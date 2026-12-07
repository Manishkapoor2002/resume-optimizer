import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/layout/AppShell";
import { Card, CardContent } from "@/components/ui/card";
import { SegmentedControl } from "@/components/ui/segmented-control";

describe("Apple Glasslight UI Primitives", () => {
  it("slides the segmented control indicator across options cleanly", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();

    const { container, rerender } = render(
      <SegmentedControl
        options={[
          { value: "one", label: "First" },
          { value: "two", label: "Second" },
          { value: "three", label: "Third" },
        ]}
        value="one"
        onChange={onChange}
        ariaLabel="Demo sections"
        asTabs
      />
    );

    const tabs = screen.getAllByRole("tab");
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(tabs[1]).toHaveAttribute("aria-selected", "false");

    const indicator = container.querySelector('[aria-hidden="true"]') as HTMLElement;
    expect(indicator.style.transform).toBe("translateX(0%)");

    await user.click(tabs[2]);
    expect(onChange).toHaveBeenCalledWith("three");

    rerender(
      <SegmentedControl
        options={[
          { value: "one", label: "First" },
          { value: "two", label: "Second" },
          { value: "three", label: "Third" },
        ]}
        value="three"
        onChange={onChange}
        ariaLabel="Demo sections"
        asTabs
      />
    );
    expect(indicator.style.transform).toBe("translateX(200%)");
  });

  it("updates optical glasslight CSS glint variables without state re-renders", () => {
    render(
      <Card interactive data-testid="glass-card">
        <CardContent>Glass panel</CardContent>
      </Card>
    );

    const card = screen.getByTestId("glass-card");
    vi.spyOn(card, "getBoundingClientRect").mockReturnValue({
      left: 100,
      top: 50,
      width: 300,
      height: 200,
      right: 400,
      bottom: 250,
      x: 100,
      y: 50,
      toJSON: () => ({}),
    });

    fireEvent.mouseMove(card, { clientX: 220, clientY: 110 });
    expect(card.style.getPropertyValue("--glint-x")).toBe("120px");
    expect(card.style.getPropertyValue("--glint-y")).toBe("60px");
  });

  it("renders desktop sidebar and smartphone bottom tab navigation in AppShell", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppShell health={null}>
          <div>Workspace body</div>
        </AppShell>
      </MemoryRouter>
    );

    expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Mobile bottom navigation" })).toBeInTheDocument();
    expect(screen.getByText("Workspace body")).toBeInTheDocument();
  });
});
