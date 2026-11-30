import json
from pathlib import Path

import xmltodict


TASKS_PATH = Path(__file__).with_name("tasks.json")


def main():
    tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    for task in tasks:
        namespace = {"xmltodict": xmltodict}
        exec(task["code"], namespace)
        result = namespace["result"]
        if task["normalisation"] == "json":
            task["expected"] = json.dumps(result)
        else:
            task["expected"] = str(result)
    TASKS_PATH.write_text(
        json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
