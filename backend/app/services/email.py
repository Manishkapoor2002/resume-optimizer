"""Transactional email delivery via Resend HTTPS API with safe dev fallback."""

import html

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


async def send_password_reset_email(to_email: str, reset_url: str) -> None:
    """Send a password reset link via Resend, or log in non-production when unconfigured."""
    api_key = settings.resend_api_key.strip()
    if not api_key:
        if settings.app_env != "production":
            logger.info(
                "Password reset link generated (RESEND_API_KEY not configured)",
                to_email=to_email,
                reset_url=reset_url,
            )
        else:
            logger.warning(
                "Password reset requested but RESEND_API_KEY is not configured in production",
            )
        return

    safe_url = html.escape(reset_url, quote=True)
    ttl = settings.password_reset_token_expire_minutes
    html_body = (
        "<div style=\"font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
        'max-width: 520px; margin: 0 auto; color: #111827;">'
        "<h2 style=\"margin-bottom: 12px;\">Reset your Resume Optimizer password</h2>"
        "<p style=\"line-height: 1.5; color: #374151;\">"
        "We received a request to reset your password. Click the button below to choose a new "
        f"password. This link expires in {ttl} minutes.</p>"
        f'<p style="margin: 24px 0;"><a href="{safe_url}" '
        'style="display: inline-block; background: #2563eb; color: #ffffff; '
        'text-decoration: none; padding: 10px 20px; border-radius: 999px; font-weight: 600;">'
        "Reset Password</a></p>"
        "<p style=\"font-size: 12px; color: #6b7280;\">"
        "If you did not request a password reset, you can safely ignore this email.</p>"
        "</div>"
    )
    text_body = (
        "Reset your Resume Optimizer password\n\n"
        f"Open this link within {ttl} minutes to set a new password:\n{reset_url}\n\n"
        "If you did not request a password reset, you can safely ignore this email."
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_API_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.email_from,
                    "to": [to_email],
                    "subject": "Reset your Resume Optimizer password",
                    "html": html_body,
                    "text": text_body,
                },
            )
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Resend password reset email delivery failed", error=str(exc))
