"""Bucle de agente con herramientas para modelos abiertos (OpenRouter)."""

import asyncio
import json
import os
import sys

from dotenv import load_dotenv
from mcp import Client
from openai import AsyncOpenAI

from harness_router.agent_loop import MCP_SERVER, call_tool
from harness_router.limits import MAX_COST_USD
from harness_router.tools import TOOLS

MODEL = "qwen/qwen4-35b-a3b"
INPUT_PRICE = 0.02 / 1_000_000
OUTPUT_PRICE = 0.15 / 1_000_000
MAX_ITERATIONS = 8
DEFAULT_GOAL = (
    "Calcula la corriente de línea de una carga trifásica de 30 kW a 400 V "
    "con factor de potencia 0.88 y guarda el resultado en corriente.md."
)


def to_openai(tool):
    """Convierte una herramienta al formato de la API de OpenAI."""
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": tool["input_schema"],
        },
    }


async def run_agent(goal):
    client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.environ["OPENROUTER_API_KEY"],
    )
    messages = [{"role": "user", "content": goal}]
    total_cost = 0.0
    print(f"MODELO: {MODEL}\nOBJETIVO: {goal}\n")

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
        tools = [to_openai(tool) for tool in TOOLS + mcp_tools]

        for iteration in range(1, MAX_ITERATIONS + 1):
            response = await client.chat.completions.create(
                model=MODEL,
                max_tokens=2048,
                tools=tools,
                messages=messages,
            )
            usage = response.usage
            total_cost += (
                usage.prompt_tokens * INPUT_PRICE
                + usage.completion_tokens * OUTPUT_PRICE
            )
            print(
                f"--- Iteración {iteration} "
                f"(entrada: {usage.prompt_tokens}, "
                f"salida: {usage.completion_tokens} tokens, "
                f"acumulado: {total_cost:.5f} USD) ---"
            )

            choice = response.choices[0]
            message = choice.message
            if message.content:
                print(message.content)

            # Condición de parada: el modelo ya no pide herramientas.
            if not message.tool_calls:
                print(f"\nFIN: {choice.finish_reason}")
                return

            if total_cost >= MAX_COST_USD:
                print(f"\nFIN: se alcanzó el tope de gasto de {MAX_COST_USD} USD")
                return

            messages.append(
                {
                    "role": "assistant",
                    "content": message.content or "",
                    "tool_calls": [c.model_dump() for c in message.tool_calls],
                }
            )

            for call in message.tool_calls:
                name = call.function.name
                try:
                    arguments = json.loads(call.function.arguments or "{}")
                    output, _ = await call_tool(
                        mcp_client, mcp_names, name, arguments
                    )
                except json.JSONDecodeError:
                    output = "Error: los argumentos no son JSON válido"
                print(f"HERRAMIENTA: {name}({call.function.arguments}) -> {output}")
                messages.append(
                    {"role": "tool", "tool_call_id": call.id, "content": output}
                )

        print(f"\nFIN: se alcanzó el tope de {MAX_ITERATIONS} iteraciones")


if __name__ == "__main__":
    load_dotenv()
    asyncio.run(run_agent(" ".join(sys.argv[1:]) or DEFAULT_GOAL))
