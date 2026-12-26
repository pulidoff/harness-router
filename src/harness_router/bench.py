"""Ejecuta el banco de tareas con varios modelos y genera la tabla."""

import asyncio
import contextlib
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from harness_router import agent_loop, open_agent, tools
from harness_router.limits import SAFE_TOOLS, set_model
from harness_router.tasks import TASKS, check

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "bench_workspace"
LOGS = ROOT / "bench_logs"
RESULTS = ROOT / "results"
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-6", "qwen/qwen4-35b-a3b"]
CATEGORIES = ["codigo", "razonamiento", "texto", "herramientas"]
BENCH_MAX_COST_USD = 1.00


def auto_approve(name, tool_input):
    """Sin preguntas: write_file queda limitado a la carpeta por safe_path."""
    return name in SAFE_TOOLS or name == "write_file"


async def no_memory(*args):
    return 0.0


def prepare():
    """Aísla el banco: sin memoria y sin preguntas."""
    agent_loop.approve = auto_approve
    agent_loop.load_memory = lambda: ""
    agent_loop.update_memory = no_memory


async def run_one(model, task):
    name = f"{model.replace('/', '_')}_{task['id']}"
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for path, content in task["files"].items():
        (folder / path).write_text(content, encoding="utf-8")
    tools.WORKSPACE = folder

    if model.startswith("claude"):
        agent, ok_reason = agent_loop, "end_turn"
        set_model(model)
    else:
        agent, ok_reason = open_agent, "stop"
    agent.MODEL = model

    start = time.perf_counter()
    with open(LOGS / f"{name}.log", "w", encoding="utf-8") as log:
        with contextlib.redirect_stdout(log):
            try:
                answer, reason, cost = await agent.run_agent(task["prompt"])
                ok, detail = check(task, answer, folder)
                ok = ok and reason == ok_reason
            except Exception as error:
                answer, reason, cost = "", "error", 0.0
                ok, detail = False, f"{type(error).__name__}: {error}"[:200]
    return {
        "model": model,
        "id": task["id"],
        "category": task["category"],
        "ok": ok,
        "reason": reason,
        "detail": detail,
        "answer": answer,
        "cost": cost,
        "seconds": time.perf_counter() - start,
    }


def table(results):
    head = ["Modelo", "Aciertos", *CATEGORIES, "Costo USD", "Segundos/tarea"]
    lines = [
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
    ]
    for model in MODELS:
        rows = [r for r in results if r["model"] == model]
        if not rows:
            continue
        cells = [model, f"{sum(r['ok'] for r in rows)}/{len(rows)}"]
        for category in CATEGORIES:
            group = [r for r in rows if r["category"] == category]
            cells.append(f"{sum(r['ok'] for r in group)}/{len(group)}")
        cells.append(f"{sum(r['cost'] for r in rows):.5f}")
        cells.append(f"{sum(r['seconds'] for r in rows) / len(rows):.1f}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


async def main(ids):
    selected = [t for t in TASKS if not ids or t["id"] in ids]
    if not selected:
        raise SystemExit("Ninguna tarea coincide con esos identificadores.")
    for folder in (WORK, LOGS, RESULTS):
        folder.mkdir(exist_ok=True)
    prepare()

    suffix = "parcial" if ids else "completo"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    data = RESULTS / f"bench-{suffix}-{stamp}.json"
    results = []
    total = 0.0
    stopped = False

    for model in MODELS:
        for task in selected:
            if total >= BENCH_MAX_COST_USD:
                stopped = True
                break
            result = await run_one(model, task)
            results.append(result)
            total += result["cost"]
            data.write_text(
                json.dumps(results, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            mark = "OK   " if result["ok"] else "FALLA"
            print(
                f"{mark} {model:20} {task['id']}  {result['seconds']:5.1f}s  "
                f"{result['cost']:.5f} USD  {result['detail']!r}",
                flush=True,
            )

    report = table(results)
    (RESULTS / f"tabla-{suffix}.md").write_text(report + "\n", encoding="utf-8")
    print(f"\n{report}\n\nGASTO TOTAL: {total:.5f} USD")
    if stopped:
        print("INCOMPLETO: se alcanzó el tope de gasto del banco.")


if __name__ == "__main__":
    load_dotenv()
    asyncio.run(main(sys.argv[1:]))
