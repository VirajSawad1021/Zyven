"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Sparkles } from "lucide-react";
import { Stars } from "../motion";
import { artFor } from "../ui";

const reducedMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Calls back once the element is on screen (or straight away when the browser cannot tell). */
function useSeen<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setSeen(true); return; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } }, { threshold: 0.25 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, seen] as const;
}

/** The hero headline: each word rises into place in turn. */
export function HeroTitle() {
  const line = (words: (string | ReactNode)[], start: number) =>
    words.map((w, i) => typeof w === "string"
      ? <span key={i} className="hero-word inline-block" style={{ animationDelay: `${start + i * 70}ms` }}>{w}&nbsp;</span>
      : <span key={i} className="hidden sm:inline-block">{w}&nbsp;</span>);
  return (
    <h1 className="mx-auto max-w-[980px] text-[44px] font-medium leading-[1.04] tracking-[-0.045em] text-ink sm:text-[76px] lg:text-[88px]">
      {line(["Agents", "that", "compile"], 0)}
      <br className="hidden sm:block" />
      {line(["their", "own", "tools."], 210)}
    </h1>
  );
}

/** A paragraph that lights up word by word as it scrolls through the viewport. Readable in grey before it does. */
export function ScrollLit({ text, className = "" }: { text: string; className?: string }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const [lit, setLit] = useState<number | null>(null);  // null: everything ink (no script, reduced motion)
  const words = text.split(" ");
  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion()) return;
    let raf = 0;
    const on = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const r = el.getBoundingClientRect();
        const vh = window.innerHeight;
        const p = Math.min(1, Math.max(0, (vh * 0.85 - r.top) / (r.height + vh * 0.35)));
        setLit(Math.round(p * words.length));
      });
    };
    on();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, [words.length]);
  return (
    <p ref={ref} className={className}>
      {words.map((w, i) => (
        <span key={i} className={`transition-colors duration-300 ${lit === null || i < lit ? "text-ink" : "text-[#c9c3b8]"}`}>{w} </span>
      ))}
    </p>
  );
}

const QUESTIONS = [
  "Differentiate x³·sin(x) and simplify the result.",
  "Shortest path from A to D, if A–B is 1, B–D is 2 and A–D is 5?",
  "Solve x² − 5x + 6 = 0 exactly.",
  "How long is it from 1998-03-09 to 2052-01-31?",
  "Is GB82 WEST 1234 5698 7654 32 a valid IBAN?",
  "What is today's date in Bikram Sambat?",
  "When is Rosh Hashanah in 2031?",
];

/** Types one agent question after another; the text is complete at rest and for reduced motion. */
export function TypedQuestion() {
  const [q, setQ] = useState(0);
  const [n, setN] = useState<number | null>(null);  // null: whole question shown
  useEffect(() => {
    if (reducedMotion()) return;
    let t = 0;
    let i = 0;
    let qi = 0;
    const full = () => QUESTIONS[qi].length;
    const tick = () => {
      i += 1;
      setN(i);
      if (i < full()) { t = window.setTimeout(tick, 28 + Math.random() * 40); return; }
      t = window.setTimeout(() => { qi = (qi + 1) % QUESTIONS.length; i = 0; setQ(qi); setN(0); t = window.setTimeout(tick, 300); }, 2600);
    };
    t = window.setTimeout(() => { setN(0); tick(); }, 900);
    return () => window.clearTimeout(t);
  }, []);
  const text = QUESTIONS[q];
  return (
    <span>
      {n === null ? text : text.slice(0, n)}
      <span className="ml-0.5 inline-block h-[1.05em] w-[2px] translate-y-[0.18em] animate-[twinkle_1s_steps(2)_infinite] bg-ink" />
    </span>
  );
}

const SKILLS: [string, string, string][] = [
  ["Symbolic calculus", "sympy", "18/18"],
  ["Graph algorithms", "networkx", "22/22"],
  ["Equation solving", "sympy", "15/15"],
  ["Calendar arithmetic", "python-dateutil", "24/24"],
  ["Unit conversion", "pint", "30/30"],
  ["IBAN and Luhn checks", "python-stdnum", "18/18"],
  ["Hijri calendar", "hijridate", "verified"],
  ["Jewish holidays", "pyluach", "verified"],
  ["Phone numbers", "phonenumbers", "verified"],
  ["Nepali dates", "py-nepali", "verified"],
];

function SkillCard({ name, lib, score }: { name: string; lib: string; score: string }) {
  return (
    <div className="group w-[244px] shrink-0 overflow-hidden rounded-xl border border-line bg-canvas shadow-[0_10px_30px_-22px_rgba(27,25,21,0.45)] transition-transform duration-300 hover:-translate-y-1">
      <div className={`art grain relative h-[84px] overflow-hidden ${artFor(name)}`}>
        <div className={`art absolute inset-0 transition-transform duration-700 group-hover:scale-110 ${artFor(name)}`} />
        <Stars seed={name} count={4} />
        <span className="frost absolute bottom-2 left-2 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] font-medium text-good">
          <Check className="h-3 w-3" strokeWidth={2.5} />Verified
        </span>
      </div>
      <div className="px-3.5 py-3">
        <p className="text-[14px] font-semibold tracking-[-0.01em]">{name}</p>
        <p className="mt-0.5 flex items-center justify-between font-mono text-[11px] text-muted"><span>{lib}</span><span>{score}</span></p>
      </div>
    </div>
  );
}

/** An endless, hover-to-pause strip of verified skill cards. */
export function SkillMarquee() {
  return (
    <div className="mask-fade-x group/m overflow-hidden py-3">
      <div className="flex w-max gap-4 animate-marquee group-hover/m:[animation-play-state:paused]">
        {[...SKILLS, ...SKILLS].map(([n, l, s], i) => <SkillCard key={i} name={n} lib={l} score={s} />)}
      </div>
    </div>
  );
}

/** An agent conversation that streams its answer once it scrolls into view. */
export function StreamingChat() {
  const [ref, seen] = useSeen<HTMLDivElement>();
  const answer = "Rosh Hashanah 5792 begins at sundown on 17 September 2031 and ends at nightfall on 19 September.";
  const [n, setN] = useState<number | null>(null);
  const [step, setStep] = useState(3);  // 0 question, 1 gap, 2 tool call, 3 answer (all visible at rest)
  useEffect(() => {
    if (!seen || reducedMotion()) return;
    let t = 0;
    const stream = (i: number) => {
      if (document.hidden) { setN(null); return; }  // background tabs throttle timers: show the whole answer
      setN(i);
      if (i < answer.length) t = window.setTimeout(() => stream(i + 2), 22);
    };
    const steps: [number, () => void][] = [
      [0, () => { setStep(0); setN(0); }], [700, () => setStep(1)], [1000, () => setStep(2)], [1100, () => { setStep(3); stream(0); }],
    ];
    const next = (k: number) => {
      if (k >= steps.length) return;
      t = window.setTimeout(() => { steps[k][1](); next(k + 1); }, steps[k][0]);
    };
    next(0);
    return () => window.clearTimeout(t);
  }, [seen]);
  return (
    <div ref={ref} className="frost relative z-10 rounded-xl border border-white/60 p-4 shadow-[0_24px_60px_-30px_rgba(27,25,21,0.5)] sm:p-5">
      <div className="flex justify-end">
        <p className="max-w-[80%] rounded-2xl rounded-br-md bg-ink px-3.5 py-2 text-[13.5px] text-white">When is Rosh Hashanah in 2031?</p>
      </div>
      <div className={`mt-3 transition-all duration-500 ${step >= 1 ? "opacity-100" : "translate-y-1 opacity-0"}`}>
        <p className="inline-flex items-center gap-1.5 rounded-md border border-line bg-canvas px-2 py-1 text-[11.5px] text-body">
          <Sparkles className="h-3 w-3" />Capability gap: Jewish calendar. Found <span className="font-mono text-[11px]">pyluach</span>, approved.
        </p>
      </div>
      <div className={`mt-2 transition-all duration-500 ${step >= 2 ? "opacity-100" : "translate-y-1 opacity-0"}`}>
        <p className="inline-flex items-center gap-1.5 rounded-md bg-good-bg px-2 py-1 font-mono text-[11px] text-good">
          <Check className="h-3 w-3" strokeWidth={2.5} />jewish_holidays: 1 Tishrei 5792 = 2031-09-18
        </p>
      </div>
      <p className={`mt-3 min-h-[3em] text-[14px] leading-relaxed text-ink transition-opacity duration-300 ${step >= 3 ? "opacity-100" : "opacity-0"}`}>
        {n === null ? answer : answer.slice(0, n)}
      </p>
    </div>
  );
}
