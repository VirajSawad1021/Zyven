import json
from pathlib import Path

TASKS_PATH = Path(__file__).with_name("tasks.json")
tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
for task in tasks:
    namespace = {}
    exec(task["code"], namespace)
    result = namespace["result"]
    task["expected"] = json.dumps(result, ensure_ascii=False) if task["normalisation"] == "json" else str(result)
TASKS_PATH.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
