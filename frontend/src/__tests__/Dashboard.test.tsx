import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError, apiClient } from "@/lib/api";
import { Dashboard } from "@/pages/Dashboard";
import type { Project } from "@/types/api";

const sampleProject: Project = {
  id: "proj-1",
  title: "Principal Engineer Resume",
  target_role: "Principal Engineer",
  target_seniority: "Principal",
  current_stage: "created",
  is_analysis_stale: false,
  is_score_stale: false,
  privacy_acknowledged_at: null,
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

describe("Dashboard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders projects, creates a new project, and deletes with confirmation", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "listProjects").mockResolvedValue({ projects: [sampleProject], total: 1 });
    vi.spyOn(apiClient, "createProject").mockResolvedValue({
      ...sampleProject,
      id: "proj-2",
      title: "Staff Backend Resume",
    });
    vi.spyOn(apiClient, "deleteProject").mockResolvedValue(undefined);

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>
    );

    expect(await screen.findByText("Principal Engineer Resume")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /new project/i }));
    await user.type(screen.getByLabelText(/project title/i), "Staff Backend Resume");
    await user.click(screen.getByRole("button", { name: /create project/i }));

    expect(await screen.findByText("Staff Backend Resume")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete Staff Backend Resume" }));
    await user.click(screen.getByRole("button", { name: /delete permanently/i }));

    await waitFor(() => {
      expect(screen.queryByText("Staff Backend Resume")).not.toBeInTheDocument();
    });
  });

  it("displays retryable error banner when loading fails", async () => {
    const user = userEvent.setup();
    const spy = vi
      .spyOn(apiClient, "listProjects")
      .mockRejectedValueOnce(
        new ApiClientError(
          { code: "NETWORK_ERROR", message: "Backend unreachable", retryable: true, details: {} },
          0
        )
      )
      .mockResolvedValueOnce({ projects: [sampleProject], total: 1 });

    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>
    );

    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /retry/i }));

    expect(await screen.findByText("Principal Engineer Resume")).toBeInTheDocument();
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
