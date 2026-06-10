"""Smoke test: MongoDB MCP Server integration via db_explorer LlmAgent.

Validates end-to-end: LlmAgent + Gemini + McpToolset → real MongoDB query.

Run from the project root:
    python3.11 scripts/test_mcp_integration.py

Requires env vars (or .env): MONGODB_URI, GOOGLE_GENAI_USE_VERTEXAI,
GOOGLE_CLOUD_PROJECT, GOOGLE_APPLICATION_CREDENTIALS.
"""

import asyncio
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# Force unbuffered output so the harness captures it
sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]

from dotenv import load_dotenv

load_dotenv()

import google.genai as genai
from google.adk.runners import InMemoryRunner
from google.genai import types

from tierra_clara.agents.db_explorer import make_db_explorer_agent

EXPECTED_REGULATION_CHUNKS = 955
QUERY = (
    "¿Cuántos documentos hay en la colección regulation_corpus "
    "de la base de datos tierra_clara?"
)


async def main() -> int:
    print("=" * 65)
    print("SMOKE TEST — MongoDB MCP Server integration")
    print("=" * 65)
    print(f"\nQuery: {QUERY}\n")

    agent = make_db_explorer_agent()
    runner = InMemoryRunner(agent=agent, app_name="tierra_clara_mcp_test")
    session = await runner.session_service.create_session(
        app_name="tierra_clara_mcp_test",
        user_id="test_user",
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=QUERY)],
    )

    print("Ejecutando…\n")
    t0 = time.monotonic()

    tool_calls: list[str] = []
    final_response = ""

    async for event in runner.run_async(
        user_id="test_user",
        session_id=session.id,
        new_message=user_message,
    ):
        # Capture tool call events to confirm MCP was actually invoked
        if hasattr(event, "content") and event.content:
            for part in event.content.parts or []:
                if hasattr(part, "function_call") and part.function_call:
                    tool_calls.append(part.function_call.name)
                    print(f"  [tool call] {part.function_call.name}")
                if hasattr(part, "function_response") and part.function_response:
                    resp_name = part.function_response.name
                    # Show a brief snippet of the raw tool response
                    resp_str = str(part.function_response.response)[:200]
                    print(f"  [tool resp] {resp_name}: {resp_str}…")

        if event.is_final_response() and event.content and event.content.parts:
            final_response = event.content.parts[0].text or ""

    elapsed = time.monotonic() - t0

    print(f"\nTiempo total: {elapsed:.1f}s")
    print("\n" + "=" * 65)
    print("RESPUESTA DEL AGENTE:")
    print(final_response)
    print("=" * 65)

    # ── Assertions ────────────────────────────────────────────────────────────

    passed = True

    # 1. At least one MCP tool was called
    if tool_calls:
        print(f"\n✓ MCP tool(s) invocados: {tool_calls}")
    else:
        print("\n✗ FAIL — ningún MCP tool fue invocado (respuesta hallucinated)")
        passed = False

    # 2. Final response is non-empty
    if final_response.strip():
        print("✓ Respuesta final no vacía")
    else:
        print("✗ FAIL — respuesta final vacía")
        passed = False

    # 3. Document count check (WARN, not FAIL, if number differs)
    count_found: int | None = None
    import re
    matches = re.findall(r"\b(\d{3,})\b", final_response)
    for m in matches:
        if abs(int(m) - EXPECTED_REGULATION_CHUNKS) <= 50:
            count_found = int(m)
            break

    if count_found is not None and count_found == EXPECTED_REGULATION_CHUNKS:
        print(f"✓ Conteo de documentos correcto: {count_found} (esperado {EXPECTED_REGULATION_CHUNKS})")
    elif count_found is not None:
        print(
            f"⚠ WARN — conteo devuelto ({count_found}) ≠ esperado ({EXPECTED_REGULATION_CHUNKS}). "
            "La colección puede haber cambiado."
        )
    else:
        print(
            f"⚠ WARN — no se encontró un número cercano a {EXPECTED_REGULATION_CHUNKS} "
            "en la respuesta. Revisar manualmente."
        )
        print(f"  Números encontrados en la respuesta: {matches[:10]}")

    print("\n" + ("✓ SMOKE TEST PASSED" if passed else "✗ SMOKE TEST FAILED"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
