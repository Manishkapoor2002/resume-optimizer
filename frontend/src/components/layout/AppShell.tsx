import { FileText, FolderKanban, Menu, Settings, X } from "lucide-react";
import * as React from "react";
import { Link, NavLink } from "react-router-dom";
import { SystemStatusBanner } from "@/components/common/SystemStatusBanner";
import { cn } from "@/lib/utils";
import type { HealthResponse } from "@/types/api";

interface AppShellProps {
  health: HealthResponse | null;
  children: React.ReactNode;
}

export function AppShell({ health, children }: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);

  const navItems = [
    { to: "/", label: "Projects", icon: FolderKanban },
    { to: "/settings", label: "Settings & AI", icon: Settings },
  ];

  return (
    <div className="flex min-h-screen bg-background">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r bg-card md:flex md:flex-col">
        <div className="flex h-16 items-center gap-2.5 border-b px-6">
          <FileText className="h-5 w-5 text-primary" />
          <Link to="/" className="text-base font-bold tracking-tight text-foreground">
            Resume Optimizer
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
                    "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-accent hover:text-foreground"
                  )
                }
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>
        <div className="border-t p-4 text-xs text-muted-foreground">
          <p className="font-medium text-foreground">Local-First Platform</p>
          <p className="mt-1">
            Files stored locally; extracted text sent to Google Gemini API on demand.
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b bg-card px-4 md:hidden">
          <Link to="/" className="flex items-center gap-2 font-bold text-foreground">
            <FileText className="h-5 w-5 text-primary" />
            <span>Resume Optimizer</span>
          </Link>
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label="Toggle navigation"
            className="rounded-md p-2 text-muted-foreground hover:bg-accent"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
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
                        isActive ? "bg-primary text-primary-foreground" : "text-muted-foreground"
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

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
