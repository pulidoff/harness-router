import os
import time

from anthropic import Anthropic
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

PROMPT = "Responde en una sola frase corta: ¿qué es un agente de IA?"
CLAUDE_MODEL = "claude-haiku-5-5"
OPEN_MODEL = "meta-llama/llama-3.1-8b-instruct"


def test_claude():
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    start = time.time()
    reply = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=100,
        messages=[{"role": "user", "content": PROMPT}],
    )
    print(f"[Claude {CLAUDE_MODEL}] {time.time() - start:.1f}s")
    print(reply.content[0].text)
    print(f"tokens: entrada={reply.usage.input_tokens} salida={reply.usage.output_tokens}\n")


def test_open_model():
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.environ["OPENROUTER_API_KEY"],
    )
    start = time.time()
    reply = client.chat.completions.create(
        model=OPEN_MODEL,
        max_tokens=100,
        messages=[{"role": "user", "content": PROMPT}],
    )
    print(f"[OpenRouter {OPEN_MODEL}] {time.time() - start:.1f}s")
    print(reply.choices[0].message.content)
    print(f"tokens: entrada={reply.usage.prompt_tokens} salida={reply.usage.completion_tokens}\n")


if __name__ == "__main__":
    for test in (test_claude, test_open_model):
        try:
            test()
        except Exception as error:
            print(f"ERROR en {test.__name__}: {type(error).__name__}: {error}\n")
