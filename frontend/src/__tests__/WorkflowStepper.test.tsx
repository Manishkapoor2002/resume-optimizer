import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WorkflowStepper } from "@/components/projects/WorkflowStepper";

describe("WorkflowStepper", () => {
  it("renders all stages and stale indicators", () => {
    render(
      <WorkflowStepper currentStage="scored" isAnalysisStale={true} isScoreStale={false} />
    );

    expect(screen.getByText("Project")).toBeInTheDocument();
    expect(screen.getByText("Upload")).toBeInTheDocument();
    expect(screen.getByText("Score")).toBeInTheDocument();
    expect(screen.getByText("Final Eval")).toBeInTheDocument();
    expect(screen.getByText("Analysis Stale")).toBeInTheDocument();
    expect(screen.queryByText("Score Stale")).not.toBeInTheDocument();
  });

  it("opens clicked workflow stages when interactive section navigation is enabled", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();

    render(
      <WorkflowStepper
        currentStage="analyzed"
        activeSection="analysis"
        hasDocument={true}
        onSelectSection={onSelect}
      />
    );

    const analyzeBtn = screen.getByRole("button", { name: /Open Analyze section/i });
    expect(analyzeBtn).toHaveAttribute("aria-current", "step");

    await user.click(screen.getByRole("button", { name: /Open Score section/i }));
    expect(onSelect).toHaveBeenCalledWith("scoring");
  });
});
