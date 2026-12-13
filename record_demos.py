"""Run three live agent scenarios and save inspectable Markdown transcripts."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

from app.agent import build_agent


SCENARIOS = {
    "ambiguous-search": [
        "Find a hex bolt.",
        "I choose P-0001. Show me its details.",
        "Find a jacket.",
    ],
    "shortlist-across-turns": [
        "Find product code FST-HB-M12X50 and show its details.",
        "Add 2 of P-0001 to my shortlist.",
        "Add 3 more of P-0001 to my shortlist.",
        "Show my shortlist and the total.",
    ],
    "invalid-quantity": [
        "Find product code FST-HB-M12X50 and show its details.",
        "Add 0 of P-0001 to my shortlist.",
        "Find a pneumatic ratchet.",
    ],
}


async def run_scenario(name: str, prompts: list[str]) -> str:
    agent = build_agent()
    config = {"configurable": {"thread_id": f"demo-{name}"}}
    lines = [f"# {name.replace('-', ' ').title()}", "", "Live OpenRouter agent transcript. Tool results are included for verification.", ""]
    seen = 0
    for prompt in prompts:
        result = await agent.ainvoke({"messages": [{"role": "user", "content": prompt}]}, config)
        lines.extend([f"**User:** {prompt}", ""])
        for message in result["messages"][seen:]:
            if isinstance(message, AIMessage) and message.tool_calls:
                for call in message.tool_calls:
                    lines.append(f"**Tool call:** `{call['name']}` with `{json.dumps(call['args'], ensure_ascii=False)}`")
                    lines.append("")
            elif isinstance(message, ToolMessage):
                lines.append(f"**Tool result:** `{message.content}`")
                lines.append("")
        lines.extend([f"**Agent:** {result['messages'][-1].content}", ""])
        seen = len(result["messages"])
    transcript = "\n".join(lines)
    return "\n".join(line.rstrip() for line in transcript.splitlines()) + "\n"


async def main() -> None:
    output = Path("demos")
    output.mkdir(exist_ok=True)
    for name, prompts in SCENARIOS.items():
        transcript = await run_scenario(name, prompts)
        (output / f"{name}.md").write_text(transcript, encoding="utf-8")
        print(f"Saved demos/{name}.md")


if __name__ == "__main__":
    asyncio.run(main())
