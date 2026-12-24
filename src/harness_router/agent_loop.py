"""Bucle de un agente con herramientas."""

import sys

from anthropic import Anthropic
from dotenv import load_dotenv

from harness_router.tools import TOOLS, run_tool

MODEL = "claude-haiku-5-5"
MAX_ITERATIONS = 8
DEFAULT_GOAL = (
    "Calcula la corriente de línea de una carga trifásica de 15 kW a 400 V "
    "con factor de potencia 0.85 usando la calculadora. Guarda el cálculo en "
    "informe.md, léelo para comprobarlo y dime qué quedó escrito."
)


def run_agent(goal):
    client = Anthropic()
    messages = [{"role": "user", "content": goal}]
    print(f"OBJETIVO: {goal}\n")

    for iteration in range(1, MAX_ITERATIONS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            tools=TOOLS,
            messages=messages,
        )
        print(
            f"--- Iteración {iteration} "
            f"(entrada: {response.usage.input_tokens}, "
            f"salida: {response.usage.output_tokens} tokens) ---"
        )

        for block in response.content:
            if block.type == "text":
                print(block.text)

        # Condición de parada: el modelo ya no pide herramientas.
        if response.stop_reason != "tool_use":
            print(f"\nFIN: {response.stop_reason}")
            return

        messages.append({"role": "assistant", "content": response.content})

        results = []
        for block in response.content:
            if block.type == "tool_use":
                output, is_error = run_tool(block.name, block.input)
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
    run_agent(" ".join(sys.argv[1:]) or DEFAULT_GOAL)
