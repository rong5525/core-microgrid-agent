from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EGLE = Path(r"F:\Projects\egle\03. Local Battery Agent")
SERVER = EGLE / "runtime" / "llama" / "llama-server.exe"
MODEL = EGLE / "models" / "llm" / "Qwen3-4B-Q4_K_M.gguf"
OUT = ROOT / "deliverables" / "Genesis_CORE_Final" / "evidence" / "local_qwen_verification.json"

sys.path.insert(0, str(ROOT / "src"))
from core_microgrid.agent import MicrogridAgent, ModelRegistry  # noqa: E402
from core_microgrid.llm import LocalLLM  # noqa: E402


def main() -> None:
    if not SERVER.exists() or not MODEL.exists():
        raise FileNotFoundError("The read-only EGLE llama.cpp runtime or Qwen model is missing.")
    creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    process = subprocess.Popen(
        [str(SERVER), "-m", str(MODEL), "--host", "127.0.0.1", "--port", "8081", "-c", "4096", "-ngl", "99"],
        cwd=SERVER.parent,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=creationflags,
    )
    llm = LocalLLM({"llm_host": "127.0.0.1", "llm_port": 8081, "llm_model_name": "Qwen3-4B-Q4_K_M.gguf"})
    started = time.perf_counter()
    try:
        deadline = time.time() + 120
        while time.time() < deadline:
            if llm.available():
                break
            if process.poll() is not None:
                raw = process.stdout.read().decode("utf-8", errors="replace") if process.stdout else ""
                raise RuntimeError(f"llama-server exited early: {raw[-4000:]}")
            time.sleep(0.5)
        if not llm.available():
            raise TimeoutError("Qwen did not become healthy within 120 seconds.")
        agent = MicrogridAgent(ModelRegistry(ROOT), llm)
        prompt = "请用两句话总结 Simulink 协调策略的峰值、成本和证据边界。"
        answer, tool = agent.respond(prompt, [])
        payload = {
            "verified": True,
            "model": MODEL.name,
            "model_size_gb": round(MODEL.stat().st_size / 1024**3, 2),
            "llama_server": str(SERVER),
            "health": llm.status(),
            "startup_seconds": round(time.perf_counter() - started, 3),
            "prompt": prompt,
            "tool": tool["tool"],
            "result_source": tool["result_source"],
            "answer": answer,
            "proxy_bypass": "http.client.HTTPConnection",
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=True, indent=2))
    finally:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


if __name__ == "__main__":
    main()
