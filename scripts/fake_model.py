"""Deterministic OpenAI-compatible stub for CI and local UI smoke."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

FIRST = {
    "judge": [],
    "explain": [{
        "path": "service/orders.py", "line": 1,
        "why": "取消函数少了一个 reason 参数，静态导入方仍按旧位置参数调用时会直接失败。",
        "confidence": "high",
    }],
    "generate": [{
        "title": "为 cancel 的参数变化补兼容验证",
        "detail": "先跑调用方导入 smoke，再覆盖省略 reason 与显式传 reason 两条路径。",
        "checklist": ["导入 web.cancel_route 并调用一次", "确认测试仍按旧签名传参"],
    }],
    "tool_plan": [{"tool": "read_diff", "args": {"path": "service/orders.py"}}],
    "uncertainties": ["没有运行目标仓库测试，行为是否兼容仍待核实。"],
}

FEEDBACK = {
    "feedback": [{
        "tool": "read_diff",
        "observation": "diff 显示 cancel 的 reason 参数被删除，return 里的 reason 改成固定字符串。",
        "effect": "签名变化是确定的；调用方 web.py 已同步改，但 tests/test_orders.py 仍在旧调用路径上。",
        "next": "在测试提交里补一条省略 reason 的调用，并保留旧参数的兼容断言。",
    }],
    "revised_checklist": ["运行 tests/test_orders.py 的导入 smoke", "确认新签名没有破坏外部调用"],
    "uncertainties": ["静态 import 不能证明运行时一定走到 cancel。"],
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003 - stdlib hook
        sys.stderr.write("fake-model: " + (fmt % args) + "\n")

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - stdlib hook
        if self.path == "/health":
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - stdlib hook
        parsed = urlparse(self.path)
        if parsed.path == "/control":
            mode = parse_qs(parsed.query).get("mode", ["ok"])[0]
            if mode not in {"ok", "empty"}:
                self._send(400, {"error": "unsupported mode"})
                return
            self.server.mode = mode
            self._send(200, {"mode": self.server.mode})
            return
        if parsed.path not in {"/v1/chat/completions", "/chat/completions"}:
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            request = json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            self._send(400, {"error": "bad json"})
            return
        messages = request.get("messages", [])
        text = "\n".join(str(item.get("content", "")) for item in messages if isinstance(item, dict))
        delay = float(os.environ.get("FAKE_MODEL_DELAY", "0"))
        if delay:
            time.sleep(delay)
        if getattr(self.server, "mode", "ok") == "empty":
            content = {"generate": [{}]}
        elif "有界只读工具循环" in text:
            content = {"action": "finish", "reason": "已有 diff 观察足够，结束工具阶段"}
        elif "工具已执行" in text:
            content = FEEDBACK
        else:
            content = json.loads(json.dumps(FIRST, ensure_ascii=False))
            path_match = re.search(r"## 变更文件\n- ([^\s]+) \[", text)
            path = path_match.group(1) if path_match else "service/orders.py"
            content["explain"][0]["path"] = path
            content["tool_plan"][0]["args"]["path"] = path
            match = re.search(r"id=([A-Za-z0-9_-]+)", text)
            if match:
                content["judge"] = [{
                    "finding_id": match.group(1),
                    "priority": "high",
                    "reason": "这是本次 diff 中唯一明确的公开契约变化，应先核对调用方。",
                    "evidence": [f"{path}:1"],
                }]
        self._send(200, {
            "id": "chatcmpl-fake",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant",
                                                   "content": json.dumps(content, ensure_ascii=False)},
                         "finish_reason": "stop"}],
        })


def main() -> None:
    port = int(os.environ.get("FAKE_MODEL_PORT", sys.argv[1] if len(sys.argv) > 1 else "8052"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.mode = os.environ.get("FAKE_MODEL_MODE", "ok")
    print(f"fake model on http://127.0.0.1:{port}/v1", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
