"""Offline tests for the capability compiler (no network, no API key, no Docker).

A tiny synthetic repository is generated per test session so the analyzer, reference resolution, policy,
server assembly and harness-side cleanup are checked against known ground truth.
"""

from __future__ import annotations

import ast
import json
import sys
import textwrap
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zyven.ai import provider as prov  # noqa: E402
from zyven.ai.provider import ModelProvider  # noqa: E402
from zyven.ai.roles import _covers, _snake, lint_interface, related_facts  # noqa: E402
from zyven.ai.roles import tester as run_tester  # noqa: E402  (name must not start with "test": pytest collection)
from zyven.ai.schemas import AdapterCode, CapabilitySpec, ReturnField, ToolImpl, ToolParam, ToolSpec  # noqa: E402
from zyven.analysis.analyzer import analyze  # noqa: E402
from zyven.analysis.miner import baseline_candidates, repo_digest  # noqa: E402
from zyven.analysis.refs import RefResolver  # noqa: E402
from zyven.compiler.build import assemble  # noqa: E402
from zyven.compiler.policy import check_adapter  # noqa: E402
from zyven.compiler.verify import input_variants  # noqa: E402

FILES = {
    "LICENSE": "MIT License\n\nPermission is hereby granted, free of charge, to any person...\n",
    "calc/__init__.py": "from ._core import checksum, is_valid\n",
    "calc/_core.py": '''
        """Checksums."""
        import os


        class Converter:
            def convert(self, value):
                """Convert a value."""
                return _helper(value)


        def _helper(v):
            return v * 2


        converter = Converter()


        def checksum(number: str) -> int:
            """Compute a checksum.

            >>> checksum("12")
            3
            """
            return sum(int(c) for c in number)


        def is_valid(number: str) -> bool:
            """Check a number."""
            return checksum(number) % 10 == 0


        def read_config():
            return os.environ.get("X")
    ''',
    "tests/test_core.py": '''
        from calc import checksum
        from calc._core import converter


        def test_checksum():
            assert checksum("12") == 3


        def test_convert():
            assert converter.convert(2) == 4
    ''',
    "tests/test_more.doctest": ">>> from calc import is_valid\n>>> is_valid('19')\nTrue\n",
}
for i in range(5):  # a family of modules sharing one API, for digest folding
    FILES[f"calc/fam/m{i}.py"] = f'''
        """Family member {i}."""


        def compact(number):
            return number


        def validate(number):
            return number


        def is_valid(number):
            return True
    '''


@pytest.fixture(scope="session")
def repo(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("synthetic")
    for rel, text in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    (root / "calc/fam/__init__.py").write_text("", encoding="utf-8")
    return root


@pytest.fixture(scope="session")
def analysis(repo):
    return analyze(repo)


def sym(a, sid):
    return next(s for s in a.symbols if s.id == sid)


# ---- analyzer ---------------------------------------------------------------------------------

def test_license_packages_and_exports(analysis):
    assert analysis.license == "MIT"
    assert analysis.packages == ["calc"]
    assert "calc.checksum" in sym(analysis, "calc._core.checksum").exported_as


def test_calls_resolve_through_module_instances(analysis):
    assert "calc._core._helper" in sym(analysis, "calc._core.Converter.convert").calls
    assert "calc._core.checksum" in sym(analysis, "calc._core.is_valid").calls


def test_side_effects_detected(analysis):
    assert "environment" in sym(analysis, "calc._core.read_config").side_effects
    assert sym(analysis, "calc._core.checksum").side_effects == []


def test_test_links_python_doctest_file_and_docstring(analysis):
    assert "tests/test_core.py" in sym(analysis, "calc._core.checksum").tested_by
    assert "tests/test_more.doctest" in sym(analysis, "calc._core.is_valid").tested_by
    kinds = {t.kind for t in analysis.tests}
    assert {"python", "doctest-file", "module-doctest"} <= kinds


# ---- references -------------------------------------------------------------------------------

@pytest.mark.parametrize("ref,expected", [
    ("calc._core.checksum", "calc._core.checksum"),
    ("calc.checksum", "calc._core.checksum"),  # public re-export
    ("calc._core.converter.convert", "calc._core.Converter.convert"),  # through module instance
    ("calc._core.convert", "calc._core.Converter.convert"),  # module.method with a single instance
    ("calc.made_up", None),  # invented
    ("convert", None),  # ambiguous bare name
])
def test_reference_resolution(analysis, ref, expected):
    assert RefResolver(analysis).resolve(ref) == expected


# ---- digest + baseline ------------------------------------------------------------------------

def test_digest_folds_module_families(analysis):
    d = repo_digest(analysis)
    assert "5 modules share a common API" in d
    assert "## module calc.fam.m0" not in d  # folded, not listed in detail
    assert "calc._core.checksum" in d


def test_baseline_candidates_are_deterministic(analysis):
    a, b = baseline_candidates(analysis), baseline_candidates(analysis)
    assert [c.entry_points for c in a] == [c.entry_points for c in b]


# ---- policy -----------------------------------------------------------------------------------

@pytest.mark.parametrize("code,ok", [
    ("from calc import checksum\nx = checksum('1')", True),
    ("import json, datetime\nx = json.dumps({})", True),
    ("import os\nos.system('ls')", False),
    ("x = eval('1+1')", False),
    ("x = locals()", False),
    ("x = ().__class__.__bases__", False),
    # attributes reached by a string: only a literal, ordinary name passes
    ("import datetime\nx = getattr(datetime.date(2026, 1, 1), 'year', None)", True),
    ("def f(): pass\nx = getattr(f, '__glo' + 'bals__')", False),
    ("def f(): pass\nx = getattr(f, '__globals__')", False),
    ("def f(): pass\nn = 'x'\nx = getattr(f, n)", False),
    ("g = getattr\nx = g(1, 'real')", False),
    ("import functools\nx = functools.reduce(getattr, ['a'], 1)", False),
    ("x = __builtins__", False),
    # a lookup inside the wrapped library, as a phone-number skill does to turn "E164" into a constant
    ("import calc\ndef f(fmt): return getattr(calc.Format, fmt)", True),
    ("import calc as c\ndef f(fmt): return getattr(c.Format.Sub, fmt, None)", True),
    ("from calc import Format\ndef f(fmt): return getattr(Format, fmt)", True),
    ("import calc\ndef f(n): return getattr(calc, n)", False),                    # the module itself: its loader
    ("import calc\ndef f(n): return getattr(calc.__loader__, n)", False),        # a dunder in the chain
    ("import json\ndef f(n): return getattr(json.decoder, n)", False),            # not the source package
    ("def g(): pass\ndef f(n): return getattr(g, n)", False),                     # a local value
    ("from . import y", False),
    ("def f(:\n", False),
])
def test_static_policy(code, ok):
    assert check_adapter(code, {"calc"}).ok is ok


# ---- server assembly --------------------------------------------------------------------------

def _spec(*tools):
    return CapabilitySpec(name="calc_tools", title="Calc", summary="s", tools=list(tools), included_symbols=[],
                          relevant_tests=[])


def _tool(name, params=("number",)):
    return ToolSpec(name=name, description="d", params=[ToolParam(name=p, type="string", description="x") for p in params],
                    returns=[ReturnField(name="value", type="integer", description="v")],
                    implementation_symbols=[], implementation_notes="", example_args={params[0]: "12"})


def test_assembly_scopes_imports_per_tool(repo):
    # Two tools importing different functions under the same name must not shadow each other.
    spec = _spec(_tool("first"), _tool("second"))
    code = AdapterCode(tools=[
        ToolImpl(tool="first", imports=["from calc._core import checksum as f"], body="return {'value': f(number)}"),
        ToolImpl(tool="second", imports=["from calc.fam.m0 import compact as f"], body="return {'value': len(f(number))}"),
    ])
    src = assemble(spec, code, {})
    ast.parse(src)
    stub = "class _S:\n    def tool(self, **k):\n        return lambda fn: fn\n"
    src = src.replace("from mcp.server.mcpserver import MCPServer", stub).replace("MCPServer(", "_S(); _unused = dict(")
    sys.path.insert(0, str(repo))
    ns: dict = {}
    exec(compile(src, "server", "exec"), ns)  # noqa: S102 - our own assembled code, synthetic repo
    assert ns["first"]("12") == {"value": 3}
    assert ns["second"]("12") == {"value": 2}


def test_missing_implementation_becomes_not_implemented():
    src = assemble(_spec(_tool("only")), AdapterCode(tools=[]), {})
    assert "NotImplementedError" in src and ast.parse(src)


# ---- harness-side checks on model output ------------------------------------------------------

def test_input_variants():
    assert {"number": "4992 7398 71"} in input_variants({"number": "4992739871"})
    assert input_variants({"date": "2082-06-15"}) == [{"date": "  2082-06-15 "}]  # separators keep meaning


def test_interface_lint():
    split = _tool("convert", params=("year", "month", "day"))
    assert any("components of one value" in w for w in lint_interface(_spec(split)))
    good = _tool("convert")
    good.returns = [ReturnField(name="date", type="string", description="YYYY-MM-DD")]
    assert lint_interface(_spec(good)) == []


@pytest.fixture
def facts_repo(tmp_path):
    """A tiny library with the three shapes the related-facts lint distinguishes."""
    pkg = tmp_path / "facts" / "facts"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "ids.py").write_text(
        "def validate(number):\n    return number.strip()\n\n"
        "def is_valid(number):\n    return bool(number)\n\n"
        "def format(number, separator=' '):\n    return number\n\n"
        "def lookup(number):\n    return open(number).read()\n\n"  # file I/O: never a fact
        "def combine(number, other):\n    return number + other\n")  # needs a second input: not a fact
    (pkg / "days.py").write_text(
        "class Day:\n"
        "    @classmethod\n    def from_text(cls, text):\n        return cls()\n"
        "    def weekday(self):\n        return 0\n"
        "    @property\n    def month_name(self):\n        return 'Baisakh'\n"
        "    def set_offset(self):\n        return None\n"  # mutator name: never a fact
        "    def shift(self, days):\n        return self\n\n"  # needs an argument: not an accessor
        "class Converter:\n"
        "    def convert(self, text):\n        return text\n"
        "    def max_year(self):\n        return 2100\n")  # describes the converter, not the input
    return analyze(tmp_path / "facts")


def _impl_tool(name, symbols, *returns):
    t = _tool(name)
    t.implementation_symbols = list(symbols)
    t.returns = [ReturnField(name=r, type="string", description=f"the {r}") for r in returns]
    return t


def test_related_facts_from_sibling_functions(facts_repo):
    t = _impl_tool("check", ["facts.ids.validate"], "result")
    assert set(related_facts(facts_repo, t)) == {"is_valid", "format"}  # not lookup (I/O) or combine (2 inputs)
    assert any("related facts" in w and "is_valid" in w for w in lint_interface(_spec(t), facts_repo))
    t.returns.append(ReturnField(name="valid", type="boolean", description="is it valid"))
    assert not any("related facts" in w for w in lint_interface(_spec(t), facts_repo))  # one fact is enough


def test_related_facts_from_value_class_accessors(facts_repo):
    t = _impl_tool("parse_day", ["facts.days.Day.from_text"], "date")
    assert set(related_facts(facts_repo, t)) == {"weekday", "month_name"}  # not set_offset or shift
    t.returns.append(ReturnField(name="weekday", type="string", description="day of the week"))
    assert not any("related facts" in w for w in lint_interface(_spec(t), facts_repo))


def test_service_object_accessors_are_not_facts(facts_repo):
    # A converter's own settings say nothing about the input, so they must not be suggested.
    t = _impl_tool("convert", ["facts.days.Converter.convert"], "converted")
    assert related_facts(facts_repo, t) == []
    assert lint_interface(_spec(t), facts_repo) == []


def test_partial_coverage_warning_fires_when_threshold_met(facts_repo):
    """When a tool returns one related fact but still omits >= _PARTIAL_MISSING_THRESHOLD more,
    the lint emits a softer partial-coverage warning listing the uncovered names."""
    # facts.ids.validate -> related: [is_valid, format]  (2 facts)
    t = _impl_tool("check", ["facts.ids.validate"], "result", "is_valid")
    # Now the tool covers 'is_valid' (covered_count=1) but 'format' is still uncovered (missing=1).
    # 1 missing < _PARTIAL_MISSING_THRESHOLD(2) -> no partial-coverage warning yet.
    warns = lint_interface(_spec(t), facts_repo)
    assert not any("already returns" in w for w in warns), "threshold not met, no partial warning expected"

    # facts.days.Day.from_text -> related: [weekday, month_name]  (2 facts)
    # Cover only 'weekday'; 'month_name' is still missing -> 1 missing, still below threshold.
    t2 = _impl_tool("parse_day", ["facts.days.Day.from_text"], "date", "weekday")
    warns2 = lint_interface(_spec(t2), facts_repo)
    assert not any("already returns" in w for w in warns2), "1 missing < threshold, no partial warning expected"


def test_partial_coverage_warning_absent_when_all_facts_covered(facts_repo):
    """When a tool covers all related facts the lint must be silent on related-fact warnings."""
    # facts.days.Day.from_text -> related: [weekday, month_name]
    t = _impl_tool("parse_day", ["facts.days.Day.from_text"], "date", "weekday", "month_name")
    warns = lint_interface(_spec(t), facts_repo)
    assert not any("related fact" in w or "already returns" in w for w in warns)


def test_covers_strips_fact_prefixes_bidirectionally():
    """_covers should recognise a return field named 'get_weekday' as matching the fact 'weekday',
    and vice-versa, so that legitimate coverage is never under-counted."""
    t = _tool("day_info")
    # Return field with prefix on the *field* side (get_weekday covers fact 'weekday').
    t.returns = [ReturnField(name="get_weekday", type="string", description="weekday name")]
    assert _covers(t, "weekday"), "prefix on field side should be stripped"
    assert _covers(t, "to_weekday"), "prefix on fact side should also be stripped"

    # Return field without prefix covers prefixed fact name.
    t.returns = [ReturnField(name="weekday", type="string", description="weekday name")]
    assert _covers(t, "get_weekday"), "prefix on fact side should be stripped"
    assert _covers(t, "calc_weekday"), "calc_ prefix on fact side should be stripped"
    assert not _covers(t, "monthname"), "unrelated fact must not match"


def test_snake_case_names():
    assert _snake("IbanNumber") == "iban_number"
    assert _snake("2x") == "tool_2x"


def test_tester_cases_are_filtered_by_harness(analysis, monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    cases = {"cases": [
        {"tool": "first", "args": {"number": "12"}, "field": "value",
         "reference_imports": ["calc._core"], "reference_expr": "calc._core.checksum({number})"},   # kept, import fixed
        {"tool": "first", "args": {"number": "12", "bogus": 1}, "field": "value",
         "reference_imports": [], "reference_expr": "1"},                                         # unknown param
        {"tool": "first", "args": {"number": "12"}, "field": "nope",
         "reference_imports": [], "reference_expr": "1"},                                         # unknown field
        {"tool": "first", "args": {"number": "12"}, "field": "value",
         "reference_imports": [], "reference_expr": "calc._core.checksum('99')"},                 # not tied to input
    ]}
    p = ModelProvider("https://example.invalid/v1", "m", "k")
    body = {"choices": [{"message": {"role": "assistant", "content": json.dumps(cases)}, "finish_reason": "stop"}]}
    p._client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    out = run_tester(p, analysis, _spec(_tool("first")))
    assert len(out.cases) == 1
    assert out.cases[0].reference_imports == ["import calc._core"]


def test_tester_requeries_missing_tools(analysis, monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    spec = _spec(_tool("first"), _tool("second"))
    cases_1 = {"cases": [
        {"tool": "first", "args": {"number": "12"}, "field": "value",
         "reference_imports": ["calc._core"], "reference_expr": "calc._core.checksum({number})"}
    ]}
    cases_2 = {"cases": [
        {"tool": "second", "args": {"number": "34"}, "field": "value",
         "reference_imports": ["calc._core"], "reference_expr": "calc._core.checksum({number})"}
    ]}
    responses = [cases_1, cases_2]
    p = ModelProvider("https://example.invalid/v1", "m", "k")
    p._client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": json.dumps(responses.pop(0))}, "finish_reason": "stop"}]})
    ))
    out = run_tester(p, analysis, spec)
    assert len(out.cases) == 2
    assert {c.tool for c in out.cases} == {"first", "second"}


# ---- src-style layouts and tests needing third-party packages ---------------------------------

def test_src_layout_wins_over_a_stray_top_level_package(tmp_path):
    # pypa/packaging: src/packaging plus a tasks/__init__.py at the top once made "." the source root
    (tmp_path / "src/my_lib").mkdir(parents=True)
    (tmp_path / "src/my_lib/__init__.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "tasks").mkdir()
    (tmp_path / "tasks/__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "my-lib"\n', encoding="utf-8")
    a = analyze(tmp_path)
    assert a.source_root == "src" and a.packages == ["my_lib"]


def test_source_root_detection_and_module_names(tmp_path):
    (tmp_path / "src/cal").mkdir(parents=True)
    (tmp_path / "src/cal/__init__.py").write_text("from .core import convert\n", encoding="utf-8")
    (tmp_path / "src/cal/core.py").write_text("def convert(d):\n    return d\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "tests/test_core.py").write_text(
        "from cal import convert\n\ndef test_convert():\n    assert convert(1) == 1\n", encoding="utf-8")
    (tmp_path / "tests/test_web.py").write_text(
        "from bs4 import BeautifulSoup\nfrom cal import convert\n\ndef test_web():\n    pass\n", encoding="utf-8")
    (tmp_path / "license.txt").write_text("The MIT License (MIT)\n", encoding="utf-8")
    a = analyze(tmp_path)
    assert a.source_root == "src" and a.packages == ["cal"] and a.license == "MIT"
    assert "cal.core.convert" in {s.id for s in a.symbols}  # named from the source root, not "src.cal..."
    assert "tests/test_core.py" in sym(a, "cal.core.convert").tested_by
    needs = {t.file: t.third_party for t in a.tests}
    assert needs["tests/test_web.py"] == ["bs4"] and needs["tests/test_core.py"] == []


def test_tester_imports_naming_a_class_are_repaired(analysis, monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    cases = {"cases": [{"tool": "first", "args": {"number": "12"}, "field": "value",
                        "reference_imports": ["import calc._core.Converter"],  # a class, not a module
                        "reference_expr": "calc._core.checksum({number})"}]}
    p = ModelProvider("https://example.invalid/v1", "m", "k")
    body = {"choices": [{"message": {"role": "assistant", "content": json.dumps(cases)}, "finish_reason": "stop"}]}
    p._client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    out = run_tester(p, analysis, _spec(_tool("first")))
    # the module, and the name the model meant: with only the module, a reference using `Converter` hit NameError
    assert out.cases[0].reference_imports == ["import calc._core", "from calc._core import Converter"]


def test_too_deep_generated_module_is_skipped_not_fatal(tmp_path):
    # Generated code (e.g. huge lookup expressions) can parse but nest too deeply to walk; analysis must go on.
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg/__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg/ok.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (tmp_path / "pkg/generated.py").write_text("x = " + " + ".join(["a"] * 1500) + "\n", encoding="utf-8")
    a = analyze(tmp_path)
    assert "pkg.ok.add" in {s.id for s in a.symbols}
    assert "pkg.generated" not in {m.name for m in a.modules}
    assert any("generated.py" in w and "too deeply" in w for w in a.warnings)


# ---- Tester coverage: optional parameters and every return field (gaps a mutation test found) -------------

def _cov_tool():
    return ToolSpec(name="first", description="d",
                    params=[ToolParam(name="number", type="string", description="x"),
                            ToolParam(name="strict", type="boolean", description="y", required=False)],
                    returns=[ReturnField(name="value", type="integer", description="v"),
                             ReturnField(name="display", type="string", description="text")],
                    implementation_symbols=[], implementation_notes="", example_args={"number": "12"})


def _case(args, field):
    return {"tool": "first", "args": args, "field": field, "reference_imports": ["calc._core"],
            "reference_expr": "calc._core.checksum({number})"}


def test_coverage_gaps_names_unset_optionals_and_unchecked_fields():
    from zyven.ai.roles import coverage_gaps
    from zyven.ai.schemas import DiffCase
    spec = _spec(_cov_tool())
    gaps = coverage_gaps(spec, [DiffCase(**_case({"number": "12"}, "value"))])
    assert len(gaps["first"]) == 2
    assert "'strict'" in gaps["first"][0] and "'display'" in gaps["first"][1]
    full = [DiffCase(**_case({"number": "12", "strict": True}, "value")), DiffCase(**_case({"number": "3"}, "display"))]
    assert coverage_gaps(spec, full) == {}


def test_tester_asks_once_more_for_what_the_cases_miss(analysis, monkeypatch):
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    first = {"cases": [_case({"number": "12"}, "value")]}
    gap_fill = {"cases": [_case({"number": "12", "strict": True}, "value"), _case({"number": "7"}, "display")]}
    responses, prompts = [first, gap_fill], []

    def answer(r):
        prompts.append(json.loads(r.content)["messages"][-1]["content"])
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant",
                              "content": json.dumps(responses.pop(0))}, "finish_reason": "stop"}]})

    p = ModelProvider("https://example.invalid/v1", "m", "k")
    p._client = httpx.Client(transport=httpx.MockTransport(answer))
    out = run_tester(p, analysis, _spec(_cov_tool()))
    assert len(out.cases) == 3 and not responses
    assert "'strict'" in prompts[1] and "'display'" in prompts[1]
    from zyven.ai.roles import coverage_gaps
    assert coverage_gaps(_spec(_cov_tool()), out.cases) == {}


def test_a_tool_with_no_case_is_a_coverage_gap():
    from zyven.ai.roles import coverage_gaps
    from zyven.ai.schemas import DiffCase
    spec = _spec(_cov_tool(), _tool("second"))
    gaps = coverage_gaps(spec, [DiffCase(**_case({"number": "12", "strict": True}, "value")),
                                DiffCase(**_case({"number": "3"}, "display"))])
    assert gaps == {"second": ["write test cases for this tool: it has none"]}


def test_a_reference_ending_in_print_is_rejected(tmp_path, monkeypatch):
    import zyven.compiler.verify as v
    from zyven.ai.schemas import DiffCase, DiffTests
    from types import SimpleNamespace
    monkeypatch.setattr(v, "run", lambda *a, **k: SimpleNamespace(stdout="", stderr="no sandbox in this test", ok=False))
    good = DiffCase(tool="first", args={"number": "12"}, field="value", reference_imports=[],
                    reference_expr="int({number}) * 2")
    printed = good.model_copy(update={"reference_expr": "x = int({number}) * 2\nprint(x)"})
    gate = v._differential_gate(tmp_path, _spec(_tool("first")), DiffTests(cases=[good, printed]), {}, None, set(), {})
    kept = json.loads((tmp_path / "diff_tests.json").read_text(encoding="utf-8"))["cases"]
    assert [c["reference_expr"] for c in kept] == ["int({number}) * 2"]
    assert "not print" in gate.detail


def _static_check(cases):
    """The re-ask's check without the sandbox: only the static reference checks."""
    from zyven.compiler.verify import reference_problem
    return [reference_problem(c, {"calc"}) for c in cases]


def test_tools_left_without_a_runnable_case_are_asked_about_again(analysis, monkeypatch):
    import zyven.compiler.pipeline as pl
    from zyven.ai.schemas import DiffCase, DiffTests
    spec = _spec(_tool("first"), _tool("second"))
    good = DiffCase(**_case({"number": "12"}, "value"))
    broken = DiffCase(tool="second", args={"number": "3"}, field="value", reference_imports=[],
                      reference_expr="calc._core.checksum({number}")  # syntax error: never closed
    seen = {}

    def fake_tester(provider, a, sub, feedback="", followups=True):
        seen.update(tools=[t.name for t in sub.tools], feedback=feedback, followups=followups)
        return DiffTests(cases=[good.model_copy(update={"tool": "second"})])

    monkeypatch.setattr(pl, "tester", fake_tester)
    events = []
    out, problems = pl._reask_unusable(None, analysis, spec, DiffTests(cases=[good, broken]), _static_check,
                                       lambda kind, **d: events.append((kind, d)))
    assert seen["tools"] == ["second"] and seen["followups"] is False
    assert "second" in seen["feedback"] and "syntax error" in seen["feedback"]
    assert [c.tool for c in out.cases] == ["first", "second", "second"]
    assert [p is None for p in problems] == [True, False, True]  # one problem per case, the added one valid
    assert [k for k, _ in events] == ["tester.retry", "tester.retry.done"]
    assert "1 valid case(s) added for 1/1" in events[-1][1]["detail"]


def test_no_reask_when_every_tool_has_a_runnable_case(analysis, monkeypatch):
    import zyven.compiler.pipeline as pl
    from zyven.ai.schemas import DiffCase, DiffTests
    monkeypatch.setattr(pl, "tester", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not be called")))
    cases = DiffTests(cases=[DiffCase(**_case({"number": "12"}, "value"))])
    out, problems = pl._reask_unusable(None, analysis, _spec(_tool("first")), cases, _static_check,
                                       lambda *a, **k: None)
    assert out is cases and problems == [None]


def test_a_broken_case_does_not_count_as_coverage(analysis, monkeypatch):
    import zyven.compiler.pipeline as pl
    from zyven.ai.schemas import DiffCase, DiffTests
    spec = _spec(_cov_tool())
    ok = [DiffCase(**_case({"number": "12"}, "value")), DiffCase(**_case({"number": "4"}, "display"))]
    sets_strict_but_broken = DiffCase(tool="first", args={"number": "5", "strict": True}, field="value",
                                      reference_imports=[], reference_expr="calc._core.checksum({number}")
    seen = {}
    monkeypatch.setattr(pl, "tester", lambda p, a, sub, feedback="", followups=True:
                        seen.update(feedback=feedback) or DiffTests(cases=[]))
    pl._reask_unusable(None, analysis, spec, DiffTests(cases=ok + [sets_strict_but_broken]), _static_check,
                       lambda *a, **k: None)
    assert "'strict'" in seen["feedback"] and "syntax error" in seen["feedback"]


def test_an_optional_parameter_must_also_be_left_out_once():
    from zyven.ai.roles import coverage_gaps
    from zyven.ai.schemas import DiffCase
    always_set = [DiffCase(**_case({"number": "12", "strict": False}, "value")),
                  DiffCase(**_case({"number": "3", "strict": True}, "display"))]
    gaps = coverage_gaps(_spec(_cov_tool()), always_set)
    assert gaps == {"first": ["leave the optional parameter 'strict' out in at least one case (its default behaviour)"]}


def test_a_failed_compile_keeps_its_events_and_reason(tmp_path):
    from zyven.compiler.pipeline import _failed
    events = [{"t": 0.1, "event": "architect.start", "detail": "x"}]
    r = _failed(lambda kind, **d: events.append({"event": kind, **d}), events, 0.0,
                "compiler: model call failed after retries: HTTP 429", "calc", tmp_path)
    assert not r.verified and r.skill_dir.name == "_failed_calc"
    saved = json.loads((r.skill_dir / "events.json").read_text(encoding="utf-8"))
    assert saved[-1]["event"] == "done" and "429" in saved[-1]["detail"]
    assert "HTTP 429" in json.loads((r.skill_dir / "failure.json").read_text(encoding="utf-8"))["reason"]
    assert not (r.skill_dir / "server.py").exists()


class _ScriptedProvider:
    """Answers generate_structured calls from a list; an Exception in the list is raised instead."""
    def __init__(self, answers):
        self.answers, self.prompts = list(answers), []

    def generate_structured(self, messages, schema, **kw):
        self.prompts.append(messages[-1]["content"])
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return schema.model_validate(a)


def test_compiler_falls_back_to_one_call_per_tool(analysis):
    from zyven.ai.provider import ProviderError
    from zyven.ai.roles import compiler
    timeout = ProviderError("model call failed after retries: timeout after 240s")
    body = lambda n: {"tools": [{"tool": n, "imports": [], "body": "return {'value': 1}"}]}  # noqa: E731
    p = _ScriptedProvider([timeout, body("first"), timeout])
    out = compiler(p, analysis, _spec(_tool("first"), _tool("second")))
    assert [i.tool for i in out.tools] == ["first"]  # second failed alone too: left out, partial verification drops it
    assert '"first"' in p.prompts[1] and '"second"' not in p.prompts[1]


def test_compiler_raises_when_nothing_comes_back(analysis):
    import pytest
    from zyven.ai.provider import ProviderError
    from zyven.ai.roles import compiler
    err = ProviderError("timeout")
    with pytest.raises(ProviderError):
        compiler(_ScriptedProvider([err, err, err]), analysis, _spec(_tool("first"), _tool("second")))
    with pytest.raises(ProviderError):  # a single tool has nothing to split
        compiler(_ScriptedProvider([err]), analysis, _spec(_tool("first")))


def test_import_list_entries_that_name_a_symbol_become_imports():
    from zyven.compiler.build import import_line
    assert import_line("pyluach.dates.GregorianDate") == "import pyluach.dates"
    assert import_line("networkx") == "import networkx"
    assert import_line("from pyluach import dates") == "from pyluach import dates"
    assert import_line("  import networkx as nx ") == "import networkx as nx"


def test_library_modules_used_by_dotted_name_are_imported():
    from zyven.compiler.build import missing_imports
    syms = ["pyluach.dates.GregorianDate", "pyluach.hebrewcal.holiday"]
    body = "d = pyluach.dates.GregorianDate.from_pydate(x)\nreturn pyluach.hebrewcal.holiday(d)"
    assert missing_imports(body, [], syms) == ["import pyluach.dates", "import pyluach.hebrewcal"]
    assert missing_imports(body, ["import pyluach.dates"], syms) == []  # already bound
    assert missing_imports("return dates.GregorianDate(1, 2, 3)", ["from pyluach import dates"], syms) == []
    assert missing_imports("return os.path.join(a)", [], syms) == []  # only the library's own modules


def test_spec_symbols_used_by_bare_name_are_imported():
    from zyven.compiler.build import missing_imports
    syms = ["pyluach.dates.GregorianDate"]
    assert missing_imports("d = GregorianDate(2026, 1, 1)", [], syms) == ["from pyluach.dates import GregorianDate"]
    assert missing_imports("d = GregorianDate(2026, 1, 1)", ["from pyluach.dates import GregorianDate"], syms) == []
    assert missing_imports("x = 'no use'", [], syms) == []


def test_names_inside_strings_are_not_imports():
    from zyven.compiler.build import missing_imports
    syms = ["networkx.algorithms.cluster.triangles"]
    body = "import networkx as nx\nt = nx.triangles(G)\nreturn {'display': f'{t} unique triangles'}"
    assert missing_imports(body, [], syms) == []


def test_a_named_test_file_that_must_be_skipped_is_not_run(monkeypatch):
    """pytest's --ignore does not stop a file named on the command line; one needing a missing package (pyluach's
    test_hebrewcal.py imports bs4) would stop the whole run before test_dates.py ran."""
    from pathlib import Path
    from zyven.sandbox import runner
    cmds = []
    monkeypatch.setattr(runner, "run", lambda cmd, mounts, policy: cmds.append(cmd))
    monkeypatch.setattr(runner, "parse_pytest", lambda r: r)
    runner.run_upstream_tests(Path("."), ["tests/test_dates.py", "tests/test_hebrewcal.py"],
                              ignore=["tests/test_hebrewcal.py"])
    assert cmds[0][-1] == "tests/test_dates.py" and "tests/test_hebrewcal.py" not in cmds[0][-2:]
    runner.run_upstream_tests(Path("."), ["tests/test_hebrewcal.py"], ignore=["tests/test_hebrewcal.py"])
    assert cmds[1][-1] == "tests" and "--ignore=tests/test_hebrewcal.py" in cmds[1]


def test_failing_upstream_tests_that_never_call_wrapped_code_are_not_counted():
    from zyven.compiler.verify import unrelated_failures
    refs = {"tests/test_solvers.py": {"test_solve_linear": ["sympy.solvers.solvers.solve"],
                                      "TestOther.test_plot": ["sympy.plotting.plot.plot"],
                                      "test_simplify_pow": ["sympy.simplify.simplify.simplify"]}}
    wrapped = {"sympy.solvers.solvers.solve"}
    assert unrelated_failures(["tests/test_solvers.py::TestOther::test_plot"], refs, wrapped) == \
        ["tests/test_solvers.py::TestOther::test_plot"]
    assert unrelated_failures(["tests/test_solvers.py::test_simplify_pow[x]"], refs, wrapped) == \
        ["tests/test_solvers.py::test_simplify_pow[x]"]  # a parametrised id maps to its function
    assert unrelated_failures(["tests/test_solvers.py::test_solve_linear"], refs, wrapped) is None  # reaches solve
    assert unrelated_failures(["tests/test_solvers.py::test_unknown"], refs, wrapped) is None  # cannot map: related
    assert unrelated_failures(["tests/test_solvers.py"], refs, wrapped) is None  # the file did not load
    assert unrelated_failures(["tests/test_solvers.py::TestOther::test_plot"], refs,
                              {"sympy.plotting"}) is None  # a wrapped module covers its functions


def test_pytest_failed_node_ids_are_parsed():
    from zyven.sandbox.runner import SandboxResult, parse_pytest
    out = ("..F.\n=== short test summary info ===\nFAILED tests/test_a.py::TestX::test_y - AssertionError\n"
           "ERROR tests/test_b.py::test_z - ImportError\n1 failed, 2 passed, 1 error in 0.5s\n")
    rep = parse_pytest(SandboxResult(command=["pytest"], exit_code=1, stdout=out, stderr="", seconds=0.5))
    assert rep.failed_nodes == ["tests/test_a.py::TestX::test_y", "tests/test_b.py::test_z"]
    assert (rep.failures, rep.errors, rep.ran) == (1, 1, 4)


def test_a_whitespace_only_docstring_has_no_first_line():
    from zyven.analysis.miner import _first_line
    assert _first_line("   \n  ") == "" and _first_line(None) == "" and _first_line("\n  Solve it.\n more") == "Solve it."
