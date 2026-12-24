"""Herramientas del agente: calculadora y archivos dentro de workspace/."""

import ast
import operator
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2] / "workspace"
MAX_CHARS = 20_000

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def evaluate(node):
    """Solo permite números y operaciones básicas."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -evaluate(node.operand)
    raise ValueError("Expresión no permitida")


def safe_path(relative):
    """Devuelve la ruta solo si queda dentro de workspace/."""
    path = (WORKSPACE / relative).resolve()
    if not path.is_relative_to(WORKSPACE):
        raise ValueError("Ruta fuera de workspace/")
    return path


def calculator(expression):
    return str(evaluate(ast.parse(expression, mode="eval").body))


def list_files():
    files = [
        str(p.relative_to(WORKSPACE)) for p in WORKSPACE.rglob("*") if p.is_file()
    ]
    return "\n".join(sorted(files)) or "(vacío)"


def read_file(path):
    return safe_path(path).read_text(encoding="utf-8")[:MAX_CHARS]


def write_file(path, content):
    target = safe_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Guardado: {path} ({len(content)} caracteres)"


FUNCTIONS = {
    "calculator": calculator,
    "list_files": list_files,
    "read_file": read_file,
    "write_file": write_file,
}


def schema(name, description, **properties):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {
                key: {"type": "string", "description": text}
                for key, text in properties.items()
            },
            "required": list(properties),
        },
    }


TOOLS = [
    schema(
        "calculator",
        "Evalúa una expresión con +, -, *, / y paréntesis. Raíz de 3 = 1.7320508.",
        expression="Ejemplo: (2 + 3) * 4",
    ),
    schema("list_files", "Lista los archivos de la carpeta de trabajo."),
    schema(
        "read_file",
        "Lee un archivo de texto de la carpeta de trabajo.",
        path="Ruta relativa, por ejemplo datos.txt",
    ),
    schema(
        "write_file",
        "Crea o sobrescribe un archivo de texto en la carpeta de trabajo.",
        path="Ruta relativa, por ejemplo informe.md",
        content="Texto completo del archivo",
    ),
]


def run_tool(name, tool_input):
    """Ejecuta una herramienta y devuelve (resultado, hubo_error)."""
    if name not in FUNCTIONS:
        return f"Herramienta desconocida: {name}", True
    try:
        WORKSPACE.mkdir(exist_ok=True)
        return FUNCTIONS[name](**tool_input), False
    except Exception as error:
        return f"Error: {error}", True
