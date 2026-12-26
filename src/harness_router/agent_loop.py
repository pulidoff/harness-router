"""Bucle de un agente con herramientas, permisos, gasto, memoria y trazas."""

import asyncio
import os
import sys

from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from mcp import Client, StdioServerParameters

from harness_router.limits import MAX_COST_USD, approve, response_cost
from harness_router.memory import (
    COMPACT_TOKENS,
    MIN_MESSAGES,
    compact,
    load_memory,
    update_memory,
)
from harness_router.tools import TOOLS, run_tool
from harness_router.tracing import claude_usage, flush, observe

MODEL = "claude-haiku-5-5"
MAX_ITERATIONS = 8
# La búsqueda la ejecuta Anthropic en sus servidores, no tu script.
WEB_SEARCH = {"type": "web_search_20250305", "name": "web_search", "max_uses": 3}
MCP_SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "harness_router.mcp_server"]
)
DEFAULT_GOAL = (
    "Calcula la corriente de línea de una carga trifásica de 22 kW a 400 V "
    "con factor de potencia 0.9 y guarda el resultado en corriente.md."
)


async def _execute(mcp_client, mcp_names, name, tool_input):
    """Envía la llamada a MCP o a la herramienta local."""
    if name not in mcp_names:
        return run_tool(name, tool_input)
    try:
        result = await mcp_client.call_tool(name, tool_input)
        text = "\n".join(c.text for c in result.content if c.type == "text")
        return text or "(sin salida)", bool(result.is_error)
    except Exception as error:
        return f"Error: {error}", True


async def call_tool(mcp_client, mcp_names, name, tool_input):
    """Pide permiso, ejecuta la herramienta y registra el paso."""
    # El permiso va fuera del paso para no medir tu tiempo de respuesta.
    allowed = approve(name, tool_input)
    with observe(name, as_type="tool", input=tool_input) as span:
        if allowed:
            output, is_error = await _execute(
                mcp_client, mcp_names, name, tool_input
            )
        else:
            output = "El usuario no permitió esta acción. No la reintentes."
            is_error = True
        span.update(
            output=output,
            level="ERROR" if is_error else "DEFAULT",
            status_message="error" if is_error else "ok",
        )
    return output, is_error


async def _loop(goal):
    """Ejecuta la tarea. Devuelve (respuesta, motivo de fin, costo)."""
    client = AsyncAnthropic()
    messages = [{"role": "user", "content": goal}]
    max_cost = float(os.environ.get("MAX_COST_USD", MAX_COST_USD))
    compact_at = int(os.environ.get("COMPACT_TOKENS", COMPACT_TOKENS))
    total_cost = 0.0
    answer = ""
    print(f"OBJETIVO: {goal}\nTOPE DE GASTO: {max_cost} USD")

    extra = {}
    memory = load_memory()
    if memory:
        extra["system"] = f"Notas de tareas anteriores:\n{memory}"
        print(f"\nMEMORIA CARGADA:\n{memory}")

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
        print(f"\nHERRAMIENTAS MCP: {', '.join(sorted(mcp_names))}\n")

        for iteration in range(1, MAX_ITERATIONS + 1):
            with observe(
                "claude",
                as_type="generation",
                model=MODEL,
                input=messages,
                metadata={"iteracion": str(iteration)},
            ) as generation:
                response = await client.messages.create(
                    model=MODEL,
                    max_tokens=2048,
                    tools=TOOLS + mcp_tools + [WEB_SEARCH],
                    messages=messages,
                    **extra,
                )
                generation.update(
                    output=[
                        block.model_dump()
                        for block in response.content
                        if block.type in ("text", "tool_use", "server_tool_use")
                    ],
                    status_message=response.stop_reason,
                    **claude_usage(response.usage),
                )
            total_cost += response_cost(response.usage)
            print(
                f"--- Iteración {iteration} "
                f"(entrada: {response.usage.input_tokens}, "
                f"salida: {response.usage.output_tokens} tokens, "
                f"acumulado: {total_cost:.5f} USD) ---"
            )

            answer = ""
            for block in response.content:
                if block.type == "text":
                    answer += block.text
                    print(block.text, end="")
                elif block.type == "server_tool_use":
                    print(f"\nBÚSQUEDA: {block.input}")
            print()

            messages.append({"role": "assistant", "content": response.content})

            # Condición de parada: el modelo terminó.
            if response.stop_reason not in ("tool_use", "pause_turn"):
                if total_cost < max_cost:
                    total_cost += await update_memory(client, MODEL, goal, answer)
                    print(f"\nMEMORIA ACTUALIZADA (total: {total_cost:.5f} USD)")
                print(f"\nFIN: {response.stop_reason}")
                return answer, response.stop_reason, total_cost

            # Tope de gasto: no se ejecuta nada más.
            if total_cost >= max_cost:
                print(f"\nFIN: se alcanzó el tope de gasto de {max_cost} USD")
                return answer, "tope_de_gasto", total_cost

            # La API pausó un turno largo: se reenvía para que continúe.
            if response.stop_reason == "pause_turn":
                continue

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

            # Contexto grande e historial acumulado: se resume.
            if (
                response.usage.input_tokens > compact_at
                and len(messages) >= MIN_MESSAGES
            ):
                messages, cost = await compact(client, MODEL, goal, messages)
                total_cost += cost
                print("\nHISTORIAL RESUMIDO\n")

        print(f"\nFIN: se alcanzó el tope de {MAX_ITERATIONS} iteraciones")
        return answer, "tope_de_iteraciones", total_cost


async def run_agent(goal):
    """Ejecuta la tarea dentro de una traza y registra si tuvo éxito."""
    try:
        with observe(
            "agente", as_type="agent", input=goal, metadata={"modelo": MODEL}
        ) as trace:
            try:
                answer, reason, total_cost = await _loop(goal)
            except BaseException:
                trace.score_trace(name="exito", value=0, data_type="BOOLEAN")
                raise
            ok = reason == "end_turn"
            trace.update(
                output=answer,
                level="DEFAULT" if ok else "WARNING",
                status_message=reason,
            )
            trace.score_trace(
                name="exito", value=1 if ok else 0, data_type="BOOLEAN"
            )
            return answer, reason, total_cost
    finally:
        flush()


if __name__ == "__main__":
    load_dotenv()
    asyncio.run(run_agent(" ".join(sys.argv[1:]) or DEFAULT_GOAL))
