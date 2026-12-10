from __future__ import annotations

import http.client
import json
from pathlib import Path
from typing import Any


class LocalLLM:
    def __init__(self, config: dict[str, Any]):
        self.host = str(config.get("llm_host", "127.0.0.1"))
        self.port = int(config.get("llm_port", 8080))
        self.model_name = str(config.get("llm_model_name", "Qwen3-4B-GGUF"))

    def _request(self, method: str, path: str, body: bytes | None = None, timeout: float = 2.0) -> tuple[int, bytes]:
        # Intentionally bypass urllib/requests so HTTP_PROXY and certificate settings cannot affect loopback.
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, path, body=body, headers={"Content-Type": "application/json"} if body else {})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def available(self) -> bool:
        try:
            status, _ = self._request("GET", "/health")
            return status == 200
        except OSError:
            try:
                status, _ = self._request("GET", "/v1/models")
                return status == 200
            except OSError:
                return False

    def status(self) -> dict[str, Any]:
        return {"available": self.available(), "endpoint": f"http://{self.host}:{self.port}", "model": self.model_name, "proxy_bypass": "http.client.HTTPConnection"}

    def organize(self, prompt: str, exact_tool_result: dict[str, Any], history: list[dict[str, str]]) -> str:
        messages = [{"role": "system", "content": "You are CORE Microgrid Local Agent. Answer in the user's language. The TOOL_RESULT is authoritative; reproduce all numbers exactly, explicitly label PHYSICS_SIMULATION versus NEURAL_NETWORK_APPROXIMATION, never invent values, and keep the answer concise. Do not reveal hidden reasoning."}]
        messages.extend({"role": m["role"], "content": m["content"]} for m in history[-6:] if m.get("role") in ("user", "assistant"))
        messages.append({"role": "user", "content": prompt + "\nTOOL_RESULT=" + json.dumps(exact_tool_result, ensure_ascii=False) + "\n/no_think"})
        body = json.dumps({"model": self.model_name, "messages": messages, "temperature": 0.15, "max_tokens": 700, "stream": False}).encode()
        status, raw = self._request("POST", "/v1/chat/completions", body, timeout=180)
        if status >= 400:
            raise RuntimeError(f"llama.cpp HTTP {status}")
        return str(json.loads(raw)["choices"][0]["message"]["content"]).strip()

