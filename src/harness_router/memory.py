"""Memoria entre sesiones y resumen del historial."""

from pathlib import Path

from harness_router.limits import response_cost
from harness_router.tracing import claude_usage, observe

MEMORY_FILE = Path(__file__).resolve().parents[2] / "memory.md"
MAX_MEMORY_CHARS = 2_000
COMPACT_TOKENS = 6_000  # si la entrada supera esto, se resume
MIN_MESSAGES = 5  # objetivo y al menos dos rondas de herramientas
DONE_MARK = "HERRAMIENTAS YA EJECUTADAS (no las repitas):"
SUMMARY_MARK = "RESUMEN DEL AVANCE:"


def load_memory():
    """Devuelve las notas guardadas, o texto vacío."""
    if not MEMORY_FILE.exists():
        return ""
    return MEMORY_FILE.read_text(encoding="utf-8").strip()


async def _ask(client, model, prompt, step):
    """Llamada corta sin herramientas. Devuelve (texto, costo)."""
    # A la traza van solo tokens y costo, no el texto de la memoria.
    with observe(step, as_type="generation", model=model) as generation:
        response = await client.messages.create(
            model=model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        generation.update(**claude_usage(response.usage))
    text = "".join(b.text for b in response.content if b.type == "text")
    return text.strip(), response_cost(response.usage)


async def update_memory(client, model, goal, answer):
    """Actualiza las notas con lo aprendido en la tarea. Devuelve el costo."""
    prompt = (
        "Actualiza las notas de memoria de un agente. Conserva solo datos, "
        "decisiones y preferencias útiles para tareas futuras, en viñetas "
        f"breves y en menos de {MAX_MEMORY_CHARS} caracteres. No guardes "
        "llaves ni contraseñas. Responde solo con las notas.\n\n"
        f"NOTAS ACTUALES:\n{load_memory() or '(ninguna)'}\n\n"
        f"TAREA:\n{goal}\n\nRESULTADO:\n{answer}"
    )
    notes, cost = await _ask(client, model, prompt, "actualizar-memoria")
    if notes:
        MEMORY_FILE.write_text(notes[:MAX_MEMORY_CHARS] + "\n", encoding="utf-8")
    return cost


def _blocks(message):
    """Devuelve los bloques de un mensaje como diccionarios."""
    content = message["content"]
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b if isinstance(b, dict) else b.model_dump() for b in content]


def _done_tools(messages):
    """Lista exacta de herramientas ejecutadas, incluidas las ya resumidas."""
    lines = []
    first = messages[0]["content"]
    if DONE_MARK in first:
        previous = first.split(DONE_MARK)[1].split(SUMMARY_MARK)[0]
        lines = previous.strip().splitlines()
    calls = {}
    for message in messages[1:]:
        for data in _blocks(message):
            if data["type"] == "tool_use":
                calls[data["id"]] = f"{data['name']}({data['input']})"
            elif data["type"] == "tool_result":
                call = calls.get(data["tool_use_id"], "herramienta")
                result = " ".join(str(data["content"]).split())[:300]
                lines.append(f"- {call} -> {result}")
    return "\n".join(lines)


def _transcript(messages):
    """Convierte el historial en texto plano para resumirlo."""
    lines = []
    for message in messages:
        for data in _blocks(message):
            if data["type"] == "text":
                lines.append(f"{message['role']}: {data['text']}")
            elif data["type"] == "tool_use":
                lines.append(f"herramienta {data['name']}: {data['input']}")
            elif data["type"] == "tool_result":
                lines.append(f"resultado: {str(data['content'])[:2000]}")
    return "\n".join(lines)


async def compact(client, model, goal, messages):
    """Reemplaza el historial por un resumen. Devuelve (mensajes, costo)."""
    prompt = (
        "Resume el avance de este agente: qué hizo, qué obtuvo y qué falta "
        "para cumplir el objetivo. Conserva cifras, nombres de archivo y "
        "errores. Sé breve.\n\n"
        f"OBJETIVO: {goal}\n\n{_transcript(messages)}"
    )
    summary, cost = await _ask(client, model, prompt, "resumir-historial")
    content = (
        f"{goal}\n\n{DONE_MARK}\n{_done_tools(messages)}\n\n"
        f"{SUMMARY_MARK}\n{summary}\n\n"
        "Continúa desde aquí con lo que falta."
    )
    return [{"role": "user", "content": content}], cost
