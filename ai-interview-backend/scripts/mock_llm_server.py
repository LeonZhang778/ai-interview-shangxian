#!/usr/bin/env python
"""可控 mock LLM 服务（OpenAI 兼容，压测专用，主规范 §7.2「大批吞吐压测使用可控 mock provider」）。

对任意 chat/completions 请求返回固定的出题 JSON（非流式 / 流式均支持）。
评估链路拿不到 __EVALUATION_JSON__ 标记会走三级容错评分（确定性、不测评分质量）。

用法：
    .venv/Scripts/python.exe scripts/mock_llm_server.py --port 8901
"""
from __future__ import annotations

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 出题契约：裸 JSON 数组（{"questions": [...]} 是 _first_question_text 明确拒绝的形状）
PAYLOAD = [
    {"question": "请介绍一下你最有挑战的项目。"},
    {"question": "数据库慢查询怎么排查？"},
    {"question": "接口幂等如何保证？"},
    {"question": "说说你对事务隔离级别的理解。"},
    {"question": "线上问题怎么回溯？"},
]
CONTENT = json.dumps(PAYLOAD, ensure_ascii=False)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # 静默访问日志
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path.endswith("/health"):
            self._send(200, b'{"status":"ok"}')
        else:
            self._send(404, b'{"error":"not found"}')

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            body = {}
        model = body.get("model", "mock-model")
        created = int(time.time())

        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            chunks = [CONTENT[i:i + 16] for i in range(0, len(CONTENT), 16)] or [""]
            for piece in chunks:
                event = {
                    "id": "chatcmpl-mock", "object": "chat.completion.chunk",
                    "created": created, "model": model,
                    "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
                }
                self.wfile.write(f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8"))
            done = {
                "id": "chatcmpl-mock", "object": "chat.completion.chunk",
                "created": created, "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
            self.wfile.write(f"data: {json.dumps(done, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            return

        payload = {
            "id": "chatcmpl-mock", "object": "chat.completion", "created": created, "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": CONTENT},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        }
        self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8901)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"[mock-llm] listening on 127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
