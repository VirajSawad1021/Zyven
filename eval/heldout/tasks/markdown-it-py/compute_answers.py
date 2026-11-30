import json
from pathlib import Path


TASKS_PATH = Path(__file__).with_name("tasks.json")


def main():
    tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    for task in tasks:
        namespace = {}
        exec(task["code"], namespace)
        value = namespace["result"]
        task["expected"] = (
            json.dumps(value) if task["normalisation"] == "json" else str(value)
        )
    TASKS_PATH.write_text(
        json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
