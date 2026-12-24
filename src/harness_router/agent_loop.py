"""Bucle de un agente con herramientas locales, búsqueda web y MCP."""

import asyncio
import sys

from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from mcp import Client, StdioServerParameters

from harness_router.tools import TOOLS, run_tool

MODEL = "claude-haiku-5-5"
MAX_ITERATIONS = 8
# La búsqueda la ejecuta Anthropic en sus servidores, no tu script.
WEB_SEARCH = {"type": "web_search_20250305", "name": "web_search", "max_uses": 3}
MCP_SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "harness_router.mcp_server"]
)
DEFAULT_GOAL = (
    "Calcula la corriente de línea de una carga trifásica de 15 kW a 400 V "
    "con factor de potencia 0.85 y guarda el resultado en corriente.md."
)


async def call_tool(mcp_client, mcp_names, name, tool_input):
    """Envía la llamada al servidor MCP o a la herramienta local."""
    if name not in mcp_names:
        return run_tool(name, tool_input)
    try:
        result = await mcp_client.call_tool(name, tool_input)
        text = "\n".join(c.text for c in result.content if c.type == "text")
        return text or "(sin salida)", bool(result.is_error)
    except Exception as error:
        return f"Error: {error}", True


async def run_agent(goal):
    client = AsyncAnthropic()
    messages = [{"role": "user", "content": goal}]
    print(f"OBJETIVO: {goal}\n")

    async with Client(MCP_SERVER) as mcp_client:
        listed = await mcp_client.list_tools()
        mcp_tools = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
            }
            for tool in listed.tools
        ]
        mcp_names = {tool["name"] for tool in mcp_tools}
        print(f"HERRAMIENTAS MCP: {', '.join(sorted(mcp_names))}\n")

        for iteration in range(1, MAX_ITERATIONS + 1):
            response = await client.messages.create(
                model=MODEL,
                max_tokens=2048,
                tools=TOOLS + mcp_tools + [WEB_SEARCH],
                messages=messages,
            )
            print(
                f"--- Iteración {iteration} "
                f"(entrada: {response.usage.input_tokens}, "
                f"salida: {response.usage.output_tokens} tokens) ---"
            )

            for block in response.content:
                if block.type == "text":
                    print(block.text, end="")
                elif block.type == "server_tool_use":
                    print(f"\nBÚSQUEDA: {block.input}")
            print()

            messages.append({"role": "assistant", "content": response.content})

            # La API pausó un turno largo: se reenvía para que continúe.
            if response.stop_reason == "pause_turn":
                continue

            # Condición de parada: el modelo ya no pide herramientas.
            if response.stop_reason != "tool_use":
                print(f"\nFIN: {response.stop_reason}")
                return

            results = []
            for block in response.content:
                if block.type == "tool_use":
                    output, is_error = await call_tool(
                        mcp_client, mcp_names, block.name, block.input
                    )
                    print(f"HERRAMIENTA: {block.name}({block.input}) -> {output}")
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": output,
                            "is_error": is_error,
                        }
                    )
            messages.append({"role": "user", "content": results})

        print(f"\nFIN: se alcanzó el tope de {MAX_ITERATIONS} iteraciones")


if __name__ == "__main__":
    load_dotenv()
    asyncio.run(run_agent(" ".join(sys.argv[1:]) or DEFAULT_GOAL))
