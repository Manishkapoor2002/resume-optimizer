import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError, apiClient } from "@/lib/api";
import { Settings } from "@/pages/Settings";
import type { HealthResponse } from "@/types/api";

const sampleHealth: HealthResponse = {
  status: "ok",
  app_name: "Resume Optimizer",
  app_version: "0.1.0",
  database_connected: true,
  foreign_keys_enabled: true,
  openrouter: {
    api_key_configured: true,
    base_url: "https://openrouter.ai/api/v1",
    default_model: "openai/gpt-4o-mini",
    task_models: { analysis: "openai/gpt-4o-mini" },
  },
  capabilities: {
    tesseract_available: false,
    weasyprint_available: true,
    spacy_model_loaded: false,
  },
};

describe("Settings", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders model registry and tests OpenRouter connection", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      api_key_configured: true,
      base_url: "https://openrouter.ai/api/v1",
      default_model: "openai/gpt-4o-mini",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [
        {
          task: "analysis",
          model: "anthropic/claude-3.5-sonnet",
          is_override: true,
          temperature: 0.1,
        },
      ],
    });
    vi.spyOn(apiClient, "testOpenRouter").mockResolvedValue({
      success: true,
      model_tested: "openai/gpt-4o-mini",
      latency_ms: 120,
      prompt_tokens: 5,
      completion_tokens: 5,
      total_tokens: 10,
      message: "Connected cleanly to OpenRouter using model 'openai/gpt-4o-mini'.",
    });

    render(
      <MemoryRouter>
        <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
      </MemoryRouter>
    );

    expect(await screen.findByText("anthropic/claude-3.5-sonnet")).toBeInTheDocument();
    expect(screen.getByText("Task Override")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /test openrouter connection/i }));
    expect(
      await screen.findByText(/Connected cleanly to OpenRouter using model/i)
    ).toBeInTheDocument();
  });

  it("shows standardized error banner when OpenRouter test fails", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      api_key_configured: false,
      base_url: "https://openrouter.ai/api/v1",
      default_model: "openai/gpt-4o-mini",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });
    vi.spyOn(apiClient, "testOpenRouter").mockRejectedValue(
      new ApiClientError(
        {
          code: "OPENROUTER_NOT_CONFIGURED",
          message: "OpenRouter API key is not configured on the backend.",
          retryable: false,
          details: {},
        },
        503
      )
    );

    render(
      <MemoryRouter>
        <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
      </MemoryRouter>
    );

    await user.click(await screen.findByRole("button", { name: /test openrouter connection/i }));
    expect(await screen.findByText(/OPENROUTER_NOT_CONFIGURED/)).toBeInTheDocument();
  });
});
