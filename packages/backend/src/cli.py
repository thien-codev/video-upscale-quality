"""Small admin CLI.

    python -m src.cli make-admin someone@example.com
    python -m src.cli seed-plans
"""

import sys

from .db import SessionLocal
from .models import User


def make_admin(email: str) -> int:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email.lower()).first()
        if not user:
            print(f"No user with email {email}")
            return 1
        user.is_admin = True
        db.commit()
        print(f"{email} is now an admin")
        return 0
    finally:
        db.close()


def seed() -> int:
    from .plans import seed_plans

    with SessionLocal() as db:
        print(f"Pricing plans seeded ({seed_plans(db)} change(s))")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "make-admin":
        return make_admin(argv[1])
    if argv == ["seed-plans"]:
        return seed()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
