"""Small admin CLI.

    python -m src.cli make-admin someone@example.com
    python -m src.cli seed-plans
    python -m src.cli ensure-bucket   (STORAGE_BACKEND=s3: create S3_BUCKET if missing)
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


def ensure_bucket(attempts: int = 60) -> int:
    """Create the S3 bucket if it doesn't exist, waiting for the service to come up."""
    import time

    from botocore.exceptions import ClientError, EndpointConnectionError

    from .config import get_settings
    from .storage import S3Storage, build_storage

    settings = get_settings()
    if settings.storage_backend.lower() != "s3":
        print("STORAGE_BACKEND is not s3; nothing to do")
        return 0
    storage = build_storage(settings)
    assert isinstance(storage, S3Storage)
    for i in range(attempts):
        try:
            try:
                storage.client.head_bucket(Bucket=storage.bucket)
                print(f"Bucket {storage.bucket} exists")
            except ClientError:
                storage.client.create_bucket(Bucket=storage.bucket)
                print(f"Bucket {storage.bucket} created")
            return 0
        except (EndpointConnectionError, ClientError, ConnectionError) as e:
            print(f"S3 not ready ({e.__class__.__name__}); retrying ({i + 1}/{attempts})")
            time.sleep(1)
    return 1


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "make-admin":
        return make_admin(argv[1])
    if argv == ["seed-plans"]:
        return seed()
    if argv == ["ensure-bucket"]:
        return ensure_bucket()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
