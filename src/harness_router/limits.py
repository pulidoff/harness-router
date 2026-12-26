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

# Precios en USD por millón de tokens (entrada, salida).
# Haiku 5.5: tarifa para prompts de hasta 100.000 tokens.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00),
}
DEFAULT_MODEL = "claude-haiku-5-5"
INPUT_PRICE = PRICES[DEFAULT_MODEL][0] / 1_000_000
OUTPUT_PRICE = PRICES[DEFAULT_MODEL][1] / 1_000_000
SEARCH_PRICE = 10 / 1000

_active_model = DEFAULT_MODEL


def set_model(model):
    """Define con qué precios se calcula el gasto."""
    global _active_model
    if model not in PRICES:
        raise ValueError(f"Modelo sin precio definido: {model}")
    _active_model = model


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


def cost_breakdown(usage):
    """Costo de una llamada, separado por concepto."""
    input_price, output_price = PRICES[_active_model]
    searches = 0
    if usage.server_tool_use:
        searches = usage.server_tool_use.web_search_requests
    return {
        "input": usage.input_tokens * input_price / 1_000_000,
        "output": usage.output_tokens * output_price / 1_000_000,
        "web_search": searches * SEARCH_PRICE,
    }


def response_cost(usage):
    """Costo estimado de una llamada al modelo."""
    return sum(cost_breakdown(usage).values())
