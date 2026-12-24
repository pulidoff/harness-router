"""Enrutador multi-modelo: elige el modelo según el tipo de tarea."""

import os
import sys
import time

from anthropic import Anthropic
from dotenv import load_dotenv
from openai import OpenAI

ROUTES = {
    "complex": ("anthropic", "claude-sonnet-5-6"),
    "simple": ("openrouter", "meta-llama/llama-3.1-8b-instruct"),
    "private": ("vllm", None),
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


def ask(provider, model, prompt):
    """Misma interfaz para todos. Devuelve (texto, tokens_in, tokens_out)."""
    if provider == "anthropic":
        response = Anthropic().messages.create(
            model=model,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        return text, response.usage.input_tokens, response.usage.output_tokens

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
    )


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
