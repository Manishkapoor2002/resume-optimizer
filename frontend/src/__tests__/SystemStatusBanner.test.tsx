import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { SystemStatusBanner } from "@/components/common/SystemStatusBanner";
import { AuthContext } from "@/context/useAuth";
import type { HealthResponse } from "@/types/api";

describe("SystemStatusBanner", () => {
  it("shows missing capability warnings when Gemini API or Tesseract is unavailable", () => {
    const health: HealthResponse = {
      status: "ok",
      app_name: "Resume Optimizer",
      app_version: "0.1.0",
      database_connected: true,
      foreign_keys_enabled: true,
      gemini: {
        api_key_configured: false,
        provider: "google-gemini",
        default_model: "gemini-3.5-flash-lite",
        task_models: {},
      },
      capabilities: {
        tesseract_available: false,
        weasyprint_available: true,
        spacy_model_loaded: true,
      },
    };

    render(
      <MemoryRouter>
        <SystemStatusBanner health={health} />
      </MemoryRouter>
    );

    expect(screen.getByText(/Gemini API key is not configured/i)).toBeInTheDocument();
    expect(screen.getByText(/Tesseract OCR binary not detected/i)).toBeInTheDocument();
  });

  it("hides all system notices when user is not logged in", () => {
    const health: HealthResponse = {
      status: "ok",
      app_name: "Resume Optimizer",
      app_version: "0.1.0",
      database_connected: true,
      foreign_keys_enabled: true,
      gemini: {
        api_key_configured: false,
        provider: "google-gemini",
        default_model: "gemini-3.5-flash-lite",
        task_models: {},
      },
      capabilities: {
        tesseract_available: false,
        weasyprint_available: false,
        spacy_model_loaded: false,
      },
    };

    const { container } = render(
      <AuthContext.Provider
        value={{
          user: null,
          isAuthenticated: false,
          loading: false,
          login: vi.fn(),
          register: vi.fn(),
          logout: vi.fn(),
          refreshUser: vi.fn(),
        }}
      >
        <MemoryRouter>
          <SystemStatusBanner health={health} />
        </MemoryRouter>
      </AuthContext.Provider>
    );

    expect(container).toBeEmptyDOMElement();
  });
});
