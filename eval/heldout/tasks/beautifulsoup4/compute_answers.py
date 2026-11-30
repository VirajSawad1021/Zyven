import json
from pathlib import Path

path = Path(__file__).with_name('tasks.json')
tasks = json.loads(path.read_text(encoding='utf-8'))
for task in tasks:
    namespace = {}
    exec(compile(task['code'], f"<{task['id']}>", 'exec'), namespace)
    value = namespace['result']
    task['expected'] = json.dumps(value, ensure_ascii=False) if task['normalisation'] == 'json' else str(value)
path.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
