import json
from pathlib import Path

path = Path(__file__).with_name("tasks.json")
tasks = json.loads(path.read_text(encoding="utf-8-sig"))
for task in tasks:
    namespace = {}
    exec(task["code"], namespace)
    value = namespace["result"]
    if task["normalisation"] == "json":
        task["expected"] = json.dumps(value)
    else:
        task["expected"] = str(value)
path.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
