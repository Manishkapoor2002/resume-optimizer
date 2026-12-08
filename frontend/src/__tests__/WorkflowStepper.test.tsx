import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WorkflowStepper } from "@/components/projects/WorkflowStepper";

describe("WorkflowStepper", () => {
  it("renders all 5 unified phases and stale/draft indicators", () => {
    render(
      <WorkflowStepper
        currentStage="scored"
        isAnalysisStale={true}
        isScoreStale={false}
        hasDraftOnly={true}
      />
    );

    expect(screen.getByText("Resume")).toBeInTheDocument();
    expect(screen.getByText("Audit")).toBeInTheDocument();
    expect(screen.getByText("Tailor")).toBeInTheDocument();
    expect(screen.getByText("Rewrite")).toBeInTheDocument();
    expect(screen.getByText("Export")).toBeInTheDocument();
    expect(screen.getByText("Analysis Stale")).toBeInTheDocument();
    expect(screen.getByText("Draft Needs Approval")).toBeInTheDocument();
    expect(screen.queryByText("Score Stale")).not.toBeInTheDocument();
  });

  it("opens clicked workflow phases when interactive section navigation is enabled", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();

    render(
      <WorkflowStepper
        currentStage="analyzed"
        activeSection="audit"
        hasDocument={true}
        onSelectSection={onSelect}
      />
    );

    const auditBtn = screen.getByRole("button", { name: /Open Audit phase/i });
    expect(auditBtn).toHaveAttribute("aria-current", "step");

    await user.click(screen.getByRole("button", { name: /Open Tailor phase/i }));
    expect(onSelect).toHaveBeenCalledWith("tailor");
  });
});
