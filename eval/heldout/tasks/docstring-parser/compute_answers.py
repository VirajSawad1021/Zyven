import json
from pathlib import Path
p = Path('tasks.json')
tasks = json.loads(p.read_text(encoding='utf-8'))
for task in tasks:
    namespace = {}
    exec(compile(task['code'], f"<task {task['id']}>", 'exec'), namespace)
    value = namespace['result']
    task['expected'] = json.dumps(value, ensure_ascii=False) if task['normalisation'] == 'json' else str(value)
p.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
