"""Task board backend: cards, a sequential worker, live events (SSE), and human approval.

Run:  uv run zyven board        (http://127.0.0.1:8765)

One task runs at a time (the model host is the bottleneck). Every card event is persisted to SQLite
and streamed to the UI. A card that needs outside code compiled waits in NEEDS_APPROVAL until a
human clicks Approve or Reject; nothing is compiled without that click.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from zyven.agent.self_extend import ApprovalRequest, run_self_extending
from zyven import paths
from zyven.ai.provider import ModelProvider, ProviderError, ProviderStats
from zyven.analysis.analyzer import analyze
from zyven.analysis.explorer import explore
from zyven.catalog.catalog import Catalog
from zyven.connections.probe import probe as probe_connection
from zyven.connections.oauth import OAuthCoordinator, friendly_error
from zyven.connections.runtime import load_enabled
from zyven.connections.store import ConnectionError_, ConnectionStore, stdio_allowed
from zyven.connections.templates import TEMPLATES
from zyven.agent.workspace import safe_path
from zyven.hub.hub import ZyvenHub
from zyven.orchestrator import settings as runtime_settings
from zyven.orchestrator.guard import install as install_guard
from zyven.orchestrator.control import DEFAULT_IMAGE, PLANNED, Control, runtime_info
from zyven.memory.skills import SkillLibrary

log = logging.getLogger("zyven.board")
ROOT = Path(__file__).resolve().parents[2]
SITE = paths.site_dir()  # the Next.js static export (`cd web && npm run build`), or the copy in the package
LEGACY = Path(__file__).with_name("legacy.html")
ART = ROOT / "web" / "public" / "art" if (ROOT / "web" / "public" / "art").exists() else SITE / "art"  # the export copies public/

AGENT_SYSTEM = (
    "You are a helpful assistant that completes the user's task using your tools when they apply. "
    "Report tool results faithfully; do not recompute what a tool already returned. Be concise. "
    "You also have a working folder: write_file creates files, run_command runs them in a sandbox with no "
    "internet, read_file and list_files look around. Test what you write before saying it works. If a package is "
    "needed, run_command_with_network (the user is asked first) can install it with "
    "`pip install --target /work/.pkgs <name>`. To publish, send or post something, use a connected service's tools "
    "if you have them. If you do not have a tool for it, say plainly what is missing; never pretend it was done."
)


class NewCard(BaseModel):
    task: str


class Decision(BaseModel):
    approved: bool


class NewConnection(BaseModel):
    name: str
    kind: str
    url: str = ""
    command: str = ""
    args: list[str] = []
    secrets: dict[str, str] = {}
    oauth: bool = False
    oauth_client_id: str = ""
    oauth_client_secret: str = ""


class ExportFolder(BaseModel):
    export_dir: str


class RuntimeChange(BaseModel):
    enabled: bool | None = None
    model: str | None = None


class Toggle(BaseModel):
    enabled: bool
    force: bool = False  # turn on a connection that zyven verify failed, after the user has read why


class NewRun(BaseModel):
    title: str = ""
    runtime: str
    prompt: str
    image: str = DEFAULT_IMAGE
    network: bool = False
    memory: str = "1g"
    cpus: str = "1"
    repo_url: str = ""
    run_at: float | None = None
    repeat_secs: float | None = None
    full_access: bool = False  # no sandbox, for runtimes that support it; needs ZYVEN_ALLOW_FULL_ACCESS=1
    zyven_tools: bool = False  # give the agent Zyven's tools (connected services, verified skills) through the hub


class Board:
    def __init__(self, db_path: Path, library: SkillLibrary, catalog: Catalog, provider: ModelProvider,
                 roles: dict[str, ModelProvider] | None = None) -> None:
        self.roles = roles or {}  # compile roles that differ from the chat model, e.g. {"tester": Codex}
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS cards (id TEXT PRIMARY KEY, task TEXT, status TEXT, created REAL,"
            " updated REAL, answer TEXT, learned TEXT, reused TEXT);"
            "CREATE TABLE IF NOT EXISTS events (card TEXT, seq INTEGER, ts REAL, kind TEXT, data TEXT);")
        self.library, self.catalog, self.provider = library, catalog, provider
        self.connections: ConnectionStore | None = None  # services the user connected (set when the app starts)
        self.workspaces: Path | None = None  # one working folder per task lives under here
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.listeners: set[asyncio.Queue] = set()
        self.approvals: dict[str, asyncio.Future] = {}
        self.loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.RLock()  # one sqlite connection is shared: every use of it, read or write, takes this lock
        # Cards interrupted by a restart are marked failed rather than silently lost.
        self.db.execute("UPDATE cards SET status='FAILED', answer='interrupted by restart' "
                        "WHERE status NOT IN ('DONE','FAILED','UNVERIFIED')")
        self.db.commit()

    # --- persistence + fan-out ---------------------------------------------------------------
    def _publish(self, payload: dict) -> None:
        def push() -> None:
            for q in list(self.listeners):
                q.put_nowait(payload)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if self.loop and running is not self.loop:
            self.loop.call_soon_threadsafe(push)  # called from a worker thread
        else:
            push()

    def emit(self, card_id: str, kind: str, data: dict) -> None:
        clean = json.loads(json.dumps(data, default=str))
        status = kind if kind.isupper() else None
        with self._lock:
            seq = self.db.execute("SELECT COUNT(*) FROM events WHERE card=?", (card_id,)).fetchone()[0]
            self.db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                            (card_id, seq, time.time(), kind, json.dumps(clean)))
            if status:
                self.db.execute("UPDATE cards SET status=?, updated=? WHERE id=?", (status, time.time(), card_id))
            self.db.commit()
        self._publish({"type": "event", "card": card_id, "kind": kind, "data": clean, "status": status})

    def card(self, card_id: str) -> dict | None:
        with self._lock:
            return self._card(card_id)

    def _card(self, card_id: str) -> dict | None:
        row = self.db.execute("SELECT id, task, status, created, updated, answer, learned, reused FROM cards "
                              "WHERE id=?", (card_id,)).fetchone()
        if not row:
            return None
        keys = ["id", "task", "status", "created", "updated", "answer", "learned", "reused"]
        c = dict(zip(keys, row))
        c["learned"] = json.loads(c["learned"] or "[]")
        c["reused"] = json.loads(c["reused"] or "[]")
        c["events"] = [{"seq": s, "ts": ts, "kind": k, "data": json.loads(d)} for s, ts, k, d in self.db.execute(
            "SELECT seq, ts, kind, data FROM events WHERE card=? ORDER BY seq", (card_id,))]
        return c

    def cards(self) -> list[dict]:
        with self._lock:
            ids = [r[0] for r in self.db.execute("SELECT id FROM cards ORDER BY created DESC LIMIT 50")]
            return [self._card(i) for i in ids]

    # --- lifecycle ----------------------------------------------------------------------------
    def create(self, task: str) -> dict:
        cid = uuid.uuid4().hex[:8]
        now = time.time()
        with self._lock:
            self.db.execute("INSERT INTO cards VALUES (?,?,?,?,?,?,?,?)", (cid, task, "QUEUED", now, now, None, "[]", "[]"))
            self.db.commit()
        self.queue.put_nowait(cid)
        self._publish({"type": "card", "card": self.card(cid)})
        return self.card(cid)

    async def worker(self) -> None:
        self.loop = asyncio.get_running_loop()
        while True:
            cid = await self.queue.get()
            with self._lock:
                task = self.db.execute("SELECT task FROM cards WHERE id=?", (cid,)).fetchone()[0]

            async def approve(req: ApprovalRequest, cid=cid) -> bool:
                fut = asyncio.get_running_loop().create_future()
                self.approvals[cid] = fut
                try:
                    return await fut
                finally:
                    self.approvals.pop(cid, None)

            try:
                connect = None
                if self.connections is not None:
                    store = self.connections

                    async def connect(tb, emit, ask, store=store):
                        return await load_enabled(tb, store, emit, ask)

                res = await run_self_extending(self.provider, task, self.library, self.catalog, approve,
                                               on_event=lambda k, d, cid=cid: self.emit(cid, k, d),
                                               system=AGENT_SYSTEM, connect=connect,
                                               workspace_dir=self.workspaces / cid if self.workspaces else None,
                                               roles=self.roles)
                answer = res.answer.final_text if res.answer else ""
                with self._lock:
                    self.db.execute("UPDATE cards SET answer=?, learned=?, reused=?, status=? WHERE id=?",
                                    (answer, json.dumps(res.learned), json.dumps(res.reused), res.status, cid))
                    self.db.commit()
            except Exception as e:  # noqa: BLE001 - a crashing task must not kill the worker
                self.emit(cid, "FAILED", {"detail": f"{type(e).__name__}: {e}"[:500]})
                with self._lock:
                    self.db.execute("UPDATE cards SET answer=? WHERE id=?", (f"error: {e}"[:500], cid))
                    self.db.commit()
            self._publish({"type": "card", "card": self.card(cid)})

    def decide(self, card_id: str, approved: bool) -> None:
        fut = self.approvals.get(card_id)
        if not fut or fut.done():
            raise KeyError(card_id)
        self.emit(card_id, "approval.decision", {"detail": "approved by user" if approved else "rejected by user"})
        fut.set_result(approved)

    def stats(self) -> dict:
        """Aggregates for the Insights view, computed from persisted cards and events."""
        cards = self.cards()
        per_card = []
        for c in cards:
            evs = c["events"]
            gates = [e for e in evs if e["kind"].startswith("compile.gate.")]
            compiles = sum(1 for e in evs if e["kind"] == "COMPILING")
            per_card.append({
                "id": c["id"], "task": c["task"][:110], "status": c["status"],
                "created": c["created"],
                "duration": round(c["updated"] - c["created"], 1) if c["updated"] and c["created"] else None,
                "learned": c["learned"], "reused": c["reused"],
                "compiled": compiles > 0, "compiles": compiles,
                "gates": [{"name": e["kind"].removeprefix("compile.gate."), "passed": bool(e["data"].get("passed"))}
                          for e in gates],
            })
        compile_cards = [p for p in per_card if p["compiled"]]
        reuse_cards = [p for p in per_card if not p["compiled"] and p["duration"] is not None]
        gate_out: dict[str, dict] = {}
        for p in per_card:
            for g in p["gates"]:
                d = gate_out.setdefault(g["name"], {"pass": 0, "fail": 0})
                d["pass" if g["passed"] else "fail"] += 1
        # Cumulative skill growth over time (learned events in card order).
        growth, seen = [], set()
        for p in sorted(per_card, key=lambda x: x["created"]):
            for s in p["learned"]:
                if s not in seen:
                    seen.add(s)
                    growth.append({"skill": s, "ts": p["created"]})
        return {
            "cards": sorted(per_card, key=lambda x: x["created"]),
            "totals": {
                "tasks": len(per_card),
                "done": sum(1 for p in per_card if p["status"] == "DONE"),
                "unverified": sum(1 for p in per_card if p["status"] == "UNVERIFIED"),
                "failed": sum(1 for p in per_card if p["status"] == "FAILED"),
                "skills": len(growth),
                "reuses": sum(len(p["reused"]) for p in per_card),
            },
            "averages": {
                "compile_s": round(sum(p["duration"] for p in compile_cards if p["duration"]) / len(compile_cards), 1)
                if compile_cards else None,
                "reuse_s": round(sum(p["duration"] for p in reuse_cards) / len(reuse_cards), 1)
                if reuse_cards else None,
            },
            "gates": gate_out,
            "growth": growth,
        }


class NoModel(ModelProvider):
    """Stands in when .env has no chat model: the board, Control center, verify and the hub still work, and only the
    features that need a model say what is missing."""

    def __init__(self, why: str) -> None:
        self.why, self.model, self.host, self.fallback = why, "", "", None
        self.stats = ProviderStats()

    @property
    def label(self) -> str:
        return "no chat model configured"

    def chat(self, *args, **kwargs):
        raise ProviderError(f"no chat model is set up ({self.why}). Put MODEL_BASE_URL, MODEL_NAME and MODEL_API_KEY "
                            f"in {paths.env_file().resolve()} (see .env.example), or use a coding agent: "
                            "zyven compile --agent codex")


def _roles(choices: dict[str, str], env_path: Path) -> dict[str, ModelProvider]:
    """`{"tester": "codex"}` -> providers; a role that cannot start is left to the chat model, with a warning."""
    from zyven.ai.agent_provider import provider_for
    out: dict[str, ModelProvider] = {}
    for role, choice in choices.items():
        try:
            out[role] = provider_for(choice, env_path)
            log.warning("compile role %s: %s", role, out[role].label)
        except ProviderError as e:
            log.warning("compile role %s left to the chat model: %s", role, e)
    return out


def _provider(env_path: Path) -> ModelProvider:
    try:
        return ModelProvider.from_env(env_path)
    except ProviderError as e:
        log.warning("starting without a chat model: %s", e)
        return NoModel(str(e))


def nested_segment(site: Path, url_path: str) -> Path | None:
    """`/app/skills/__next.app.skills.__PAGE__.txt` -> `<site>/app/skills/__next.app/skills/__PAGE__.txt`, if that
    file exists inside the site. None when the request is not such a segment or the file is not there."""
    folder, _, name = url_path.lstrip("/").rpartition("/")
    parts = name[len("__next."):-len(".txt")].split(".")
    if len(parts) < 2 or any(p in ("", "..") or "/" in p or "\\" in p for p in parts):
        return None
    root = site.resolve()
    candidate = (root / folder / f"__next.{parts[0]}" / Path(*parts[1:-1]) / f"{parts[-1]}.txt").resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def create_app(env_path: Path | None = None, data_dir: Path | None = None,
               board_dir: Path | None = None, roles: dict[str, str] | None = None) -> FastAPI:
    """data_dir holds catalog checkouts and analysis caches; board_dir (default: data_dir) holds the board's own
    state, its tasks and skill library, so a separate board can start clean without re-cloning the catalog."""
    state: dict = {}
    env_path = env_path or paths.env_file()
    data_dir = data_dir or paths.home()
    board_dir = board_dir or data_dir

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        data_dir.mkdir(parents=True, exist_ok=True)
        board_dir.mkdir(parents=True, exist_ok=True)
        board = Board(board_dir / "board.sqlite", SkillLibrary(board_dir / "library"),
                      Catalog(paths.catalog_file(), data_dir), _provider(env_path), _roles(roles or {}, env_path))
        state["board"] = board
        state["control"] = Control(board_dir / "board.sqlite", board_dir, board)
        runtime_settings.install(runtime_settings.RuntimeSettings(board_dir))
        state["connections"] = board.connections = ConnectionStore(board_dir)
        board.workspaces = board_dir / "workspaces"
        state["oauth"] = OAuthCoordinator(state["connections"])
        hub.loop = asyncio.get_running_loop()
        state["control"].hub, state["control"].hub_url = hub, lambda: f"http://127.0.0.1:{BOARD_PORT}/hub/mcp"
        worker = asyncio.create_task(board.worker())
        async with hub.server.session_manager.run():  # a mounted app's own lifespan does not run, so start it here
            yield
        worker.cancel()

    hub = ZyvenHub(lambda: state["connections"],
                   lambda: [sk.server_spec() for sk in state["board"].library.list()],
                   lambda *a: state["control"].request_approval(*a),
                   lambda run_id, text: state["control"]._emit(run_id, "error", text))

    app = FastAPI(title="Zyven board", lifespan=lifespan)
    app.mount("/hub", hub.asgi())  # MCP over HTTP at /hub/mcp, only with a live per-run token
    install_guard(app)  # refuse other websites and foreign host names: the board can run programs

    # The Next.js site (web/out) is mounted last, after every API route. The single-file page is a
    # no-build fallback: it is served at / when the site is not built, and always at /legacy.
    @app.get("/legacy")
    def legacy():
        return FileResponse(LEGACY)

    @app.get("/art/{name}")
    def art(name: str):
        if "/" in name or "\\" in name or ".." in name:
            raise HTTPException(400, "bad path")
        f = ART / name
        if not f.exists():
            raise HTTPException(404, "not found")
        return FileResponse(f, media_type="image/webp")

    @app.get("/api/cards")
    def list_cards():
        return state["board"].cards()

    @app.post("/api/cards")
    def new_card(body: NewCard):
        if not body.task.strip():
            raise HTTPException(400, "task is empty")
        return state["board"].create(body.task.strip())

    @app.post("/api/cards/{card_id}/decision")
    def decide(card_id: str, body: Decision):
        try:
            state["board"].decide(card_id, body.approved)
        except KeyError:
            raise HTTPException(409, "card is not waiting for approval") from None
        return {"ok": True}

    @app.get("/api/skills")
    def skills():
        b: Board = state["board"]
        health = b.library.health()
        out = []
        for s in b.library.list():
            try:
                prov = json.loads((s.dir / "provenance.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                prov = {}
            out.append({"name": s.name, "title": s.spec.title, "summary": s.spec.summary, "source": s.source,
                        "verified_for": s.verified_for, "tools": [t.name for t in s.spec.tools],
                        "health": health.get(s.name, {"ok": 0, "calls": 0}),
                        "commit": str(prov.get("commit", ""))[:12], "repository": prov.get("repository", ""),
                        "network_hosts": list(prov.get("network_hosts") or [])})
        return out

    @app.get("/api/skills/{name}/upstream")
    def skill_upstream(name: str):
        """zyven outdated for one skill, on request (git ls-remote; nothing is fetched or written)."""
        from zyven.outdated import check
        b: Board = state["board"]
        skill = next((s for s in b.library.list() if s.name == name), None)
        if skill is None:
            raise HTTPException(404, "unknown skill")
        st = check(skill.dir, fetch=False)
        return {"state": st.state, "commit": st.commit[:12], "upstream": st.upstream[:12], "detail": st.detail}

    @app.get("/api/catalog")
    def catalog():
        b: Board = state["board"]
        # capabilities: what the Scout or a reviewer proposed for this repository, so the page shows what can be learned
        return [{"repo": r.name, "url": r.url, "commit": r.commit, "license": r.license, "note": r.note,
                 "capabilities": [c.title for c in b.catalog.capabilities(r)]}
                for r in b.catalog.repos]

    @app.get("/api/stats")
    def stats():
        return state["board"].stats()

    # --- agent control center: runtimes, runs, environments ---

    @app.get("/api/runtimes")
    def runtimes():
        return {"runtimes": runtime_info(state["control"].adapters), "planned": PLANNED, "default_image": DEFAULT_IMAGE}

    @app.post("/api/runtime-settings/{name}")
    def runtime_setting(name: str, body: RuntimeChange):
        try:
            return runtime_settings.current().update(name, body.enabled, body.model)
        except KeyError:
            raise HTTPException(404, "unknown runtime") from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.get("/api/runs")
    def runs():
        return state["control"].list()

    @app.post("/api/runs")
    def new_run(body: NewRun):
        try:
            return state["control"].create(**body.model_dump())
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.get("/api/runs/{run_id}")
    def run_detail(run_id: str):
        try:
            return state["control"].get(run_id)
        except KeyError:
            raise HTTPException(404, "unknown run") from None

    def _run_file(run_id: str, rel: str):
        """A file a run created or changed, resolved inside that run's own folder (never a client-supplied host path)."""
        try:
            run = state["control"].get(run_id)
        except KeyError:
            raise HTTPException(404, "unknown run") from None
        changed = set((run.get("files") or {}).get("added", [])) | set((run.get("files") or {}).get("modified", []))
        if rel not in changed:
            raise HTTPException(404, "that file was not created or changed by this run")
        try:
            path = safe_path(state["control"].workdir(run_id), rel)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        if not path.is_file():
            raise HTTPException(404, "the file is gone")
        return path

    @app.get("/api/runs/{run_id}/files/{rel:path}")
    def run_file(run_id: str, rel: str):
        path = _run_file(run_id, rel)
        # Always a download, never shown by the board: a file a model wrote (an HTML page, say) must not run on this origin.
        return FileResponse(path, filename=path.name, media_type="application/octet-stream",
                            headers={"X-Content-Type-Options": "nosniff"})

    @app.get("/api/runs/{run_id}/archive")
    def run_archive(run_id: str):
        import io
        import zipfile

        try:
            run = state["control"].get(run_id)
        except KeyError:
            raise HTTPException(404, "unknown run") from None
        names = sorted(set((run.get("files") or {}).get("added", [])) | set((run.get("files") or {}).get("modified", [])))
        buf, total = io.BytesIO(), 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for rel in names:
                path = _run_file(run_id, rel)
                total += path.stat().st_size
                if total > 50 * 1024 * 1024:
                    raise HTTPException(413, "the changed files are over 50 MB; open the folder instead")
                z.write(path, rel)
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="run-{run_id}.zip"'})

    @app.get("/api/export-settings")
    def export_settings():
        return {"export_dir": runtime_settings.current().export_dir(), "suggested": str(Path.home() / "Desktop")}

    @app.post("/api/export-settings")
    def export_settings_set(body: ExportFolder):
        try:
            return {"export_dir": runtime_settings.current().set_export_dir(body.export_dir)}
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @app.post("/api/runs/{run_id}/export")
    def run_export(run_id: str):
        """Copy the files this run created or changed into the user's chosen export folder, in a new subfolder.
        The click is the permission; nothing already there is overwritten."""
        import re
        import shutil

        target = runtime_settings.current().export_dir()
        if not target or not Path(target).is_dir():
            raise HTTPException(400, "choose an export folder first")
        run = state["control"].get(run_id)
        names = sorted(set((run.get("files") or {}).get("added", [])) | set((run.get("files") or {}).get("modified", [])))
        if not names:
            raise HTTPException(400, "this run changed no files")
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", run["title"]).strip("-.")[:40] or "run"
        dest, n = Path(target) / slug, 2
        while dest.exists():
            dest = Path(target) / f"{slug}-{n}"
            n += 1
        for rel in names:
            src = _run_file(run_id, rel)
            out = dest / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out)
        return {"copied": len(names), "to": str(dest)}

    @app.post("/api/runs/{run_id}/reveal")
    def run_reveal(run_id: str):
        """Open this run's folder in the file manager of the machine the board runs on."""
        folder = state["control"].workdir(run_id)
        if not folder.is_dir():
            raise HTTPException(404, "the run has no folder")
        if os.name == "nt":
            os.startfile(folder)  # noqa: S606 - a folder the board created itself, not a client-supplied path
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
        return {"opened": str(folder)}

    @app.post("/api/runs/{run_id}/cancel")
    def run_cancel(run_id: str):
        state["control"].cancel(run_id)
        return {"ok": True}

    # --- connections: MCP servers the user connects (secrets stay on this machine) ---
    @app.get("/api/connections")
    def connections():
        rows = [{**c, "signing_in": state["oauth"].active(c["id"])} for c in state["connections"].list()]
        return {"connections": rows, "templates": TEMPLATES, "stdio_allowed": stdio_allowed()}

    @app.post("/api/connections")
    def connection_add(body: NewConnection):
        try:
            return state["connections"].add(**body.model_dump())
        except ConnectionError_ as e:
            raise HTTPException(400, str(e)) from None

    @app.post("/api/connections/{cid}/test")
    async def connection_test(cid: str):
        try:
            return await probe_connection(state["connections"], cid)
        except KeyError:
            raise HTTPException(404, "unknown connection") from None

    @app.post("/api/connections/{cid}/signin")
    async def connection_signin(cid: str, request: Request):
        redirect_uri = str(request.base_url).rstrip("/") + "/oauth/callback"
        try:
            url = await state["oauth"].start(cid, redirect_uri)
        except KeyError:
            raise HTTPException(404, "unknown connection") from None
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        except Exception as e:  # noqa: BLE001 - the service refused or is unreachable: tell the user why
            raise HTTPException(502, f"could not start the sign-in. {friendly_error(e)}"[:400]) from None
        return {"url": url, "signed_in": url is None}

    @app.post("/api/connections/{cid}/signout")
    def connection_signout(cid: str):
        try:
            state["oauth"].sign_out(cid)
        except KeyError:
            raise HTTPException(404, "unknown connection") from None
        return state["connections"].get(cid)

    @app.get("/oauth/callback")
    async def oauth_callback(code: str | None = None, error: str | None = None, iss: str | None = None,
                             oauth_state: str = Query("", alias="state")):
        def page(title: str, body: str, status: int = 200) -> HTMLResponse:
            html = (f"<!doctype html><meta charset=utf-8><title>{title}</title><body style='font:16px system-ui;"
                    f"max-width:32em;margin:15vh auto;padding:0 1em'><h2>{title}</h2><p>{body}</p>")
            return HTMLResponse(html, status_code=status)

        try:
            state["oauth"].complete(oauth_state, code, error, iss)
        except KeyError:
            return page("Sign-in not recognised", "This tab belongs to an older sign-in attempt: pressing Sign in again "
                        "replaces the previous one. Close this tab, use the newest sign-in tab, or press Sign in once "
                        "more on the Connections page.", 400)
        if error or not code:
            return page("Sign-in cancelled", "The service did not sign you in. You can close this tab.")
        return page("Signed in", "You can close this tab and go back to Zyven.")

    @app.post("/api/connections/{cid}/enabled")
    def connection_enable(cid: str, body: Toggle):
        try:
            conn = state["connections"].get(cid)
            v = conn.get("verify") or {}
            if body.enabled and v.get("verdict") == "FAIL" and not body.force:
                failed = [f"{c['name']}: {c['detail']}" for c in v.get("checks", []) if c["status"] == "FAIL"]
                raise HTTPException(409, "zyven verify found problems with this server: " + "; ".join(failed)
                                    + ". Read them before turning it on; use 'Turn on anyway' only if you trust it.")
            if body.enabled:
                state["connections"].update(cid, verify_override=bool(body.force and v.get("verdict") == "FAIL"))
            return state["connections"].set_enabled(cid, body.enabled)
        except KeyError:
            raise HTTPException(404, "unknown connection") from None
        except ConnectionError_ as e:
            raise HTTPException(400, str(e)) from None

    @app.delete("/api/connections/{cid}")
    def connection_remove(cid: str):
        try:
            state["connections"].remove(cid)
        except KeyError:
            raise HTTPException(404, "unknown connection") from None
        return {"ok": True}

    @app.get("/api/approvals")
    def approvals(pending: bool = True):
        return state["control"].approvals_for(pending_only=pending)

    @app.post("/api/approvals/{approval_id}")
    def approval_decide(approval_id: str, body: Decision):
        try:
            return state["control"].decide(approval_id, body.approved)
        except KeyError:
            raise HTTPException(404, "unknown approval") from None
        except ValueError as e:
            raise HTTPException(409, str(e)) from None

    # --- repo explorer: static analysis -> funnel + module graph (cached per repo, computed in a thread) ---
    jobs: dict[str, dict] = {}

    def _explore_file(name: str) -> Path:
        return data_dir / "explore" / f"{name}.json"

    def _repo(name: str):
        b: Board = state["board"]
        r = next((x for x in b.catalog.repos if x.name == name), None)
        if r is None:
            raise HTTPException(404, "unknown repo")
        return b, r

    def _run_explore(name: str) -> None:
        try:
            b, r = _repo(name)
            d = b.catalog.checkout_dir(r)
            if not (d / ".git").exists():
                raise RuntimeError("repo is not cloned yet; run catalog sync first")
            t0 = time.time()
            caps = [{"name": c.name, "title": c.title, "entry_points": list(c.entry_points)}
                    for c in b.catalog.capabilities(r)]
            out = explore(analyze(d), caps)
            out["analyzed_in_s"] = round(time.time() - t0, 1)
            out["analyzed_at"] = time.time()
            _explore_file(name).parent.mkdir(parents=True, exist_ok=True)
            _explore_file(name).write_text(json.dumps(out), encoding="utf-8")
            jobs[name] = {"state": "done"}
        except Exception as e:  # surfaced in the UI instead of a silent hang
            jobs[name] = {"state": "error", "error": f"{type(e).__name__}: {e}"}

    @app.get("/api/explore")
    def explore_list():
        b: Board = state["board"]
        out = []
        for r in b.catalog.repos:
            f = _explore_file(r.name)
            cached = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
            funnel = cached["funnel"] if cached else []
            out.append({"repo": r.name, "note": r.note, "license": r.license,
                        "cloned": (b.catalog.checkout_dir(r) / ".git").exists(),
                        "job": jobs.get(r.name, {"state": "idle"}),
                        "analyzed": cached is not None,
                        "symbols": funnel[0]["count"] if funnel else None,
                        "mcp_able": funnel[4]["count"] if funnel else None})
        return out

    @app.get("/api/explore/{name}")
    def explore_get(name: str):
        _repo(name)
        f = _explore_file(name)
        if not f.exists():
            raise HTTPException(404, "not analyzed yet")
        return json.loads(f.read_text(encoding="utf-8"))

    @app.post("/api/explore/{name}/analyze")
    def explore_start(name: str):
        _repo(name)
        if jobs.get(name, {}).get("state") == "running":
            return jobs[name]
        jobs[name] = {"state": "running", "started": time.time()}
        threading.Thread(target=_run_explore, args=(name,), daemon=True).start()
        return jobs[name]

    @app.get("/api/stream")
    async def stream():
        b: Board = state["board"]
        q: asyncio.Queue = asyncio.Queue()
        b.listeners.add(q)

        async def gen():
            try:
                yield "retry: 2000\n\n"
                while True:
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=15)
                        yield f"data: {json.dumps(msg)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                b.listeners.discard(q)

        # no-transform: a proxy that compresses (the Next dev server, nginx) would otherwise buffer the stream and
        # hold every update back until it closes.
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})

    if (SITE / "index.html").exists():
        @app.middleware("http")
        async def next_segment_files(request: Request, call_next):
            """Next.js 16 prefetches page data as `__next.app.skills.__PAGE__.txt` but its static export writes
            `__next.app/skills/__PAGE__.txt`; hosts are expected to map one to the other (without this, every page
            load logged a row of 404s)."""
            path = request.url.path
            name = path.rsplit("/", 1)[-1]
            if request.method == "GET" and name.startswith("__next.") and name.endswith(".txt"):
                file = nested_segment(SITE, path)
                if file is not None:
                    return FileResponse(file, media_type="text/plain")
            return await call_next(request)

        app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
    else:
        @app.get("/")
        def index():
            return FileResponse(LEGACY)

    return app


BOARD_PORT = 8765  # where the board listens; the agents are told to reach the hub there


def serve(host: str = "127.0.0.1", port: int = 8765, board_dir: Path | None = None,
          roles: dict[str, str] | None = None) -> None:
    global BOARD_PORT
    BOARD_PORT = port
    import uvicorn

    uvicorn.run(create_app(board_dir=board_dir, roles=roles), host=host, port=port, log_level="warning")
