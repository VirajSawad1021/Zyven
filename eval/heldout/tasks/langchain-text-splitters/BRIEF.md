# Write 10 evaluation tasks for the Python library `langchain-text-splitters` (version 1.2.0)

You are writing questions for a study of how well AI models answer exact questions about popular Python libraries.
Work only inside this folder. Do not read or write anything outside it, and do not use the network.

## What you have
- `docs/langchain-text-splitters-1.2.0/`: the library's public documentation (`PYPI_DESCRIPTION.md`, and under `sdist/` the README and
  any docs shipped in its source release).
- `.venv\Scripts\python.exe`: Python with `langchain-text-splitters` 1.2.0 installed (import name `langchain_text_splitters`). Use it to run code. You
  may also read the library's docstrings (`help(...)`), which are part of its public API reference.

## What to produce
1. `tasks.json`: a JSON list of exactly 10 tasks. Each task is an object:
   - `"id"`: `"langchain-text-splitters-01"` ... `"langchain-text-splitters-10"`
   - `"question"`: one self-contained question a person could ask, in plain English, with every input written out in
     full (text, numbers, options). It must have exactly one correct answer. You may name the library and the
     function or class. Say what form the answer takes (for example "Give the resulting HTML" or "Answer with the
     number only").
   - `"function"`: the documented function, class or method the question exercises (e.g. `"langchain_text_splitters.something"`).
   - `"code"`: a short Python snippet that computes the answer with the library's documented public API and assigns it
     to a variable named `result`. It may import `langchain_text_splitters` and the standard library, nothing else.
   - `"expected"`: the answer, as a string, filled in by running `compute_answers.py` (never typed by hand).
   - `"normalisation"`: how an answer is compared to `expected`, one of: `"exact"`, `"strip"` (surrounding whitespace
     ignored), `"casefold+strip"`, `"json"` (both parsed as JSON and compared as values, so key order and spacing do
     not matter; `expected` must then be valid JSON).
2. `compute_answers.py`: for every task, runs `code` in a fresh namespace, takes `result`, and writes it into
   `expected` in `tasks.json` (`str(result)`, or `json.dumps(result)` when the normalisation is `"json"`). Run it with
   `.venv\Scripts\python.exe compute_answers.py`. Running it twice must give the same file.
3. `NOTES.md`: a few lines: which documented functions you covered and any task you dropped and why.

## Rules
- Cover the library's **main documented functions**, spread across its different areas, not ten variations of one
  function. Prefer what the README and docs present.
- **At least 3 of the 10 tasks must use a documented optional parameter or option with a non-default value**, so
  the answer depends on exactly how the library behaves with that option.
- Every answer must come from running the library. Nothing may depend on the current date or time, randomness, the
  machine, the network, or files outside the installed package. Drop any task whose answer is not deterministic and
  note it in NOTES.md.
- Keep each answer reasonably short (under about 1,000 characters).
- Questions must be clear to someone who has not read these instructions. Do not make them tricky on purpose.
- When `compute_answers.py` has run and `tasks.json` has all 10 `expected` values, stop.

## Note for this library
Only `langchain-text-splitters` and its required dependencies are installed, no optional extras (no BeautifulSoup,
tiktoken, spaCy, NLTK, sentence-transformers). Use only splitters that work with what is installed; check each
`code` snippet runs before moving on. Write `tasks.json` with Python's `json.dump`, not by hand, so it stays valid.
