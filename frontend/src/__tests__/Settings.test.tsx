import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthContext } from "@/context/useAuth";
import { ApiClientError, apiClient } from "@/lib/api";
import { Settings } from "@/pages/Settings";
import type { HealthResponse } from "@/types/api";

const sampleHealth: HealthResponse = {
  status: "ok",
  app_name: "Resume Optimizer",
  app_version: "0.1.0",
  database_connected: true,
  foreign_keys_enabled: true,
  gemini: {
    api_key_configured: true,
    provider: "google-gemini",
    default_model: "gemini-3.5-flash-lite",
    task_models: { analysis: "gemini-4-hydrogen" },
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

  it("renders model registry and tests Gemini API connection", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      api_key_configured: true,
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [
        {
          task: "analysis",
          model: "gemini-4-hydrogen",
          is_override: true,
          temperature: 1.0,
        },
      ],
    });
    vi.spyOn(apiClient, "testConnection").mockResolvedValue({
      success: true,
      provider: "gemini",
      model_tested: "gemini-3.5-flash-lite",
      latency_ms: 120,
      prompt_tokens: 5,
      completion_tokens: 5,
      total_tokens: 10,
      message: "Connected cleanly to GEMINI API using model 'gemini-3.5-flash-lite'.",
    });

    render(
      <MemoryRouter>
        <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
      </MemoryRouter>
    );

    expect(await screen.findByText("gemini-4-hydrogen")).toBeInTheDocument();
    expect(screen.getByText("Task Override")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /test gemini connection/i }));
    expect(
      await screen.findByText(/Connected cleanly to Gemini API using model/i)
    ).toBeInTheDocument();
  });

  it("shows standardized error banner when AI API test fails", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      api_key_configured: false,
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });
    vi.spyOn(apiClient, "testConnection").mockRejectedValue(
      new ApiClientError(
        {
          code: "PROVIDER_NOT_CONFIGURED",
          message: "Provider 'gemini' is not configured",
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

    await user.click(await screen.findByRole("button", { name: /test gemini connection/i }));
    expect(await screen.findByText(/PROVIDER_NOT_CONFIGURED/)).toBeInTheDocument();
  });

  it("saves and removes a user's personal Gemini API key without exposing it", async () => {
    const user = userEvent.setup();
    const onRefreshHealth = vi.fn().mockResolvedValue(undefined);

    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      api_key_configured: false,
      user_api_key_configured: false,
      user_api_key_hint: null,
      server_api_key_configured: false,
      active_key_source: "none",
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });
    const saveSpy = vi.spyOn(apiClient, "saveGeminiKey").mockResolvedValue({
      api_key_configured: true,
      user_api_key_configured: true,
      user_api_key_hint: "...WXYZ",
      server_api_key_configured: false,
      active_key_source: "user",
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });
    const deleteSpy = vi.spyOn(apiClient, "deleteGeminiKey").mockResolvedValue({
      api_key_configured: false,
      user_api_key_configured: false,
      user_api_key_hint: null,
      server_api_key_configured: false,
      active_key_source: "none",
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });

    render(
      <MemoryRouter>
        <Settings health={sampleHealth} onRefreshHealth={onRefreshHealth} />
      </MemoryRouter>
    );

    const keyInput = await screen.findByLabelText(/Personal Gemini API Key/i);
    await user.type(keyInput, "AIzaSyPrivateKeyValueWXYZ");
    // Find the submit button within the same form
    const form = keyInput.closest("form");
    const saveButton = form?.querySelector('button[type="submit"]');
    await user.click(saveButton as HTMLButtonElement);

    expect(saveSpy).toHaveBeenCalledWith("AIzaSyPrivateKeyValueWXYZ");
    expect(await screen.findByText(/encrypted and activated for your account/i)).toBeInTheDocument();
    expect((keyInput as HTMLInputElement).value).toBe("");

    const deleteButton = form?.querySelector('button[type="button"]');
    await user.click(deleteButton as HTMLButtonElement);
    expect(deleteSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/Personal Gemini API key removed/i)).toBeInTheDocument();
  });

  it("hides admin system capabilities and model registry from standard users", async () => {
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      is_admin_view: false,
      api_key_configured: true,
      user_api_key_configured: false,
      active_key_source: "server",
      provider: "google-gemini",
      default_model: null,
      timeout_seconds: null,
      max_retries: null,
      tasks: [],
    });

    render(
      <MemoryRouter>
        <AuthContext.Provider
          value={{
            user: {
              id: "u1",
              email: "user@example.com",
              full_name: "Normal User",
              role: "user",
              is_active: true,
              created_at: "2026-12-07T00:00:00Z",
            },
            loading: false,
            isAuthenticated: true,
            login: vi.fn(),
            register: vi.fn(),
            logout: vi.fn(),
            refreshUser: vi.fn(),
          }}
        >
          <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Standard Account")).toBeInTheDocument();
    expect(screen.getByLabelText(/Personal Gemini API Key/i)).toBeInTheDocument();
    expect(screen.queryByText("Local System Capabilities")).not.toBeInTheDocument();
    expect(screen.queryByText("Task Model Registry")).not.toBeInTheDocument();
  });

  it("shows system capabilities and model registry to admin users", async () => {
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      is_admin_view: true,
      api_key_configured: true,
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [
        {
          task: "analysis",
          model: "gemini-4-hydrogen",
          is_override: true,
          temperature: 1.0,
        },
      ],
    });

    render(
      <MemoryRouter>
        <AuthContext.Provider
          value={{
            user: {
              id: "a1",
              email: "admin@example.com",
              full_name: "Admin User",
              role: "admin",
              is_active: true,
              created_at: "2026-12-07T00:00:00Z",
            },
            loading: false,
            isAuthenticated: true,
            login: vi.fn(),
            register: vi.fn(),
            logout: vi.fn(),
            refreshUser: vi.fn(),
          }}
        >
          <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Administrator")).toBeInTheDocument();
    expect(screen.getByText("Local System Capabilities")).toBeInTheDocument();
    expect(screen.getByText("Task Model Registry")).toBeInTheDocument();
    expect(screen.getByText("gemini-4-hydrogen")).toBeInTheDocument();
  });

  it("saves and removes a user's personal Gemini API key without exposing it", async () => {
    const user = userEvent.setup();
    const onRefreshHealth = vi.fn().mockResolvedValue(undefined);

    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      api_key_configured: false,
      user_api_key_configured: false,
      user_api_key_hint: null,
      server_api_key_configured: false,
      active_key_source: "none",
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });
    const saveSpy = vi.spyOn(apiClient, "saveGeminiKey").mockResolvedValue({
      api_key_configured: true,
      user_api_key_configured: true,
      user_api_key_hint: "...WXYZ",
      server_api_key_configured: false,
      active_key_source: "user",
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });
    const deleteSpy = vi.spyOn(apiClient, "deleteGeminiKey").mockResolvedValue({
      api_key_configured: false,
      user_api_key_configured: false,
      user_api_key_hint: null,
      server_api_key_configured: false,
      active_key_source: "none",
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [],
    });

    render(
      <MemoryRouter>
        <Settings health={sampleHealth} onRefreshHealth={onRefreshHealth} />
      </MemoryRouter>
    );

    const keyInput = await screen.findByLabelText(/Personal Gemini API Key/i);
    await user.type(keyInput, "AIzaSyPrivateKeyValueWXYZ");
    // Find the submit button within the same form
    const form = keyInput.closest("form");
    const saveButton = form?.querySelector('button[type="submit"]');
    await user.click(saveButton as HTMLButtonElement);

    expect(saveSpy).toHaveBeenCalledWith("AIzaSyPrivateKeyValueWXYZ");
    expect(await screen.findByText(/encrypted and activated for your account/i)).toBeInTheDocument();
    expect((keyInput as HTMLInputElement).value).toBe("");

    const deleteButton = form?.querySelector('button[type="button"]');
    await user.click(deleteButton as HTMLButtonElement);
    expect(deleteSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/Personal Gemini API key removed/i)).toBeInTheDocument();
  });

  it("hides admin system capabilities and model registry from standard users", async () => {
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      is_admin_view: false,
      api_key_configured: true,
      user_api_key_configured: false,
      active_key_source: "server",
      provider: "google-gemini",
      default_model: null,
      timeout_seconds: null,
      max_retries: null,
      tasks: [],
    });

    render(
      <MemoryRouter>
        <AuthContext.Provider
          value={{
            user: {
              id: "u1",
              email: "user@example.com",
              full_name: "Normal User",
              role: "user",
              is_active: true,
              created_at: "2026-12-07T00:00:00Z",
            },
            loading: false,
            isAuthenticated: true,
            login: vi.fn(),
            register: vi.fn(),
            logout: vi.fn(),
            refreshUser: vi.fn(),
          }}
        >
          <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Standard Account")).toBeInTheDocument();
    expect(screen.getByLabelText(/Personal Gemini API Key/i)).toBeInTheDocument();
    expect(screen.queryByText("Local System Capabilities")).not.toBeInTheDocument();
    expect(screen.queryByText("Task Model Registry")).not.toBeInTheDocument();
  });

  it("shows system capabilities and model registry to admin users", async () => {
    vi.spyOn(apiClient, "getModelRegistry").mockResolvedValue({
      is_admin_view: true,
      api_key_configured: true,
      provider: "google-gemini",
      default_model: "gemini-3.5-flash-lite",
      timeout_seconds: 60,
      max_retries: 3,
      tasks: [
        {
          task: "analysis",
          model: "gemini-4-hydrogen",
          is_override: true,
          temperature: 1.0,
        },
      ],
    });

    render(
      <MemoryRouter>
        <AuthContext.Provider
          value={{
            user: {
              id: "a1",
              email: "admin@example.com",
              full_name: "Admin User",
              role: "admin",
              is_active: true,
              created_at: "2026-12-07T00:00:00Z",
            },
            loading: false,
            isAuthenticated: true,
            login: vi.fn(),
            register: vi.fn(),
            logout: vi.fn(),
            refreshUser: vi.fn(),
          }}
        >
          <Settings health={sampleHealth} onRefreshHealth={vi.fn().mockResolvedValue(undefined)} />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Administrator")).toBeInTheDocument();
    expect(screen.getByText("Local System Capabilities")).toBeInTheDocument();
    expect(screen.getByText("Task Model Registry")).toBeInTheDocument();
    expect(screen.getByText("gemini-4-hydrogen")).toBeInTheDocument();
  });
});
