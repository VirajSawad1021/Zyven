"use client";

import { useState } from "react";
import { BookOpen, Box, Check, GitBranch, Globe, RefreshCw, ShieldCheck, Sparkles, Terminal, WifiOff } from "lucide-react";
import { Badge, Empty, Hero, ToolChip, artFor } from "../components/ui";
import { Reveal, Stars } from "../components/motion";
import type { CatalogRepo, Skill } from "../lib/types";
import { api } from "../lib/api";

const GATES: [string, string][] = [
  ["policy", "Policy"], ["import", "Import"], ["upstream_tests", "Upstream"],
  ["input_robustness", "Robustness"], ["mcp_smoke", "MCP"], ["differential", "Differential"],
];

/** A card with a painted top that drifts on hover; the badges float on the painting. */
function Tile({ seed, tag, children, mark = "verified" }: { seed: string; tag?: string; mark?: "verified" | "pinned"; children: React.ReactNode }) {
  return (
    <div className="group flex h-full flex-col overflow-hidden rounded-xl border border-line bg-canvas transition-[border-color,box-shadow,transform] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-1 hover:border-line-strong hover:shadow-[0_22px_44px_-26px_rgba(27,25,21,0.45)]">
      <div className={`art grain relative h-[76px] shrink-0 overflow-hidden ${artFor(seed)}`}>
        <div className={`art tile-art absolute inset-0 ${artFor(seed)}`} />
        <Stars seed={seed} count={5} from={50} to={95} />
        <div className="tile-badge absolute inset-x-3 bottom-2.5 z-10 flex items-center justify-between gap-2">
          {tag ? <span className="frost min-w-0 truncate rounded-md px-2 py-0.5 font-mono text-[11px] text-ink">{tag}</span> : <span />}
          {mark === "verified" ? (
            <span className="frost inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] font-medium text-good">
              <Check className="h-3 w-3" strokeWidth={2.5} />Verified
            </span>
          ) : (
            <span className="frost inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] font-medium text-body">
              <GitBranch className="h-3 w-3" />Pinned
            </span>
          )}
        </div>
      </div>
      <div className="flex flex-1 flex-col p-4">{children}</div>
    </div>
  );
}

/** Calls that came back healthy, as a small ring that draws itself. */
function HealthRing({ ok, calls }: { ok: number; calls: number }) {
  const pct = calls ? Math.round((100 * ok) / calls) : 100;
  return (
    <span className="inline-flex items-center gap-1.5" title={`${ok} of ${calls} calls healthy`}>
      <svg viewBox="0 0 36 36" className="h-4 w-4 -rotate-90">
        <circle cx="18" cy="18" r="15.9" pathLength={100} fill="none" strokeWidth="4" className="stroke-panel-2" />
        <circle cx="18" cy="18" r="15.9" pathLength={100} fill="none" strokeWidth="4" strokeLinecap="round"
          strokeDasharray="100" strokeDashoffset={100 - pct} className={`ring-draw ${pct < 100 ? "stroke-warn" : "stroke-good"}`} />
      </svg>
      <span className="tabular-nums">{pct}% healthy</span>
    </span>
  );
}

/** The repository part of a pinned source URL, e.g. opensource-nepal/py-nepali @ 3ff1947. */
const shortSource = (src: string) => src.replace(/^https?:\/\/github\.com\//, "").replace(/\s*@\s*/, " @ ");

/** Upstream freshness, checked on demand. */
function Upstream({ s }: { s: Skill }) {
  const [up, setUp] = useState<{ state: string; upstream: string; detail: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const check = async () => {
    setBusy(true);
    try { setUp(await api<{ state: string; upstream: string; detail: string }>(`/api/skills/${encodeURIComponent(s.name)}/upstream`)); }
    catch { setUp({ state: "unknown", upstream: "", detail: "check failed" }); }
    finally { setBusy(false); }
  };
  if (up) {
    return (
      <span className={`animate-fade-in ${up.state === "behind" ? "text-warn" : up.state === "up to date" ? "text-good" : ""}`} title={up.detail}>
        {up.state === "behind" ? `behind (${up.upstream})` : up.state}
      </span>
    );
  }
  return (
    <button onClick={check} disabled={busy} title="Compare the pinned commit with upstream" className="group/up inline-flex items-center gap-1 hover:text-ink">
      <RefreshCw className={`h-3 w-3 transition-transform duration-500 group-hover/up:rotate-180 ${busy ? "animate-spin" : ""}`} />check upstream
    </button>
  );
}

export function Skills({ skills, onGoTasks }: { skills: Skill[]; onGoTasks: () => void }) {
  return (
    <>
      <Hero
        icon={<Sparkles />}
        cover="skills-library"
        title="Skills"
        sub="Tools compiled from open-source code and kept because they passed the sandbox. The agent loads them over MCP when it needs them."
      />
      {skills.length === 0 ? (
        <Empty seed="skills" title="No skills learned yet"
          body="Run a task that needs a capability the agent doesn&apos;t have. Once you approve the compile and it passes every gate, the verified skill lands here, reusable forever."
          action={<button onClick={onGoTasks} className="inline-flex h-8 items-center rounded-full bg-ink px-3.5 text-[12px] font-semibold text-white hover:bg-ink-soft">Go to tasks</button>} />
      ) : (
        <div className="stagger grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {skills.map((s, i) => {
            const h = s.health ?? { ok: 0, calls: 0 };
            const passed = GATES.filter(([g]) => s.verified_for.includes(g)).length;
            const hosts = s.network_hosts ?? [];
            const extra = s.tools.length - 2;
            return (
              <Reveal key={s.name} delay={Math.min(i, 5) * 80}><Tile seed={s.name}>
                <p className="text-[15.5px] font-semibold leading-snug tracking-tight text-ink">{s.title || s.name}</p>
                <p className="mt-0.5 truncate font-mono text-[11px] text-muted">{s.name}</p>
                {s.summary && <p className="mt-2 line-clamp-2 text-[13px] leading-relaxed text-body" title={s.summary}>{s.summary}</p>}

                <div className="mt-3 flex min-w-0 flex-wrap gap-1.5">
                  {s.tools.slice(0, 2).map((t) => (
                    <span key={t} className="min-w-0 max-w-full [&>span]:max-w-full"><ToolChip><Terminal className="h-3 w-3 shrink-0" /><span className="truncate">{t}</span></ToolChip></span>
                  ))}
                  {extra > 0 && <span title={s.tools.slice(2).join(", ")}><ToolChip>+{extra} more</ToolChip></span>}
                </div>

                <div className="mt-auto pt-4">
                  <div className="mb-1.5 flex items-center justify-between text-[11px] text-muted">
                    <span className="inline-flex items-center gap-1 font-medium text-body"><ShieldCheck className="h-3 w-3" />Sandbox gates</span>
                    <span className="tabular-nums">{passed}/{GATES.length} passed</span>
                  </div>
                  <div className="seg-fill flex gap-1">
                    {GATES.map(([g, label]) => {
                      const ok = s.verified_for.includes(g);
                      return (
                        <span key={g} title={ok ? `${label}: passed` : `${label}: not run for this skill`}
                          className="h-1.5 flex-1 overflow-hidden rounded-full bg-panel-2">
                          {ok && <i className="bg-good" />}
                        </span>
                      );
                    })}
                  </div>
                  <div className="mt-3.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line pt-3 text-[11px] text-muted">
                    <HealthRing ok={h.ok} calls={h.calls} />
                    <span className="inline-flex items-center gap-1" title={hosts.length ? `Reaches only ${hosts.join(", ")}` : "No network in the sandbox"}>
                      {hosts.length ? <Globe className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}{hosts.length ? `${hosts.length} host${hosts.length === 1 ? "" : "s"}` : "offline"}
                    </span>
                    <Upstream s={s} />
                  </div>
                  <p className="mt-1.5 flex min-w-0 items-center gap-1 font-mono text-[11px] text-muted" title={s.source}>
                    <Box className="h-3 w-3 shrink-0" /><span className="truncate">{shortSource(s.source)}</span>
                  </p>
                </div>
              </Tile></Reveal>
            );
          })}
        </div>
      )}
    </>
  );
}

export function Catalog({ repos }: { repos: CatalogRepo[] }) {
  return (
    <>
      <Hero
        icon={<BookOpen />}
        cover="catalog"
        title="Catalog"
        sub="Pinned repositories Zyven may compile capabilities from: reviewer-curated, commit-pinned, licenses recorded. Nothing outside this list is ever fetched."
      />
      {repos.length === 0 ? (
        <Empty seed="catalog" title="Catalog is empty" body={<>Add pinned repositories to <span className="font-mono">catalog/repos.json</span>.</>} />
      ) : (
        <div className="stagger grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {repos.map((r, i) => (
            <Reveal key={r.repo} delay={Math.min(i, 5) * 80}><Tile seed={r.repo} mark="pinned">
              <p className="text-[15px] font-semibold tracking-tight text-ink">{r.repo}</p>
              {r.note && <p className="mt-0.5 text-[13px] leading-relaxed text-body">{r.note}</p>}
              {r.capabilities && r.capabilities.length > 0 && (
                <div className="mt-2.5">
                  <p className="mb-1 text-[11px] font-medium text-muted">Can compile</p>
                  <div className="flex flex-wrap gap-1.5">
                    {r.capabilities.slice(0, 4).map((c) => (
                      <span key={c} className="rounded-md border border-line bg-panel px-1.5 py-0.5 text-[11.5px] text-body">{c}</span>
                    ))}
                    {r.capabilities.length > 4 && <span className="px-1 py-0.5 text-[11.5px] text-muted">+{r.capabilities.length - 4} more</span>}
                  </div>
                </div>
              )}
              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[12px] text-muted">
                <Badge><Box className="h-3 w-3" /> {r.license}</Badge>
                <span className="font-mono text-[11px]">@ {r.commit.slice(0, 7)}</span>
                <a href={r.url} target="_blank" rel="noopener noreferrer" className="ml-auto text-[12px] text-info hover:underline">source ↗</a>
              </div>
            </Tile></Reveal>
          ))}
        </div>
      )}
    </>
  );
}
