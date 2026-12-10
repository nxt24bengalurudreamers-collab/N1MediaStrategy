"""Creates a sign-in user in the control store. The password is read from an environment variable, never typed here.

Usage (from the repository root):
  set NEW_USER_PASSWORD=<at least 12 characters>
  .venv\\Scripts\\python.exe platform_svc\\tools\\create_user.py --username nike.planner2 --role end_user --environment nike --password-env NEW_USER_PASSWORD
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "platform_svc/src"))

from platform_svc.services.auth import hash_password  # noqa: E402
from platform_svc.common.helpers import new_id, now_iso  # noqa: E402
from platform_svc.common.db import execute, fetch_one, get_engine, migrate  # noqa: E402
from platform_svc.common.settings import get_settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--username", required=True)
    parser.add_argument("--role", choices=["admin", "end_user"], required=True)
    parser.add_argument("--environment", help="environment id, for example nike (required for end users)")
    parser.add_argument("--password-env", required=True, help="name of the environment variable holding the password")
    args = parser.parse_args()
    password = os.environ.get(args.password_env, "")
    if len(password) < 12:
        sys.exit(f"the password in {args.password_env} must be at least 12 characters")
    if args.role == "end_user" and not args.environment:
        sys.exit("end users need --environment")
    settings = get_settings()
    engine = get_engine(settings)
    migrate(engine)
    if fetch_one(engine, "SELECT user_id FROM users WHERE username = :u", {"u": args.username}):
        sys.exit("that username already exists")
    execute(engine, "INSERT INTO users (user_id, username, password_hash, role, environment_id, is_active, created_at) "
                    "VALUES (:id, :u, :h, :r, :e, :a, :t)",
            {"id": new_id("usr"), "u": args.username, "h": hash_password(password, settings.auth_pbkdf2_iterations),
             "r": args.role, "e": args.environment, "a": True, "t": now_iso()})
    print(f"created {args.role} {args.username}" + (f" in {args.environment}" if args.environment else ""))


if __name__ == "__main__":
    main()
