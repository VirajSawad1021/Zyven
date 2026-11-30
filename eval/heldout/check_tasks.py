"""Recompute every expected answer of one library's task file and compare.

Run with a Python that has exactly that library at the version in tasks/versions.json installed, in isolated mode:

    python -I eval/heldout/check_tasks.py eval/heldout/tasks/<library>/tasks.json

Prints the task count, the normalisations used and any mismatch (an empty "mismatch" list means every answer holds).
"""
import json, sys
tasks = json.load(open(sys.argv[1], encoding="utf-8"))
bad = []
for t in tasks:
    ns = {}
    try:
        exec(t["code"], ns)
        r = ns["result"]
        got = json.dumps(r) if t["normalisation"] == "json" else str(r)
        if t["normalisation"] == "json":
            ok = json.loads(got) == json.loads(t["expected"])
        else:
            ok = got == t["expected"]
    except Exception as e:
        ok, got = False, f"ERROR {e!r}"
    if not ok:
        bad.append((t["id"], got[:200], t["expected"][:200]))
print(json.dumps({"n": len(tasks), "ids": [t["id"] for t in tasks], "norms": sorted({t["normalisation"] for t in tasks}),
                  "mismatch": bad, "maxlen": max(len(t["expected"]) for t in tasks)}))
