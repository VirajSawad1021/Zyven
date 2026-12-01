"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowUp, Bot, Calendar, Check, ChevronDown, Columns3, Container, FileText, MessagesSquare, Plus, Rocket, Settings2, Square, Terminal, User, X,
} from "lucide-react";
import { Badge, Button, Eyebrow, Hero, LiveDot } from "../components/ui";
import { Stars } from "../components/motion";
import { api, post } from "../lib/api";
import { relTime, type Tone } from "../lib/labels";

interface RuntimeStatus { installed: boolean; signed_in: boolean | null; detail: string }
interface RuntimeInfo { label: string; open_weight: boolean; available: boolean; note: string; exposes: Record<string, boolean>; status?: RuntimeStatus;
  settings?: { enabled: boolean; model: string }; env_enabled?: boolean;
  full_access?: { supported: boolean; allowed: boolean }; supports_hub?: boolean }
interface Runtimes { runtimes: Record<string, RuntimeInfo>; planned: Record<string, string>; default_image: string }
interface Run {
  id: string; title: string; runtime: string; full_access?: boolean; zyven_tools?: boolean; prompt: string; image: string; network: boolean; memory: string; cpus: string;
  repo_url: string; run_at: number | null; status: string; created: number; updated: number; exit_code: number | null;
  files: { added: string[]; modified: string[] } | null; answer?: string; log?: { ts: number; kind: string; text: string }[];
}

const TONE: Record<string, Tone> = { QUEUED: "neutral", SCHEDULED: "info", RUNNING: "info", NEEDS_APPROVAL: "warn", COMPLETED: "good", FAILED: "bad", CANCELLED: "neutral" };
const LABEL: Record<string, string> = { QUEUED: "Queued", SCHEDULED: "Scheduled", RUNNING: "Running", NEEDS_APPROVAL: "Needs approval", COMPLETED: "Completed", FAILED: "Failed", CANCELLED: "Cancelled" };
const DOT: Record<string, string> = { QUEUED: "bg-muted", SCHEDULED: "bg-info", RUNNING: "bg-info animate-pulse", NEEDS_APPROVAL: "bg-warn", COMPLETED: "bg-good", FAILED: "bg-bad", CANCELLED: "bg-line-strong" };
const EXPOSES: Record<string, string> = { live_output: "live output", tool_calls: "tool calls", approvals: "approvals", file_changes: "file changes", tokens: "token usage" };
const input = "w-full rounded-lg border border-line-strong/80 bg-canvas px-3 py-2 text-[13px] text-ink placeholder:text-[#aaa79f] focus:border-ink focus:outline-none focus:ring-1 focus:ring-ink";
const runtimeName = (id: string, rt?: Runtimes) => rt?.runtimes[id]?.label ?? (id === "docker" ? "Docker" : id === "zyven" ? "Zyven agent" : id);

function RuntimeSwitch({ id, info, onChanged }: { id: string; info: RuntimeInfo; onChanged: () => void }) {
  const [model, setModel] = useState(info.settings?.model ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (!info.settings) return null;
  const save = async (body: { enabled?: boolean; model?: string }) => {
    setBusy(true); setErr(null);
    try { await post(`/api/runtime-settings/${id}`, body); onChanged(); } catch (e) { setErr(e instanceof Error ? e.message : "failed"); } finally { setBusy(false); }
  };
  return (
    <div className="flex flex-wrap items-center gap-2.5">
      {info.env_enabled
        ? <Badge tone="good">On (set by environment variable)</Badge>
        : <Button size="sm" variant={info.settings.enabled ? "secondary" : "primary"} loading={busy} onClick={() => save({ enabled: !info.settings!.enabled })}>{info.settings.enabled ? "Turn off" : "Turn on"}</Button>}
      {id !== "github" && (
        <>
          <input className={`${input} max-w-[260px]`} placeholder="model (empty = the program's own default)" value={model} onChange={(e) => setModel(e.target.value)} />
          <Button size="sm" variant="secondary" loading={busy} disabled={model === (info.settings.model ?? "")} onClick={() => save({ model })}>Save model</Button>
        </>
      )}
      {err && <span className="text-[12.5px] text-bad">{err}</span>}
    </div>
  );
}

/** The runtime picker: one pill that opens a menu of every runtime, its status and what it exposes. */
function RuntimePicker({ rt, value, onChange }: { rt: Runtimes; value: string; onChange: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("mousedown", close);
    return () => window.removeEventListener("mousedown", close);
  }, [open]);
  const info = rt.runtimes[value];
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen(!open)}
        className="flex h-8 items-center gap-1.5 rounded-full border border-line bg-panel px-3 text-[12.5px] font-medium text-ink transition-colors hover:border-line-strong">
        {value === "docker" ? <Container className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5" />}{info.label}
        <ChevronDown className={`h-3.5 w-3.5 text-muted transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="absolute bottom-10 left-0 z-30 w-[300px] animate-rise rounded-xl border border-line bg-canvas p-1.5 shadow-[0_24px_60px_-20px_rgba(27,25,21,0.35)]">
          {Object.entries(rt.runtimes).map(([id, r]) => (
            <button key={id} type="button" onClick={() => { onChange(id); setOpen(false); }} title={r.note}
              className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors ${id === value ? "bg-panel-2" : "hover:bg-panel"}`}>
              <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${r.available ? "bg-good" : "bg-line-strong"}`} />
              <span className={r.available ? "text-ink" : "text-muted"}>{r.label}</span>
              {r.open_weight && <span className="rounded-full bg-good-bg px-1.5 text-[10px] font-semibold text-good">open</span>}
              {!r.available && <span className="ml-auto text-[11px] text-muted">off</span>}
              {id === value && <Check className="ml-auto h-3.5 w-3.5" />}
            </button>
          ))}
          {Object.entries(rt.planned).map(([id, why]) => (
            <p key={id} title={why} className="flex items-center gap-2.5 px-2.5 py-2 text-[12.5px] text-muted">
              <span className="h-1.5 w-1.5 rounded-full border border-line-strong" />{id}<span className="ml-auto text-[11px]">adapter not built</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

/** A new task, written like a message: the runtime and options sit in the composer's toolbar. */
function Composer({ rt, onCreated, onSettingsChanged }: { rt: Runtimes; onCreated: (id: string) => void; onSettingsChanged: () => void }) {
  const [runtime, setRuntime] = useState("docker");
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [image, setImage] = useState(rt.default_image);
  const [network, setNetwork] = useState(false);
  const [memory, setMemory] = useState("1g");
  const [cpus, setCpus] = useState("1");
  const [repo, setRepo] = useState("");
  const [when, setWhen] = useState("");
  const [every, setEvery] = useState("0");
  const [fullAccess, setFullAccess] = useState(false);
  const [zyvenTools, setZyvenTools] = useState(true);
  const [fullSure, setFullSure] = useState(false);
  const [options, setOptions] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const info = rt.runtimes[runtime];
  const docker = runtime === "docker";
  const scheduled = !!when || Number(every) > 0;
  const blocked = !prompt.trim() || !info.available || (fullAccess && (!fullSure || Number(every) > 0));

  async function submit() {
    if (blocked) return;
    setBusy(true); setErr(null);
    try {
      const run = await post<Run>("/api/runs", {
        runtime, title, prompt, image, network, memory, cpus, repo_url: repo,
        run_at: when ? new Date(when).getTime() / 1000 : null,
        repeat_secs: Number(every) || null,
        full_access: fullAccess && fullSure,
        zyven_tools: !!info.supports_hub && zyvenTools,
      });
      setPrompt(""); setTitle(""); setFullAccess(false); setFullSure(false); onCreated(run.id);
    } catch (e) { setErr(e instanceof Error ? e.message : "failed"); } finally { setBusy(false); }
  }

  const placeholder = docker ? "A shell command to run in the container, e.g. python -c 'print(6*7)' > answer.txt"
    : runtime === "github" ? '{"action": "create_repo", "name": "my-repo", "description": "...", "private": true}'
    : `What should ${info.label} do?`;

  return (
    <div className="mx-auto w-full max-w-[720px]">
      <div className="art grain art-breathe art-sage relative mb-6 h-20 overflow-hidden rounded-2xl">
        <Stars seed="composer" count={8} />
      </div>
      <h2 className="text-center text-[26px] font-semibold tracking-[-0.025em] text-ink">What should run?</h2>
      <p className="mx-auto mt-1.5 max-w-[520px] text-center text-[13.5px] leading-relaxed text-body">
        Write a command or a task, pick where it runs, and follow it live. Nothing leaves its sandbox without your approval.
      </p>

      <div className="mt-6 rounded-2xl border border-line-strong bg-canvas shadow-[0_18px_50px_-34px_rgba(27,25,21,0.45)] transition-shadow focus-within:shadow-[0_22px_60px_-30px_rgba(27,25,21,0.55)]">
        <input className="w-full rounded-t-2xl bg-transparent px-4 pt-3.5 text-[13px] font-medium text-ink placeholder:text-[#aaa79f] focus:outline-none"
          placeholder="Title (optional)" value={title} onChange={(e) => setTitle(e.target.value)} />
        <textarea className={`block min-h-[96px] w-full resize-none bg-transparent px-4 py-2.5 text-[14px] leading-relaxed text-ink placeholder:text-[#aaa79f] focus:outline-none ${docker || runtime === "github" ? "font-mono text-[13px]" : ""}`}
          value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder={placeholder}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submit(); } }} />
        <div className="flex flex-wrap items-center gap-2 border-t border-line px-3 py-2.5">
          <RuntimePicker rt={rt} value={runtime} onChange={setRuntime} />
          <button type="button" onClick={() => setOptions(!options)}
            className={`flex h-8 items-center gap-1.5 rounded-full border px-3 text-[12.5px] font-medium transition-colors ${options ? "border-ink bg-ink text-white" : "border-line bg-panel text-body hover:border-line-strong hover:text-ink"}`}>
            <Settings2 className="h-3.5 w-3.5" />Options
          </button>
          {scheduled && <Badge tone="info"><Calendar className="h-3 w-3" />{when ? new Date(when).toLocaleString() : "repeats"}</Badge>}
          {fullAccess && <Badge tone="bad">full PC access</Badge>}
          <span className="ml-auto hidden items-center gap-1 text-[11px] text-muted sm:flex"><kbd className="kbd">Ctrl</kbd><kbd className="kbd">Enter</kbd></span>
          <button type="button" onClick={submit} disabled={blocked || busy} aria-label={scheduled ? "Schedule task" : "Run task"}
            className="flex h-9 items-center gap-1.5 rounded-full bg-ink px-3.5 text-[13px] font-medium text-white transition-[transform,background] hover:-translate-y-px hover:bg-accent-ink disabled:translate-y-0 disabled:bg-[#cfcac0]">
            {scheduled ? <Calendar className="h-3.5 w-3.5" /> : <ArrowUp className="h-4 w-4" />}{scheduled ? "Schedule" : "Run"}
          </button>
        </div>

        {options && (
          <div className="animate-page space-y-4 border-t border-line bg-panel/60 px-4 py-4 text-[12.5px]">
            <p className="leading-relaxed text-body">{info.note} <span className="text-muted">
              Exposes: {Object.entries(info.exposes).map(([k, v]) => `${EXPOSES[k]} ${v ? "✓" : "✗"}`).join(" · ")}. Anything marked ✗ is shown as &ldquo;not exposed&rdquo;, never estimated.</span></p>
            {info.status && (
              <p className="flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-full ${!info.status.installed ? "bg-bad" : info.status.signed_in === false ? "bg-warn" : info.status.signed_in ? "bg-good" : "bg-muted"}`} />
                <span className="font-medium">{!info.status.installed ? "Not installed" : info.status.signed_in === false ? "Not signed in" : info.status.signed_in ? "Installed and signed in" : "Installed"}</span>
                {info.status.detail && <span className="text-muted">{info.status.detail}</span>}
              </p>
            )}
            <RuntimeSwitch key={`${runtime}:${info.settings?.model ?? ""}`} id={runtime} info={info} onChanged={onSettingsChanged} />
            {docker && (
              <div className="grid gap-2.5 sm:grid-cols-3">
                <label className="text-[11px] font-semibold text-ink">Image<input className={`${input} mt-1 font-mono`} value={image} onChange={(e) => setImage(e.target.value)} /></label>
                <label className="text-[11px] font-semibold text-ink">Memory<input className={`${input} mt-1`} value={memory} onChange={(e) => setMemory(e.target.value)} /></label>
                <label className="text-[11px] font-semibold text-ink">CPUs<input className={`${input} mt-1`} value={cpus} onChange={(e) => setCpus(e.target.value)} /></label>
                <label className="text-[11px] font-semibold text-ink sm:col-span-2">Repo to check out (https, optional; needs network on)
                  <input className={`${input} mt-1 font-mono`} placeholder="https://github.com/owner/repo" value={repo} onChange={(e) => setRepo(e.target.value)} /></label>
                <label className="flex items-center gap-2 self-end pb-2 text-[12px]"><input type="checkbox" checked={network} onChange={(e) => setNetwork(e.target.checked)} /> Allow network</label>
              </div>
            )}
            <div className="grid gap-2.5 sm:grid-cols-3">
              <label className="text-[11px] font-semibold text-ink">Start at (optional)<input type="datetime-local" className={`${input} mt-1`} value={when} onChange={(e) => setWhen(e.target.value)} /></label>
              <label className="text-[11px] font-semibold text-ink">Repeat<select className={`${input} mt-1`} value={every} onChange={(e) => setEvery(e.target.value)}>
                <option value="0">Once</option><option value="3600">Every hour</option><option value="86400">Every day</option><option value="604800">Every week</option></select></label>
            </div>
            {info.supports_hub && (
              <label className="flex items-start gap-2">
                <input type="checkbox" className="mt-0.5" checked={zyvenTools} onChange={(e) => setZyvenTools(e.target.checked)} />
                <span><b>Give this task Zyven&apos;s tools</b> <span className="text-muted">(your connected services and the verified skills). Anything that changes something waits for your approval.</span></span>
              </label>
            )}
            {info.full_access?.supported && (
              <div className={`rounded-lg border px-3 py-2.5 ${fullAccess ? "border-bad/40 bg-bad-bg" : "border-line bg-canvas"}`}>
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" disabled={!info.full_access.allowed} checked={fullAccess}
                    onChange={(e) => { setFullAccess(e.target.checked); setFullSure(false); }} />
                  Full PC access (no sandbox)
                </label>
                {!info.full_access.allowed && (
                  <p className="mt-1 text-muted">Off. To allow it, set <code className="font-mono">ZYVEN_ALLOW_FULL_ACCESS=1</code> and restart Zyven. This is a deliberate step on the machine itself.</p>
                )}
                {fullAccess && (
                  <>
                    <p className="mt-1.5 text-bad">This task will not be sandboxed. It can read, change and delete any file your account can and run any program. A wrong or manipulated model can do real damage. It cannot repeat on a schedule.</p>
                    <label className="mt-1.5 flex items-center gap-2"><input type="checkbox" checked={fullSure} onChange={(e) => setFullSure(e.target.checked)} /> I understand and want this task to run with full access.</label>
                  </>
                )}
              </div>
            )}
          </div>
        )}
      </div>
      {!info.available && <p className="mt-2.5 text-center text-[12.5px] text-warn">{info.label} is off. Open Options to see how to turn it on.</p>}
      {err && <p className="mt-2.5 text-center text-[12.5px] text-bad">{err}</p>}

      <div className="chips-in mt-5 flex flex-wrap justify-center gap-2">
        {[
          ["Write a file", "python -c \"open('answer.txt','w').write(str(6*7))\""],
          ["Python version", "python --version"],
          ["List the image", "ls -la /"],
        ].map(([label, cmd]) => (
          <button key={label} type="button" onClick={() => { setRuntime("docker"); setPrompt(cmd); }}
            className="rounded-full border border-line bg-canvas px-3 py-1.5 text-[12px] text-body transition-[transform,color,border-color] hover:-translate-y-px hover:border-line-strong hover:text-ink">
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}

function ExportBar({ id }: { id: string }) {
  const [info, setInfo] = useState<{ export_dir: string | null; suggested: string } | null>(null);
  const [path, setPath] = useState("");
  const [editing, setEditing] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<{ export_dir: string | null; suggested: string }>("/api/export-settings").then(setInfo).catch(() => {}); }, []);
  if (!info) return null;
  const save = async () => {
    setErr(null);
    try { const r = await post<{ export_dir: string }>("/api/export-settings", { export_dir: path }); setInfo({ ...info, export_dir: r.export_dir }); setEditing(false); }
    catch (e) { setErr(e instanceof Error ? e.message : "failed"); }
  };
  const copy = async () => {
    setErr(null); setMsg(null);
    try { const r = await post<{ copied: number; to: string }>(`/api/runs/${id}/export`); setMsg(`Copied ${r.copied} file${r.copied === 1 ? "" : "s"} to ${r.to}`); }
    catch (e) { setErr(e instanceof Error ? e.message : "failed"); }
  };
  return (
    <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[12px]">
      {info.export_dir && !editing ? (
        <>
          <button onClick={copy} className="rounded-lg bg-ink px-2.5 py-1 text-white">Save a copy to {info.export_dir.split(/[/\\]/).pop() || info.export_dir}</button>
          <button onClick={() => { setPath(info.export_dir ?? ""); setEditing(true); }} className="text-muted underline-offset-2 hover:underline">change folder</button>
        </>
      ) : (
        <>
          <input className={`${input} max-w-[360px] font-mono`} placeholder={`Existing folder, e.g. ${info.suggested}`} value={path} onChange={(e) => setPath(e.target.value)} />
          <button onClick={() => { setPath(info.suggested); }} className="text-muted underline-offset-2 hover:underline">use Desktop</button>
          <button onClick={save} disabled={!path.trim()} className="rounded-lg border border-line-strong px-2.5 py-1 hover:bg-panel-2 disabled:opacity-50">Set export folder</button>
        </>
      )}
      {msg && <span className="text-good">{msg}</span>}
      {err && <span className="text-bad">{err}</span>}
    </div>
  );
}

/** One run, read like a conversation: your task, then the runtime's live output, then what it produced. */
function Thread({ id, onClose, rt }: { id: string; onClose: () => void; rt: Runtimes }) {
  const [run, setRun] = useState<Run | null>(null);
  const logRef = useRef<HTMLPreElement>(null);
  useEffect(() => {
    let live = true;
    const tick = () => api<Run>(`/api/runs/${id}`).then((r) => live && setRun(r)).catch(() => {});
    tick();
    const t = setInterval(tick, 1500);
    return () => { live = false; clearInterval(t); };
  }, [id]);
  const lines = run?.log?.length ?? 0;
  useEffect(() => { const el = logRef.current; if (el) el.scrollTop = el.scrollHeight; }, [lines]);
  if (!run) return <div className="flex-1 p-8"><div className="skeleton h-40 rounded-xl" /></div>;
  const active = ["RUNNING", "QUEUED", "SCHEDULED"].includes(run.status);
  const doneLine = [...(run.log ?? [])].reverse().find((l) => l.text.startsWith("done:"));
  const tokens = doneLine ? doneLine.text.replace(/^done:\s*/, "") : "";
  const toolCalls = (run.log ?? []).filter((l) => l.kind === "tool").length;
  const changed = run.files ? run.files.added.length + run.files.modified.length : 0;
  const mono = run.runtime === "docker" || run.runtime === "github";

  return (
    <div key={id} className="flex min-w-0 flex-1 flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-3.5">
        <div className="min-w-0">
          <p className="truncate text-[15px] font-semibold tracking-[-0.01em]">{run.title}</p>
          <p className="mt-0.5 truncate font-mono text-[11px] text-muted">#{run.id} · {runtimeName(run.runtime, rt)}{run.runtime === "docker" ? ` · ${run.image} · network ${run.network ? "on" : "off"} · ${run.memory}/${run.cpus} cpu` : ""}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {run.full_access && <Badge tone="bad">full PC access</Badge>}<Badge tone={TONE[run.status]}>{run.status === "RUNNING" && <LiveDot />}{LABEL[run.status]}</Badge>
          {run.runtime !== "zyven" && active && <Button size="sm" variant="danger" onClick={() => post(`/api/runs/${id}/cancel`)}><Square className="h-3 w-3" /> Cancel</Button>}
          <button onClick={onClose} className="rounded-lg p-1.5 text-muted hover:bg-panel-2" aria-label="Close"><X className="h-4 w-4" /></button>
        </div>
      </div>

      <div className="stagger flex-1 space-y-5 overflow-y-auto px-5 py-6">
        <div className="flex justify-end gap-2.5">
          <div className={`max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-tr-md bg-ink px-4 py-2.5 text-[13.5px] leading-relaxed text-white ${mono ? "font-mono text-[12.5px]" : ""}`}>
            {run.prompt}
          </div>
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-cream-2"><User className="h-3.5 w-3.5" /></span>
        </div>

        <div className="flex gap-2.5">
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-ink text-white">
            {run.runtime === "docker" ? <Container className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5" />}
          </span>
          <div className="min-w-0 flex-1 space-y-3">
            {run.status === "SCHEDULED" && run.run_at && (
              <p className="text-[13px] text-body">Scheduled for {new Date(run.run_at * 1000).toLocaleString()}.</p>
            )}
            {run.runtime === "zyven" ? (
              <>
                <p className="text-[13px] text-body">Running on the Zyven agent. Its full timeline, approvals and compile gates are on the <a className="text-info underline" href="/app/">Tasks</a> board.</p>
                {run.answer && <div className="animate-page whitespace-pre-wrap rounded-2xl rounded-tl-md border border-good/30 bg-good-bg px-4 py-3 text-[13.5px]">{run.answer}</div>}
              </>
            ) : (
              <div className="overflow-hidden rounded-2xl rounded-tl-md border border-[#2a2722] bg-ink">
                <p className="flex items-center gap-1.5 border-b border-white/10 px-4 py-2 text-[11px] text-white/50"><Terminal className="h-3 w-3" />Output{run.status === "RUNNING" && <span className="ml-1 h-1.5 w-1.5 animate-pulse rounded-full bg-[#7fd49b]" />}</p>
                <pre ref={logRef} className="scroll-quiet m-0 max-h-[340px] overflow-auto px-4 py-3 font-mono text-[12px] leading-relaxed text-[#e9e7e1]">
                  {(run.log ?? []).map((l, i) => <div key={i} className={`animate-fade-in ${l.kind === "error" ? "text-[#f0a0a0]" : l.kind === "info" ? "text-[#8d8b84]" : l.kind === "tool" ? "text-[#9db8e8]" : ""}`}>{l.kind === "info" ? "# " : l.kind === "tool" ? "» " : ""}{l.text}</div>)}
                  {!run.log?.length && <span className="text-[#8d8b84]"># waiting for output…</span>}
                </pre>
                <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-white/10 px-4 py-2 text-[11.5px] text-white/60">
                  <span>Exit code <b className="font-mono text-white/90">{run.exit_code ?? "—"}</b></span>
                  <span>Tokens {tokens ? <b className="font-mono text-white/90">{tokens}</b> : <i className="text-white/40">not exposed</i>}</span>
                  <span>Tool calls {rt.runtimes[run.runtime]?.exposes?.tool_calls ? <b className="font-mono text-white/90">{toolCalls}</b> : <i className="text-white/40">not exposed</i>}</span>
                </div>
              </div>
            )}
            {run.files && (
              <div className="rounded-2xl border border-line bg-canvas px-4 py-3 text-[12.5px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-medium text-ink"><FileText className="h-3.5 w-3.5" />{changed ? `${changed} changed file${changed === 1 ? "" : "s"}` : "No files changed"}</span>
                  {changed > 0 && (
                    <span className="flex gap-2">
                      <a href={`/api/runs/${id}/archive`} className="rounded-lg border border-line-strong px-2.5 py-1 text-[12px] hover:bg-panel-2">Download all (.zip)</a>
                      <button onClick={() => post(`/api/runs/${id}/reveal`).catch(() => {})} className="rounded-lg border border-line-strong px-2.5 py-1 text-[12px] hover:bg-panel-2">Open folder</button>
                    </span>
                  )}
                </div>
                {changed > 0 && (
                  <ul className="mt-2 space-y-0.5 font-mono text-[12px]">
                    {run.files.added.map((f) => <li key={f} className="text-good">+ <a className="underline-offset-2 hover:underline" href={`/api/runs/${id}/files/${f}`}>{f}</a></li>)}
                    {run.files.modified.map((f) => <li key={f} className="text-warn">~ <a className="underline-offset-2 hover:underline" href={`/api/runs/${id}/files/${f}`}>{f}</a></li>)}
                  </ul>
                )}
                {changed > 0 && <ExportBar id={id} />}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

interface Approval { id: string; run: string; kind: string; summary: string; detail: string; created: number }

function Approvals({ items, onDecided }: { items: Approval[]; onDecided: () => void }) {
  if (!items.length) return null;
  const decide = (id: string, approved: boolean) => post(`/api/approvals/${id}`, { approved }).then(onDecided).catch(onDecided);
  return (
    <div className="mb-4 animate-page rounded-2xl border border-warn/40 bg-warn-bg/40 p-4">
      <Eyebrow>Waiting for your approval</Eyebrow>
      <p className="mt-1 text-[12px] text-muted">An agent wants to do something outside its sandbox. Nothing happens unless you approve; unanswered requests are denied after an hour.</p>
      <div className="stagger mt-3 space-y-2.5">
        {items.map((a) => (
          <div key={a.id} className="rounded-xl border border-line bg-canvas p-3">
            <p className="text-[13px] font-medium">{a.summary} <span className="ml-1 rounded-full bg-panel-2 px-1.5 font-mono text-[10px] text-muted">{a.kind}</span></p>
            {a.detail && <pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap rounded-lg bg-panel px-2.5 py-2 font-mono text-[11.5px]">{a.detail}</pre>}
            <div className="mt-2.5 flex items-center gap-2">
              <Button size="sm" onClick={() => decide(a.id, true)}><Check className="h-3 w-3" /> Approve</Button>
              <Button size="sm" variant="danger" onClick={() => decide(a.id, false)}><X className="h-3 w-3" /> Deny</Button>
              <span className="font-mono text-[11px] text-muted">run #{a.run} · {relTime(a.created)}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

const COLUMNS: { key: string; title: string; hint: string; statuses: string[] }[] = [
  { key: "later", title: "Queued", hint: "Waiting to start or scheduled", statuses: ["QUEUED", "SCHEDULED"] },
  { key: "live", title: "Running", hint: "Working now", statuses: ["RUNNING"] },
  { key: "you", title: "Needs you", hint: "Waiting for your approval", statuses: ["NEEDS_APPROVAL"] },
  { key: "done", title: "Done", hint: "Finished, failed or stopped", statuses: ["COMPLETED", "FAILED", "CANCELLED"] },
];

/** Every run as a card in the column of its state; a card opens its live thread. */
function Board({ runs, rt, onOpen, onNew }: { runs: Run[]; rt: Runtimes; onOpen: (id: string) => void; onNew: () => void }) {
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
      {COLUMNS.map((col) => {
        const items = runs.filter((r) => col.statuses.includes(r.status));
        return (
          <section key={col.key} className="flex min-h-[420px] flex-col rounded-2xl border border-line bg-panel/50 p-2">
            <header className="flex items-center gap-2 px-2 pb-2 pt-1.5" title={col.hint}>
              <span className={`h-2 w-2 rounded-full ${col.key === "live" ? "bg-info animate-pulse" : col.key === "you" ? "bg-warn" : col.key === "done" ? "bg-good" : "bg-muted"}`} />
              <h3 className="text-[13px] font-semibold text-ink">{col.title}</h3>
              <span className="text-[12px] tabular-nums text-muted">{items.length}</span>
              {col.key === "later" && (
                <button onClick={onNew} aria-label="New task" className="ml-auto rounded-md p-1 text-muted transition-colors hover:bg-canvas hover:text-ink">
                  <Plus className="h-3.5 w-3.5" />
                </button>
              )}
            </header>
            <div className="stagger flex flex-1 flex-col gap-2">
              {items.length === 0 && (
                <p className="m-auto px-4 text-center text-[12px] leading-relaxed text-muted">
                  {col.key === "later" ? "Nothing queued." : col.key === "live" ? "Nothing running." : col.key === "you" ? "No approvals waiting." : "Nothing finished yet."}
                </p>
              )}
              {items.map((r) => (
                <button key={r.id} onClick={() => onOpen(r.id)}
                  className="group rounded-xl border border-line bg-canvas p-3 text-left shadow-[0_1px_2px_rgba(27,25,21,0.04)] transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-0.5 hover:border-line-strong hover:shadow-[0_10px_24px_-16px_rgba(27,25,21,0.35)]">
                  <span className="flex items-start gap-2">
                    <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${DOT[r.status] ?? "bg-muted"}`} />
                    <span className="line-clamp-2 text-[13px] font-medium leading-snug text-ink">{r.title}</span>
                  </span>
                  {r.prompt && r.prompt !== r.title && <span className="mt-1.5 line-clamp-2 pl-3.5 font-mono text-[11px] leading-relaxed text-muted">{r.prompt}</span>}
                  <span className="mt-2.5 flex items-center gap-1.5 pl-3.5 text-[11px] text-muted">
                    <span className="rounded-[5px] border border-line bg-panel px-1.5 py-px">{runtimeName(r.runtime, rt)}</span>
                    {r.status === "SCHEDULED" && r.run_at ? new Date(r.run_at * 1000).toLocaleTimeString() : relTime(r.created)}
                    {col.key === "done" && <span className={`ml-auto ${r.status === "COMPLETED" ? "text-good" : r.status === "FAILED" ? "text-bad" : ""}`}>{LABEL[r.status]}</span>}
                    {r.full_access && <span className="ml-auto text-bad">full access</span>}
                  </span>
                </button>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}

const FILTERS: { key: string; title: string; statuses: string[] | null }[] = [
  { key: "all", title: "All", statuses: null },
  { key: "running", title: "Live", statuses: ["RUNNING", "QUEUED"] },
  { key: "approval", title: "Waiting", statuses: ["NEEDS_APPROVAL"] },
  { key: "scheduled", title: "Later", statuses: ["SCHEDULED"] },
  { key: "done", title: "Done", statuses: ["COMPLETED", "FAILED", "CANCELLED"] },
];

export function Control() {
  const [rt, setRt] = useState<Runtimes | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [sel, setSel] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [view, setView] = useState<"board" | "thread">("board");
  const open = (id: string | null) => { setSel(id); setView("thread"); };
  const [pending, setPending] = useState<Approval[]>([]);
  const load = useCallback(() => {
    api<Run[]>("/api/runs").then(setRuns).catch(() => {});
    api<Approval[]>("/api/approvals").then(setPending).catch(() => {});
  }, []);
  useEffect(() => {
    const loadRuntimes = () => api<Runtimes>("/api/runtimes").then(setRt).catch(() => {});
    loadRuntimes();
    load();
    const t = setInterval(load, 2000);
    const t2 = setInterval(loadRuntimes, 8000);  // sign-in checks finish in the background; pick up the answer
    return () => { clearInterval(t); clearInterval(t2); };
  }, [load]);
  if (!rt) return <Hero icon={<Rocket />} title="Control" sub="Loading the runtimes…" />;
  const count = (s: string[] | null) => (s ? runs.filter((r) => s.includes(r.status)).length : runs.length);
  const shown = runs.filter((r) => { const f = FILTERS.find((x) => x.key === filter); return !f?.statuses || f.statuses.includes(r.status); });

  return (
    <>
      <Hero icon={<Rocket />} cover="control" title="Control"
        sub="Assign work to any runtime and follow it live, like a conversation. Each runtime reports only what it truly exposes." />
      <Approvals items={pending} onDecided={load} />
      <div className="mb-4 flex items-center gap-2">
        <div className="inline-flex rounded-full border border-line bg-panel-2/70 p-1" role="tablist" aria-label="View">
          {([["board", "Board", Columns3], ["thread", "Conversation", MessagesSquare]] as const).map(([k, label, Icon]) => (
            <button key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)}
              className={`flex h-8 items-center gap-1.5 rounded-full px-3.5 text-[13px] font-medium transition-all duration-200 ${view === k ? "bg-canvas text-ink shadow-[0_1px_3px_rgba(27,25,21,0.1)]" : "text-body hover:text-ink"}`}>
              <Icon className="h-[15px] w-[15px]" strokeWidth={1.75} />{label}
            </button>
          ))}
        </div>
        <Button className="ml-auto" onClick={() => open(null)}><Plus className="h-4 w-4" /> New task</Button>
      </div>
      {view === "board" ? <div key="board" className="page-in"><Board runs={runs} rt={rt} onOpen={open} onNew={() => open(null)} /></div> : (
      <div key="thread" className="page-in flex min-h-[620px] overflow-hidden rounded-2xl border border-line bg-canvas shadow-[0_24px_60px_-44px_rgba(27,25,21,0.45)] max-lg:flex-col">
        <aside className="flex w-full shrink-0 flex-col border-line bg-panel/60 lg:w-[290px] lg:border-r max-lg:max-h-[300px] max-lg:border-b">
          <div className="p-3">
            <div className="flex flex-wrap gap-0.5">
              {FILTERS.map((f) => (
                <button key={f.key} onClick={() => setFilter(f.key)}
                  className={`flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-[11.5px] font-medium transition-colors ${filter === f.key ? "bg-canvas text-ink shadow-sm" : "text-muted hover:text-ink"}`}>
                  {f.title}<span className="tabular-nums opacity-60">{count(f.statuses)}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="scroll-quiet stagger flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
            {shown.length === 0 && <p className="px-3 py-6 text-center text-[12.5px] text-muted">{runs.length ? "Nothing here." : "No tasks yet. Write one on the right."}</p>}
            {shown.map((r) => (
              <button key={r.id} onClick={() => setSel(r.id)}
                className={`group flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2.5 text-left transition-colors ${sel === r.id ? "bg-canvas shadow-[0_1px_3px_rgba(27,25,21,0.08)]" : "hover:bg-canvas/70"}`}>
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${DOT[r.status] ?? "bg-muted"}`} />
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-1 text-[13px] font-medium text-ink">{r.title}</span>
                  <span className="mt-0.5 flex items-center gap-1.5 text-[11px] text-muted">
                    {runtimeName(r.runtime, rt)} · {r.status === "SCHEDULED" && r.run_at ? new Date(r.run_at * 1000).toLocaleTimeString() : relTime(r.created)}
                    {r.full_access && <span className="text-bad">· full access</span>}
                  </span>
                </span>
              </button>
            ))}
          </div>
        </aside>
        <section className="flex min-w-0 flex-1 flex-col">
          {sel ? <Thread id={sel} rt={rt} onClose={() => setSel(null)} /> : (
            <div className="flex flex-1 items-start justify-center overflow-y-auto px-5 py-8 sm:py-10">
              <Composer rt={rt} onCreated={(id) => { setSel(id); load(); }} onSettingsChanged={() => api<Runtimes>("/api/runtimes").then(setRt).catch(() => {})} />
            </div>
          )}
        </section>
      </div>
      )}
    </>
  );
}
