import { FolderKanban, Menu, Moon, Settings, ShieldCheck, Sun, X } from "lucide-react";
import * as React from "react";
import { Link, NavLink } from "react-router-dom";
import { SystemStatusBanner } from "@/components/common/SystemStatusBanner";
import { ThemeContext } from "@/context/useTheme";
import { cn } from "@/lib/utils";
import type { HealthResponse } from "@/types/api";

interface AppShellProps {
  health: HealthResponse | null;
  children: React.ReactNode;
}

function BrandMark() {
  return (
    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/80 text-primary-foreground shadow-[inset_0_1px_0_rgba(255,255,255,0.38),0_4px_12px_-3px_hsl(var(--primary)/0.45)]">
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="4" y="4" width="16" height="16" rx="3.5" stroke="currentColor" strokeWidth="1.9" />
        <path
          d="M8.5 9.5H15.5M8.5 13H13M8.5 16.5H11"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
        />
        <circle cx="16" cy="15.5" r="1.75" fill="currentColor" />
      </svg>
    </span>
  );
}

function AppearanceToggle({
  isDark,
  onToggle,
  compact = false,
}: {
  isDark: boolean;
  onToggle: () => void;
  compact?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-pressed={isDark}
      aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
      className={cn(
        "glass-subtle group relative inline-flex items-center gap-2 rounded-full border border-border/80 text-xs font-medium text-foreground transition-[transform,background-color,border-color] duration-200 ease-apple-spring hover:bg-white/80 active:scale-[0.97] dark:hover:bg-white/10 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/25",
        compact ? "h-8 px-2.5" : "h-9 px-3"
      )}
    >
      <span
        aria-hidden="true"
        className="relative flex h-5 w-9 items-center rounded-full bg-slate-900/10 p-0.5 transition-colors duration-300 dark:bg-white/15"
      >
        <span
          className={cn(
            "flex h-4 w-4 items-center justify-center rounded-full bg-white shadow-[0_1px_3px_rgba(15,23,42,0.28)] transition-transform duration-300 ease-apple-spring dark:bg-slate-900",
            isDark ? "translate-x-4" : "translate-x-0"
          )}
        >
          {isDark ? (
            <Moon className="h-2.5 w-2.5 text-primary" />
          ) : (
            <Sun className="h-2.5 w-2.5 text-amber-500" />
          )}
        </span>
      </span>
      <span className="pr-0.5">{compact ? (isDark ? "Light" : "Dark") : isDark ? "Light Mode" : "Dark Mode"}</span>
    </button>
  );
}

export function AppShell({ health, children }: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const themeCtx = React.useContext(ThemeContext);
  const isDark = themeCtx?.theme === "dark";

  const navItems = [
    { to: "/", label: "Projects", icon: FolderKanban },
    { to: "/settings", label: "Settings & AI", icon: Settings },
  ];

  return (
    <div className="relative flex min-h-[100dvh] bg-background text-foreground">
      {/* Fixed optical ambient backdrop for Liquid Glass translucency without scroll repaint */}
      <div aria-hidden="true" className="apple-ambient-canvas pointer-events-none fixed inset-0 z-0" />

      {/* Desktop macOS-Style Floating Vibrancy Sidebar */}
      <aside className="relative z-10 hidden w-72 shrink-0 p-4 pr-0 md:flex">
        <div className="glass-surface sticky top-4 flex h-[calc(100dvh-2rem)] w-full flex-col justify-between rounded-[28px] p-4">
          <div className="space-y-5">
            <div className="flex items-center justify-between px-2 pt-1">
              <Link
                to="/"
                className="flex items-center gap-3 font-display text-base font-semibold tracking-tight text-foreground transition-opacity hover:opacity-85"
              >
                <BrandMark />
                <span>Resume Optimizer</span>
              </Link>
            </div>

            <nav className="space-y-1.5" aria-label="Primary">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) =>
                      cn(
                        "group relative flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium transition-[transform,background-color,color,box-shadow] duration-200 ease-apple-spring active:scale-[0.985]",
                        isActive
                          ? "bg-primary/[0.12] text-primary shadow-[inset_0_1px_0_rgba(255,255,255,0.65)] dark:bg-primary/20 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]"
                          : "text-muted-foreground hover:bg-white/60 hover:text-foreground dark:hover:bg-white/[0.06]"
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0 transition-transform duration-200 ease-apple-spring group-hover:scale-105" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </nav>
          </div>

          <div className="glass-subtle rounded-2xl p-3.5 text-xs text-muted-foreground">
            <div className="flex items-center gap-2 font-medium text-foreground">
              <ShieldCheck className="h-4 w-4 shrink-0 text-primary" />
              <span>Local-First Privacy</span>
            </div>
            <p className="mt-1.5 leading-relaxed">
              Source files remain on disk; extracted text routes to Gemini only on explicit confirmation.
            </p>
          </div>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        {/* Desktop Floating Glass Utility Header */}
        <div className="sticky top-4 z-30 mx-auto hidden w-full max-w-[1400px] px-8 pt-4 md:block">
          <header className="glass-surface flex items-center justify-between rounded-full px-5 py-2.5">
            <div className="flex items-center gap-2.5 pl-1">
              <span className="h-2 w-2 rounded-full bg-emerald-500/80 shadow-[0_0_0_3px_rgba(16,185,129,0.18)] motion-safe:animate-soft-pulse" />
              <p className="text-xs font-medium text-muted-foreground">
                Resume Optimization Studio
              </p>
            </div>
            {themeCtx ? (
              <AppearanceToggle isDark={isDark} onToggle={themeCtx.toggleTheme} />
            ) : null}
          </header>
        </div>

        {/* Mobile Floating Glass Header */}
        <header className="glass-surface pt-safe sticky top-0 z-30 flex min-h-[4rem] items-center justify-between rounded-b-2xl border-t-0 px-4 md:hidden">
          <Link
            to="/"
            className="flex min-w-0 items-center gap-2.5 font-display text-sm font-semibold tracking-tight text-foreground"
          >
            <BrandMark />
            <span className="truncate">Resume Optimizer</span>
          </Link>
          <div className="flex shrink-0 items-center gap-2">
            {themeCtx ? (
              <AppearanceToggle isDark={isDark} onToggle={themeCtx.toggleTheme} compact />
            ) : null}
            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-label="Toggle navigation"
              aria-expanded={mobileMenuOpen}
              className="glass-subtle flex h-10 w-10 items-center justify-center rounded-full text-muted-foreground transition-transform duration-150 ease-apple-spring hover:text-foreground active:scale-95"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </header>

        {mobileMenuOpen ? (
          <nav
            className="glass-elevated mx-3 mt-2 rounded-2xl p-3 motion-safe:animate-glass-drawer md:hidden"
            aria-label="Mobile navigation"
          >
            <div className="flex flex-col gap-1">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={() => setMobileMenuOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "flex min-h-[44px] items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors",
                        isActive ? "bg-primary/15 text-primary" : "text-muted-foreground hover:text-foreground"
                      )
                    }
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </NavLink>
                );
              })}
            </div>
          </nav>
        ) : null}

        <SystemStatusBanner health={health} />

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 pb-24 pt-5 sm:py-7 md:px-8 md:pb-8">
          {children}
        </main>

        {/* Smartphone Floating Liquid Glass Bottom Tab Bar */}
        <nav
          aria-label="Mobile bottom navigation"
          className="bottom-safe fixed inset-x-3 z-40 md:hidden"
        >
          <div className="glass-elevated mx-auto grid max-w-md grid-cols-2 gap-1.5 rounded-full p-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  className={({ isActive }) =>
                    cn(
                      "flex min-h-[44px] items-center justify-center gap-2 rounded-full px-3 py-2 text-xs font-semibold transition-[transform,background-color,color,box-shadow] duration-200 ease-apple-spring active:scale-[0.97]",
                      isActive
                        ? "bg-primary text-primary-foreground shadow-[inset_0_1px_0_rgba(255,255,255,0.28),0_4px_12px_-4px_hsl(var(--primary)/0.5)]"
                        : "text-muted-foreground hover:text-foreground"
                    )
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </div>
        </nav>
      </div>
    </div>
  );
}
