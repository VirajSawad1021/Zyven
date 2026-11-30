import json
from pathlib import Path


tasks_path = Path(__file__).with_name("tasks.json")
tasks = json.loads(tasks_path.read_text(encoding="utf-8"))

for task in tasks:
    namespace = {}
    exec(task["code"], namespace)
    value = namespace["result"]
    if task["normalisation"] == "json":
        task["expected"] = json.dumps(value)
    else:
        task["expected"] = str(value)

tasks_path.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
