import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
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
});
