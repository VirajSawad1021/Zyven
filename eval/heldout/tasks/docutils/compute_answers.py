import json
from pathlib import Path


tasks_path = Path(__file__).with_name('tasks.json')
tasks = json.loads(tasks_path.read_text(encoding='utf-8'))
for task in tasks:
    namespace = {}
    exec(task['code'], namespace)
    value = namespace['result']
    task['expected'] = (json.dumps(value, ensure_ascii=False)
                        if task['normalisation'] == 'json' else str(value))
tasks_path.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + '\n',
                      encoding='utf-8')
