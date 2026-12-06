import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/layout/AppShell";
import { ThemeProvider } from "@/context/ThemeContext";

describe("Dark mode toggle", () => {
  const store = new Map<string, string>();

  beforeEach(() => {
    store.clear();
    document.documentElement.classList.remove("dark");
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => {
        store.set(key, value);
      },
      removeItem: (key: string) => {
        store.delete(key);
      },
      clear: () => {
        store.clear();
      },
    });
  });

  it("toggles dark mode class on documentElement and persists choice", async () => {
    const user = userEvent.setup();

    render(
      <ThemeProvider>
        <MemoryRouter>
          <AppShell health={null}>
            <div>Workspace Content</div>
          </AppShell>
        </MemoryRouter>
      </ThemeProvider>
    );

    const toggleButtons = screen.getAllByRole("button", { name: /switch to dark mode/i });
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(toggleButtons[0]).toHaveAttribute("aria-pressed", "false");

    await user.click(toggleButtons[0]);

    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(store.get("ro_theme_mode")).toBe("dark");

    const lightButtons = screen.getAllByRole("button", { name: /switch to light mode/i });
    expect(lightButtons[0]).toHaveAttribute("aria-pressed", "true");

    await user.click(lightButtons[0]);
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(store.get("ro_theme_mode")).toBe("light");
  });
});
