"""Reproducible smoke check for the H1-H7 behavior atlas integration."""

from pathlib import Path
import sys

from core_microgrid.agent import MicrogridAgent, ModelRegistry
from core_microgrid.llm import LocalLLM


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parents[1]
    registry = ModelRegistry(root)
    agent = MicrogridAgent(registry, LocalLLM({}))
    tool = agent.tool("请总结 H1 到 H7 的用户偏好")
    assert registry.status()["h1_h7_atlas"] == {"available": True, "classes": 7}
    assert tool["tool"] == "h1_h7_atlas"
    assert len(tool["atlas"]["classes"]) == 7
    answer = agent.deterministic_answer(tool)
    assert all(f"H{i}" in answer for i in range(1, 8))
    print(answer)
    clear_tool = agent.tool("H1到H7哪些类别能清晰分开？")
    assert clear_tool["tool"] == "clear_pattern_screening"
    clear_answer = agent.deterministic_answer(clear_tool)
    assert "共4类家庭配置、6个运行模式" in clear_answer
    assert "H4-P2低循环" in clear_answer
    print(clear_answer)


if __name__ == "__main__":
    main()
