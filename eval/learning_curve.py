"""Learning curve: does the agent get cheaper and better as it accumulates verified skills?

Runs a fixed sequence of mixed tasks through the self-extending agent twice:
  memory_on  : one skill library kept across the sequence (skills learned once, reused later)
  memory_off : the library is emptied before every task (every task must compile what it needs)
Approvals are auto-approved here (offline experiment) and recorded as such in the results.

  uv run python eval/learning_curve.py --conditions memory_on memory_off
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval import tasks as nepali_tasks  # noqa: E402
from eval import tasks_stdnum  # noqa: E402
from eval.run_eval import SYSTEM_BASE, extract_answer  # noqa: E402
from eval.run_eval import score as nepali_score  # noqa: E402
from zyven.agent.self_extend import run_self_extending  # noqa: E402
from zyven.ai.provider import ModelProvider  # noqa: E402
from zyven.catalog.catalog import Catalog  # noqa: E402
from zyven.memory.skills import SkillLibrary  # noqa: E402

SYSTEM = (SYSTEM_BASE + " Use YYYY-MM-DD for dates, the English weekday name for weekdays, the operator's name "
          "for phone operators. " + tasks_stdnum.SYSTEM_HINT)


def sequence() -> list:
    """12 tasks alternating domains, so later tasks can reuse skills learned earlier."""
    nep = {t.category: [] for t in nepali_tasks.generate(4, seed=7)}
    for t in nepali_tasks.generate(4, seed=7):
        nep[t.category].append(t)
    std = {t.category: [] for t in tasks_stdnum.generate(4, seed=11)}
    for t in tasks_stdnum.generate(4, seed=11):
        std[t.category].append(t)
    order = [("n", "ad_to_bs"), ("n", "phone_operator"), ("s", "iban_valid"), ("n", "bs_to_ad"),
             ("s", "luhn_valid"), ("n", "phone_operator"), ("s", "iban_valid"), ("n", "ad_to_bs"),
             ("s", "luhn_valid"), ("s", "iban_check_digits"), ("n", "bs_to_ad"), ("s", "iban_valid")]
    used: dict[str, int] = {}
    out = []
    for src, cat in order:
        pool = nep[cat] if src == "n" else std[cat]
        i = used.get(cat, 0)
        used[cat] = i + 1
        out.append((src, pool[i]))
    return out


async def run_condition(name: str, provider: ModelProvider, out_dir: Path) -> list[dict]:
    lib_root = out_dir / f"library_{name}"
    shutil.rmtree(lib_root, ignore_errors=True)
    catalog = Catalog(ROOT / "catalog" / "repos.json", ROOT / "workspace")
    rows = []

    async def approve(req) -> bool:  # offline experiment: approval is automatic and logged
        return True

    for i, (src, task) in enumerate(sequence(), start=1):
        if name == "memory_off":
            shutil.rmtree(lib_root, ignore_errors=True)
        library = SkillLibrary(lib_root)
        calls_before, started = provider.stats.calls, time.monotonic()
        res = await run_self_extending(provider, task.question, library, catalog, approve,
                                       on_event=lambda k, d: None, system=SYSTEM, max_tokens=4096)
        ans = extract_answer(res.answer.final_text if res.answer else "")
        correct = (nepali_score if src == "n" else tasks_stdnum.score)(task, ans) if res.answer else False
        compiles = sum(1 for e in res.events if e["event"] == "COMPILING")
        row = {"condition": name, "step": i, "task_id": task.id, "category": task.category, "question": task.question,
               "expected": task.expected, "answer": ans, "correct": bool(correct), "status": res.status,
               "compiles": compiles, "learned": res.learned, "reused": res.reused,
               "skills_in_library": len(library.list()), "seconds": round(time.monotonic() - started, 1),
               "model_calls": provider.stats.calls - calls_before, "approval": "auto (offline experiment)"}
        rows.append(row)
        print(f"[{name}] step {i:2} {task.category:18} correct={row['correct']!s:5} compiles={compiles} "
              f"reused={len(res.reused)} library={row['skills_in_library']} {row['seconds']:6.1f}s "
              f"calls={row['model_calls']}", flush=True)
    return rows


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conditions", nargs="+", default=["memory_on", "memory_off"])
    args = ap.parse_args()
    provider = ModelProvider.from_env(ROOT / ".env")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "workspace" / "learning_curve" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for c in args.conditions:
        rows += await run_condition(c, provider, out_dir)
    results = ROOT / "eval" / "results" / f"learning-curve-{stamp}.json"
    results.write_text(json.dumps({"model": provider.label, "rows": rows}, indent=1, ensure_ascii=False),
                       encoding="utf-8")
    for c in args.conditions:
        rs = [r for r in rows if r["condition"] == c]
        print(f"{c}: correct {sum(r['correct'] for r in rs)}/{len(rs)} · compiles {sum(r['compiles'] for r in rs)} · "
              f"time {sum(r['seconds'] for r in rs):.0f}s · model calls {sum(r['model_calls'] for r in rs)}")
    print(f"wrote {results}")


if __name__ == "__main__":
    asyncio.run(main())
