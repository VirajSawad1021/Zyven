import json
from pathlib import Path


TASKS_PATH = Path(__file__).with_name("tasks.json")


def main():
    tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    for task in tasks:
        namespace = {}
        exec(task["code"], namespace)
        result = namespace["result"]
        if task["normalisation"] == "json":
            task["expected"] = json.dumps(result)
        else:
            task["expected"] = str(result)
    TASKS_PATH.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
