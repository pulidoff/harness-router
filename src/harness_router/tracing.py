"""Trazas en Langfuse: costo, latencia y éxito de cada paso."""

import os
from contextlib import contextmanager

from langfuse import get_client

from harness_router.limits import INPUT_PRICE, OUTPUT_PRICE, SEARCH_PRICE

# La librería de Anthropic crea sus propios pasos y duplica tokens y costo.
# Se desactivan antes de crear cualquier cliente.
os.environ["ANTHROPIC_OPEN_TELEMETRY"] = "false"


class _SinTraza:
    """Sustituto cuando las trazas están desactivadas."""

    def update(self, **kwargs):
        pass

    def score_trace(self, **kwargs):
        pass


def enabled():
    if os.environ.get("TRACE", "1") == "0":
        return False
    return bool(
        os.environ.get("LANGFUSE_PUBLIC_KEY")
        and os.environ.get("LANGFUSE_SECRET_KEY")
    )


@contextmanager
def observe(name, as_type="span", **kwargs):
    """Abre un paso de la traza. La latencia se mide sola."""
    if not enabled():
        yield _SinTraza()
        return
    with get_client().start_as_current_observation(
        name=name, as_type=as_type, **kwargs
    ) as observation:
        yield observation


def claude_usage(usage):
    """Tokens y costo de una llamada a Claude, en el formato de Langfuse."""
    searches = 0
    if usage.server_tool_use:
        searches = usage.server_tool_use.web_search_requests
    cost = {
        "input": usage.input_tokens * INPUT_PRICE,
        "output": usage.output_tokens * OUTPUT_PRICE,
        "web_search": searches * SEARCH_PRICE,
    }
    cost["total"] = sum(cost.values())
    return {
        "usage_details": {
            "input": usage.input_tokens,
            "output": usage.output_tokens,
        },
        "cost_details": cost,
    }


def flush():
    """Envía lo pendiente antes de que termine el programa."""
    if enabled():
        get_client().flush()
        print("TRAZAS ENVIADAS")
