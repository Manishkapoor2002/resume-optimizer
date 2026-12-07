"""Administrative CLI utilities for managing user roles safely from the server."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence

from sqlalchemy import select, update

from app.core.logging import audit_event
from app.db.database import AsyncSessionLocal
from app.db.models.base import utc_now
from app.db.models.user import User, UserSession


async def set_user_role(*, email: str, role: str) -> int:
    """Update a user's role in the database and revoke their active sessions."""
    normalized_email = email.strip().lower()
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()
        if user is None:
            print(f"[error] User not found: {normalized_email}", file=sys.stderr)
            return 1

        previous_role = user.role
        user.role = role
        await db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=utc_now())
        )
        await db.commit()
        audit_event(
            "user_role_changed",
            user_id=user.id,
            outcome="success",
            detail=f"{previous_role}->{role}",
        )
        print(
            f"[ok] Updated {normalized_email} role: {previous_role} -> {role} "
            "(active sessions revoked)."
        )
        return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Resume Optimizer admin CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    promote = subparsers.add_parser("promote-admin", help="Grant admin role to a user")
    promote.add_argument("--email", required=True, help="Registered user email")

    demote = subparsers.add_parser("demote-admin", help="Revoke admin role (set to user)")
    demote.add_argument("--email", required=True, help="Registered user email")

    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run CLI command."""
    args = parse_args(argv)
    target_role = "admin" if args.command == "promote-admin" else "user"
    return asyncio.run(set_user_role(email=args.email, role=target_role))


if __name__ == "__main__":
    raise SystemExit(main())
