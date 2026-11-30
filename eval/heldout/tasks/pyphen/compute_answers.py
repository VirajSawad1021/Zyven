import json
from pathlib import Path


def main():
    tasks_path = Path(__file__).with_name('tasks.json')
    tasks = json.loads(tasks_path.read_text(encoding='utf-8-sig'))
    for task in tasks:
        namespace = {}
        exec(task['code'], namespace)
        result = namespace['result']
        if task['normalisation'] == 'json':
            task['expected'] = json.dumps(result)
        else:
            task['expected'] = str(result)
    tasks_path.write_text(
        json.dumps(tasks, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )


if __name__ == '__main__':
    main()
