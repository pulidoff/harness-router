"""Enrutador multi-modelo: elige el modelo según el tipo de tarea."""

import os
import sys
import time

from anthropic import Anthropic
from dotenv import load_dotenv
from openai import OpenAI

from harness_router.tracing import flush, observe

ROUTES = {
    "complex": ("anthropic", "claude-sonnet-5-6"),
    "simple": ("openrouter", "meta-llama/llama-3.1-8b-instruct"),
    "private": ("vllm", None),
}

# USD por millón de tokens (entrada, salida). Verificar si cambian.
PRICES = {
    "claude-sonnet-5-6": (2.00, 10.00),
    "meta-llama/llama-3.1-8b-instruct": (0.02, 0.04),
}


def choose(task_type):
    """Devuelve (proveedor, modelo) según las reglas."""
    if task_type not in ROUTES:
        raise ValueError(f"Tipo desconocido. Usa: {', '.join(ROUTES)}")
    provider, model = ROUTES[task_type]
    if provider == "vllm":
        model = os.environ.get("VLLM_MODEL")
        if not model or not os.environ.get("VLLM_BASE_URL"):
            raise RuntimeError(
                "Tarea privada: no hay modelo propio configurado. "
                "No se envía a ningún servicio de terceros."
            )
    return provider, model


def _call(provider, model, prompt):
    """Llama al modelo. Devuelve (texto, tokens_in, tokens_out, motivo)."""
    if provider == "anthropic":
        response = Anthropic(open_telemetry=False).messages.create(
            model=model,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        return (
            text,
            response.usage.input_tokens,
            response.usage.output_tokens,
            response.stop_reason,
        )

    if provider == "openrouter":
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.environ["OPENROUTER_API_KEY"],
        )
    else:
        client = OpenAI(
            base_url=os.environ["VLLM_BASE_URL"],
            api_key=os.environ.get("VLLM_API_KEY", "none"),
        )
    response = client.chat.completions.create(
        model=model,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return (
        response.choices[0].message.content,
        response.usage.prompt_tokens,
        response.usage.completion_tokens,
        response.choices[0].finish_reason,
    )


def ask(provider, model, prompt):
    """Misma interfaz para todos. Devuelve (texto, tokens_in, tokens_out)."""
    # Las tareas privadas nunca se envían a Langfuse.
    if provider == "vllm":
        return _call(provider, model, prompt)[:3]

    try:
        with observe(
            "router", as_type="generation", model=model, input=prompt
        ) as generation:
            try:
                text, tokens_in, tokens_out, reason = _call(
                    provider, model, prompt
                )
            except BaseException:
                generation.score_trace(
                    name="exito", value=0, data_type="BOOLEAN"
                )
                raise
            price_in, price_out = PRICES[model]
            input_cost = tokens_in * price_in / 1_000_000
            output_cost = tokens_out * price_out / 1_000_000
            ok = reason in ("end_turn", "stop")
            generation.update(
                output=text,
                level="DEFAULT" if ok else "WARNING",
                status_message=reason,
                usage_details={"input": tokens_in, "output": tokens_out},
                cost_details={
                    "input": input_cost,
                    "output": output_cost,
                    "total": input_cost + output_cost,
                },
            )
            generation.score_trace(
                name="exito", value=1 if ok else 0, data_type="BOOLEAN"
            )
            return text, tokens_in, tokens_out
    finally:
        flush()


def main():
    load_dotenv()
    if len(sys.argv) < 3:
        print('Uso: router.py <complex|simple|private> "tu pregunta"')
        return
    try:
        provider, model = choose(sys.argv[1])
    except (ValueError, RuntimeError) as error:
        print(error)
        return
    print(f"RUTA: {provider} -> {model}\n")
    start = time.time()
    text, tokens_in, tokens_out = ask(provider, model, " ".join(sys.argv[2:]))
    print(text)
    print(
        f"\n({time.time() - start:.1f} s, "
        f"entrada: {tokens_in}, salida: {tokens_out} tokens)"
    )


if __name__ == "__main__":
    main()
