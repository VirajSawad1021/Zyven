<div align="center">

# Zyven

**Agents that compile their own tools, and check every tool they are given.**

Zyven turns open-source code into verified MCP tools that an AI agent learns when it needs them, and keeps
only after they pass a locked-down sandbox. Any model or coding agent can write the tools; the gates decide.
The same checks work on MCP servers Zyven did not build, before your agent trusts them.

```bash
uvx --from git+https://github.com/VirajSawad1021/Zyven zyven verify --discover   # check every MCP server you have installed
```

**Demo video:** [watch it on Google Drive](https://drive.google.com/drive/folders/17Z5dbSa2UQmzx8eyQ6716iMhUfkipIRD)

[![CI](https://github.com/VirajSawad1021/Zyven/actions/workflows/ci.yml/badge.svg)](https://github.com/VirajSawad1021/Zyven/actions/workflows/ci.yml)
![Published results: open-weight models](https://img.shields.io/badge/published%20results-open--weight%20models-4a5a3f)
![MCP](https://img.shields.io/badge/tools-MCP-e8895a)
![License: MIT](https://img.shields.io/badge/license-MIT-141413)

Winner, Frogtoberfest 2026 (Leapfrog)

![Zyven landing page](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/landing.jpg)

</div>

## Why

AI agents now write code and act through tools, but when an answer has to be exactly right (a derivative, a shortest
path, a version rule, a check digit, a calendar date) a model guesses, and it guesses with confidence. The correct,
tested code already exists in open-source libraries, but an agent can't use it until someone builds a tool around it
and checks that tool. And the tool servers agents already use are often written by strangers and never checked.

Zyven does that step automatically, and refuses to hand over anything it can't prove:

1. **Discover.** Read a repository's source with static analysis, never running it: public functions, call graph,
   tests, side effects, license.
2. **Compile.** Model roles (any OpenAI-compatible model, or a coding agent such as Codex, Claude Code or OpenCode)
   propose a small MCP server around the library. Every name they write is checked against the analysis, so invented
   functions are rejected. The Tester can come from a different model family than the Compiler.
3. **Verify.** Six gates run in a Docker sandbox with no network. One of them compares every tool's answer with the
   library called directly.
4. **Use.** The agent hot-loads the verified skill mid-task and keeps it. The next task that needs it reuses it in
   seconds instead of compiling for minutes.

![The six sandbox gates for the IBAN skill](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/showcase-verify.jpg)

*The IBAN skill's gates, from an earlier build of the app.*

## Results

Every run uses the open-weight model `gemma-4-26b-a4b-it`, with the same tasks and budget in each condition. Ground
truth is computed by the source library itself, and the raw records are in `eval/results/`.

The table below is from single-run measurements. New runs can use `--repeat 3` to report
mean ± half-range and record the model, host and requested seed for every run. The held-out
suite remains a separate experiment.

| Suite | Source | Model alone | Model + Zyven-compiled skills |
|---|---|---|---|
| IBAN validity, IBAN check digits, Luhn | [python-stdnum](https://github.com/arthurdejong/python-stdnum) | **0 / 18** | **18 / 18** |
| Hijri ↔ Gregorian, Jewish holidays, phone validity and E.164 | [hijridate](https://github.com/dralshehri/hijridate), [pyluach](https://github.com/simlist/pyluach), [phonenumbers](https://github.com/daviddrysdale/python-phonenumbers) | **18 / 30** | **27 / 30*** |
| Bikram Sambat dates, weekdays, phone operators | [py-nepali](https://github.com/opensource-nepal/py-nepali) | **9 / 40** | **40 / 40** |

**With a small model.** Gemma 4 E4B is a 4-billion-parameter model that runs on one free Kaggle GPU. It gains the most from
verified skills:

| Suite (Gemma 4 E4B) | Source | Model alone | Model + Zyven-compiled skills |
|---|---|---|---|
| Calendar arithmetic: month ends, nth weekday, Orthodox Easter | [python-dateutil](https://github.com/dateutil/dateutil) | **11 / 24** | **24 / 24** |
| Unit conversion: speed, temperature, energy, pressure, data | [pint](https://github.com/hgrecco/pint) | **22 / 30** | **29 / 30** |
| IBAN validity, IBAN check digits, Luhn | python-stdnum | **6 / 18** | **18 / 18** |
| Hijri ↔ Gregorian, Jewish holidays, phone validity and E.164 | hijridate, pyluach, phonenumbers | **10 / 30** | **30 / 30** |
| Graph algorithms | networkx | **22 / 24** at 77.8 s per question | **24 / 24** at 12.9 s per question |

The dateutil, pint and Jewish-holiday skills were compiled through OpenCode by Reflection Beam 1.0, a 501B
open-weight model. Details: `eval/results/e4b-four-suites-20261124.md` and `eval/results/e4b-networkx-20261122.md`.

<details>
<summary>Per-category breakdown</summary>

**python-stdnum** (366 modules)

| Condition | IBAN valid? | IBAN check digits | Card number passes Luhn? | Total |
|---|---|---|---|---|
| Model alone | 0/6 | 0/6 | 0/6 | **0/18** |
| Model + compiled skills | 6/6 | 6/6 | 6/6 | **18/18** |

**Calendars and phone numbers**

| Condition | Hijri → Greg | Greg → Hijri | Jewish holiday | Phone valid? | Phone → E.164 | Total |
|---|---|---|---|---|---|---|
| Model alone | 2/6 | 3/6 | 3/6 | 5/6 | 5/6 | **18/30** |
| Model + compiled skills | 6/6 | 6/6 | 3/6* | 6/6 | 6/6 | **27/30** |

**py-nepali** (Bikram Sambat calendar)

| Condition | Date conversions · weekday · phone operator | Total |
|---|---|---|
| Model alone | 2/10 · 0/10 · 1/10 · 6/10 | **9/40** |
| Model + hand-written skill | 10/10 each | **40/40** |
| Model + compiled skills | 10/10 each | **40/40** |

**networkx** (graph algorithms, `gemma-4-26b-a4b-it`, skill compiled by `gemma-4-31b-it`)

| Condition | Output cap | Questions | Total |
|---|---|---|---|
| Model alone | 4096 tokens | 24 | **1/24** |
| Model + compiled skill | 4096 tokens | 24 | **19/24** |
| Model alone | 8192 tokens | 12 | **3/12** |
| Model + compiled skill | 8192 tokens | 12 | **11/12** |

**networkx with a small model** (`gemma-4-e4b-it`, Gemma 4 E4B on a free Kaggle GPU, same 24 tasks, 4096-token cap)

| Condition | Total | Avg sec/task |
|---|---|---|
| Model alone | **22/24** | 77.8 |
| Model + compiled skill | **24/24** | 12.9 |

The small model answers most of these questions on its own, but slowly; with the verified skill it gets every one right
and is about six times faster. Details in `eval/results/e4b-networkx-20261122.md`.

**Calendars and phone numbers with a small model** (`gemma-4-e4b-it`, same 30 tasks, 4096-token cap)

| Condition | Hijri → Greg | Greg → Hijri | Jewish holiday | Phone valid? | Phone → E.164 | Total |
|---|---|---|---|---|---|---|
| Model alone | 0/6 | 0/6 | 1/6 | 4/6 | 4/6 | **9/30** |
| Model + compiled skills | 6/6 | 6/6 | 0/6 (no skill) | 6/6 | 6/6 | **24/30** |

Every category with a skill was answered correctly; the Jewish-holiday category had no skill in either condition.
Details in `eval/results/e4b-global-20261122.md`.

At the 4096-token cap, 23 of 24 runs without the skill used up the budget working the answer out by hand and gave none,
and all 5 misses with the skill were the same cap, not wrong tool results. Doubling the cap helps both conditions; the
skill still adds the most (3/12 to 11/12). The second run is a smaller sample (12 questions per condition), so read
it as a direction. A check with a second model through the Qoder CLI (5 questions per condition, dev only, not
counted here) pointed the same way. Details are in `eval/results/run-20261025-150806.md` and
`eval/results/run-20261025-170753.md`.

</details>

\*There was no Jewish-holiday skill in this run: the hosted endpoint timed out on that compile, so that category ran
without a skill in both conditions. Details are in `eval/results/global-open-model.md`.

Without tools, the model tries to compute checksums and calendars by hand and usually runs out of budget.

**How to read these numbers.** The baseline is the model alone, not the model with a Python interpreter, the suites are small
and were developed against these libraries, and the 4096-token cap decides much of the baseline (see
[`LIMITATIONS.md`](https://github.com/VirajSawad1021/Zyven/blob/main/LIMITATIONS.md) section 5). A model-plus-interpreter baseline and a held-out suite are open
([#24](https://github.com/VirajSawad1021/Zyven/issues/24), [#25](https://github.com/VirajSawad1021/Zyven/issues/25)).

### Do the gates catch bugs? A mutation test

`eval/mutation_test.py` breaks verified skills on purpose, one small realistic bug at a time: a flipped comparison, an
off-by-one constant, swapped arguments, a dropped statement or return field. Then it runs the gates with the skill's
own saved test cases. No model is involved.

On 2026-11-06, with 6 mutants per tool across `graph_algorithms` (networkx) and `version_specifiers` (packaging), the gates
caught **47 of 56 mutants (84%)**. Four of the nine survivors are *equivalent*: they change nothing observable, such as
swapping the ends of an edge in an undirected graph. That makes it **47 of 52 real bugs (90%)**.

The differential gate alone would have caught 44 of them. The five real misses are gaps in the Tester's cases, not in
the gates:
- a weighted-graph option that no case sets
- no case comparing two equal versions
- a display string that is not compared

[Report](https://github.com/VirajSawad1021/Zyven/blob/main/eval/results/mutation-20261106-222233.md). The run checks itself: the unmutated skill must pass before and
after the mutants, and a Docker failure stops the run instead of counting as a catch.

### What the gates caught during development

- **Differential gate:** merged imports in a generated server made the "Luhn" tool silently run a different
  checksum algorithm. Every other gate passed. The comparison with the library failed 3 of 8 cases, and the build
  now scopes imports per tool.
- **Input robustness:** a card-number tool crashed on `4992 7398 71` (with spaces). The Repair role fixed it.
- **Partial verification:** an IBAN check-digit tool that could not be repaired was dropped from the package
  instead of being shipped unverified.

## The app

`zyven board` serves the landing page, the board and the APIs on one port. The screenshots below are the real app on
a clean board (`zyven board --board-dir … --tester codex`): the open-weight `gemma-4-26b-a4b-it` played the Architect,
Compiler and Repair roles, and Codex wrote the differential tests.

**Task board.** Give the agent a task. When it lacks a capability it proposes a pinned repository, waits for your
approval, compiles in the sandbox and finishes the task with the new tool. Anything risky waits for your click.

![Task board](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/board.jpg)

*The current board after its first task. The agent noticed it had no tool for Bikram Sambat dates, matched py-nepali in
the catalog, asked for approval, cloned it at its pinned commit, and compiled `nepali_date_conversion`: 78 upstream tests,
differential 15/15 plus generated cases, all six gates after one repair. The board loads a skill only if its differential
gate ran and passed. (This run predates the gap-check fix that also asks for the phone-operator part of the task.)*

An earlier run on the same board showed the compile-then-reuse loop: the first IBAN task compiled a skill from
python-stdnum (366 modules) in 2 minutes, the second reused it and finished in 19 seconds, and a UK phone number the
model could answer on its own needed no tool at all.

![Compile once, reuse later (an earlier build of the board)](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/board-compile-reuse.jpg)

**A finished task.** The answer, the tool calls that produced it, the skill learned from the repository, and the six
sandbox gates it passed. Answers render as Markdown, with maths when there is any.

<p align="center"><img src="https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/answer.jpg" alt="A finished task with its answer, tool calls and gates" width="640"></p>

**Insights.** The learning curve, measured: how much faster a reuse is than a compile, every task on a log-scale
timeline, skill-library growth, and a grid of which gate stopped each compile attempt. In this run, a phone-number skill
compiled from python-phonenumbers passed the library's own 158 tests, but the differential gate caught one tool
disagreeing with the library on a UK mobile number. Two repairs didn't fix it, so the skill was not loaded.

![Insights dashboard](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/insights.jpg)

*The current board after its first task. The paragraph above describes an earlier, longer run.*

**Repository explorer.** What could a repository become? Here it is py-nepali: 2,745 lines in 30 modules, 654 tests in
15 files, and 281 symbols, of which an estimated 124 could become MCP tools. (On networkx: 102,639 lines in 309 modules,
9,707 tests and 2,247 symbols, an estimated 1,454 of them MCP-able.) It is static analysis only, so
nothing is executed. The interactive module graph lets you zoom, pan, drag, search, and click a module to see what it
imports and what imports it.

![py-nepali in the repository explorer](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/graph.jpg)

**Skill library.** Every verified skill is kept with its tools, call health, provenance (repository and pinned
commit) and exactly which of the six gates it passed, so the next task can reuse it.

![Skills](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/skills.jpg)

**Catalog.** The pinned repositories Zyven may compile from: reviewer-curated, commit-pinned, licenses recorded, and
nothing outside the list is ever fetched. Each card lists what can be compiled from it. Adding a repository is an entry
in `catalog/repos.json`; the board clones it at its pinned commit the first time you approve a compile from it.

![Catalog](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/catalog.jpg)

**Control center, connections and the hub (optional extras).** Beyond the task board, the Control center runs work
on other runtimes and shows each run live (output, tool calls, token use, the files it changed). Everything below is
off until you switch it on, and none of it is used for any result in this README.

![Control center: the board view](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/control.jpg)

*The board view: runs move from Queued to Running, Needs you and Done (here three sandboxed Docker commands and one
scheduled for tomorrow). The conversation view follows one run live.*

| Runtime | What it is | Checked |
|---|---|---|
| Zyven agent | the built-in agent above, using the model in `.env` | yes |
| Docker command | one shell command in a locked-down container (network off by default) | yes |
| GitHub | create a repository or issue with `gh`, after you approve the exact command | unit tests only; no real `gh` call yet |
| Codex | `codex exec` headless, in Codex's own sandbox | live, on Windows |
| OpenCode | `opencode run` headless, locked to its task folder | live, on Windows |
| Qoder CLI | `qodercli -p` headless, built-in tools limited to read and edit, hub tools through a config file | live, on Windows (Qwen3.8-Flash; model host not verified) |
| Claude Code | `claude -p` headless | live, on Windows (2.1.327): wrote inside its task folder; its attempt to write outside was blocked |
| Antigravity | `agy` print mode | experimental: no answer seen yet. It waited without output because the account's quota was exhausted (agy 1.5.11 retries silently; its log says so), so runs stop after 2 minutes of silence |

The coding agents use whatever provider each program is signed in to (for example a ChatGPT account for Codex) or the
free hosted models OpenCode offers. They are labelled as not verified open-weight. You turn each one on, and pick a
model, from the Control center page.

- **Connections.** (screenshot below) Connect any MCP server by URL or local command, or sign in through a service's own page (OAuth with
  PKCE; tokens stay in a local file that the API never returns and that refreshes silently). Test a connection to see
  its real tools. A tool its server does not mark read-only asks for your approval before it runs. Notion's hosted
  server was tested live (sign-in, a read, and a write that was denied). Google Docs, Gmail and Slack's hosted
  servers have templates; Google Docs connected and listed its tools, while Gmail and Slack were not run against the
  real services (Slack refuses automatic app registration and needs its own app).

![Connections: templates grouped by how they connect](https://raw.githubusercontent.com/VirajSawad1021/Zyven/main/docs/screenshots/connections.jpg)
- **The Zyven hub.** A task started on Codex or OpenCode can be given "Zyven's tools": the board serves an MCP endpoint
  (`/hub/mcp`) with a short-lived token per run, offering your enabled connections and your verified skills. The agent
  needs no model key from Zyven. Anything that changes something raises an approval card with its exact arguments, and
  the agent's call waits for your click. Tested live with Codex and OpenCode against Notion, and with Codex using a
  verified Docker skill (IBAN validation, compiled earlier by `gemma-4-26b-a4b-it`): two calls, correct answers, 24 s
  for the whole task including the container start.
- **Approvals.** Denial, a one-hour timeout, a cancel and a restart all mean no.
- **Getting results out.** Download a file or a zip from a finished run, open its folder, or copy its files into one
  export folder you choose (in a new subfolder, never overwriting).
- **Full PC access (no sandbox).** Off. It needs `ZYVEN_ALLOW_FULL_ACCESS=1` on the machine and then a per-task
  confirmation, works only for Codex, OpenCode and Claude Code, cannot repeat on a schedule, and is badged on the run.
- **Local only.** The board has no login. It refuses requests whose `Host` is not this machine and changing requests
  from other websites. See `LIMITATIONS.md` for what that does not cover.

## How it works

```
repo ──► Analyzer (AST, never executes repo code) ──► Scout (AI) ──► Architect (AI) ──► Compiler (AI) ──► Tester (AI)
          symbols, call graph, tests,                   which          tools, params,     tool bodies     library-reference
          doctests, side effects, license               capabilities   boundary, tests                    test cases (never
                                                                                                          sees the adapter)
                                         ▼
            Harness assembles the MCP server (signatures, per-tool imports, docstrings) + static policy check
                                         ▼
   Sandbox gates (Docker: no network · non-root · read-only · capabilities dropped · resource limits)
   policy · import · upstream tests · input robustness · MCP smoke · differential vs. library
                                         ▼
        fail ──► Repair (AI, bounded) ──► re-verify ──► still failing tools are dropped and recorded
        pass ──► skill package: server.py · capability.json · provenance.json · validation-report.json
```

**The model proposes; the harness decides.**
- Every symbol the model names is resolved against the static analysis.
- Generated code is policy-checked before it runs.
- Verified skills also run in the sandbox when the agent uses them, not only during verification.
- Only observed sandbox results mark a skill as verified, and only for the named checks.

The self-extending agent wraps this pipeline:
1. A gap check decides whether the agent's current tools are enough.
2. A capability match picks a source from the pinned catalog.
3. A human approval comes before anything is compiled.
4. The skill library stores verified skills with their provenance and call health.

## Quick start

### Install (no clone)

You need [uv](https://docs.astral.sh/uv/) (or pipx) and Docker. You don't need a model key: coding agents, `verify`
and `mcp` work without one.

```bash
uvx --from git+https://github.com/VirajSawad1021/Zyven zyven setup     # builds the sandbox image, creates ~/.zyven
uvx --from git+https://github.com/VirajSawad1021/Zyven zyven doctor    # what is ready, what is missing, how to fix it
uvx --from git+https://github.com/VirajSawad1021/Zyven zyven verify -- npx -y @modelcontextprotocol/server-memory
```

Or install it once with `pipx install git+https://github.com/VirajSawad1021/Zyven` (or `uv tool install ...`) and run
`zyven setup`, `zyven doctor`, `zyven board` and so on. An installed copy keeps everything in `~/.zyven`, or
`ZYVEN_HOME` if set: the board, the skill library that `zyven mcp` serves, and the settings file `~/.zyven/.env`.
`zyven doctor` warns when the sandbox image is older than the files it was built from, because gates run on a stale
image can give wrong results.

### From a clone (development)

Requirements:
- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Docker
- Node 20+, to build the site
- for the chat-model roles: an API key for an OpenAI-compatible host (published results use open-weight models)

```bash
git clone https://github.com/VirajSawad1021/Zyven.git && cd Zyven
uv sync
cp .env.example .env                          # set MODEL_API_KEY (optional with --agent codex)
uv run zyven setup                            # build the sandbox image
uv run zyven sync                             # optional: clone every pinned repo now (the board clones one when you approve it)
cd web && npm ci && npm run build && cd ..    # build the site (optional: there is a no-build fallback)
uv run zyven board                            # http://127.0.0.1:8765
```

Open `http://127.0.0.1:8765/app/` and click one of the example tasks.

### Command line

```bash
uv run zyven analyze path/to/repo             # deterministic analysis + rules-only baseline
uv run zyven scout   path/to/repo             # AI: capabilities worth compiling
uv run zyven compile path/to/repo --capability <name>
uv run zyven compile path/to/repo --capability iban --entry stdnum.iban.validate   # reviewer-set boundary
uv run zyven compile path/to/repo --capability weather --allow-host api.weather.example   # a skill that may reach one API
uv run zyven sync --scout                     # clone the catalog and cache the Scout's capabilities
uv run zyven board --port 8765                # board, site and APIs
uv run zyven board --tester codex             # board compiles with a Tester from another family (also --architect,
                                              # --compiler, --repair)
uv run zyven reassemble --dry-run             # which skills an improved harness would rebuild (no model calls)
uv run zyven reassemble                       # rebuild them; all six gates rerun, the old server kept on failure
uv run zyven export skills/<name>             # a standalone MCP server: Dockerfile, library pinned to the verified
                                              # commit, README with the gate results and agent config (no Zyven needed)
uv run zyven outdated --fetch                 # skills whose library moved on since they were verified, and
                                              # whether the changes touch modules the skill uses

uv run python eval/run_eval.py --suite stdnum --limit 6 --label compiled --skill skills/<name>/server.py
uv run python eval/run_eval.py --suite stdnum --limit 6 --repeat 3 --interpreter \
  --label compiled --skill skills/<name>/server.py
uv run python eval/run_eval.py --suite global --limit 6 --label compiled --skill skills/<name>/server.py
```

`--interpreter` adds two conditions: Python with the suite library importable, and Python without it
(only the standard library and packages baked into the sandbox image). It needs Docker and
`zyven-sandbox:py312`. Every JSONL record carries the run number, model, host, requested seed and
token counts; `eval/results/run-<stamp>.json` holds the run configuration.

### Coding agents as the compiler

Any of the five roles can be done by a coding agent run headless instead of the chat model in `.env`: **Codex**,
**Claude Code**, **Antigravity** (`agy`), **OpenCode** or the **Qoder CLI**. The agent writes the spec, the adapter, the
tests or the repair; Zyven's gates still decide what ships. Any agent writes the tools, and Zyven proves they work.

```bash
uv run zyven compile path/to/repo --capability <name> --agent codex                 # Codex does every role
uv run zyven compile path/to/repo --capability <name> --compiler claude:opus        # one role only
uv run zyven compile path/to/repo --capability <name> --compiler codex --tester qoder   # tests from a different vendor
```

Each agent runs in a fresh empty folder with its tools cut to the minimum (Codex read-only sandbox, Claude Code with no
tools, OpenCode with every permission denied) and answers in text. Its answer goes through the same schema validation,
reference resolution, policy check and six sandbox gates as a chat model's. `provenance.json` records who did each role
(`"roles"`). An agent uses its own sign-in, so the code and prompts go to whichever provider it is signed in to.

First run (2026-11-06, not part of the published numbers): `--agent codex` on pypa/packaging `version_specifiers`
was **verified on the first attempt in 163 s**: 4 tools, 2,108 upstream tests, 6/6 robustness probes, MCP smoke,
12/12 differential cases. The run before it failed the policy gate and so found an analyzer bug: a stray
`tasks/__init__.py` hid packaging's `src/` layout, so imports read `src.packaging...`. The analyzer now prefers
the package `pyproject.toml` names.

### Use verified skills from Claude Code, Codex or any agent

`zyven mcp` serves the verified skills in your library as a plain stdio MCP server. The coding agent starts it
itself, so the board does not have to be running:

```bash
uv run zyven mcp --print-config            # prints the exact commands below for this machine
claude mcp add --scope user zyven -- <python> -m zyven.cli mcp --board-dir <board>/      # Claude Code
codex mcp add zyven -- <python> -m zyven.cli mcp --board-dir <board>/                    # Codex
```

Each skill runs in its Docker sandbox, as on the board. The tools are marked read-only, so agents can call them without
asking. `--skill NAME` limits what is offered. `--connections` also offers the services connected on the board (Notion,
GitHub, ...); with no board there are no approval cards, so a tool that changes something is then guarded only by your
agent's own permission prompt.

Tested with Codex headless and no board running. Asked "does 1.0.0rc1 satisfy `>=1.0`, and which of 2.0.0, 2.0.0b3,
1.9.12 is newest?", it called `check_version_requirement` and `sort_versions` and answered correctly. The first answer
is *no*: PEP 440 leaves pre-releases out by default.

Also tested with Claude Code (2.1.327, `claude -p`, no board running): asked for the shortest path weight in a small
weighted graph, it called `shortest_path_weight` from the verified `graph_algorithms` skill, which ran in the sandbox, and
answered 11, the same as networkx. Docker must be running: if it is not, the agent is told so in words.

### Verify any MCP server

`zyven verify` checks an MCP server Zyven did not build, from the outside: a command over stdio or a URL.

It catches all three published tool-poisoning proof-of-concept servers from Invariant Labs, including the WhatsApp rug
pull through its lock file, and passes all seven official reference servers (55 tools) with no failed check. See
`eval/results/verify-real-world-20261123.md`.

With `--call`, it also calls the tools with valid sample input, four times each, and reads what they return: hidden
instructions in results, leaked tokens and keys (masked in the report), and tools that change after a few uses. On
Damn Vulnerable MCP Server this fails 7 of the 15 challenges and lists the risky capability for 3 more, while the
official servers still pass with all 55 tools called (`eval/results/verify-dvmcp-20261124.md`).

On 23 popular community servers (Playwright, Sentry, Firecrawl, Notion, Heroku, Kubernetes, Brave, Exa, arXiv and
more), 22 started in the sandbox and 21 passed, with 348 tools checked and 119 called
(`eval/results/verify-community-20261124.md`).

```bash
uv run zyven verify -- npx -y @modelcontextprotocol/server-everything      # a command (runs on this machine)
uv run zyven verify --url https://example.com/mcp --header "Authorization: Bearer ..."
uv run zyven verify --probe --lock mcp-lock.json -- python my_server.py    # also send invalid input; pin definitions
uv run zyven verify --docker IMAGE --call all -- python my_server.py  # call every tool with valid input, in the sandbox
uv run zyven verify --docker zyven-sandbox:py312 --mount ./skill:/skill -- python /skill/server.py   # in the sandbox
uv run zyven verify --docker node:22-slim --mount ./srv:/work --allow-host api.example.com -- node /work/index.js
                                                  # in the sandbox, reaching only api.example.com
uv run zyven verify --discover                    # every server in your Claude Desktop/Code, Cursor, Codex... configs
uv run zyven verify --config ~/.cursor/mcp.json   # or name the config files yourself
```

`--allow-host` limits a sandboxed server's network to named hosts. The container sits on a Docker network with
no route out, and an egress proxy forwards only to the allowlist. HTTPS is tunnelled, never decrypted. Anything
else the server tries is refused and listed in the report, which also shows whether a server tries to contact
anything you did not expect.

`--discover` reads the usual config files:
- Claude Desktop and Claude Code (`~/.claude.json`, `.mcp.json`)
- Cursor, Windsurf, VS Code (`.vscode/mcp.json`), Gemini CLI, and Codex (`~/.codex/config.toml`)

It checks every server it finds and ends with one table. Each server runs as its client would run it. The `env` values
from the config are passed to that server and never printed. Query strings and user info are dropped from URLs in
reports.

| Check | Fails when |
|---|---|
| handshake | the server does not start, finish the MCP handshake or list its tools in time |
| schemas | a tool name is invalid or repeated, or an input/output schema is not valid JSON Schema |
| descriptions | a name, description or parameter carries **tool poisoning**: invisible Unicode (decoded and shown), terminal escape sequences (concealed text read back, cursor tricks, hyperlink targets, clipboard writes), `<IMPORTANT>` blocks, "do not tell the user", requests to read `~/.ssh` or send data to a URL |
| annotations | a tool is marked both read-only and destructive (a missing `readOnlyHint` is a warning) |
| stability | the tool definitions change between two connections, or differ from the lock file (a **rug pull**). The lock also records the server's name and version, the launch command, the image build and the hosts it reached; a renamed server fails, and the other changes are warnings |
| robustness | with `--probe`: input the tool's own schema forbids is accepted, or the server stops answering |
| results | with `--probe`: the text those calls return, error messages included, carries hidden text or instructions aimed at the model (injection through tool output). Only invalid input is sent, so normal results are not seen |
| pinning | a warning when the launch command runs whatever was published last (`npx -y pkg`, `uvx pkg`, a docker tag): pin `pkg@1.2.3`, `--from pkg==1.2.3` or `image@sha256:...` |
| isolation | a warning, not a failure, when the server ran on this machine instead of in the sandbox |
| cross-server | with `--discover` or `--config`: a warning when two servers offer the same tool name, or one server's text names another server's tool (**tool shadowing**) |

Nothing is called unless `--probe` is given, and probes only send input the schema rejects. A stdio server gets only a
minimal environment (`--env NAME` passes a variable through), so your shell's secrets are not handed to it. It still
runs with your permissions, so use `--docker` for code you do not trust. Zyven's own compiled skills pass every check
with no warnings: they declare themselves read-only and carry parameter descriptions in their schemas.

The official reference servers, checked on 2026-11-06 with `--probe` inside the sandbox (`node:22-slim`, no network).
Each was installed with `npm install --ignore-scripts` and mounted read-only:

| Server (npm, v1.0.0) | Tools | Verdict | Warnings |
|---|---|---|---|
| `@modelcontextprotocol/server-everything` | 13 | PASS | 1 tool with an undocumented parameter |
| `@modelcontextprotocol/server-filesystem` | 14 | PASS | 12 tools with undocumented parameters (e.g. `read_file.path`) |
| `@modelcontextprotocol/server-memory` | 9 | PASS | 4 tools with undocumented parameters |
| `@modelcontextprotocol/server-sequential-thinking` | 1 | PASS | a 2,781-character description (worth reading) |

All of them had valid schemas, no poisoning, correct annotations and the same definitions on a second connection. They
also rejected every invalid probe: 54 in all.

Fifteen popular community servers, checked the same way on 2026-11-06. This is what `zyven verify` reports, not a
security audit. Warnings are quality findings, not vulnerabilities. Servers that must reach their service to start ran
with `--allow-network`, and their reports say so. Each got dummy API keys, so nothing real was accessed.

| Server (npm) | Tools | Verdict | Warnings |
|---|---|---|---|
| `@playwright/mcp` 0.0.84 | 25 | PASS | none |
| `@browsermcp/mcp` 2.4.0 | 1 | PASS | none |
| `@upstash/context7-mcp` 4.5.0 | 2 | PASS | one 2,006-character description |
| `firecrawl-mcp` 3.37.0 | 28 | PASS | 23 tools with undocumented parameters; one long description |
| `@notionhq/notion-mcp-server` 2.6.1 | 24 | PASS | 12 tools with undocumented parameters; 12 without a read-only hint |
| `tavily-mcp` 0.2.22 | 5 | PASS | no read-only hints |
| `@brave/brave-search-mcp-server` 2.1.4 | 8 | PASS | no read-only hints |
| `exa-mcp-server` 3.4.3 | 3 | PASS | 1 tool with an undocumented parameter |
| `@wonderwhy-er/desktop-commander` 0.3.1 | 25 | PASS | 20 tools with undocumented parameters; 8 descriptions of 2,000-6,135 characters |
| `@executeautomation/playwright-mcp-server` 1.0.12 | 33 | PASS | no read-only hints |
| `@sentry/mcp-server` 0.48.0 | 73 | PASS | 66 tools with undocumented parameters; one long description |
| `@heroku/mcp-server` 1.2.13 | 33 | PASS | no read-only hints |
| `@supabase/mcp-server-supabase` 0.16.0 | 31 | PASS (network) | 26 tools with undocumented parameters |
| `figma-developer-mcp` 0.13.2 | 2 | PASS (network) | 1 of 2 tools without a read-only hint |
| `mcp-server-kubernetes` 4.2.1 | - | inconclusive | did not start in the sandbox, even with network (it likely needs a cluster config) |

None showed tool poisoning or a changed tool list, and every server that started rejected all invalid probes. Without
read-only hints, a client must ask before every call. Undocumented parameters leave the model guessing. Very long
descriptions cost context on every request and are hard for a person to review.

The scan also improved `verify`. desktop-commander writes the container's host name into a tool description, so two
sandbox runs first looked like a rug pull. Every sandbox container now has the same host name, `zyven-sandbox`.

**In CI, for MCP server authors.** The repository is also a GitHub Action. It writes the report to the job summary and
fails the step on a FAIL, or on any warning with `strict`:

```yaml
- uses: VirajSawad1021/Zyven@main          # pin a release tag or commit once there is one
  with:
    command: node dist/index.js            # your server's stdio command (or `url:` for a hosted one)
    probe: true                            # also send input the schemas forbid
    lock-file: mcp-lock.json               # commit it: a changed definition then fails review
    strict: false
```

The action installs Zyven from its own checkout, so it runs exactly the version you pinned. The command is split into
words, never run through a shell. Outputs: `verdict` (PASS or FAIL), `report` (the JSON path) and `sarif`. This
repository's CI uses it on the good and poisoned fixtures.

To see findings in the repository's **Security → Code scanning** tab, upload the SARIF file (the job needs
`security-events: write`). Each finding has a stable rule ID such as `descriptions/hide-from-user` or
`stability/lock-mismatch`, and is attached to the lock file, or to the file in the command:

```yaml
- id: zyven
  uses: VirajSawad1021/Zyven@main
  with:
    command: node dist/index.js
    lock-file: mcp-lock.json
- if: always()
  uses: github/codeql-action/upload-sarif@v3   # pin to a commit SHA in your workflow
  with:
    sarif_file: ${{ steps.zyven.outputs.sarif }}
    category: zyven-verify
```

On the command line, `zyven verify --sarif out.sarif ...` writes the same file, also with `--discover` (one run for
every configured server, attached to its config file).

**Run it afterwards with least privilege.** After a check in the sandbox with an allowlist, `--srt-settings FILE`
writes a settings file for Anthropic's [sandbox-runtime](https://github.com/anthropics/sandbox-runtime) that allows only
the hosts the server reached, no writes, and no reads of credential folders such as `~/.ssh` and `~/.aws`:

```bash
zyven verify --docker zyven-sandbox:py312 --mount ./server:/srv --allow-host api.example.com \
  --srt-settings srt.json -- python /srv/server.py
srt --settings srt.json python server/server.py
```

The check makes only a few calls, so a server can need more hosts or a writable folder in real use; add them to the
file by hand.

CI runs the file under srt 0.0.83 on macOS and Linux (`scripts/check_srt.py`): the allowed host answers, another
host is refused, nothing can be written, and a credential folder cannot be read. On macOS, programs that use Apple's
own TLS stack (the system `curl`) cannot verify certificates inside srt's sandbox; Python and Node servers bring their
own certificate roots and are not affected. Windows needs srt's one-time `windows-install` and was not tried.

**As a pre-commit hook.** Checks every server in an MCP client config you commit (`.mcp.json`, `.cursor/mcp.json`,
`.vscode/mcp.json`, `claude_desktop_config.json`, `.codex/config.toml`):

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/VirajSawad1021/Zyven
    rev: main                              # pin a release tag or commit once there is one
    hooks:
      - id: zyven-verify
        # args: [--docker, zyven-sandbox:py312]   # run the servers in the sandbox (needs `zyven setup` once)
```

The servers run on your machine as your client would run them, unless you add the `--docker` argument. A failing
server stops the commit; `git commit --no-verify` skips the hook.

**A hosted server behind a sign-in.** `zyven verify --connection NAME` checks a server connected on the board with
its stored key or OAuth sign-in, so servers like Notion's or Google's can be verified too. A name prefix is enough
(`--connection notion`). The tokens are used through the board's own store and refreshed there, never copied, so the
board stays signed in. Checked live against Notion's hosted server: 77 tools, every check passed, still signed in
afterwards.

**On the Connections page**, the same checks run every time you press **Test**:
- **The result is shown on the card.** A server that fails, for example on tool poisoning, offers only a
  **Turn on anyway** button, which asks you to confirm.
- **A Test is also an approval of the exact definitions you saw.** Zyven records each tool's hash.
- **A changed definition is refused.** If a later run, from the board's agent, the hub or `zyven mcp --connections`,
  finds a definition that changed or a tool that is new, the whole server is not loaded. The run's log says what
  changed and asks you to test again. That is rug-pull protection at run time, not only at review time.

### Agents and connectors (optional)

Everything here is off by default. In the Control center page (`/app/control/`), select a runtime, press **Turn on**
and optionally set a model. Environment variables also work (`ZYVEN_ENABLE_CODEX=1`, `ZYVEN_ENABLE_OPENCODE=1`,
`ZYVEN_ENABLE_CLAUDE=1`, `ZYVEN_ENABLE_AGY=1`, `ZYVEN_ENABLE_QODER=1`, `ZYVEN_ENABLE_GITHUB=1`). Each program must be installed
and signed in by itself (`codex login`, `opencode auth login`, and so on); the page shows "installed / signed in" for each.

The **Qoder CLI** runtime runs `qodercli` headless with no shell or web tools, and can be given Zyven's verified tools
through the hub. Pick the model on the Control center page (the demo used a Qwen model); Zyven does not verify which
weights or host answer, so Qoder results are not part of the published numbers. If `qodercli` is not on `PATH`, set
`ZYVEN_QODERCLI` to its path.

Two switches stay environment-only on purpose, so they cannot be turned on from the web page:
`ZYVEN_ALLOW_STDIO_CONNECTORS=1` (connectors that start a local command) and `ZYVEN_ALLOW_FULL_ACCESS=1` (tasks
without a sandbox). `ZYVEN_ALLOWED_HOSTS` adds host names the board answers to, if you serve it on purpose beyond
this machine. On the Connections page, add a service, press **Test**, then **Turn on**.

### Working on the frontend

The site is a Next.js static export in `web/`. The board server mounts `web/out`. Without a build, `/` falls back
to a single-file page, which is also always available at `/legacy`.

```bash
cd web
npm run dev                                   # http://localhost:3000, proxies /api to the board
                                              # (set ZYVEN_API to point at another board)
```

## Working on large repositories

- **Tests:** pytest runs unittest suites, `*.doctest` files and docstring examples. The gates report how many
  doctest examples were actually checked.
- **Digest folding:** families of modules that share one API are folded for the model. For python-stdnum this cuts
  182k characters to 37k, with 237 validator modules in one block.
- **Human-set boundaries:** `--entry` overrides the Scout's choice of entry points.
- **Any layout:** packages under `src/` or another subfolder are detected and used as the import root in the
  analyzer, the sandbox and the skill runtime.
- **Tests the sandbox can't run** (they import packages that aren't installed, e.g. `bs4`) are skipped with the
  reason recorded, never silently counted.

## Repository layout

| Path | Contents |
|---|---|
| `zyven/analysis/` | analyzer, rules-only miner and digests, reference resolution, repo explorer |
| `zyven/ai/` | model provider (retries, failover), coding agents as providers (`agent_provider.py`), typed schemas, AI roles |
| `zyven/compiler/` | server assembly, static policy, verification gates, compile pipeline |
| `zyven/mcpverify/` | `zyven verify`: outside-in checks for any MCP server (schemas, tool poisoning, rug pulls, robustness) |
| `zyven/sandbox/` | Docker runner, image, in-container MCP smoke and differential test runners |
| `zyven/agent/` | MCP toolbox, tool-using agent loop, gap check, self-extending agent |
| `zyven/catalog/` | the pinned catalog: clone, scout, curate |
| `zyven/memory/` | skill library: verified skills, provenance, call health |
| `zyven/connections/` | connected MCP servers: local secret store, OAuth sign-in, tool listing, templates |
| `zyven/hub/` | the Zyven hub: connected services and verified skills offered to coding agents over MCP |
| `zyven/orchestrator/` | board server: tasks, approvals, SSE, explorer API; Control center, runtime adapters (Docker, GitHub, Codex, OpenCode, Qoder CLI, Claude Code, Antigravity), local-only guard |
| `web/` | Next.js site and board UI (static export served by the board) |
| `toolkit/` | hand-written reference skill (baseline) |
| `eval/` | task suites, before/after runner, results |
| `catalog/repos.json` | pinned source repositories, commits and licenses |
| `scripts/` | offline checks: open-weight model policy, control-center smoke test |
| `docs/` | demo script, narration text, animated explainer slides (`docs/demo/`), screenshots |

## Models and sources

The published results above use open-weight models only, end to end. The endpoint is configurable: Google AI Studio
(Gemma), OpenRouter, Groq or a local Ollama, with automatic failover to a backup host. Closed models and coding agents
work too (see [Coding agents as the compiler](#coding-agents-as-the-compiler)); they are labelled in provenance and kept
out of the published numbers.

| Repo | Commit | License | Used as |
|---|---|---|---|
| [arthurdejong/python-stdnum](https://github.com/arthurdejong/python-stdnum) | `006192e` | LGPL-2.1 | wrapped (imported, not copied) |
| [dralshehri/hijridate](https://github.com/dralshehri/hijridate) | `f6f0f4f` | MIT | wrapped (imported, not copied) |
| [simlist/pyluach](https://github.com/simlist/pyluach) | `c1ffe42` | MIT | wrapped (imported, not copied) |
| [daviddrysdale/python-phonenumbers](https://github.com/daviddrysdale/python-phonenumbers) | `e921470` | Apache-2.0 | wrapped (imported, not copied) |
| [opensource-nepal/py-nepali](https://github.com/opensource-nepal/py-nepali) | `3ff1947` | MIT | wrapped (imported, not copied) |
| [sympy/sympy](https://github.com/sympy/sympy) | `16fa855` | BSD-3-Clause | wrapped (imported, not copied) |
| [pypa/packaging](https://github.com/pypa/packaging) | `929fd4b` | Apache-2.0 OR BSD-2-Clause | wrapped (imported, not copied) |
| [networkx/networkx](https://github.com/networkx/networkx) | `49ca229` | BSD-3-Clause | wrapped (imported, not copied) |

The pinned list lives in `catalog/repos.json`.

The default model is `gemma-4-26b-a4b-it`, distributed under the
[Gemma Terms of Use](https://ai.google.dev/gemma/terms). The repository keeps committed results open-weight with a
deterministic, offline check (it flags closed models and coding agents, including one used for a single role):

```bash
uv run python scripts/check_open_models.py
```

It scans committed config, skill provenance and eval reports, and runs in CI on every pull request.

## Documentation

- **[Architecture](https://github.com/VirajSawad1021/Zyven/blob/main/ARCHITECTURE.md)**: System design, subsystems, end-to-end execution flow, and trust boundaries.
- **[AI Usage Disclosure](https://github.com/VirajSawad1021/Zyven/blob/main/AI_USAGE.md)**: Complete inventory of every file and function where open-weight model outputs are programmatically consumed and validated.
- **[Scope & Limitations](https://github.com/VirajSawad1021/Zyven/blob/main/LIMITATIONS.md)**: What multi-gate verification proves, what it does not prove, and system boundaries.
- **[Security policy](https://github.com/VirajSawad1021/Zyven/blob/main/SECURITY.md)**: How to report a vulnerability privately, what is in scope, and how releases are built and signed.
- **[Contributing](https://github.com/VirajSawad1021/Zyven/blob/main/CONTRIBUTING.md)**: How to set up, run the checks, add a catalog library or a verify check, and send a pull request.

## Status

Works end to end: the capability compiler (six sandbox gates), the self-extending agent and the board.

Added since the competition:
- coding agents (Codex, Claude Code, OpenCode, Qoder CLI, Antigravity) as compile roles
- `zyven verify` for any MCP server: tool poisoning, terminal escapes and hidden text, rug pulls with a lock file that
  also records the server version, launch command and image, version pinning, checks across servers (tool shadowing),
  scanning tool output, SARIF output for GitHub code scanning, a GitHub Action and a pre-commit hook
- `zyven mcp` for Claude Code, Codex and other agents
- install with `uvx`/`pipx`, plus `zyven setup` and `zyven doctor`
- `zyven reassemble`, `zyven export` and `zyven outdated`
- a mutation test of the gates (`eval/mutation_test.py`)

Open work is tracked in [issues](https://github.com/VirajSawad1021/Zyven/issues), and
[CONTRIBUTING.md](https://github.com/VirajSawad1021/Zyven/blob/main/CONTRIBUTING.md) explains how to help.

Known gaps in the optional extras: the GitHub connector has not been run against the real service;
Antigravity has not answered yet, because the development account's quota was exhausted; Gmail and hosted Slack sign-in were not run
against the real services; the Qoder CLI runtime was checked with a Qwen model whose host and exact weights are not
verified; and these extras were checked by hand on Windows only (CI runs the core on Windows, macOS and Linux). `LIMITATIONS.md` lists the trust assumptions.

## License

MIT
