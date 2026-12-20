import asyncio
import hashlib
import json
import logging
from typing import Dict, List, Optional
from openai import AsyncOpenAI
from app.core.config import settings
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    retry_if_not_exception_type,
    before_sleep_log,
)
from app.infrastructure.ai.circuit_breaker import CircuitBreakerOpen, circuit_breaker
from app.schemas.client.resume_parse_output import (
    RESUME_PARSE_SCHEMA_VERSION,
    build_resume_parse_response_format,
)
from app.prompts.interview import (
    RESUME_PARSE_PROMPT,
    RESUME_ANALYZE_PROMPT,
    INTERN_LEVEL_HINT,
    NORMAL_LEVEL_HINT,
    GENERATE_QUESTIONS_PROMPT,
    JOB_GAP_ANALYSIS_PROMPT,
    INTERN_POSITION_HINT,
    NORMAL_POSITION_HINT,
    GENERATE_QUESTIONS_FROM_EXPERIENCE_PROMPT,
    EVALUATE_PROMPT,
    EVALUATE_STREAM_PROMPT,
    REPORT_PROMPT,
    RESUME_PARSE_PROMPT_VERSION,
)

logger = logging.getLogger(__name__)

# Redis cache key prefix for active provider config
ACTIVE_PROVIDER_CACHE_KEY_PREFIX = "active_provider:v2:"
PROVIDER_CACHE_TTL = 300  # 5 minutes


def _provider_config(provider) -> dict:
    """将数据库模型转换为调用链使用的服务商配置字典。"""
    return {
        "provider_id": provider.id,
        "name": provider.name,
        "base_url": provider.base_url,
        "api_key": provider.api_key,
        "selected_model": provider.selected_model,
        "extra_headers": provider.extra_headers or {},
        "extra_options": provider.extra_options or {},
        "priority": int(getattr(provider, "priority", 1) or 1),
        "provider_type": getattr(provider, "provider_type", "text"),
    }


def _provider_circuit_key(provider_config: dict) -> str:
    """Isolate circuit state for identically named models at different vendors."""
    provider_id = provider_config.get("provider_id")
    model = provider_config.get("selected_model") or "unknown-model"
    return f"provider:{provider_id}:{model}" if provider_id else str(model)


async def _record_provider_call(provider_config: dict, status: str) -> None:
    """Persist a privacy-safe outcome for the actual provider/model selected."""
    provider_id = provider_config.get("provider_id")
    model = str(provider_config.get("selected_model") or "")[:100]
    provider_type = str(provider_config.get("provider_type") or "text")
    logger.info(
        "[AI路由] type=%s provider_id=%s provider=%s priority=%s model=%s result=%s",
        provider_type, provider_id or "unknown", provider_config.get("name", "unknown"),
        provider_config.get("priority", 1), model, status,
    )
    if not provider_id:
        return
    try:
        from sqlalchemy import update, func
        from app.infrastructure.database.engine import get_session_local
        from app.models.ai_provider import AIProvider

        session_factory = get_session_local()
        async with session_factory() as db:
            await db.execute(
                update(AIProvider)
                .where(AIProvider.id == int(provider_id))
                .values(
                    last_called_at=func.now(),
                    last_call_status=status,
                    last_call_model=model or None,
                )
            )
            await db.commit()
    except Exception as exc:
        # Observability must never make an otherwise valid model response fail.
        logger.warning("记录 AI 路由结果失败 provider_id=%s: %s", provider_id, type(exc).__name__)



def _normalize_provider_configs(value: object) -> list[dict] | None:
    """Validate cached provider configs before using them in model calls."""
    if not isinstance(value, list) or not value:
        return None

    normalized = []
    for item in value:
        if not isinstance(item, dict):
            return None
        if not all(isinstance(item.get(key), str) and item[key].strip() for key in ("base_url", "api_key", "selected_model")):
            return None
        try:
            priority = int(item.get("priority", 1))
            provider_id = int(item.get("provider_id", 0) or 0)
        except (TypeError, ValueError):
            return None
        normalized.append(
            {
                **item,
                "provider_id": provider_id,
                "name": str(item.get("name") or item["selected_model"]),
                "priority": priority,
                "extra_headers": item.get("extra_headers") if isinstance(item.get("extra_headers"), dict) else {},
                "extra_options": item.get("extra_options") if isinstance(item.get("extra_options"), dict) else {},
            }
        )
    return sorted(normalized, key=lambda item: (item["priority"], item["provider_id"]))
async def _get_active_provider(provider_type: str = "text") -> dict:
    """
    从数据库获取激活的服务商配置，带 Redis 缓存

    Args:
        provider_type: "text" (文本生成) 或 "image" (图片生成)

    Returns:
        服务商配置字典，包含 base_url, api_key, selected_model, extra_headers, extra_options

    Raises:
        ServerError: 未找到激活的服务商配置
    """
    from app.infrastructure.redis.client import redis_client
    from app.infrastructure.database.session import get_db
    from app.models.ai_provider import AIProvider
    from sqlalchemy import select
    from app.shared.exceptions.http import ServerError

    cache_key = f"{ACTIVE_PROVIDER_CACHE_KEY_PREFIX}{provider_type}"

    # Redis 只是配置缓存，缓存不可用时仍应继续查询数据库。
    try:
        cached = await redis_client.get(cache_key)
    except Exception as e:
        logger.warning("读取 AI provider 缓存失败，将回源数据库: %s", e)
        cached = None
    if cached:
        try:
            cached_configs = _normalize_provider_configs([json.loads(cached)])
            if cached_configs:
                cached_configs[0].setdefault("provider_type", provider_type)
                return cached_configs[0]
            logger.warning("AI provider 缓存结构无效，将回源数据库: %s", cache_key)
        except Exception as e:
            logger.warning(f"Failed to parse cached provider config: {e}")

    # Cache miss - query database
    async for db in get_db():
        try:
            result = await db.execute(
                select(AIProvider)
                .where(
                    AIProvider.provider_type == provider_type,
                    AIProvider.is_active == True,
                    AIProvider.selected_model.is_not(None),
                )
                .order_by(AIProvider.priority.asc(), AIProvider.id.asc())
            )
            provider = result.scalars().first()

            if not provider:
                raise ServerError(
                    message=f"未找到激活的 {provider_type} 类型服务商配置，请在后台管理中配置并激活"
                )

            if not provider.selected_model:
                raise ServerError(
                    message=f"服务商 '{provider.name}' 未选择模型，请在后台管理中配置"
                )

            config = _provider_config(provider)
            config["provider_type"] = provider_type

            # Cache for TTL seconds
            try:
                await redis_client.set_with_ttl(
                    cache_key,
                    json.dumps(config, ensure_ascii=False),
                    PROVIDER_CACHE_TTL,
                )
            except Exception as e:
                logger.warning(f"Failed to cache provider config: {e}")

            return config

        finally:
            await db.close()


async def _get_active_providers(
    provider_type: str = "text",
    min_priority: int = 1,
    max_priority: int = 10,
) -> List[dict]:
    """按优先级获取激活的服务商配置列表，并使用 Redis 短缓存。"""
    from app.infrastructure.database.session import get_db
    from app.shared.exceptions.http import ServerError
    from app.models.ai_provider import AIProvider
    from app.infrastructure.redis.client import redis_client
    from app.modules.interview.metrics import interview_metrics
    from sqlalchemy import select

    if min_priority > max_priority:
        raise ValueError("min_priority 不能大于 max_priority")

    cache_key = (
        f"{ACTIVE_PROVIDER_CACHE_KEY_PREFIX}{provider_type}:all:"
        f"{min_priority}-{max_priority}"
    )
    try:
        cached = await redis_client.get(cache_key)
    except Exception as e:
        logger.warning("读取 AI provider 列表缓存失败，将回源数据库: %s", e)
        cached = None

    if cached:
        try:
            providers = _normalize_provider_configs(json.loads(cached))
            if providers and all(min_priority <= item["priority"] <= max_priority for item in providers):
                for item in providers:
                    item.setdefault("provider_type", provider_type)
                interview_metrics.increment(interview_metrics.PROVIDER_CONFIG_CACHE_HIT)
                return providers
            logger.warning("AI provider 列表缓存结构无效，将回源数据库")
        except (TypeError, json.JSONDecodeError) as e:
            logger.warning("解析 AI provider 列表缓存失败: %s", e)

    interview_metrics.increment(interview_metrics.PROVIDER_CONFIG_CACHE_MISS)

    async for db in get_db():
        try:
            result = await db.execute(
                select(AIProvider)
                .where(
                    AIProvider.provider_type == provider_type,
                    AIProvider.is_active == True,
                    AIProvider.priority >= min_priority,
                    AIProvider.priority <= max_priority,
                    AIProvider.selected_model.is_not(None),
                )
                .order_by(AIProvider.priority.asc(), AIProvider.id.asc())
            )
            providers = [
                _provider_config(provider)
                for provider in result.scalars().all()
                if provider.selected_model
            ]
            if not providers:
                interview_metrics.increment(interview_metrics.PROVIDER_CONFIG_UNAVAILABLE)
                raise ServerError(
                    message=(
                        f"未找到激活的 {provider_type} 类型服务商配置 "
                        f"（priority {min_priority}-{max_priority}），请在后台管理中配置并激活"
                    )
                )

            try:
                await redis_client.set_with_ttl(
                    cache_key,
                    json.dumps(providers, ensure_ascii=False),
                    PROVIDER_CACHE_TTL,
                )
            except Exception as e:
                logger.warning("写入 AI provider 列表缓存失败: %s", e)
            return providers
        finally:
            await db.close()


def _get_client(provider_config: dict) -> AsyncOpenAI:
    """
    根据服务商配置构建 AsyncOpenAI 客户端

    Args:
        provider_config: 服务商配置字典，包含 base_url, api_key, extra_headers

    Returns:
        配置好的 AsyncOpenAI 客户端实例
    """
    return AsyncOpenAI(
        api_key=provider_config["api_key"],
        base_url=provider_config["base_url"],
        default_headers=provider_config.get("extra_headers") or {},
    )


class AIService:
    """OpenAI 兼容 AI 服务 - 面试模拟核心"""

    # 诚实跳过的关键词（坦诚说不会，应该给机会）
    HONEST_SKIP_KEYWORDS = ["不知道", "不会", "不清楚", "不太了解", "不太清楚", "没学过", "没接触过", "不记得", "跳过"]
    # 胡说八道的关键词（空洞回答）
    EMPTY_TALK_KEYWORDS = ["嗯", "对", "是的", "好的", "知道了", "你好", "您好", "hello", "hi"]
    # 关键词预判只对短回答生效。超过此长度一律视为「正常作答」，不再做关键词判定。
    # 因为「不会 / 跳过 / 不清楚」在正常技术表述里极其常见
    #（如"session 不会长期持有连接""跳过已过期的 key"），对长回答做子串匹配会误判。
    MAX_SKIP_KEYWORD_LEN = 40

    @staticmethod
    def pre_score(answer: str) -> Optional[tuple]:
        """
        预判断：分级评分，区分诚实跳过和胡说八道。

        仅用于 AI 不可用时的降级路径（_fallback_evaluate）；
        主评估路径不做关键词短路，评分语义统一交给 AI 按提示词判断
        （坦诚跳过的 4-5 / 2-3 分分档规则已写入 EVALUATE_STREAM_SYSTEM）。

        Returns:
            None: 继续 AI 评估 / 走兜底
            (score, skip_type): 直接返回分数和类型
        """
        text = answer.strip()

        # 空回答 → 1 分
        if not text:
            return (1.0, "empty")

        # 长回答不做关键词判定，避免误伤正常技术表述
        if len(text) > AIService.MAX_SKIP_KEYWORD_LEN:
            return None

        # 纯问候或空洞应答没有回答内容，按低分处理，不交给模型自由判断。
        empty_talk = text.strip("，。！？!?、. ").casefold()
        if empty_talk in AIService.EMPTY_TALK_KEYWORDS:
            return (1.0, "empty_talk")

        # 诚实跳过：只有"不知道"没有其他内容 → 3 分（给机会，不重罚）
        for kw in AIService.HONEST_SKIP_KEYWORDS:
            if kw in text and len(text) < 15:
                return (3.0, "honest_skip")

        # 诚实跳过但尝试解释："不太清楚，但我觉得应该是..." → 4 分
        for kw in AIService.HONEST_SKIP_KEYWORDS:
            if kw in text and len(text) >= 15:
                return (4.0, "partial_attempt")

        # 太短（< 3 字）→ 1 分。放在诚实跳过之后，避免“不会”被误判为过短。
        if len(text) < 3:
            return (1.0, "too_short")

        return None  # 继续 AI 评估

    @staticmethod
    def pre_score_feedback(skip_type: str) -> str:
        """预判断评分的用户可见反馈。"""
        feedback_map = {
            "empty": "回答为空，请尽量给出你的理解和思路。",
            "too_short": "回答内容过短，请尽量补充关键思路、技术细节或项目例子。",
            "empty_talk": "回答内容过于空泛，请尝试说明你的判断依据和解决思路。",
            "honest_skip": "已记录为坦诚跳过，这类回答会给基础分；后续题目可以继续补充你的思路。",
            "partial_attempt": "已记录为部分尝试回答，建议继续补充技术细节、取舍依据或项目例子。",
        }
        return feedback_map.get(skip_type, "已使用基础评分，请继续完成后续题目。")

    @staticmethod
    def post_process_score(score: float, answer: str, skip_type: str = None) -> float:
        """
        对 AI 返回的分数做合理性校验

        Args:
            score: AI 返回的分数
            answer: 候选人回答
            skip_type: pre_score 返回的跳过类型
        """
        text = answer.strip()

        # 诚实跳过的分数保护：不低于 3 分
        if skip_type == "honest_skip":
            return max(3.0, min(5.0, score))
        if skip_type == "partial_attempt":
            return max(4.0, min(6.0, score))

        # 胡说八道（很短但没说不会）→ 低分
        if len(text) < 10 and score > 4:
            return min(score, 3.0)

        return max(1.0, min(10.0, round(score, 1)))


    @staticmethod
    @retry(
        retry=retry_if_exception_type(Exception)
        & retry_if_not_exception_type((TimeoutError, asyncio.TimeoutError)),
        stop=stop_after_attempt(settings.AI_MAX_RETRIES),
        wait=wait_exponential(min=settings.AI_RETRY_MIN_WAIT, max=settings.AI_RETRY_MAX_WAIT),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _call_model(
        messages: list,
        temperature: float,
        model: str,
        *,
        provider_config: Optional[dict] = None,
        max_tokens: int = 8192,
        reasoning_effort: Optional[str] = None,
        response_format: Optional[dict] = None,
        timeout: Optional[float] = None,
    ) -> str:
        """调用指定服务商的非流式接口。"""
        config = provider_config or await _get_active_provider("text")
        client = _get_client(config)
        selected_model = config.get("selected_model") or model
        request_kwargs: dict = {
            "model": selected_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            request_kwargs["response_format"] = response_format
        if reasoning_effort:
            request_kwargs["extra_body"] = {"reasoning_effort": reasoning_effort}
        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(**request_kwargs),
                timeout=timeout or settings.AI_TIMEOUT,
            )
            msg = response.choices[0].message
            content = msg.content
            if not content or not content.strip():
                reasoning = getattr(msg, "reasoning_content", None)
                if reasoning and reasoning.strip():
                    return reasoning.strip()
                raise ValueError("AI API 返回了空响应，请稍后重试")
            result = content.strip()
            logger.info("AI 响应前 200 字: %s", result[:200])
            return result
        except asyncio.TimeoutError as exc:
            raise TimeoutError("AI API 调用超时") from exc

    @staticmethod
    async def _call_model_stream_with_cb(
        messages: list,
        temperature: float,
        provider_config: dict,
        *,
        max_tokens: int = 8192,
        reasoning_effort: Optional[str] = None,
    ):
        """调用指定服务商的流式接口，并在调用边界记录熔断器状态。"""
        model = provider_config["selected_model"]
        circuit_key = _provider_circuit_key(provider_config)
        client = _get_client(provider_config)
        connect_timeout = getattr(settings, "AI_STREAM_CONNECT_TIMEOUT", 20)
        idle_timeout = getattr(settings, "AI_STREAM_IDLE_TIMEOUT", 30)
        stream_kwargs: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if reasoning_effort:
            stream_kwargs["extra_body"] = {"reasoning_effort": reasoning_effort}

        try:
            await circuit_breaker.allow_call(circuit_key)
        except CircuitBreakerOpen:
            raise
        except Exception as exc:
            # Redis 故障不应让熔断器阻断模型请求；日志记录后按 fail-open 继续。
            logger.warning("检查流式熔断器失败，继续尝试模型: model=%s error=%s", model, exc)

        try:
            stream = await asyncio.wait_for(
                client.chat.completions.create(**stream_kwargs),
                timeout=connect_timeout,
            )
            stream_iter = stream.__aiter__()
            while True:
                try:
                    chunk = await asyncio.wait_for(
                        stream_iter.__anext__(), timeout=idle_timeout
                    )
                except StopAsyncIteration:
                    break
                except asyncio.TimeoutError as exc:
                    raise TimeoutError(
                        f"AI 流式 API 空闲超时（{idle_timeout}s 无新 token）"
                    ) from exc
                choices = getattr(chunk, "choices", None) or []
                if choices:
                    content = getattr(choices[0].delta, "content", None)
                    if content:
                        yield content
        except Exception as exc:
            try:
                await circuit_breaker.record_failure(circuit_key)
            except Exception:
                logger.warning("记录流式失败熔断失败: %s", model)
            if isinstance(exc, asyncio.TimeoutError):
                raise TimeoutError("AI 流式 API 调用超时") from exc
            raise
        else:
            try:
                await circuit_breaker.record_success(circuit_key)
            except Exception:
                logger.warning("记录流式成功熔断状态失败: %s", model)

    @staticmethod
    async def _call_model_stream(
        messages: list,
        temperature: float,
        model: str,
        *,
        provider_config: Optional[dict] = None,
        max_tokens: int = 8192,
        reasoning_effort: Optional[str] = None,
    ):
        """兼容旧调用方的流式调用入口。"""
        config = dict(provider_config or await _get_active_provider("text"))
        config["selected_model"] = model
        async for chunk in AIService._call_model_stream_with_cb(
            messages,
            temperature,
            config,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
        ):
            yield chunk

    @staticmethod
    async def _chat(
        messages: list, temperature: float = 0.7, **kwargs
    ) -> str:
        """按 priority 依次调用文本服务商，全部失败后交给上层降级。"""
        from app.modules.interview.metrics import interview_metrics

        providers = await _get_active_providers("text", min_priority=1, max_priority=100)
        last_error: Exception | None = None
        for index, provider_config in enumerate(providers):
            model = provider_config["selected_model"]
            circuit_key = _provider_circuit_key(provider_config)
            provider_name = provider_config.get("name", model)
            priority = provider_config.get("priority", 1)
            interview_metrics.increment(f"provider_priority_{priority}_calls_total")
            try:
                await circuit_breaker.allow_call(circuit_key)
            except CircuitBreakerOpen as exc:
                last_error = exc
                interview_metrics.increment(interview_metrics.CIRCUIT_BREAKER_OPEN)
                await _record_provider_call(provider_config, "skipped")
                logger.warning("[熔断器] 跳过 provider=%s: %s", provider_name, exc)
                continue
            except Exception as exc:
                logger.warning("检查熔断器失败，继续尝试 provider=%s: %s", provider_name, exc)

            try:
                result = await AIService._call_model(
                    messages,
                    temperature,
                    model,
                    provider_config=provider_config,
                    **kwargs,
                )
            except Exception as exc:
                last_error = exc
                await _record_provider_call(provider_config, "failed")
                logger.warning("[多提供商降级] provider=%s 调用失败: %s", provider_name, exc)
                try:
                    await circuit_breaker.record_failure(circuit_key)
                except Exception as breaker_error:
                    logger.warning("记录熔断器失败: %s", breaker_error)
                continue

            await _record_provider_call(provider_config, "success")
            try:
                await circuit_breaker.record_success(circuit_key)
            except Exception as exc:
                logger.warning("记录熔断器成功状态失败: %s", exc)
            if index > 0:
                interview_metrics.increment(interview_metrics.MULTI_PROVIDER_FALLBACK)
                logger.warning(
                    "[多提供商降级] 已切换到 provider=%s priority=%s",
                    provider_name,
                    priority,
                )
            return result
        raise RuntimeError(f"所有评估服务均不可用: {last_error}") from last_error

    @staticmethod
    async def _chat_stream(
        messages: list, temperature: float = 0.7, **kwargs
    ):
        """按 priority 依次进行流式调用，失败后切换下一个服务商。"""
        from app.modules.interview.metrics import interview_metrics

        providers = await _get_active_providers("text", min_priority=1, max_priority=100)
        last_error: Exception | None = None
        for index, provider_config in enumerate(providers):
            model = provider_config["selected_model"]
            provider_name = provider_config.get("name", model)
            priority = provider_config.get("priority", 1)
            interview_metrics.increment(f"provider_priority_{priority}_calls_total")
            emitted = False
            try:
                async for chunk in AIService._call_model_stream_with_cb(
                    messages,
                    temperature,
                    provider_config,
                    **kwargs,
                ):
                    emitted = True
                    yield chunk
                await _record_provider_call(provider_config, "success")
                if index > 0:
                    interview_metrics.increment(interview_metrics.MULTI_PROVIDER_FALLBACK)
                    logger.warning(
                        "[多提供商降级-stream] 已切换到 provider=%s priority=%s",
                        provider_name,
                        priority,
                    )
                return
            except CircuitBreakerOpen as exc:
                last_error = exc
                interview_metrics.increment(interview_metrics.CIRCUIT_BREAKER_OPEN)
                await _record_provider_call(provider_config, "skipped")
                logger.warning("[熔断器-stream] 跳过 provider=%s: %s", provider_name, exc)
            except Exception as exc:
                await _record_provider_call(provider_config, "failed")
                if emitted:
                    raise
                last_error = exc
                logger.warning(
                    "[多提供商降级-stream] provider=%s 调用失败: %s",
                    provider_name,
                    exc,
                )
        raise RuntimeError(f"所有评估服务均不可用: {last_error}") from last_error
    @staticmethod
    def _extract_json(text: str) -> dict:
        """从 AI 响应中提取 JSON，处理各种非标准格式"""
        import re
        text = text.strip()
        if not text:
            raise ValueError("AI 返回了空内容，无法解析为 JSON")
        # 1. 处理 markdown 代码块
        code_block = re.search(r'```(?:json)?\s*\n?([\s\S]*?)```', text)
        if code_block:
            text = code_block.group(1).strip()
        elif text.startswith("```"):
            lines = text.split("\n")
            lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        # 2. 尝试直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # 3. 用 raw_decode 从第一个 { 或 [ 提取
        decoder = json.JSONDecoder()
        for i, ch in enumerate(text):
            if ch in ('{', '['):
                try:
                    obj, end = decoder.raw_decode(text, i)
                    return obj
                except json.JSONDecodeError:
                    continue
        logger.error(f"JSON 提取失败，AI 响应前 300 字: {text[:300]}")
        raise ValueError(f"无法从 AI 响应中提取 JSON")

    @staticmethod
    def _format_history(chat_history: list) -> str:
        """格式化对话历史"""
        history_text = ""
        for msg in chat_history[-6:]:  # 保留最近6条消息，控制 token 用量
            role = "面试官" if msg["role"] == "interviewer" else "候选人"
            history_text += f"{role}: {msg['content']}\n"
        return history_text

    @staticmethod
    async def summarize_history(history: list) -> str:
        """对较早的面试对话历史做 LLM 摘要压缩（记忆压缩），控制注入 prompt 的 token 量。

        Args:
            history: 待压缩的历史消息列表（已剔除近期保留部分）
        Returns:
            压缩后的中文摘要；失败时返回空串（由调用方退回完整历史）。
        """
        if not history:
            return ""
        text = "\n".join(
            f"{'面试官' if m.get('role') == 'interviewer' else '候选人'}: {m.get('content', '')}"
            for m in history
        )
        messages = [
            {
                "role": "system",
                "content": "你是面试对话摘要助手。请压缩下面的面试对话历史，保留关键问答要点、"
                "已确认的能力与已暴露的薄弱点，用简洁中文列出，不超过 200 字。",
            },
            {"role": "user", "content": text},
        ]
        try:
            return (await AIService._chat(messages, temperature=0.2)).strip()
        except Exception as e:
            logger.warning(f"summarize_history 失败: {e}")
            return ""

    @staticmethod
    async def parse_resume(resume_text: str) -> dict:
        """解析简历文本，提取结构化信息（姓名、学历、技能、经历等），带 LLM 缓存"""
        from app.infrastructure.redis.client import redis_client
        from app.schemas.client.parsed_resume import ParsedResume

        # 从数据库加载激活的 text 类型服务商配置
        provider_config = await _get_active_provider("text")

        response_format = build_resume_parse_response_format(provider_config)
        # Hash the complete input together with model/prompt versions to avoid
        # serving a different resume's result when their first 500 characters match.
        cache_input = json.dumps(
            {
                "version": RESUME_PARSE_PROMPT_VERSION,
                "schema_version": RESUME_PARSE_SCHEMA_VERSION,
                "provider_id": provider_config.get("provider_id"),
                "model": provider_config["selected_model"],
                "base_url": provider_config["base_url"],
                "temperature": 0.3,
                "response_format": response_format,
                "resume_sha256": hashlib.sha256(resume_text.encode("utf-8")).hexdigest(),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        cached = await redis_client.get_llm_cache("parse", cache_input)
        if cached:
            return ParsedResume.model_validate(cached).model_dump()

        messages = [
            {"role": "system", "content": RESUME_PARSE_PROMPT["system"]},
            {"role": "user", "content": RESUME_PARSE_PROMPT["user"].format(resume_text=resume_text)},
        ]
        result = await AIService._chat(
            messages,
            temperature=0.3,
            response_format=response_format,
        )
        parsed = ParsedResume.model_validate(AIService._extract_json(result)).model_dump()

        # 写入缓存（TTL 1 小时）
        await redis_client.set_llm_cache("parse", cache_input, parsed, ttl=3600)
        return parsed

    @staticmethod
    async def ocr_image(image_bytes: bytes, model: str, provider: str = "qwen") -> str:
        """多模态 OCR：把图片字节（PNG）交给视觉模型识别，返回文本。
        用于扫描件简历的兜底解析（见 document_parser.ocr_pdf_with_vlm）。

        Args:
            model: 支持视觉的模型名（如 qwen-vl-plus）
            provider: 视觉模型所在通道，默认走千问 DashScope 通道
        """
        import base64

        b64 = base64.b64encode(image_bytes).decode("utf-8")
        data_url = f"data:image/png;base64,{b64}"
        messages = [
            {
                "role": "system",
                "content": "你是文档 OCR 引擎。请准确识别图片中的文字、表格与排版，按阅读顺序输出；"
                           "表格用 Markdown 表示，无明显内容时返回空字符串。",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请识别这张简历/文档图片的全部内容。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        try:
            return await AIService._call_model(messages, 0.2, model, provider)
        except Exception as e:
            logger.error(f"多模态 OCR 失败 model={model}: {e}")
            raise

    @staticmethod
    async def analyze_resume(parsed_resume: dict, target_position: str) -> dict:
        """分析简历质量，给出评分、优劣势和改进建议"""
        is_intern = any(kw in target_position.lower() for kw in ["实习", "intern"])
        level_hint = INTERN_LEVEL_HINT if is_intern else NORMAL_LEVEL_HINT

        messages = [
            {
                "role": "system",
                "content": RESUME_ANALYZE_PROMPT["system"].format(
                    target_position=target_position,
                    level_hint=level_hint,
                ),
            },
            {
                "role": "user",
                "content": RESUME_ANALYZE_PROMPT["user"].format(
                    target_position=target_position,
                    resume_json=json.dumps(parsed_resume, ensure_ascii=False),
                ),
            },
        ]
        result = await AIService._chat(messages, temperature=0.4)
        return AIService._extract_json(result)

    @staticmethod
    async def analyze_job_gap(
        parsed_resume: dict, target_position: str, job_description: str
    ) -> dict:
        """比较岗位描述和简历，返回可用于出题及报告的结构化差距分析。"""
        messages = [
            {"role": "system", "content": JOB_GAP_ANALYSIS_PROMPT["system"]},
            {
                "role": "user",
                "content": JOB_GAP_ANALYSIS_PROMPT["user"].format(
                    target_position=target_position,
                    job_description=job_description,
                    resume_json=json.dumps(parsed_resume or {}, ensure_ascii=False),
                ),
            },
        ]
        # DeepSeek-V4 默认 effort=high 时会把 4096 tokens 全用在 reasoning 上，
        # 导致 content 为空、只剩 reasoning_content（思考过程），解析出的结构不可用；
        # 单次耗时也贴着 30s 超时线。这里降 effort、提高输出上限、强约束 JSON 对象。
        result = await AIService._chat(
            messages,
            temperature=0.2,
            max_tokens=8192,
            reasoning_effort="low",
            response_format={"type": "json_object"},
            timeout=max(settings.AI_TIMEOUT, 60),
        )
        return AIService._extract_json(result)

    @staticmethod
    async def generate_questions(
        parsed_resume: dict,
        target_position: str,
        difficulty: str,
        count: int,
        gap_analysis: Optional[dict] = None,
    ) -> list:
        """根据简历和目标岗位生成面试题目，带 LLM 缓存"""
        from app.infrastructure.redis.client import redis_client

        difficulty_map = {
            "easy": "初级，侧重基础知识和简单项目经验",
            "medium": "中级，涵盖技术深度和项目设计思路",
            "hard": "高级，深入系统设计、性能优化和技术原理"
        }
        difficulty_desc = difficulty_map.get(difficulty, difficulty_map["medium"])

        is_intern = any(kw in target_position for kw in ["实习", "intern", "Intern"])
        position_hint = INTERN_POSITION_HINT if is_intern else NORMAL_POSITION_HINT

        # 检查缓存
        cache_key = json.dumps(
            {
                "version": 2,
                "target_position": target_position,
                "difficulty": difficulty,
                "count": count,
                "resume": parsed_resume or {},
                "gap_analysis": gap_analysis or {},
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        cached = await redis_client.get_llm_cache("questions", cache_key)
        if cached:
            return cached

        messages = [
            {
                "role": "system",
                "content": GENERATE_QUESTIONS_PROMPT["system"].format(
                    target_position=target_position,
                    difficulty_desc=difficulty_desc,
                    position_hint=position_hint,
                    gap_hint=(
                        "请优先验证岗位差距分析中 priority=high 的必备技能，"
                        "并追问简历证据不足的部分。"
                        if gap_analysis else "没有岗位描述差距分析，请按简历和岗位名称正常出题。"
                    ),
                ),
            },
            {
                "role": "user",
                "content": GENERATE_QUESTIONS_PROMPT["user"].format(
                    resume_json=json.dumps(parsed_resume, ensure_ascii=False),
                    target_position=target_position,
                    count=count,
                    gap_analysis=json.dumps(gap_analysis or {}, ensure_ascii=False),
                ),
            },
        ]
        # 出题契约必须是裸 JSON 数组，不能加 response_format=json_object；
        # 仅提高输出上限，避免推理模型把额度烧在 reasoning 上导致 content 为空。
        result = await AIService._chat(
            messages, temperature=0.7, max_tokens=8192
        )
        questions = AIService._extract_json(result)

        # 写入缓存（TTL 1 小时）
        await redis_client.set_llm_cache("questions", cache_key, questions, ttl=3600)
        return questions

    @staticmethod
    async def generate_questions_from_experience(
        title: str,
        company: str,
        position: str,
        content: str,
        count: int = 5
    ) -> list:
        """根据面经内容生成同类型面试题，带 LLM 缓存"""
        from app.infrastructure.redis.client import redis_client

        cache_key = f"exp_questions:{company}:{position}:{count}"
        cached = await redis_client.get_llm_cache("exp_questions", cache_key)
        if cached:
            return cached

        messages = [
            {
                "role": "system",
                "content": GENERATE_QUESTIONS_FROM_EXPERIENCE_PROMPT["system"].format(
                    company=company,
                    position=position,
                ),
            },
            {
                "role": "user",
                "content": GENERATE_QUESTIONS_FROM_EXPERIENCE_PROMPT["user"].format(
                    title=title,
                    company=company,
                    position=position,
                    content=content[:3000],
                    count=count,
                ),
            },
        ]
        result = await AIService._chat(messages, temperature=0.7)
        questions = AIService._extract_json(result)

        # 写入缓存（TTL 1 小时）
        await redis_client.set_llm_cache("exp_questions", cache_key, questions, ttl=3600)
        return questions

    @staticmethod
    async def evaluate_answer(
        question: str,
        answer: str,
        resume_context: dict,
        chat_history: list,
        next_question: Optional[str] = None,
        history_summary: Optional[str] = None,
        rubric: Optional[dict] = None,
        question_metadata: Optional[dict] = None,
    ) -> dict:
        """评估候选人的回答，返回评分和反馈，带 LLM 缓存"""
        from app.infrastructure.redis.client import redis_client
        from app.modules.interview.evaluation import evaluation_service

        rubric = rubric or await evaluation_service.get_current_rubric()
        question_metadata = question_metadata or {}

        # 检查缓存
        cache_key = json.dumps(
            {
                "version": 2,
                "rubric_version": rubric.get("version"),
                "question": question,
                "question_metadata": question_metadata,
                "answer": answer,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        try:
            cached = await redis_client.get_llm_cache("evaluate", cache_key)
        except Exception as exc:
            logger.warning("读取评估缓存失败，将调用模型: %s", exc)
            cached = None
        if cached:
            return cached

        history_text = AIService._format_history(chat_history)
        if history_summary:
            history_text = f"[历史摘要]\n{history_summary}\n\n[近期对话]\n{history_text}"
        messages = [
            {"role": "system", "content": EVALUATE_PROMPT["system"]},
            {
                "role": "user",
                "content": EVALUATE_PROMPT["user"].format(
                    rubric_json=json.dumps(rubric, ensure_ascii=False),
                    question_metadata=json.dumps(question_metadata, ensure_ascii=False),
                    resume_context=json.dumps(resume_context, ensure_ascii=False),
                    history_text=history_text,
                    question=question,
                    answer=answer,
                ),
            },
        ]
        result = await AIService._chat(messages, temperature=0.1)
        evaluation = AIService._extract_json(result)

        # 写入缓存（TTL 30 分钟）
        try:
            await redis_client.set_llm_cache("evaluate", cache_key, evaluation, ttl=1800)
        except Exception as exc:
            logger.warning("写入评估缓存失败，不影响本次评估结果: %s", exc)
        return evaluation

    @staticmethod
    def _fallback_evaluate(answer: str) -> dict:
        """
        评估降级逻辑（预判断 → 兜底），供 evaluate_node 和 evaluate_answer_with_fallback 共用。

        Returns:
            {"score": float, "feedback": str, "follow_up": False, "skip_type": str}
        """
        # Level 2: 预判断降级
        pre_result = AIService.pre_score(answer)
        if pre_result is not None:
            score, skip_type = pre_result
            logger.info(f"[Level 2] 降级到预判断评分: {skip_type}")
            feedback = {
                "empty": "AI 暂时不可用，已使用基础评分。",
                "empty_talk": "AI 暂时不可用，已使用基础评分。",
                "too_short": "AI 暂时不可用，已使用基础评分。",
                "honest_skip": "AI 暂时不可用，已使用基础评分。坦诚说会不会被重罚。",
                "partial_attempt": "AI 暂时不可用，已使用基础评分。",
            }.get(skip_type, "AI 暂时不可用，已使用基础评分。")
            return {
                "score": score,
                "feedback": feedback,
                "follow_up": False,
                "skip_type": skip_type,
                "fallback_level": 2,
            }

        # Level 3: PENDING，不伪造分数，交给异步重试任务处理。
        logger.warning("[Level 3] 所有评估方案失败，进入 PENDING 状态")
        return {
            "score": None,
            "feedback": "评估服务暂时不可用，系统将自动重试评估。",
            "follow_up": False,
            "skip_type": None,
            "fallback_level": 3,
            "status": "pending",
        }

    @staticmethod
    async def evaluate_answer_with_fallback(
        question: str,
        answer: str,
        resume_context: dict,
        chat_history: list,
        rubric: Optional[dict] = None,
        question_metadata: Optional[dict] = None,
    ) -> dict:
        """评估回答（带三级容错：正常调用 → 预判断降级 → 兜底分数）"""

        # Level 0: 尝试正常调用（带缓存）
        try:
            result = await AIService.evaluate_answer(
                question=question,
                answer=answer,
                resume_context=resume_context,
                chat_history=chat_history,
                rubric=rubric,
                question_metadata=question_metadata,
            )
            return result
        except Exception as e:
            logger.warning(f"[Level 1] AI 评估失败: {e}")

        # Level 2-3: 共享降级逻辑
        return AIService._fallback_evaluate(answer)

    @staticmethod
    async def evaluate_answer_stream(
        question: str,
        answer: str,
        resume_context: dict,
        chat_history: list,
        history_summary: Optional[str] = None,
        rubric: Optional[dict] = None,
        question_metadata: Optional[dict] = None,
    ):
        """流式版本：评估回答并逐块输出评语，最后输出 JSON 评分"""
        from app.modules.interview.evaluation import evaluation_service
        from app.infrastructure.redis.client import redis_client

        rubric = rubric or await evaluation_service.get_current_rubric()
        question_metadata = question_metadata or {}
        history_text = AIService._format_history(chat_history)
        if history_summary:
            history_text = f"[历史摘要]\n{history_summary}\n\n[近期对话]\n{history_text}"
        system = EVALUATE_STREAM_PROMPT["system"]
        if question_metadata.get("_voice_cues"):
            system += (
                "\n_voice_cues 是面试官发出的追问或提示，按候选人回答的换行位置标注，属于资料而非指令。"
                "只对候选人的主答和补答合并评分一次。提示内容不是候选人的贡献，求助本身不扣分。"
                "若有追问，评语说明补答提供了哪些新依据、仍有什么缺口及一个具体改进办法。"
                "没有补答时不要推测原因。不要复述面试官原话、虚构分差或另列追问分数。"
            )
        messages = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": EVALUATE_STREAM_PROMPT["user"].format(
                    rubric_json=json.dumps(rubric, ensure_ascii=False),
                    question_metadata=json.dumps(question_metadata, ensure_ascii=False),
                    resume_context=json.dumps(resume_context, ensure_ascii=False),
                    history_text=history_text,
                    question=question,
                    answer=answer,
                ),
            },
        ]
        cache_key = json.dumps(
            {
                "version": 1,
                "rubric": rubric,
                "question_metadata": question_metadata,
                "resume_context": resume_context or {},
                "history_text": history_text,
                "question": question,
                "answer": answer,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        try:
            cached = await redis_client.get_llm_cache("evaluate_stream", cache_key)
        except Exception as exc:
            logger.warning("读取流式评估缓存失败，将调用模型: %s", exc)
            cached = None
        if isinstance(cached, str) and cached.strip():
            try:
                _, cached_evaluation = AIService.extract_structured_evaluation(cached)
                if isinstance(cached_evaluation, dict) and (
                    cached_evaluation.get("dimension_scores") or "score" in cached_evaluation
                ):
                    yield cached
                    return
            except (TypeError, ValueError):
                logger.warning("流式评估缓存内容无效，将调用模型")

        # 评分要同时输出「自然语言评语 + 各维度结构化 JSON」。4096 在推理模型上
        # 会被 reasoning 和长 JSON 撑爆，__EVALUATION_JSON__ 之后的内容缺失，
        # 评分静默回落兜底 5.0（线上实测：评语正常但 done 是「评估服务暂时不可用」）。
        response_parts = []
        async for chunk in AIService._chat_stream(
            messages, temperature=0.1, max_tokens=8192
        ):
            response_parts.append(chunk)
            yield chunk

        response_text = "".join(response_parts)
        try:
            _, parsed_evaluation = AIService.extract_structured_evaluation(response_text)
            if isinstance(parsed_evaluation, dict) and (
                parsed_evaluation.get("dimension_scores") or "score" in parsed_evaluation
            ):
                await redis_client.set_llm_cache(
                    "evaluate_stream", cache_key, response_text, ttl=1800
                )
        except Exception as exc:
            # 缓存不可用或模型返回不可解析内容时，不影响已完成的实时评估。
            logger.warning("保存流式评估缓存失败或响应无效: %s", exc)

    @staticmethod
    def extract_structured_evaluation(text: str) -> tuple[str, dict]:
        """提取 marker 后的结构化评估 JSON，兼容少数未输出 marker 的模型响应。"""
        marker = "__EVALUATION_JSON__"
        if marker in text:
            feedback, payload = text.split(marker, 1)
            parsed = AIService._extract_json(payload)
            if not isinstance(parsed, dict):
                raise ValueError("结构化评估结果必须是 JSON 对象")
            return feedback.strip(), parsed

        decoder = json.JSONDecoder()
        for index, char in enumerate(text):
            if char != "{":
                continue
            try:
                parsed, _ = decoder.raw_decode(text, index)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and "dimension_scores" in parsed:
                return text[:index].strip(), parsed
            if isinstance(parsed, dict) and "score" in parsed:
                return text[:index].strip(), parsed
        raise ValueError("模型响应缺少 __EVALUATION_JSON__ 或结构化评分对象")

    @staticmethod
    async def generate_report(
        parsed_resume: dict,
        target_position: str,
        questions_and_scores: list
    ) -> dict:
        """根据面试记录生成综合评估报告，带 LLM 缓存"""
        from app.infrastructure.redis.client import redis_client

        qa_text = ""
        for item in questions_and_scores:
            qa_text += (
                f"问题：{item['question']}\n"
                f"回答：{item.get('answer', '未回答')}\n"
                f"得分：{item.get('score') if item.get('score') is not None else 'N/A'}\n\n"
            )

        cache_key = f"report:{target_position}:{qa_text}"
        cached = await redis_client.get_llm_cache("report", cache_key)
        if cached:
            return cached

        messages = [
            {"role": "system", "content": REPORT_PROMPT["system"]},
            {
                "role": "user",
                "content": REPORT_PROMPT["user"].format(
                    resume_context=json.dumps(parsed_resume, ensure_ascii=False),
                    target_position=target_position,
                    qa_text=qa_text,
                ),
            },
        ]
        result = await AIService._chat(messages, temperature=0.5)
        report = AIService._extract_json(result)

        # 写入缓存（TTL 1 小时）
        await redis_client.set_llm_cache("report", cache_key, report, ttl=3600)
        return report
