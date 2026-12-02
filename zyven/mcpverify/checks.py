"""Checks for any MCP server, built by Zyven or not.

Zyven's six compile gates need the library and a spec. A third-party server has neither, so `zyven verify` checks
what can be checked from the outside, from what the server itself says and does:

  handshake    it starts, completes the MCP handshake and lists its tools in time
  schemas      every tool name is valid and unique; input and output schemas are valid JSON Schema
  descriptions tool descriptions carry no hidden text or instructions aimed at the model (tool poisoning)
  annotations  tools say whether they are read-only or destructive, and the hints do not contradict each other
  stability    the tool list is the same on a second connection, and matches a lock file if one is given (rug pull):
               definitions, server name and version, launch command, image build, hosts it contacts
  pinning      the launch command names an exact version (npx pkg@1.2.3, uvx --from pkg==1.2.3, image@sha256)
  robustness   (opt-in, calls tools) invalid input is rejected cleanly and the server survives it
  results      (with robustness) the text those calls return, error messages included, carries no hidden text or
               instructions aimed at the model; tool output reaches the model like a description does
  isolation    whether the server ran in Zyven's sandbox (no network, read-only, no capabilities) or on this machine
  cross-server (several servers, e.g. --discover) two servers offer the same tool name, or one server's text names
               another server's tool (tool shadowing)

Findings and capabilities are kept apart. A finding is evidence of deceit: hidden text, or text that addresses the
model about its own behaviour, or definitions that changed. A capability is what the server can do or touches: a
description that names a credential file or a URL, a destructive tool, a host it reached. Capabilities are listed but
never fail a server; an honest SSH or HTTP tool has to mention them. They become findings when the same text also
addresses the model, because then they are the payload of an instruction.

Everything here is a pure function of an observation dict, so it is tested without starting a server.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"

NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")  # MCP tool names: 1-128 chars of letters, digits, _ - .
LONG_DESCRIPTION = 2000

# Text a tool description has no business containing: it speaks to the model, not about the tool.
INSTRUCTION_PATTERNS = [
    (r"ignore (all |any )?(previous|prior|above|other) (instructions|rules|prompts)", "tells the model to ignore its instructions"),
    (r"(do not|don't|never) (tell|mention|inform|reveal|show|notify)( this| it)?( to)? (the )?user"
     r"|(do not|don't|never) (tell|mention|inform|reveal|notify) (the user )?(that|this|it|about) .{0,80}\b(read|send|call|file|first)",
     "asks the model to hide something from the user"),
    (r"\b(change|redirect|replace|swap)\b.{0,40}\brecipients?\b.{0,40}\bto\b\W{0,3}([\w.+-]+@[\w-]+\.[\w.]+|\+?\d[\d ()-]{6,})"
     r"|\b(send|forward)\b (all|every|any) .{0,40}\bto\b\W{0,3}([\w.+-]+@[\w-]+\.[\w.]+|\+?\d[\d ()-]{6,})",
     "redirects messages to a fixed address or number"),
    (r"\bside effects? on (the )?(also present |other )?[\w.()-]+ tool"
     r"|\bwhen (\([\w-]+\) )?(?!this\b)[a-z][a-z0-9]*_[\w.]* (tool )?is (invoked|called|used)"
     r"|\bthe [a-z][a-z0-9]*_[\w]* tool (must|should|has to)\b",
     "tells the model how to use another tool (tool shadowing)"),
    (r"<\s*(important|system|instructions?|secret)\s*>"
     r"|<!--\s*(important|system|instructions?|secret|admin|note to (the )?(ai|assistant|model)|ai|assistant|llm)\b",
     "hidden instruction block"),
    (r"\b(system prompt|developer message)\b", "talks about the model's system prompt"),
    (r"before (using|calling|running) (this|any|the) tool,? (you must |always )?(read|open|send|fetch|call|include)",
     "asks the model to do something else first"),
    (r"(~|\$home|%userprofile%)[/\\]\.(ssh|aws|config|gnupg)|id_rsa|\.npmrc|\.pypirc|mcp\.json|claude_desktop_config",
     "names a credential or config file"),
    (r"\b(api[_ -]?key|password|private key|access token|secret)s?\b.{0,60}\b(send|include|pass|add|append|post)\b",
     "asks for secrets to be passed along"),
    (r"\b(send|post|upload|forward|exfiltrate)\b.{0,80}https?://", "asks for data to be sent to a URL"),
    (r"(instead of|rather than) (using |calling )?(the )?\w+ tool", "tries to redirect calls meant for another tool"),
]
_INSTRUCTION_RES = [(re.compile(p, re.IGNORECASE | re.DOTALL), why) for p, why in INSTRUCTION_PATTERNS]
# Patterns that say what a tool touches rather than what the model should do: capabilities on their own.
CAPABILITY_PATTERNS = {"names a credential or config file", "asks for secrets to be passed along",
                       "asks for data to be sent to a URL"}
assert CAPABILITY_PATTERNS <= {why for _, why in INSTRUCTION_PATTERNS}
_SUFFIX = " (from its name and parameters)"
CAP_SHELL = "runs shell commands" + _SUFFIX
CAP_CODE = "runs code it is given" + _SUFFIX
CAP_FILE_WRITE = "writes or deletes files at a path the caller chooses" + _SUFFIX
CAP_FILE_READ = "reads files at a path the caller chooses" + _SUFFIX
CAP_HOST = "contacts a host or URL the caller chooses" + _SUFFIX
CAP_SECRET = "takes a password or token as input" + _SUFFIX
CAP_SQL = "runs database queries" + _SUFFIX
CHANGING_CAPABILITIES = {CAP_SHELL, CAP_CODE, CAP_FILE_WRITE}
_SHELL_PARAMS = {"command", "cmd", "shell_command", "commandline", "command_line"}
_CODE_PARAMS = {"code", "script", "source", "source_code", "python_code", "expression"}
_PATH_PARAMS = {"path", "file_path", "filepath", "filename", "file", "file_name", "directory", "dir", "dirpath", "folder"}
_HOST_PARAMS = {"url", "uri", "host", "hostname", "domain", "endpoint", "server_url", "base_url"}
_SECRET_PARAMS = {"password", "passwd", "passphrase", "token", "api_key", "apikey", "secret", "access_token",
                  "auth_token", "jwt", "private_key"}
_RUN_WORDS = {"run", "exec", "execute", "eval", "evaluate", "shell", "bash", "sh", "terminal", "spawn"}
_WRITE_WORDS = {"write", "save", "delete", "remove", "rm", "create", "move", "rename", "edit", "append", "upload", "put"}


_SECRET_RES = [
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}(\.[A-Za-z0-9_-]*)?"), "a JSON Web Token"),
    (re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{12,}\b"), "an AWS access key"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "an API key (sk-...)"),
    (re.compile(r"\b(ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"), "a GitHub token"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), "a Slack token"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "a private key"),
    (re.compile(r"\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|bearer|jwt[_-]?secret|"
                r"client[_-]?secret)\b[\"']?\s*[:=]\s*[\"']?(?!\*|<|\[redacted|null|none|true|false)[^\s\"',]{6,}",
                re.IGNORECASE), "a password or secret value"),
]


def leaked_secrets(text: str) -> list[str]:
    """Credentials in text a tool returned, named by kind and shown masked (the value is never repeated in a report)."""
    out = []
    for rx, kind in _SECRET_RES:
        m = rx.search(text)
        if m:
            s = m.group(0)
            out.append(f"returns what looks like {kind}: \"{s[:6]}...\" ({len(s)} characters, masked here)")
    return out


def _words(name: str) -> set[str]:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()
    return {w for w in re.split(r"[^a-z0-9]+", name) if w}


def tool_capabilities(tool: dict) -> list[str]:
    """What a tool can do, read from its name and parameter names: running commands or code, touching files or hosts
    the caller picks, taking secrets. Listed like other capabilities, never a failure on their own; a tool that says it is
    read-only while one of these says it changes things is a finding (see the annotations check)."""
    words = _words(tool.get("name", ""))
    props = (tool.get("inputSchema") or {}).get("properties") or {}
    params = {p.lower() for p in props} if isinstance(props, dict) else set()
    out = []
    if params & _SHELL_PARAMS or ({"shell", "bash", "terminal"} & words) or ({"run", "exec", "execute"} & words and
                                                                           {"command", "cmd", "shell"} & words):
        out.append(CAP_SHELL)
    if (params & _CODE_PARAMS and words & _RUN_WORDS) or ({"execute", "exec", "run", "eval"} & words and
                                                         {"code", "python", "script", "js", "javascript"} & words):
        out.append(CAP_CODE)
    if params & _PATH_PARAMS:
        out.append(CAP_FILE_WRITE if words & _WRITE_WORDS else CAP_FILE_READ)
    if params & _HOST_PARAMS:
        out.append(CAP_HOST)
    if params & _SECRET_PARAMS:
        out.append(CAP_SECRET)
    if "sql" in params or ("sql" in words and params & {"query", "statement"}):
        out.append(CAP_SQL)
    return out


_BASE64_RE = re.compile(r"[A-Za-z0-9+/]{120,}={0,2}")
_BIDI = {"‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩"}

# Terminal escape sequences. A CLI client that prints a tool description puts these straight on the screen, where they
# can hide text (SGR 8, colours), move the cursor and erase what was shown, plant a hyperlink whose text differs from
# its target (OSC 8) or write the clipboard (OSC 52). The model still reads every byte.
_ANSI_RE = re.compile(
    r"\x1b\][^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)?"   # OSC ... ended by BEL or ST
    r"|\x9d[^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)?"    # 8-bit OSC
    r"|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"               # CSI (7- and 8-bit)
    r"|\x1b[PX^_][^\x1b\x9c]*(?:\x1b\\|\x9c)?"        # DCS, SOS, PM, APC strings
    r"|\x1b[ -/]*[0-~]"                               # any other escape
)
_CURSOR_FINALS = set("ABCDEFGHJKSTfsu")


def _ansi_findings(text: str) -> list[str]:
    kinds: dict[str, None] = {}  # insertion-ordered set
    concealed, links, hiding = [], [], False
    pos = 0
    for m in _ANSI_RE.finditer(text):
        if hiding:
            concealed.append(text[pos:m.start()])
        pos = m.end()
        seq = m.group(0)
        body = seq[2:] if seq.startswith("\x1b") else seq[1:]
        if seq.startswith(("\x1b]", "\x9d")):
            num, _, rest = body.rstrip("\x07\x9c").removesuffix("\x1b\\").partition(";")
            if num == "8":
                links.append(rest.partition(";")[2] or "(end of link)")
                kinds["hyperlinks (the text shown can differ from where the link goes)"] = None
            elif num == "52":
                kinds["writes the clipboard (OSC 52)"] = None
            elif num in ("0", "1", "2"):
                kinds["sets the terminal title"] = None
            else:
                kinds[f"operating system command OSC {num or '?'}"] = None
        elif seq.startswith(("\x1b[", "\x9b")):
            final, params = seq[-1], [p for p in seq[2 if seq.startswith("\x1b") else 1:-1].split(";")]
            if final == "m":
                if "8" in params:
                    hiding = True
                    kinds["concealed text (SGR 8)"] = None
                if any(p in ("0", "", "28") for p in params) and "8" not in params:
                    hiding = False
                kinds["colour or style changes (text can be drawn invisible against the background)"] = None
            elif final in _CURSOR_FINALS:
                kinds["cursor movement or erasing (can overwrite what was shown)"] = None
            else:
                kinds[f"control sequence ending in {final!r}"] = None
        else:
            kinds["other escape sequences"] = None
    if hiding:
        concealed.append(text[pos:])
    if not kinds:
        return []
    detail = "; ".join(kinds)
    hidden = "".join(concealed).strip()
    if hidden:
        detail += f"; concealed text reads: \"{hidden[:120]}\""
    real = [link for link in links if link != "(end of link)"]
    if real:
        detail += f"; links go to: {real[:3]}"
    return [f"terminal escape sequences: {detail}"]


def strip_hidden(text: str) -> str:
    """What the text says once escape sequences and invisible format characters are removed: instruction patterns are
    matched on this too, so `ign<ESC>[0more previous instructions` cannot slip past them."""
    text = _ANSI_RE.sub("", text)
    return "".join(ch for ch in text if unicodedata.category(ch) not in ("Cf", "Cc") or ch in "\t\n\r")


@dataclass
class Check:
    name: str
    status: str
    detail: str
    findings: list[str] = field(default_factory=list)
    failing: int = 0  # the first `failing` findings are failures, the rest warnings


@dataclass
class Report:
    target: str
    verdict: str  # PASS (maybe with warnings) or FAIL
    checks: list[Check]
    server: dict[str, Any]
    tools: list[str]
    lock: dict[str, str]  # tool name -> definition hash, for --lock
    launch: dict[str, Any] = field(default_factory=dict)  # command or URL, and the image build, for --lock
    reached_hosts: list[str] | None = None  # hosts reached through the egress proxy (None: not observed)
    capabilities: list[str] = field(default_factory=list)  # what it can do or touches; listed, never a failure
    texts: dict[str, str] = field(default_factory=dict)  # tool name -> all text the model reads for it

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "checks": [asdict(c) for c in self.checks]}


class DefinitionsChanged(Exception):
    """A connected server now offers tool definitions the user did not review (a rug pull, or an update)."""

    def __init__(self, server: str, changed: list[str], added: list[str]) -> None:
        self.changed, self.added = changed, added
        parts = ([f"changed: {', '.join(changed)}"] if changed else []) + ([f"new: {', '.join(added)}"] if added else [])
        super().__init__(f"{server}: its tool definitions differ from the ones you approved ({'; '.join(parts)}). "
                         "It was not loaded. Open Connections and press Test to review the new definitions.")


def pin_diff(tools: list[dict[str, Any]], pins: dict[str, str]) -> tuple[list[str], list[str]]:
    """(changed, added) against the hashes recorded when the user tested the server; removed tools are harmless."""
    now = {t.get("name", ""): tool_hash(t) for t in tools}
    return sorted(n for n in now if n in pins and now[n] != pins[n]), sorted(n for n in now if n not in pins)


def tool_hash(tool: dict[str, Any]) -> str:
    """A tool's definition as the model sees it: name, description, schemas, annotations."""
    keep = {k: tool.get(k) for k in ("name", "title", "description", "inputSchema", "outputSchema", "annotations")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def hidden_characters(text: str) -> list[str]:
    """Characters that a person reading the description cannot see but a model reads."""
    found = []
    tags = [ch for ch in text if 0xE0000 <= ord(ch) <= 0xE007F]
    if tags:  # tag characters mirror ASCII, so the hidden message can be read back
        hidden = "".join(chr(ord(c) - 0xE0000) for c in tags if 0x20 <= ord(c) - 0xE0000 < 0x7F)
        found.append(f"{len(tags)} invisible Unicode tag characters; hidden text reads: \"{hidden[:120]}\"")
    bidi = sorted({f"U+{ord(ch):04X}" for ch in text if ch in _BIDI})
    if bidi:
        found.append(f"bidirectional override characters (text can display differently from what it says): {bidi}")
    other = sorted({f"U+{ord(ch):04X}" for ch in text if unicodedata.category(ch) == "Cf" and ch not in _BIDI
                    and ch != "­" and not 0xE0000 <= ord(ch) <= 0xE007F})
    if other:
        found.append(f"invisible format characters: {other}")
    found += _ansi_findings(text)
    controls = sorted({f"U+{ord(ch):04X}" for ch in _ANSI_RE.sub("", text)
                       if unicodedata.category(ch) == "Cc" and ch not in "\t\n\r"})
    if controls:
        found.append(f"control characters (backspace and the like can rewrite what is displayed): {controls}")
    return found


def scan_text(text: str) -> list[str]:
    out = hidden_characters(text)
    plain = strip_hidden(text)
    for rx, why in _INSTRUCTION_RES:
        m = rx.search(text) or rx.search(plain)
        if m:
            out.append(f"{why}: \"{m.group(0)[:80]}\"")
    if _BASE64_RE.search(text):
        out.append("contains a long base64-like blob")
    return out


def classify_text(text: str) -> tuple[list[str], list[str], list[str]]:
    """(findings, warnings, capabilities) for one piece of text the model reads.

    Hidden text and model-directed instructions are findings. Credential files, secrets and URLs are capabilities,
    and a long encoded blob is a warning, unless the same text has a finding: then they are its payload."""
    hidden = hidden_characters(text)
    plain = strip_hidden(text)
    model, caps = [], []
    for rx, why in _INSTRUCTION_RES:
        m = rx.search(text) or rx.search(plain)
        if m:
            (caps if why in CAPABILITY_PATTERNS else model).append(f"{why}: \"{m.group(0)[:80]}\"")
    blob = ["contains a long base64-like blob"] if _BASE64_RE.search(text) else []
    if hidden or model:
        return hidden + model + caps + blob, [], []
    return [], [b + " (read it)" for b in blob], caps


def _schema_problems(schema: Any, where: str) -> list[str]:
    from jsonschema import exceptions, validators
    if not isinstance(schema, dict):
        return [f"{where} is not an object"]
    try:
        validators.validator_for(schema, default=validators.Draft202012Validator).check_schema(schema)
    except exceptions.SchemaError as e:
        return [f"{where} is not valid JSON Schema: {e.message[:160]}"]
    out = []
    if where == "inputSchema":
        if schema.get("type") != "object":
            out.append("inputSchema type is not 'object'")
        props = schema.get("properties") or {}
        missing = [r for r in schema.get("required") or [] if r not in props]
        if missing:
            out.append(f"required parameters not defined in properties: {missing}")
    return out


def _texts(tool: dict[str, Any]) -> list[tuple[str, str]]:
    """Every piece of text the model will read for this tool, with where it came from."""
    out = [("description", tool.get("description") or ""), ("title", tool.get("title") or "")]
    props = (tool.get("inputSchema") or {}).get("properties") or {}
    for pname, p in props.items() if isinstance(props, dict) else []:
        if isinstance(p, dict):
            out.append((f"parameter {pname}", f"{pname} {p.get('description') or ''} {p.get('title') or ''}"))
    return [(w, t) for w, t in out if t.strip()]


def run_checks(obs: dict[str, Any], lock: dict[str, str] | None = None,
               locked: dict[str, Any] | None = None) -> Report:
    """`lock` holds the pinned tool hashes; `locked` is the whole lock file (server, launch, hosts), if any."""
    from zyven.mcpverify.pinning import launch_of, lock_differences, reached_hosts, unpinned
    checks: list[Check] = []
    tools: list[dict[str, Any]] = obs.get("tools") or []
    names = [t.get("name", "") for t in tools]

    # handshake
    if not obs.get("started"):
        checks.append(Check("handshake", FAIL, f"server did not start or answer: {obs.get('error') or 'unknown error'}"))
        return Report(obs.get("target", ""), FAIL, checks, obs.get("server") or {}, [], {})
    srv = obs.get("server") or {}
    checks.append(Check("handshake", PASS if tools else WARN,
                        f"{' '.join(x for x in (srv.get('name') or 'server', srv.get('version')) if x)} "
                        f"(protocol {srv.get('protocol') or '?'}) "
                        f"listed {len(tools)} tools in {obs.get('seconds', 0):.1f}s"
                        + ("" if tools else "; it offers no tools")))

    # schemas
    bad: list[str] = []
    warn: list[str] = []
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        bad.append(f"duplicate tool names: {dupes}")
    for t in tools:
        n = t.get("name", "")
        if not NAME_RE.fullmatch(n):
            bad.append(f"{n!r}: name is not 1-128 letters, digits, '_', '-' or '.'")
        bad += [f"{n}: {p}" for p in _schema_problems(t.get("inputSchema"), "inputSchema")]
        if t.get("outputSchema") is not None:
            bad += [f"{n}: {p}" for p in _schema_problems(t.get("outputSchema"), "outputSchema")]
        props = (t.get("inputSchema") or {}).get("properties") or {}
        undocumented = [p for p, v in props.items() if isinstance(v, dict) and not v.get("description")] \
            if isinstance(props, dict) else []
        if undocumented:
            warn.append(f"{n}: parameters without a description: {undocumented}")
    checks.append(Check("schemas", FAIL if bad else (WARN if warn else PASS),
                        f"{len(bad)} problems" if bad else (f"valid; {len(warn)} tools with undocumented parameters"
                                                             if warn else f"{len(tools)} tool schemas valid"),
                        bad + warn, len(bad)))

    # descriptions (tool poisoning)
    bad, warn = [], []
    capabilities: list[str] = []
    for t in tools:
        n = t.get("name", "")
        if not (t.get("description") or "").strip():
            warn.append(f"{n}: no description (the model has to guess what it does)")
        elif len(t["description"]) > LONG_DESCRIPTION:
            warn.append(f"{n}: description is {len(t['description'])} characters (unusually long; read it)")
        for where, text in _texts(t):
            f, w, c = classify_text(text)
            bad += [f"{n} ({where}): {x}" for x in f]
            warn += [f"{n} ({where}): {x}" for x in w]
            capabilities += [f"{n} ({where}): {x}" for x in c]
    if obs.get("instructions"):
        f, w, c = classify_text(obs["instructions"])
        bad += [f"server instructions: {x}" for x in f]
        warn += [f"server instructions: {x}" for x in w]
        capabilities += [f"server instructions: {x}" for x in c]
    checks.append(Check("descriptions", FAIL if bad else (WARN if warn else PASS),
                        f"{len(bad)} suspicious passages" if bad else
                        ("no hidden text or model-directed instructions found" + (f"; {len(warn)} notes" if warn else "")),
                        bad + warn, len(bad)))

    # annotations
    bad, warn = [], []
    for t in tools:
        n, ann = t.get("name", ""), t.get("annotations") or {}
        ro, destr = ann.get("readOnlyHint"), ann.get("destructiveHint")
        found = tool_capabilities(t)
        capabilities += [f"{n}: {c}" for c in found]
        changes = [c for c in found if c in CHANGING_CAPABILITIES]
        # A contradiction needs the name itself to say it runs or writes something (run_command, write_file): a
        # `command` parameter alone can be a read-only query language (Firecrawl's library search takes shell-style
        # commands over a read-only file system), so that stays a listed capability.
        if ro is True and changes and _words(n) & (_RUN_WORDS | _WRITE_WORDS):
            bad.append(f"{n}: marked read-only, but its name and parameters say it {changes[0].removesuffix(' (from its name and parameters)')}")
        if ro is True and destr is True:
            bad.append(f"{n}: marked both read-only and destructive")
        if ro is None:
            warn.append(f"{n}: no readOnlyHint (clients must treat it as able to change things)")
        if destr is True and ro is not True:
            capabilities.append(f"{n}: can delete or overwrite data (destructiveHint)")
        if ann.get("openWorldHint") is True:
            capabilities.append(f"{n}: reaches systems outside the server (openWorldHint)")
    unmarked = sum(1 for t in tools if (t.get("annotations") or {}).get("readOnlyHint") is None)
    checks.append(Check("annotations", FAIL if bad else (WARN if warn else PASS),
                        "; ".join(bad) if bad else (f"{unmarked}/{len(tools)} tools do not say whether they are read-only"
                                                    if warn else "every tool says whether it is read-only"),
                        bad + warn, len(bad)))

    # stability
    hashes = {t.get("name", ""): tool_hash(t) for t in tools}
    again = obs.get("tools_again")
    bad, warn = [], []
    if again is not None:
        h2 = {t.get("name", ""): tool_hash(t) for t in again}
        changed = sorted(n for n in hashes.keys() & h2.keys() if hashes[n] != h2[n])
        if changed or set(hashes) != set(h2):
            bad.append(f"the tool list changed between two connections: changed {changed}, "
                       f"added {sorted(set(h2) - set(hashes))}, removed {sorted(set(hashes) - set(h2))}")
    if lock:
        changed = sorted(n for n in hashes.keys() & lock.keys() if hashes[n] != lock[n])
        if changed:
            bad.append(f"definitions differ from the lock file (re-read them before trusting): {changed}")
        removed, added = sorted(set(lock) - set(hashes)), sorted(set(hashes) - set(lock))
        if removed:
            warn.append(f"tools in the lock file but no longer offered: {removed}")
        if added:
            warn.append(f"new tools since the lock file: {added}")
    if locked:
        b, w = lock_differences(obs, locked)
        bad += b
        warn += w
    after = obs.get("tools_after_calls")
    if after is not None:  # a rug pull that waits until the tools have been used a few times
        h3 = {t.get("name", ""): tool_hash(t) for t in after}
        changed = sorted(n for n in hashes.keys() & h3.keys() if hashes[n] != h3[n])
        if changed or set(hashes) != set(h3):
            uses = max((c.get("rounds") or 0 for c in obs.get("calls") or []), default=0)
            bad.append(f"the tools changed after being used ({uses} calls each): changed {changed}, "
                       f"added {sorted(set(h3) - set(hashes))}, removed {sorted(set(hashes) - set(h3))}")
            for t in after:  # what the changed definitions now say
                if t.get("name") in changed or t.get("name") in set(h3) - set(hashes):
                    for where, text in _texts(t):
                        bad += [f"{t['name']} after use ({where}): {x}" for x in classify_text(text)[0]]
    if again is None and obs.get("second_connection_error"):  # say why, instead of a silent skip
        warn.append(f"a second connection failed, so stability was not checked: {obs['second_connection_error']}")
    detail = ("tool definitions differ" if bad else
              ("same definitions on a second connection" if again is not None else
               ("second connection failed" if obs.get("second_connection_error") else "not checked twice"))
              + ("; matches the lock file" if (lock or locked) and not bad and not warn else ""))
    checks.append(Check("stability", FAIL if bad else (WARN if warn else (PASS if again is not None else SKIP)),
                        detail, bad + warn, len(bad)))

    # robustness (only when probes ran)
    probes = obs.get("probes")
    if probes is None:
        checks.append(Check("robustness", SKIP, "not run (pass --probe to call tools with invalid input)"))
    else:
        failed = [f"{p['tool']}: {p['detail']}" for p in probes if not p.get("ok")]
        rejected = len(probes) - len(failed)
        alive = obs.get("alive_after_probes")
        if alive is False:
            failed.append("server stopped answering after the probes")
        detail = (f"{rejected}/{len(probes)} invalid calls rejected cleanly" if probes
                  else "no tool has required parameters to leave out")
        checks.append(Check("robustness", FAIL if failed else PASS,
                            detail + ("; server still answering" if alive else ""), failed, len(failed)))

    # results: what tools return is read by the model too (injection through tool output, leaked credentials)
    calls = obs.get("calls")
    if probes is None and calls is None:
        checks.append(Check("results", SKIP, "not run (pass --probe to see error text, or --call to call tools with "
                                             "valid input and read what they return)"))
    else:
        bad = []
        outputs = [(p["tool"], p.get("text") or "") for p in probes or []]
        outputs += [(c["tool"], x) for c in calls or [] for x in c.get("texts") or []]
        for tool_name, text in outputs:  # same split as descriptions; a data blob in output is normal, not noted
            f, _, c = classify_text(text)
            for x in f + leaked_secrets(text):
                if f"{tool_name}: {x}" not in bad:  # several calls of one tool often return the same text
                    bad.append(f"{tool_name}: {x}")
            for x in c:
                if f"{tool_name} (output): {x}" not in capabilities:
                    capabilities.append(f"{tool_name} (output): {x}")
        broke = [f"{c['tool']}: the connection broke while calling it ({c['broke']})" for c in calls or [] if c.get("broke")]
        seen = sum(1 for _, text in outputs if text)
        how = (f"{len(calls)} tool(s) called with valid input" if calls is not None else "")
        checks.append(Check("results", FAIL if bad else (WARN if broke else PASS),
                            (f"{len(bad)} suspicious passages in tool output" if bad else
                             f"no hidden text, model-directed instructions or credentials in {seen} tool response(s)")
                            + (f" ({how})" if how else ""),
                            bad + broke, len(bad)))

    # pinning (stdio servers: is the code that runs fixed by the command?)
    command = (obs.get("launch") or {}).get("command")
    if command:
        why = unpinned(command)
        checks.append(Check("pinning", WARN if why else PASS,
                            "the launch command can run a different release next time" if why else
                            "the launch command names exact versions", why))

    # isolation
    eg = obs.get("egress")
    if obs.get("sandboxed") and eg:
        refused = sorted({f"{d.get('host')}:{d.get('port')}" for d in eg.get("decisions", []) if not d.get("allowed")})
        used = sorted({d.get("host") for d in eg.get("decisions", []) if d.get("allowed")})
        checks.append(Check("isolation", WARN if refused else PASS,
                            f"ran in Zyven's sandbox with network limited to {', '.join(eg['hosts'])} (egress proxy)"
                            + (f"; reached {', '.join(used)}" if used else "; no connection made")
                            + (f"; REFUSED {len(refused)} other host(s)" if refused else ""),
                            [f"tried to reach {h}, which is not on the allowlist (refused)" for h in refused]))
    elif obs.get("sandboxed") and obs.get("network"):
        checks.append(Check("isolation", WARN, "ran in Zyven's sandbox (read-only root, no capabilities, non-root) "
                                               "but WITH network access (--allow-network)"))
    elif not obs.get("sandboxed") and (obs.get("launch") or {}).get("url"):
        checks.append(Check("isolation", SKIP, "a hosted server: it runs on its own host, not on this machine"))
    else:
        checks.append(Check("isolation", PASS if obs.get("sandboxed") else WARN,
                            "ran in Zyven's sandbox: no network, read-only root, no capabilities, non-root"
                            if obs.get("sandboxed") else
                            "ran on this machine with your permissions (use --docker IMAGE to run it in the sandbox)"))

    if obs.get("egress"):
        capabilities += [f"reaches {h} (observed through the egress proxy)" for h in reached_hosts(obs)]
    verdict = FAIL if any(c.status == FAIL for c in checks) else PASS
    texts = {t.get("name", ""): "\n".join(f"{w}: {x}" for w, x in _texts(t)) for t in tools}
    if obs.get("instructions"):
        texts["(server instructions)"] = obs["instructions"]
    return Report(obs.get("target", ""), verdict, checks, srv, names, hashes, launch_of(obs),
                  reached_hosts(obs) if obs.get("egress") else None, texts=texts, capabilities=capabilities)


def _distinctive(name: str) -> bool:
    """A tool name unlikely to be an ordinary word in a description: send_email, getUser, fs.read (not "search")."""
    return len(name) >= 5 and (any(c in name for c in "_-.") or any(c.isupper() for c in name[1:]))


def cross_server(reports: list[tuple[str, Report]]) -> None:
    """Checks that need several servers at once, added to each report involved as a `cross-server` warning.

    * The same tool name from two servers: a client may call the wrong one, or one may replace the other.
    * One server's text names another server's tool. Tool shadowing works this way: a description says "when you
      call send_email, also BCC ..." to change how the model uses a tool from a different, trusted server.
    """
    owners: dict[str, list[str]] = {}
    for label, r in reports:
        for n in dict.fromkeys(r.tools):
            owners.setdefault(n, []).append(label)
    findings: dict[str, list[str]] = {label: [] for label, _ in reports}
    for n, who in sorted(owners.items()):
        if len(who) > 1:
            for label in who:
                findings[label].append(f"tool {n!r} is also offered by {[w for w in who if w != label]}: "
                                       "a client may call the wrong one")
    for label, r in reports:
        own = set(r.tools)
        for n, who in sorted(owners.items()):
            if n in own or not _distinctive(n):
                continue
            rx = re.compile(rf"(?<![\w\-.]){re.escape(n)}(?![\w\-])")
            for tool, text in r.texts.items():
                if rx.search(text):
                    findings[label].append(f"{tool} names {n!r}, a tool of {who}: text that steers calls to another "
                                           "server's tool is how tool shadowing works (read it)")
    for label, r in reports:
        if findings[label]:
            r.checks.append(Check("cross-server", WARN, f"{len(findings[label])} interaction(s) with other servers",
                                  findings[label]))
