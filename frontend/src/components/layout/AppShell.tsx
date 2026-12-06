import { FolderKanban, Menu, Moon, Settings, Sun, X } from "lucide-react";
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
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="shrink-0 text-primary"
    >
      <rect x="3" y="3" width="18" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
      <path d="M8 9H16M8 13H13.5M8 17H11.5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
      <circle cx="16.5" cy="15.5" r="2" fill="currentColor" />
    </svg>
  );
}

export function AppShell({ health, children }: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const themeCtx = React.useContext(ThemeContext);

  const navItems = [
    { to: "/", label: "Projects", icon: FolderKanban },
    { to: "/settings", label: "Settings & AI", icon: Settings },
  ];

  return (
    <div className="flex min-h-[100dvh] bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-border/85 bg-card md:flex md:flex-col">
        <div className="flex h-16 items-center justify-between border-b border-border/80 px-5">
          <Link to="/" className="flex items-center gap-2.5 font-display text-base font-semibold tracking-tight text-foreground">
            <BrandMark />
            <span>Resume Optimizer</span>
          </Link>
        </div>

        <nav className="flex-1 space-y-1 p-4" aria-label="Primary">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  cn(
                    "relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-[background-color,color] duration-150",
                    isActive
                      ? "bg-primary/10 text-primary before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-primary"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="space-y-3 border-t border-border/80 p-4 text-xs text-muted-foreground">
          {themeCtx ? (
            <button
              type="button"
              onClick={themeCtx.toggleTheme}
              aria-label={themeCtx.theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="flex w-full items-center justify-between rounded-md border border-border/80 bg-background/70 px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-muted"
            >
              <span>Appearance</span>
              <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
                {themeCtx.theme === "dark" ? (
                  <>
                    <Moon className="h-3.5 w-3.5" /> Dark
                  </>
                ) : (
                  <>
                    <Sun className="h-3.5 w-3.5" /> Light
                  </>
                )}
              </span>
            </button>
          ) : null}
          <div>
            <p className="font-medium text-foreground">Local-First Architecture</p>
            <p className="mt-1 leading-relaxed">
              Source files remain on disk; extracted text routes to Gemini only on explicit confirmation.
            </p>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-border/80 bg-card px-4 md:hidden">
          <Link to="/" className="flex items-center gap-2 font-display font-semibold tracking-tight text-foreground">
            <BrandMark />
            <span>Resume Optimizer</span>
          </Link>
          <div className="flex items-center gap-1">
            {themeCtx ? (
              <button
                type="button"
                onClick={themeCtx.toggleTheme}
                aria-label={themeCtx.theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground"
              >
                {themeCtx.theme === "dark" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-label="Toggle navigation"
              className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </header>

        {mobileMenuOpen ? (
          <nav className="border-b bg-card p-3 md:hidden" aria-label="Mobile navigation">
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
                        "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium",
                        isActive ? "bg-primary/10 text-primary" : "text-muted-foreground"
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

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-8 md:px-8">{children}</main>
      </div>
    </div>
  );
}
