"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowUpRight, BookOpen, ChartColumn, CornerDownLeft, LayoutGrid, Menu, Network, Plug, Rocket, Search, Sparkles, X,
} from "lucide-react";
import { Logo } from "./Logo";
import { useBoardData } from "../lib/board";

type BadgeKey = "approvals" | "skills";
type NavItem = { href: string; label: string; icon: typeof LayoutGrid; badge?: BadgeKey; hint: string };

const GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "Work",
    items: [
      { href: "/app/", label: "Tasks", icon: LayoutGrid, badge: "approvals", hint: "Give the agent work and approve new tools" },
      { href: "/app/control/", label: "Control", icon: Rocket, hint: "Assign work to coding agents and watch it run" },
      { href: "/app/connections/", label: "Connections", icon: Plug, hint: "Connected MCP servers and what they may do" },
    ],
  },
  {
    label: "Tools",
    items: [
      { href: "/app/skills/", label: "Skills", icon: Sparkles, badge: "skills", hint: "Verified tools the agent can call" },
      { href: "/app/catalog/", label: "Catalog", icon: BookOpen, hint: "Pinned open-source repositories" },
      { href: "/app/explore/", label: "Explorer", icon: Network, hint: "Look inside a repository before compiling it" },
    ],
  },
  {
    label: "Measure",
    items: [{ href: "/app/insights/", label: "Insights", icon: ChartColumn, hint: "What the skills saved, in numbers" }],
  },
];
const NAV = GROUPS.flatMap((g) => g.items);

const norm = (p: string) => (p.endsWith("/") ? p : `${p}/`);
const isActive = (href: string, path: string) => (href === "/app/" ? path === "/app/" : path.startsWith(href));

function useCounts(): Record<BadgeKey, number> {
  const { cards, skills } = useBoardData();
  return {
    approvals: cards.filter((c) => c.status === "NEEDS_APPROVAL").length,
    skills: skills.length,
  };
}

function Status() {
  const { conn } = useBoardData();
  const live = conn === "live";
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-muted">
      <span className={`h-1.5 w-1.5 rounded-full transition-colors ${live ? "bg-good" : "bg-warn"}`} />
      {live ? "Connected" : conn === "connecting" ? "Connecting" : "Reconnecting"}
    </span>
  );
}

/** The workspace pages as one pill bar; a white highlight slides to the active page. */
function TopNav({ path }: { path: string }) {
  const counts = useCounts();
  const navRef = useRef<HTMLElement>(null);
  const markRef = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const place = () => {
      const nav = navRef.current, mark = markRef.current;
      const link = nav?.querySelector<HTMLElement>('[aria-current="page"]');
      if (!nav || !mark) return;
      if (!link) { mark.style.opacity = "0"; return; }
      mark.style.width = `${link.offsetWidth}px`;
      mark.style.transform = `translateX(${link.offsetLeft}px)`;
      mark.style.opacity = "1";
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [path, counts.approvals, counts.skills]);
  return (
    <nav ref={navRef} aria-label="Workspace" className="relative hidden items-center gap-0.5 rounded-full border border-line bg-panel-2/70 p-1 lg:flex">
      <span ref={markRef} aria-hidden
        className="pointer-events-none absolute left-0 top-1 bottom-1 rounded-full bg-canvas opacity-0 shadow-[0_1px_3px_rgba(27,25,21,0.1)] transition-[transform,width,opacity] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]" />
      {NAV.map((it) => {
        const active = isActive(it.href, path);
        const n = it.badge ? counts[it.badge] : 0;
        return (
          <Link key={it.href} href={it.href} title={it.hint} aria-current={active ? "page" : undefined}
            className={`group relative z-10 flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium transition-colors duration-150 ${
              active ? "text-ink" : "text-body hover:text-ink"}`}>
            <it.icon className={`h-[15px] w-[15px] shrink-0 transition-colors ${active ? "text-ink" : "text-muted group-hover:text-body"}`} strokeWidth={1.75} />
            {it.label}
            {n > 0 && (
              <span className={`flex h-[17px] min-w-[17px] items-center justify-center rounded-full px-1 text-[10px] font-semibold tabular-nums ${
                it.badge === "approvals" ? "bg-ink text-white" : "bg-canvas text-muted"}`}>{n}</span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

/** Below lg: the same pages as a dropdown sheet under the header, grouped. */
function MobileMenu({ path, onNavigate }: { path: string; onNavigate: () => void }) {
  const counts = useCounts();
  return (
    <nav aria-label="Workspace" className="animate-fade-in border-t border-line bg-canvas px-3 pb-4 pt-2 lg:hidden">
      {GROUPS.map((g) => (
        <div key={g.label} className="mt-2">
          <p className="mb-1 px-3 text-[11px] font-medium text-muted">{g.label}</p>
          {g.items.map((it) => {
            const active = isActive(it.href, path);
            const n = it.badge ? counts[it.badge] : 0;
            return (
              <Link key={it.href} href={it.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
                className={`flex h-10 items-center gap-2.5 rounded-lg px-3 text-[14px] font-medium ${active ? "bg-panel-2 text-ink" : "text-body hover:bg-panel-2/60"}`}>
                <it.icon className="h-4 w-4 text-muted" strokeWidth={1.75} /> {it.label}
                {n > 0 && <span className="ml-auto text-[12px] tabular-nums text-muted">{n}</span>}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

type Command = { id: string; label: string; hint: string; group: string; icon: typeof LayoutGrid; run: () => void };

/** Ctrl K: jump to a page or a skill. Arrow keys move, Enter opens, Esc closes; focus returns to the opener. */
function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const { skills } = useBoardData();
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const listRef = useRef<HTMLDivElement>(null);

  const commands = useMemo<Command[]>(() => {
    const go = (href: string) => () => { router.push(href); onClose(); };
    return [
      ...NAV.map((n) => ({ id: n.href, label: n.label, hint: n.hint, group: "Pages", icon: n.icon, run: go(n.href) })),
      ...skills.slice(0, 40).map((s) => ({
        id: `skill:${s.name}`, label: s.title || s.name, hint: s.name, group: "Skills", icon: Sparkles, run: go("/app/skills/"),
      })),
    ];
  }, [router, onClose, skills]);

  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? commands.filter((c) => `${c.label} ${c.hint}`.toLowerCase().includes(t)) : commands;
  }, [commands, q]);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, shown.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); shown[sel]?.run(); }
    else if (e.key === "Escape") { e.preventDefault(); onClose(); }
  };

  useEffect(() => {
    listRef.current?.querySelector(`[data-i="${sel}"]`)?.scrollIntoView({ block: "nearest" });
  }, [sel]);

  if (!open) return null;
  let last = "";
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[12vh]" onKeyDown={onKey}>
      <div className="absolute inset-0 animate-fade-in bg-ink/20" onClick={onClose} aria-hidden />
      <div role="dialog" aria-modal="true" aria-label="Search or jump to"
        className="relative w-full max-w-[560px] animate-rise overflow-hidden rounded-xl border border-line bg-canvas shadow-[0_24px_64px_-16px_rgba(27,25,21,0.28),0_4px_16px_rgba(27,25,21,0.08)]">
        <div className="flex h-12 items-center gap-2.5 border-b border-line px-4">
          <Search className="h-4 w-4 text-muted" />
          <input
            autoFocus value={q} onChange={(e) => { setQ(e.target.value); setSel(0); }}
            placeholder="Search pages and skills"
            className="h-full flex-1 bg-transparent text-[14px] text-ink outline-none placeholder:text-muted"
            aria-label="Search pages and skills"
          />
          <kbd className="kbd">Esc</kbd>
        </div>
        <div ref={listRef} className="scroll-quiet max-h-[360px] overflow-y-auto p-1.5" role="listbox">
          {shown.length === 0 && <p className="px-3 py-8 text-center text-[13px] text-muted">Nothing matches &ldquo;{q}&rdquo;.</p>}
          {shown.map((c, i) => {
            const head = c.group !== last ? c.group : null;
            last = c.group;
            return (
              <div key={c.id}>
                {head && <p className="px-2.5 pb-1 pt-2.5 text-[11px] font-medium text-muted">{head}</p>}
                <button
                  data-i={i} role="option" aria-selected={i === sel}
                  onMouseMove={() => setSel(i)} onClick={c.run}
                  className={`flex min-h-9 w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left transition-colors ${i === sel ? "bg-accent-soft" : ""}`}
                >
                  <c.icon className="h-4 w-4 shrink-0 text-muted" strokeWidth={1.75} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] font-medium text-ink">{c.label}</span>
                    <span className="block truncate text-[11.5px] text-muted">{c.hint}</span>
                  </span>
                  {i === sel && <CornerDownLeft className="h-3.5 w-3.5 text-muted" />}
                </button>
              </div>
            );
          })}
        </div>
        <div className="flex items-center gap-3 border-t border-line bg-panel px-4 py-2 text-[11.5px] text-muted">
          <span className="flex items-center gap-1"><kbd className="kbd">↑</kbd><kbd className="kbd">↓</kbd> move</span>
          <span className="flex items-center gap-1"><kbd className="kbd">Enter</kbd> open</span>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** The app frame: a sticky header with the logo, one pill navigation and search; the page below on warm paper. */
export function Shell({ children }: { children: ReactNode }) {
  const path = norm(usePathname() ?? "/app/");
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const [scrolled, setScrolled] = useState(false);
  const wide = path.startsWith("/app/explore");

  const openPalette = () => {
    opener.current = document.activeElement as HTMLElement | null;
    setDrawer(false);
    setPalette(true);
  };
  const closePalette = () => {
    setPalette(false);
    opener.current?.focus?.();
  };

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 4);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        opener.current = document.activeElement as HTMLElement | null;
        setPalette((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="min-h-screen bg-canvas">
      <header className={`sticky top-0 z-30 border-b transition-[background,border-color] duration-200 ${
        scrolled || drawer ? "border-line bg-canvas/90 backdrop-blur-md" : "border-transparent bg-canvas"}`}>
        <div className={`mx-auto flex h-16 items-center gap-3 px-4 sm:px-8 ${wide ? "max-w-[1320px]" : "max-w-[1240px]"}`}>
          <Logo href="/" />
          <div className="flex flex-1 justify-center"><TopNav path={path} /></div>
          <button onClick={openPalette} aria-label="Search or jump to"
            className="flex h-8 items-center gap-2 rounded-full border border-line px-3 text-[12.5px] text-muted transition-colors hover:border-line-strong hover:text-ink">
            <Search className="h-3.5 w-3.5" />
            <span className="hidden items-center gap-0.5 xl:flex"><kbd className="kbd">Ctrl</kbd><kbd className="kbd">K</kbd></span>
          </button>
          <span className="hidden xl:inline-flex"><Status /></span>
          <a href="https://github.com/VirajSawad1021/Zyven" target="_blank" rel="noreferrer"
            className="hidden items-center gap-0.5 rounded-full px-2 py-1 text-[12.5px] text-muted transition-colors hover:bg-panel-2 hover:text-ink xl:inline-flex">
            GitHub <ArrowUpRight className="h-3 w-3" />
          </a>
          <button onClick={() => setDrawer((o) => !o)} aria-label={drawer ? "Close menu" : "Open menu"} aria-expanded={drawer}
            className="rounded-full p-2 text-body hover:bg-panel-2 hover:text-ink lg:hidden">
            {drawer ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
        {drawer && <MobileMenu path={path} onNavigate={() => setDrawer(false)} />}
      </header>

      <main key={path} className={`mx-auto px-4 pb-20 pt-8 sm:px-8 sm:pt-10 ${wide ? "max-w-[1320px]" : "max-w-[1120px]"}`}>
        <div className="page-in">{children}</div>
      </main>

      <CommandPalette open={palette} onClose={closePalette} />
    </div>
  );
}
