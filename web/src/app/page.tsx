"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, ArrowUpRight, Check, Copy, Minus, Plus, Search } from "lucide-react";
import { GITHUB, SiteShell } from "../components/site/Chrome";
import { Showcase } from "../components/site/Showcase";
import { CountUp, ScrollReveal as Reveal, Star, Stars } from "../components/motion";
import { HeroTitle, ScrollLit, SkillMarquee, StreamingChat, TypedQuestion } from "../components/site/Showpieces";

const INSTALL = "uvx --from git+https://github.com/VirajSawad1021/Zyven zyven verify --discover";


const FAQ: [string, string][] = [
  ["Why not just let the model write the code itself?", "Because exact work is where models slip: a derivative, a shortest path, a calendar date, a check digit. The correct, tested logic already exists in open-source libraries. Zyven has the model write only a thin adapter around that code, and the sandbox proves the adapter answers exactly what the library answers."],
  ["Does anything run without my approval?", "No. When the agent finds a gap it proposes a repository from the pinned catalog and waits. Nothing is cloned, compiled or executed until you approve the card on the board."],
  ["What does 'verified' actually mean?", "A skill is verified only for the gates it passed, and they are listed on it: policy, import, the library's own upstream tests, input robustness, an MCP smoke test, and differential tests against the library. Tools that cannot be repaired are dropped from the package and recorded, never shipped unverified."],
  ["Is repository code run on my machine?", "Analysis is static: the source is parsed, never imported. Everything that executes does so in a Docker container with no network, a non-root user, a read-only filesystem, every Linux capability dropped and resource limits."],
  ["Which models does it use?", "Any OpenAI-compatible model, or a coding agent (Codex, Claude Code, OpenCode, Qoder) for any role. The published skills and results use open-weight models: Gemma 4, and Reflection Beam 1.0 and DeepSeek V4.1 through OpenCode."],
  ["Can it check MCP servers I didn't build?", "Yes. zyven verify connects to any MCP server, reads its tools for hidden instructions, pins their definitions against rug pulls, can call them in the sandbox and reports leaked credentials. It runs locally, needs no account and calls no model."],
  ["Does it get faster over time?", "Yes. Verified skills are stored with their provenance and health. The next task that needs the same capability reuses the skill instead of compiling, which is why a reuse takes seconds and a compile takes minutes."],
];

function CopyCommand() {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(INSTALL); setDone(true); setTimeout(() => setDone(false), 1600); }
    catch { /* the command stays selectable */ }
  };
  return (
    <div className="mt-7 flex w-full max-w-[600px] items-center gap-2 rounded-[10px] border border-line bg-canvas py-1.5 pl-3.5 pr-1.5">
      <span className="select-all truncate font-mono text-[12.5px] text-body"><span className="text-muted">$ </span>{INSTALL}</span>
      <button onClick={copy} aria-label="Copy the command"
        className="ml-auto inline-flex h-7 shrink-0 items-center gap-1 rounded-md px-2 text-[12px] text-muted transition-colors hover:bg-panel-2 hover:text-ink">
        {done ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}{done ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

function Faq() {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <div className="divide-y divide-line border-y border-line">
      {FAQ.map(([q, a], i) => (
        <div key={q}>
          <button onClick={() => setOpen(open === i ? null : i)} className="flex w-full items-center justify-between gap-6 py-6 text-left" aria-expanded={open === i}>
            <span className="text-[18px] tracking-[-0.01em] text-ink sm:text-[20px]">{q}</span>
            {open === i ? <Minus className="h-5 w-5 shrink-0 text-muted" /> : <Plus className="h-5 w-5 shrink-0 text-muted" />}
          </button>
          <div className={`grid transition-all duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${open === i ? "grid-rows-[1fr] pb-6 opacity-100" : "grid-rows-[0fr] opacity-0"}`}>
            <p className="max-w-3xl overflow-hidden text-[15px] leading-relaxed text-body">{a}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

const ROWS = [
  {
    n: "01", id: "discover", t: "Read the repository, never run it",
    b: "The analyzer walks the AST of the whole repository: public symbols, call graph, tests, doctests, side effects and license. It links each function to the tests that exercise it, so the model starts from facts, not guesses.",
    art: "/art/sage.webp",
    vis: (
      <div className="space-y-2.5">
        {[["stdnum.iban.validate", "tested · pure"], ["stdnum.luhn.checksum", "tested · pure"], ["stdnum.util.get_cc_module", "reads files · skipped"]].map(([s, m], i) => (
          <div key={s} className="flex items-center justify-between gap-3 vis-item rounded-2xl bg-canvas/90 px-4 py-3 shadow-sm backdrop-blur" style={{ marginLeft: i * 18 }}>
            <span className="font-mono text-[13px]">{s}</span>
            <span className={`text-[12px] ${i === 2 ? "text-warn" : "text-muted"}`}>{m}</span>
          </div>
        ))}
      </div>
    ),
  },
  {
    n: "02", id: "compile", t: "The model proposes. The harness decides.",
    b: "Scout picks capabilities, Architect designs the tools, Compiler writes them and Tester writes reference cases without ever seeing the adapter. Every name the model writes is resolved against the analysis; invented or ambiguous ones are rejected before any code runs.",
    art: "/art/warm.webp",
    vis: (
      <div className="space-y-2.5">
        {[["Scout", "2 capabilities"], ["Architect", "3 tools · lint passed"], ["Compiler", "server.py"], ["Tester", "reference cases"]].map(([r, v]) => (
          <div key={r} className="flex items-center justify-between vis-item rounded-2xl bg-canvas/90 px-4 py-3 shadow-sm backdrop-blur">
            <span className="flex items-center gap-2 text-[14px] font-medium"><Star className="h-3 w-3 text-clay" />{r}</span>
            <span className="text-[13px] text-muted">{v}</span>
          </div>
        ))}
      </div>
    ),
  },
  {
    n: "03", id: "verify", t: "Kept only if it survives the sandbox",
    b: "Six gates run in a locked-down container. A failure goes to a bounded Repair step and is verified again; a tool that still fails is dropped and recorded. What is left ships with its provenance: repository, pinned commit and the exact gates it passed.",
    art: "/art/orb.webp",
    vis: (
      <div className="space-y-2.5">
        {[["Upstream tests", "pass"], ["Input robustness", "repaired, then pass"], ["Differential vs library", "pass"]].map(([c, v]) => (
          <div key={c} className="flex items-center justify-between gap-3 vis-item rounded-2xl bg-canvas/90 px-4 py-3 shadow-sm backdrop-blur">
            <span className="text-[14px]">{c}</span>
            <span className={`text-[12px] font-medium ${v === "pass" ? "text-good" : "text-warn"}`}>{v}</span>
          </div>
        ))}
      </div>
    ),
  },
];

const GATES = [
  { t: "Policy", b: "Generated code is checked before it runs: import allowlist, no eval, exec or locals.", svg: <path d="M40 10 64 20v18c0 16-10 26-24 32-14-6-24-16-24-32V20z" /> },
  { t: "Import", b: "The assembled MCP server must import cleanly inside the container.", svg: <><rect x="14" y="22" width="52" height="40" rx="6" /><path d="M14 34h52" /></> },
  { t: "Upstream tests", b: "The library's own test suite runs against the pinned checkout and must still pass.", svg: <><path d="M20 42l12 12 28-28" /><circle cx="40" cy="40" r="30" /></> },
  { t: "Input robustness", b: "Spaces, lowercase, separators and junk: tools must answer, not crash.", svg: <><path d="M12 40c8-14 16-14 24 0s16 14 24 0 8-14 8-14" /></> },
  { t: "MCP smoke", b: "Every tool is listed and called over the real MCP protocol.", svg: <><circle cx="24" cy="40" r="10" /><circle cx="56" cy="40" r="10" /><path d="M34 40h12" /></> },
  { t: "Differential", b: "Tool answers are compared with the library called directly. This gate caught a silent wrong-algorithm bug.", svg: <><rect x="10" y="24" width="26" height="32" rx="4" /><rect x="44" y="24" width="26" height="32" rx="4" /><path d="M36 40h8" /></> },
];

const SUITES = [
  { name: "Calendar arithmetic", repo: "python-dateutil", what: "Differences between dates, relative deltas, recurrences", alone: 11, with: 24, total: 24 },
  { name: "Unit conversion", repo: "pint", what: "Speeds, energies, pressures and compound units", alone: 22, with: 29, total: 30 },
  { name: "IBAN and Luhn checks", repo: "python-stdnum", what: "IBAN validity, IBAN check digits, Luhn", alone: 6, with: 18, total: 18 },
  { name: "Calendars and phone numbers", repo: "hijridate · pyluach · phonenumbers", what: "Hijri dates, Jewish holidays, phone validity and E.164", alone: 10, with: 30, total: 30 },
];

function SuiteBars({ s }: { s: (typeof SUITES)[number] }) {
  const bar = (v: number, cls: string, label: string) => (
    <div>
      <div className="flex items-baseline justify-between text-[12px]">
        <span className="text-body">{label}</span>
        <span className="font-mono tabular-nums text-ink">{v}/{s.total}</span>
      </div>
      <div className="mt-1.5 h-2.5 rounded-full bg-panel-2">
        <div className={`grow-on-reveal h-2.5 rounded-full ${cls}`} style={{ width: `${Math.max(1.5, (v / s.total) * 100)}%` }} />
      </div>
    </div>
  );
  return (
    <div className="flex h-full flex-col rounded-[24px] border border-line bg-canvas p-6">
      <p className="text-[13px] text-muted">{s.repo}</p>
      <p className="mt-1 text-[19px] font-medium tracking-[-0.02em]">{s.name}</p>
      <p className="mt-1 text-[13px] leading-relaxed text-body">{s.what}</p>
      <p className="mt-6 text-[56px] font-medium leading-none tracking-[-0.04em]">
        <CountUp to={Math.round((s.with / s.total) * 100)} /><span className="text-[28px] text-muted">%</span>
      </p>
      <p className="mt-1 text-[12px] text-muted">correct with compiled skills</p>
      <div className="mt-auto space-y-3 pt-6">
        {bar(s.alone, "bg-line-strong", "Model alone")}
        {bar(s.with, "bg-clay", "Model + Zyven skills")}
      </div>
    </div>
  );
}

export default function Landing() {
  return (
    <SiteShell>
      {/* ---------------- hero ---------------- */}
      <section className="relative mx-auto max-w-[1240px] px-5 pb-14 pt-16 text-center sm:px-8 sm:pt-24">
        <p className="hero-word mx-auto mb-7 inline-flex items-center gap-2 rounded-full border border-line bg-canvas/70 py-1 pl-1 pr-3.5 text-[12.5px] font-medium text-body shadow-[0_1px_2px_rgba(27,25,21,0.05)]">
          <span className="rounded-full bg-ink px-2 py-0.5 text-[11px] text-white">New</span>
          Verify any MCP server, no account needed
        </p>
        <HeroTitle />
        <p className="hero-word mx-auto mt-7 max-w-[600px] text-[17px] leading-relaxed text-body sm:text-[18px]" style={{ animationDelay: "420ms" }}>
          Any well-tested Python library can become a tool your agent trusts: calculus, graph search, parsers, calendars,
          standards. Zyven compiles it into MCP tools, proves each one in a locked-down sandbox, and checks the servers you did not build.
        </p>
        <div className="hero-word mt-8 flex flex-wrap justify-center gap-3" style={{ animationDelay: "500ms" }}>
          <Link href="/app/" className="group inline-flex h-12 items-center gap-2 rounded-full bg-ink px-6 text-[15px] font-medium text-white transition-[background,transform] hover:-translate-y-px hover:bg-ink-soft">
            Open the board <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
          </Link>
          <a href={GITHUB} target="_blank" rel="noreferrer" className="group inline-flex h-12 items-center gap-1.5 rounded-full border border-line-strong bg-canvas/60 px-6 text-[15px] font-medium text-ink transition-[background,transform] hover:-translate-y-px hover:bg-canvas">
            Read the code <ArrowUpRight className="h-4 w-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
          </a>
        </div>
        <div className="hero-word mx-auto flex justify-center" style={{ animationDelay: "580ms" }}><CopyCommand /></div>
      </section>

      {/* ---------------- product showcase ---------------- */}
      <section id="product" className="mx-auto max-w-[1240px] scroll-mt-20 px-3 sm:px-8">
        <Reveal delay={200}>
          <Showcase />
        </Reveal>
      </section>

      {/* ---------------- ask anything ---------------- */}
      <section className="pt-32">
        <Reveal className="mx-auto max-w-[1240px] px-5 text-center sm:px-8">
          <p className="text-[15px] text-muted">Ask the agent anything exact</p>
          <div className="mx-auto mt-5 flex min-h-[64px] max-w-[760px] items-center gap-3 rounded-full border border-line-strong bg-canvas px-6 py-4 text-left text-[17px] font-medium tracking-[-0.01em] shadow-[0_18px_50px_-34px_rgba(60,30,10,0.45)] sm:text-[20px]">
            <Search className="h-5 w-5 shrink-0 text-muted" /><TypedQuestion />
          </div>
          <p className="mt-4 text-[14px] text-body">It answers with a verified skill, compiled from the library that gets it right.</p>
        </Reveal>
        <div className="mt-10"><SkillMarquee /></div>
      </section>

      {/* ---------------- scroll-lit statement ---------------- */}
      <section className="mx-auto max-w-[1240px] px-5 pb-28 sm:px-8">
        <ScrollLit className="max-w-[980px] text-[28px] font-medium leading-[1.25] tracking-[-0.03em] sm:text-[44px]"
          text="Your agent guesses. Open-source code knows, from calculus to shortest paths to calendars. Zyven turns that code into tools, and proves each one before your agent trusts it." />
      </section>

      {/* ---------------- agent conversation ---------------- */}
      <section className="mx-auto max-w-[1240px] px-5 pb-28 sm:px-8">
        <div className="grid items-center gap-10 lg:grid-cols-[0.9fr_1.1fr]">
          <Reveal>
            <p className="text-[15px] text-muted">In the middle of a task</p>
            <h2 className="mt-2 text-[36px] font-medium leading-[1.08] tracking-[-0.03em] sm:text-[48px]">It notices the gap, asks, and answers.</h2>
            <p className="mt-4 max-w-md text-[16px] leading-relaxed text-body">
              When the agent lacks a capability it proposes a pinned repository and waits for you. Once approved, the tool is compiled,
              proven in the sandbox and hot-loaded, and the answer comes from the library itself.
            </p>
          </Reveal>
          <Reveal delay={100}>
            <div className="art grain art-breathe art-sage relative overflow-hidden rounded-[28px] p-5 sm:p-10">
              <Stars seed="chat" count={10} />
              <StreamingChat />
            </div>
          </Reveal>
        </div>
      </section>

      {/* ---------------- how it works ---------------- */}
      <section id="how" className="scroll-mt-16 border-y border-line bg-canvas">
        <div className="mx-auto max-w-[1240px] px-5 py-28 sm:px-8">
          <Reveal>
            <p className="text-[15px] text-muted">How it works</p>
            <h2 className="mt-2 max-w-3xl text-[36px] font-medium leading-[1.08] tracking-[-0.03em] sm:text-[52px]">From a repository to a tool you can trust.</h2>
          </Reveal>
          <div className="mt-20 space-y-28">
            {ROWS.map((row, i) => (
              <div key={row.n} id={row.id} className={`grid items-center gap-10 lg:grid-cols-2 lg:gap-20 ${i % 2 ? "lg:[&>*:first-child]:order-2" : ""}`}>
                <Reveal>
                  <div className="grain art-breathe relative overflow-hidden rounded-[28px] bg-cover bg-center px-6 py-14 sm:px-12" style={{ backgroundImage: `url(${row.art})` }}>
                    <Stars seed={row.id} count={7} />
                    <div className="relative mx-auto max-w-md">{row.vis}</div>
                  </div>
                </Reveal>
                <Reveal delay={120}>
                  <p className="font-mono text-[13px] text-muted">{row.n}</p>
                  <h3 className="mt-3 text-[28px] font-medium leading-tight tracking-[-0.025em] sm:text-[34px]">{row.t}</h3>
                  <p className="mt-4 max-w-lg text-[16px] leading-relaxed text-body">{row.b}</p>
                </Reveal>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------- gates ---------------- */}
      <section id="gates" className="relative scroll-mt-16 overflow-hidden bg-ink text-white">
        <div className="mx-auto grid max-w-[1240px] gap-12 px-5 py-28 sm:px-8 lg:grid-cols-[0.9fr_1.3fr]">
          <Reveal>
            <p className="text-[15px] text-white/50">Six sandbox gates</p>
            <h2 className="mt-2 text-[36px] font-medium leading-[1.08] tracking-[-0.03em] sm:text-[52px]">The model writes it. The sandbox proves it.</h2>
            <p className="mt-5 max-w-md text-[16px] leading-relaxed text-white/60">
              Every gate runs in Docker with no network, a non-root user, a read-only filesystem and every capability dropped. A skill is verified
              only for the gates it actually passed. In a mutation test, the gates caught 90% of deliberately planted bugs.
            </p>
            <div className="mt-8 rounded-[20px] border border-white/10 bg-canvas/[0.04] p-5">
              <p className="text-[12px] font-medium uppercase tracking-[0.08em] text-clay">Caught in development</p>
              <p className="mt-2 text-[14px] leading-relaxed text-white/70">
                A generated &ldquo;Luhn&rdquo; tool silently ran a different checksum. Every other gate passed. The differential gate disagreed with
                the library on 3 of 8 cases, and the build now scopes imports per tool.
              </p>
            </div>
          </Reveal>
          <div className="grid gap-4 sm:grid-cols-2">
            {GATES.map((c, i) => (
              <Reveal key={c.t} delay={i * 70}>
                <div className="h-full rounded-[24px] border border-white/10 bg-canvas/[0.03] p-6 transition-colors hover:bg-canvas/[0.06]">
                  <div className="flex items-start justify-between">
                    <svg viewBox="0 0 80 80" className="draw h-12 w-12 fill-none stroke-white/70" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">{c.svg}</svg>
                    <span className="font-mono text-[12px] text-white/35">0{i + 1}</span>
                  </div>
                  <p className="mt-6 text-[17px] font-medium">{c.t}</p>
                  <p className="mt-2 text-[14px] leading-relaxed text-white/55">{c.b}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------- results ---------------- */}
      <section id="results" className="mx-auto max-w-[1240px] scroll-mt-16 px-5 py-28 sm:px-8">
        <Reveal>
          <p className="text-[15px] text-muted">Measured, not claimed</p>
          <h2 className="mt-2 max-w-3xl text-[36px] font-medium leading-[1.08] tracking-[-0.03em] sm:text-[52px]">
            Same model, same budget. <span className="text-muted">The only difference is the tools.</span>
          </h2>
          <p className="mt-5 max-w-2xl text-[15px] leading-relaxed text-body">
            Gemma 4 E4B, a 4-billion-parameter open model on one free GPU, with the same questions and budget in both runs. Ground truth
            comes from each library itself; raw records are in the repository.
          </p>
        </Reveal>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {SUITES.map((s, i) => (
            <Reveal key={s.name} delay={i * 100} className="h-full">
              <SuiteBars s={s} />
            </Reveal>
          ))}
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            [<><CountUp to={101} /><span className="text-muted">/102</span></>, "answers right with verified skills (49 alone)"],
            [<>3<span className="text-muted">/3</span></>, "published MCP tool-poisoning attacks caught"],
            [<>0</>, "false alarms on the 7 official MCP servers, every tool called"],
            [<>21<span className="text-muted">/22</span></>, "popular community MCP servers pass"],
          ].map(([v, l], i) => (
            <Reveal key={i} delay={i * 60} className="h-full">
              <div className="h-full rounded-[20px] border border-line bg-canvas p-5 transition-transform duration-300 hover:-translate-y-1">
                <p className="text-[32px] font-medium leading-none tracking-[-0.03em] tabular-nums">{v}</p>
                <p className="mt-2 text-[13px] leading-snug text-body">{l as string}</p>
              </div>
            </Reveal>
          ))}
        </div>      </section>

      {/* ---------------- faq ---------------- */}
      <section id="faq" className="mx-auto grid max-w-[1240px] scroll-mt-20 gap-10 px-5 pb-28 sm:px-8 lg:grid-cols-[0.8fr_1.2fr]">
        <Reveal>
          <h2 className="text-[36px] font-medium leading-[1.08] tracking-[-0.03em] sm:text-[48px]">Questions people ask first</h2>
        </Reveal>
        <Reveal delay={100}>
          <Faq />
        </Reveal>
      </section>

      {/* ---------------- final cta ---------------- */}
      <section className="mx-auto max-w-[1240px] px-5 pb-28 sm:px-8">
        <Reveal>
          <div className="relative overflow-hidden rounded-[36px] bg-cream px-6 py-20 text-center sm:py-28">
            <div aria-hidden className="pointer-events-none absolute inset-0 animate-[drift_12s_ease-in-out_infinite] bg-[url(/art/orb.webp)] bg-[length:auto_150%] bg-center bg-no-repeat" />
            <Stars seed="cta" count={16} />
            <div className="relative">
              <h2 className="mx-auto max-w-3xl text-[40px] font-medium leading-[1.04] tracking-[-0.035em] sm:text-[64px]">Give your agent a repository. Get back a tool it can trust.</h2>
              <div className="mt-9 flex flex-wrap justify-center gap-3">
                <Link href="/app/" className="inline-flex h-12 items-center gap-2 rounded-full bg-ink px-6 text-[15px] font-medium text-white hover:bg-ink-soft">
                  Open the board <ArrowRight className="h-4 w-4" />
                </Link>
                <a href={GITHUB} target="_blank" rel="noreferrer" className="inline-flex h-12 items-center rounded-full bg-canvas/80 px-6 text-[15px] font-medium text-ink backdrop-blur hover:bg-canvas">
                  Star on GitHub
                </a>
              </div>
            </div>
          </div>
        </Reveal>
      </section>
    </SiteShell>
  );
}
