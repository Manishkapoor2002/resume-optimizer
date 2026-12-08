import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/context/AuthContext";
import { apiClient } from "@/lib/api";
import { AuthPage } from "@/pages/AuthPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";

describe("AuthPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, "getMe").mockRejectedValue(new Error("unauthenticated"));
  });

  it("requires full name and validates password length on registration, and submits login cleanly", async () => {
    const user = userEvent.setup();
    const registerSpy = vi.spyOn(apiClient, "register").mockResolvedValue({
      user: {
        id: "user-2",
        email: "alex@example.com",
        full_name: "Alex Morgan",
        role: "user",
        is_active: true,
        created_at: "2026-12-06T00:00:00Z",
      },
      access_token: "tok",
      token_type: "bearer",
      csrf_token: "csrf",
      expires_at: "2026-12-06T01:00:00Z",
    });
    const loginSpy = vi.spyOn(apiClient, "login").mockResolvedValue({
      user: {
        id: "user-1",
        email: "alex@example.com",
        full_name: "Alex Morgan",
        role: "user",
        is_active: true,
        created_at: "2026-12-06T00:00:00Z",
      },
      access_token: "tok",
      token_type: "bearer",
      csrf_token: "csrf",
      expires_at: "2026-12-06T01:00:00Z",
    });

    render(
      <AuthProvider>
        <AuthPage />
      </AuthProvider>
    );

    await user.click(screen.getByRole("button", { name: /^create account$/i }));
    await user.type(screen.getByLabelText(/email address/i), "alex@example.com");
    await user.type(screen.getByLabelText(/password/i), "StrongPassword123!");
    await user.click(screen.getByRole("button", { name: /^register account$/i }));

    expect(await screen.findByText(/full name is required/i)).toBeInTheDocument();
    expect(registerSpy).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText(/full name/i), "Alex Morgan");
    const passwordInput = screen.getByLabelText(/password/i);
    await user.clear(passwordInput);
    await user.type(passwordInput, "short");
    await user.click(screen.getByRole("button", { name: /^register account$/i }));

    expect(
      await screen.findByText(/password must be at least 10 characters/i)
    ).toBeInTheDocument();

    const signInTabs = screen.getAllByRole("button", { name: /^sign in$/i });
    await user.click(signInTabs[0]);
    await user.clear(passwordInput);
    await user.type(passwordInput, "StrongPassword123!");
    await user.click(screen.getAllByRole("button", { name: /^sign in$/i })[1]);

    await waitFor(() => {
      expect(loginSpy).toHaveBeenCalledWith({
        email: "alex@example.com",
        password: "StrongPassword123!",
      });
    });
  });

  it("submits forgot-password email and completes reset-password form", async () => {
    const user = userEvent.setup();
    const forgotSpy = vi.spyOn(apiClient, "forgotPassword").mockResolvedValue({
      message: "If an account exists for that email, a password reset link has been sent.",
    });
    const resetSpy = vi.spyOn(apiClient, "resetPassword").mockResolvedValue({
      message: "Password updated successfully. Please sign in with your new password.",
    });

    const { unmount } = render(
      <AuthProvider>
        <AuthPage />
      </AuthProvider>
    );

    await user.click(screen.getByRole("button", { name: /forgot password\?/i }));
    await user.type(screen.getByLabelText(/email address/i), "alex@example.com");
    await user.click(screen.getByRole("button", { name: /send reset link/i }));

    expect(
      await screen.findByText(/If an account exists for that email/i)
    ).toBeInTheDocument();
    expect(forgotSpy).toHaveBeenCalledWith("alex@example.com");
    unmount();

    render(
      <MemoryRouter initialEntries={["/reset-password?token=valid-reset-token-123456"]}>
        <Routes>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
        </Routes>
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/^new password$/i), "NewStrongPass123!");
    await user.type(screen.getByLabelText(/confirm new password/i), "NewStrongPass123!");
    await user.click(screen.getByRole("button", { name: /update password/i }));

    expect(
      await screen.findByText(/Password updated successfully/i)
    ).toBeInTheDocument();
    expect(resetSpy).toHaveBeenCalledWith("valid-reset-token-123456", "NewStrongPass123!");
  });
});
