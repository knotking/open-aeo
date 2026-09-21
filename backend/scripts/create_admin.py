"""Bootstraps the first real platform admin — the classic invite-system
chicken-and-egg problem (an invite needs an existing admin to send it; the
first admin can't come from one). Not needed for local dev, where the
header-bootstrap identity is already role="admin" (see core/identity.py) —
this is specifically for a real deployment with OPEN_AEO_REQUIRE_API_KEY=true,
where that fallback is disabled and someone needs a real, working admin
credential before anything else can happen.

Run with: python scripts/create_admin.py <email> <display_name> <password>

Prints the raw API key to stdout ONCE — it is hashed before being stored
(core/models.py's ApiKey.key_hash) and cannot be recovered afterward. Save it
somewhere real immediately; if it's lost, create a second admin rather than
trying to recover this one.
"""

import sys

from open_aeo.core import service
from open_aeo.core.auth import hash_password
from open_aeo.core.db import init_db, new_session
from open_aeo.core.models import User


def main() -> None:
    if len(sys.argv) != 4:
        print(f"Usage: python {sys.argv[0]} <email> <display_name> <password>", file=sys.stderr)
        sys.exit(1)

    email, display_name, password = sys.argv[1], sys.argv[2], sys.argv[3]
    init_db()

    user = service.create_user_if_missing(email, display_name, role="admin")
    with new_session() as session:
        row = session.get(User, user["id"])
        if row.role != "admin":
            # create_user_if_missing doesn't overwrite an existing user's
            # role (see its own docstring) — this email already existed as a
            # non-admin; promote it explicitly rather than silently no-op-ing.
            row.role = "admin"
            session.commit()
        row.password_hash = hash_password(password)
        session.commit()

    raw_key = service.create_api_key_for_user(user["id"])
    print(f"Admin user created: {email} (id={user['id']}, role=admin)")
    print(f"API key (shown once, save it now): {raw_key}")


if __name__ == "__main__":
    main()
