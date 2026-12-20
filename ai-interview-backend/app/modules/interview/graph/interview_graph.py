"""
LangGraph 面试流程状态机

将 submit_answer / submit_answer_stream 的逻辑统一为一个图。
四个节点：load_context → evaluate → determine_next_step → persist_interview_turn

流式模式通过 asyncio.Queue 实现：evaluate 节点内部的 LLM token
实时推入队列，外层 generator 读取队列并 yield SSE 事件。

本次增强（补齐 LangGraph 不足）：
- 可观测性：trace_node 包装四个节点，记录进入/完成/耗时/异常；条件路由打印分支走向。
- 会话记忆分离：聊天历史由 load_context 从 DB 加载（长期记忆外部化），State 仅承载本轮工作记忆。

注：曾挂载进程内 MemorySaver 作为 checkpointer，现已移除，原因见 build_interview_graph。
"""

import asyncio
import functools
import logging
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.modules.interview.graph.nodes.interview_nodes import (
    determine_next_step_node,
    evaluate_node,
    load_context_node,
    persist_interview_turn_node,
)
from app.modules.interview.graph.checkpoint import redis_checkpoint_manager

logger = logging.getLogger(__name__)

_SENTINEL = object()  # 队列终止信号
_BACKGROUND_GRAPH_DRAIN_TASKS: set[asyncio.Task] = set()


# ---------------------------------------------------------------------------
# 可观测性：节点耗时 / 分支日志
# ---------------------------------------------------------------------------

def trace_node(name: str):
    """节点装饰器：记录进入、完成、耗时与异常，便于按节点埋点。

    说明：LangSmith / OpenTelemetry 接入为可选增强（需外部服务与密钥），
    此处用项目既有 logging 实现轻量、零依赖的可观测性。
    """

    def decorator(fn):
        @functools.wraps(fn)
        async def wrapper(state, runtime: Runtime[InterviewRuntimeContext] | None = None):
            start = time.perf_counter()
            logger.info(f"[graph][node={name}] ▶ 进入")
            try:
                result = await fn(state, runtime)
                dur_ms = (time.perf_counter() - start) * 1000
                logger.info(f"[graph][node={name}] ✔ 完成 耗时={dur_ms:.1f}ms")
                return result
            except Exception as e:
                dur_ms = (time.perf_counter() - start) * 1000
                logger.error(f"[graph][node={name}] ✘ 异常 耗时={dur_ms:.1f}ms err={e}")
                raise

        return wrapper

    return decorator


# ---------------------------------------------------------------------------
# State 定义
# ---------------------------------------------------------------------------

class InterviewState(TypedDict):
    """面试流程状态，所有节点共享"""

    # 输入
    interview_id: int
    user_id: int
    answer: str
    answer_message_id: int | None

    # 上下文（由 load_context 填充）
    current_question: str
    parsed_resume: dict
    chat_history: list
    history_summary: str | None  # 记忆压缩后的较早历史摘要
    questions: list
    current_index: int
    target_position: str
    resume_id: int | None
    experience_id: int | None
    scoring_rubric: dict
    question_metadata: dict

    # 评估结果（由 evaluate 填充）
    evaluation: dict
    score: float | None
    feedback: str
    skip_type: str | None

    # 后续步骤（由 determine_next_step 填充）
    next_question: str | None
    is_finished: bool
    overall_score: float

    # 错误
    error: str | None

    # 输出（由 persist_interview_turn 填充）
    result: dict


class InterviewRuntimeContext(TypedDict):
    """Request-only dependencies that must not enter persisted graph state."""

    db: object
    chunk_queue: object | None


# ---------------------------------------------------------------------------
# 图构建
# ---------------------------------------------------------------------------

def _route_after_evaluate(state: dict) -> str:
    """评估后的路由：成功走 success，降级/失败走 fallback"""
    if state.get("error"):
        logger.warning("[graph] 路由分支=fallback（上游 error，启用容错降级）")
        return "fallback"
    logger.info("[graph] 路由分支=success")
    return "success"


def build_interview_graph(checkpointer=None):
    """构建面试流程图（带条件边路由）"""
    graph = StateGraph(
        InterviewState,
        context_schema=InterviewRuntimeContext,
    )

    # 用 trace_node 包装，注入节点级可观测性
    graph.add_node("load_context", trace_node("load_context")(load_context_node))
    graph.add_node("evaluate", trace_node("evaluate")(evaluate_node))
    graph.add_node(
        "determine_next_step",
        trace_node("determine_next_step")(determine_next_step_node),
    )
    graph.add_node(
        "persist_interview_turn",
        trace_node("persist_interview_turn")(persist_interview_turn_node),
    )

    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "evaluate")
    graph.add_conditional_edges(
        "evaluate",
        _route_after_evaluate,
        {
            "success": "determine_next_step",
            "fallback": "determine_next_step",
        },
    )
    graph.add_edge("determine_next_step", "persist_interview_turn")
    graph.add_edge("persist_interview_turn", END)

    # Runtime context 中只放 AsyncSession / Queue 等请求级对象，避免进入 Redis JSON。
    # Redis Checkpoint 负责跨 Worker 共享图状态；数据库幂等约束仍是最终写入保障。
    return graph.compile(checkpointer=checkpointer)


# 模块级单例：submit 与 stream 共用同一编译图（无状态，各次调用互不影响）
interview_graph = build_interview_graph(checkpointer=redis_checkpoint_manager.saver)


# ---------------------------------------------------------------------------
# 流式执行器（SSE 用）
# ---------------------------------------------------------------------------

async def interview_graph_stream(
    input_data: dict,
    thread_id: str = "default",
    *,
    context: dict,
):
    """
    流式执行面试图，实时 yield LLM token + 最终结果。

    Args:
        input_data: 图输入状态
        thread_id:  会话标识（iv:{interview_id}:{question_index}）。
        context:    请求级依赖，不会写入 Redis Checkpoint。

    事件格式：
      {"type": "chunk", "content": "..."}     ← LLM token（逐字）
      {"type": "done", "score": 7.5, ...}     ← 最终结果
    """
    queue = asyncio.Queue()

    # 把队列注入 runtime context，evaluate 节点会把 token 推入队列；
    # queue 不进入持久化 State，避免 Redis 序列化 asyncio.Queue。
    runtime_context = dict(context)
    runtime_context["chunk_queue"] = queue

    # 后台任务执行图，完成后往队列放终止信号
    graph_task = asyncio.create_task(
        interview_graph.ainvoke(
            input_data,
            context=runtime_context,
            config={"configurable": {"thread_id": thread_id}},
        )
    )
    graph_task.add_done_callback(lambda _: queue.put_nowait(_SENTINEL))

    # 实时读取队列中的 token 并 yield。SSE 观察者关闭时，图仍须完成落库；
    # 后台排空队列，避免断开后的 token 持续占用内存。
    try:
        while True:
            chunk = await queue.get()
            if chunk is _SENTINEL:
                break
            yield {"type": "chunk", "content": chunk}
    except (GeneratorExit, asyncio.CancelledError):
        async def _drain_detached_stream():
            while not graph_task.done():
                try:
                    await asyncio.wait_for(queue.get(), timeout=5)
                except asyncio.TimeoutError:
                    pass
            try:
                await graph_task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                # 消费后台异常，避免生成器关闭后出现未检索的 Task exception。
                logger.error("[graph] 已断开的流对应图执行失败: %s", e, exc_info=True)
            while not queue.empty():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

        drain_task = asyncio.create_task(_drain_detached_stream())
        _BACKGROUND_GRAPH_DRAIN_TASKS.add(drain_task)
        drain_task.add_done_callback(_BACKGROUND_GRAPH_DRAIN_TASKS.discard)
        raise

    # 等图执行完成，取最终结果。
    # 关键兜底：图执行过程中任何异常（上游 LLM 断连/超时/节点报错）都不能让 SSE 静默中断，
    # 否则前端收不到 done 事件，会永久停留在“光标闪烁”的 think 态。
    # 此处把异常转换为显式 error 事件，保证流一定有终态。
    try:
        graph_result = await graph_task
    except Exception as e:
        logger.error(f"[graph] 图执行异常，转为 error 事件返回: {e}", exc_info=True)
        yield {"type": "error", "content": "评估服务暂时不可用，请稍后重试。"}
        return

    result = graph_result.get("result", {}) or {}
    if result.get("error"):
        logger.error(f"[graph] 图返回错误结果: {result['error']}")
        yield {"type": "error", "content": result["error"]}
        return

    yield {"type": "done", **result}
