"""Permisos (aprobación humana) y tope de gasto por tarea."""

# Solo leen o calculan: se ejecutan sin preguntar.
SAFE_TOOLS = {
    "calculator",
    "list_files",
    "read_file",
    "run_command",
    "three_phase_current",
}

MAX_COST_USD = 0.05

# Precios en USD de Claude Haiku 5.5 para prompts de hasta 100.000 tokens.
INPUT_PRICE = 0.10 / 1_000_000
OUTPUT_PRICE = 0.50 / 1_000_000
SEARCH_PRICE = 10 / 1000


def approve(name, tool_input):
    """Pide permiso para toda herramienta que no esté en SAFE_TOOLS."""
    if name in SAFE_TOOLS:
        return True
    print(f"\nPERMISO REQUERIDO: {name}")
    for key, value in tool_input.items():
        print(f"  {key}: {value}")
    try:
        answer = input("¿Permitir? [s/N]: ")
    except EOFError:
        return False
    return answer.strip().lower() == "s"


def response_cost(usage):
    """Costo estimado de una llamada al modelo."""
    searches = 0
    if usage.server_tool_use:
        searches = usage.server_tool_use.web_search_requests
    return (
        usage.input_tokens * INPUT_PRICE
        + usage.output_tokens * OUTPUT_PRICE
        + searches * SEARCH_PRICE
    )
