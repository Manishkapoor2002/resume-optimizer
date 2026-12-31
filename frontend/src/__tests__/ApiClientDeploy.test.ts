import { afterEach, describe, expect, it, vi } from "vitest";

describe("apiClient cross-origin configuration", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("prefixes API_BASE and uses Bearer token when VITE_API_BASE_URL is configured", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://resume-api.onrender.com/");
    vi.resetModules();

    const { apiClient } = await import("@/lib/api");
    expect(apiClient.isCrossOrigin()).toBe(true);
    expect(apiClient.getExportPdfUrl("proj-1", "exp-2", true)).toBe(
      "https://resume-api.onrender.com/api/v1/projects/proj-1/exports/exp-2/pdf?download=true"
    );

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          user: {
            id: "user-1",
            email: "dev@example.com",
            full_name: "Dev",
            role: "user",
            is_active: true,
            created_at: "2026-12-07T00:00:00Z",
          },
          csrf_token: "csrf-xyz",
          access_token: "jwt-cross-origin-123",
          expires_at: "2026-12-07T01:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.login({ email: "dev@example.com", password: "StrongPassword123!" });
    expect(window.sessionStorage.getItem("ro_access_token")).toBe("jwt-cross-origin-123");

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ projects: [], total: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    await apiClient.listProjects();

    const [, secondInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect((secondInit.headers as Record<string, string>).Authorization).toBe(
      "Bearer jwt-cross-origin-123"
    );
  });
});
