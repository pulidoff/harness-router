"""Hito 1: bucle mínimo de un agente con una sola herramienta."""

import ast
import operator
import sys

from anthropic import Anthropic
from dotenv import load_dotenv

MODEL = "claude-haiku-5-5"
MAX_ITERATIONS = 5
DEFAULT_GOAL = (
    "Una carga trifásica de 15 kW trabaja a 400 V con factor de potencia 0.85. "
    "Calcula la corriente de línea. Usa la calculadora para las operaciones."
)

TOOLS = [
    {
        "name": "calculator",
        "description": (
            "Evalúa una expresión aritmética con +, -, *, / y paréntesis. "
            "Para raíz de 3 usa 1.7320508."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Ejemplo: (2 + 3) * 4",
                }
            },
            "required": ["expression"],
        },
    }
]

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def evaluate(node):
    """Recorre la expresión y solo permite números y operaciones básicas."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -evaluate(node.operand)
    raise ValueError("Expresión no permitida")


def run_tool(name, tool_input):
    """Ejecuta una herramienta y devuelve (resultado, hubo_error)."""
    if name != "calculator":
        return f"Herramienta desconocida: {name}", True
    try:
        tree = ast.parse(tool_input["expression"], mode="eval")
        return str(evaluate(tree.body)), False
    except Exception as error:
        return f"Error: {error}", True


def run_agent(goal):
    client = Anthropic()
    messages = [{"role": "user", "content": goal}]
    print(f"OBJETIVO: {goal}\n")

    for iteration in range(1, MAX_ITERATIONS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=1024,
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
