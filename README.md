# harness-router

A small agent harness in Python: a tool-using agent loop with permissions, spend limits, memory and tracing, plus a multi-model router (Claude, open models via OpenRouter, and a self-hosted model on a rented GPU).

## Features

- **Agent loop** for Claude and for open models, with a maximum number of iterations.
- **Tools:** calculator, file read/write, a short list of shell commands, and a custom MCP server for three-phase current. The Claude agent can also search the web.
- **Safety:** file access limited to `workspace/`, command allowlist, human approval for sensitive actions, and a spend cap per task.
- **Memory:** history summarization and notes across sessions (Claude agent).
- **Tracing:** cost, latency and completion status of each step in Langfuse.
- **Benchmark:** 24 tasks with automatic checks.

## Architecture

```mermaid
flowchart LR
    U[User] --> A[Claude agent]
    U --> O[Open-model agent]
    U --> R[Router]
    A --> C[Claude API]
    O --> OR[OpenRouter]
    R -->|complex| C
    R -->|simple| OR
    R -->|private| V[vLLM on rented GPU]
    A --> T[Tools and MCP server]
    O --> T
    A -.-> L[Langfuse]
    O -.-> L
    R -.->|except private| L
```

The router sends a single prompt to a model chosen by task type. The agents run the tool loop.

## Setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

Create a `.env` file (never commit it):

```text
ANTHROPIC_API_KEY=
OPENROUTER_API_KEY=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=
# Only for the private route
VLLM_BASE_URL=
VLLM_API_KEY=
VLLM_MODEL=
```

## Usage

```bash
uv run python -m harness_router.agent_loop "your goal"
uv run python -m harness_router.open_agent "your goal"
uv run python -m harness_router.router complex "your question"
uv run python -m harness_router.bench
```

The router accepts `complex`, `simple` or `private`. Console messages and benchmark tasks are in Spanish.

Traces include prompts, answers and tool inputs and outputs (including file contents). Set `TRACE=0` to disable them. The `private` route sends no traces.

## Benchmark

24 tasks, 6 per category (code, reasoning, writing, tool use), run on 2026-12-26.

| Model | Passed | Code | Reasoning | Writing | Tools | Cost (USD) | Seconds/task |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 24/24 | 6/6 | 6/6 | 6/6 | 6/6 | 0.019 | 4.4 |
| claude-sonnet-5-6 | 24/24 | 6/6 | 6/6 | 6/6 | 6/6 | 0.304 | 4.4 |
| qwen/qwen4-35b-a3b | 22/24 | 6/6 | 6/6 | 4/6 | 6/6 | 0.002 | 3.9 |

On these tasks Haiku matched Sonnet at about 1/16 of the cost.

### Limitations

- The tasks are easy and each ran once, so this does not show that the models are equivalent.
- Writing tasks only check length and required terms, not quality.
- Costs are estimated from token counts and list prices.
- One Qwen failure hit the 2048 output-token limit; the other exceeded the word limit.
- After a first full run, one ambiguous prompt and one overly strict check were fixed, and all models were run again. Both runs are in `results/`.
