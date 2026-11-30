import json
from pathlib import Path


TASKS_PATH = Path(__file__).with_name("tasks.json")


def main():
    tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    for task in tasks:
        namespace = {"__builtins__": __builtins__}
        exec(task["code"], namespace)
        value = namespace["result"]
        if task["normalisation"] == "json":
            task["expected"] = json.dumps(value)
        else:
            task["expected"] = str(value)
    TASKS_PATH.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
