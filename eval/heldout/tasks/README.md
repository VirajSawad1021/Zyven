# Held-out study tasks

Ten tasks per study library, written on 2026-11-30 before any library was compiled (PROTOCOL.md, section 4).

- **Who wrote them:** a coding agent (Codex CLI, run headless) in an empty folder per library, given only that
  library's public documentation (its PyPI description and the docs in its source release), the library installed at
  the version in `versions.json`, and the brief kept next to each task file (`<library>/BRIEF.md`). It had no access
  to Zyven or to any compile output.
- **Answers:** every `expected` value was computed by running the task's `code` with the library
  (`<library>/compute_answers.py`), and recomputed independently with `../check_tasks.py` in an isolated interpreter.
  All 200 hold.
- **Normalisation:** each task names its own (`exact`, `strip`, `casefold+strip`, or `json`, where both sides are
  parsed as JSON and compared as values).
- **Hashes:** `SHA256SUMS` covers every file in this folder and is committed before the first compile.

What happened while writing them:

- The brief asks for at least 3 of the 10 tasks to use a documented option with a non-default value. All libraries
  meet it except text-unidecode, whose one documented function (`unidecode(text)`) has no options; its NOTES.md says so.
- langchain-text-splitters: the first run used splitters that need optional packages that are not installed and did
  not finish. It was run again with the note at the end of its brief; only the second run's files are here.
- xmltodict: the agent's snippets relied on its own script importing the library. `import xmltodict` was added at the
  top of each snippet so every snippet runs on its own; no answer changed.
- humanize was the pilot. Its first set (written before the option rule existed) was replaced by a run under the same
  brief as the other libraries.

The owner reads every task for clarity (wording only, not difficulty) before the first compile. Any wording change
made in that read is listed here.
