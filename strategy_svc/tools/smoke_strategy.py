"""Smoke test of the strategy flow against a running stack (platform on 8100, strategy on 8101).

Signs in, uploads the DS01 brief, starts a strategy run, polls until it finishes, prints the stages and the channel
split. Exit code 0 only when the run succeeded. Start the services first (start.bat).

Usage, from the repository root:
    .venv\\Scripts\\python.exe strategy_svc\\tools\\smoke_strategy.py
    .venv\\Scripts\\python.exe strategy_svc\\tools\\smoke_strategy.py --user nike.planner --password-env SEED_PASSWORD_NIKE_PLANNER

The password is read from the environment variable named by --password-env. If that is not set, it is read from
platform_svc/.env (KEY=VALUE, git-ignored). The password is never printed.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "doc/data/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"
DEFAULT_BRIEF = PACK / "DS01_NorthwindSnacks_US_Awareness/00_Media_Brief_IO.xlsx"
DEFAULT_CASE = "strategy_ds01_northwind_us_awareness"
TERMINAL = ("succeeded", "needs_review", "failed")


def read_password(env_name: str) -> str:
    value = os.environ.get(env_name)
    if value:
        return value
    env_file = ROOT / "platform_svc" / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, raw = line.partition("=")
            if key.strip() == env_name:
                return raw.strip().strip('"').strip("'")
    raise SystemExit(f"password not found: set the environment variable {env_name} or add it to platform_svc/.env")


def error_text(response: httpx.Response) -> str:
    try:
        error = response.json()["error"]
        return f"{error['code']}: {error['message']}"
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Strategy smoke test against a running stack.")
    parser.add_argument("--platform-base", default="http://127.0.0.1:8100")
    parser.add_argument("--strategy-base", default="http://127.0.0.1:8101")
    parser.add_argument("--user", default="nike.planner")
    parser.add_argument("--password-env", default="SEED_PASSWORD_NIKE_PLANNER")
    parser.add_argument("--brief", type=Path, default=DEFAULT_BRIEF)
    parser.add_argument("--use-case", default=DEFAULT_CASE)
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()

    password = read_password(args.password_env)
    platform = args.platform_base.rstrip("/")
    strategy = args.strategy_base.rstrip("/")
    try:
        with httpx.Client(timeout=30.0) as http:
            r = http.post(f"{platform}/api/platform/v1/auth/login", json={"username": args.user, "password": password})
            if r.status_code != 200:
                print(f"sign-in failed: {error_text(r)}")
                return 1
            headers = {"Authorization": f"Bearer {r.json()['token']}"}
            print(f"signed in as {args.user}")

            with args.brief.open("rb") as handle:
                r = http.post(f"{platform}/api/platform/v1/uploads", headers=headers,
                              files={"file": (args.brief.name, handle, "application/octet-stream")},
                              data={"use_case_id": args.use_case})
            if r.status_code != 201:
                print(f"upload failed: {error_text(r)}")
                return 1
            upload_id = r.json()["upload_id"]
            print(f"uploaded {args.brief.name} ({r.json()['size_bytes']} bytes, pii {r.json()['pii_status']})")

            r = http.post(f"{strategy}/api/strategy/v1/runs", headers=headers,
                          json={"upload_id": upload_id, "use_case_id": args.use_case})
            if r.status_code != 202:
                print(f"run not started: {error_text(r)}")
                return 1
            run_id = r.json()["run_id"]
            print(f"run {run_id} started")

            deadline = time.time() + args.timeout
            run = {}
            while time.time() < deadline:
                run = http.get(f"{strategy}/api/strategy/v1/runs/{run_id}", headers=headers).json()
                if run.get("status") in TERMINAL:
                    break
                time.sleep(0.5)
            else:
                print(f"timed out after {args.timeout:g} seconds; last status {run.get('status')}")
                return 1

            print("stages:")
            for stage in run["stages"]:
                print(f"  {stage['name']:<20} {stage['status']:<8} {stage.get('detail') or ''}")
            print(f"status: {run['status']}")
            if run.get("error"):
                print(f"error: {run['error']['code']}: {run['error']['message']}")

            plan = http.get(f"{strategy}/api/strategy/v1/runs/{run_id}/plan", headers=headers)
            if plan.status_code == 200:
                body = plan.json()
                print(f"channel split, plan v{body['plan_meta']['version']} "
                      f"(budget {body['budget']['total']:,.2f} {body['budget']['currency']}):")
                for entry in body["channel_split"]:
                    print(f"  {entry['channel']:<14} {entry['share_pct']:>6g}%  {entry['amount']:>14,.2f}  {entry['role']}")
    except httpx.HTTPError as exc:
        print(f"cannot reach the services: {type(exc).__name__}. Start them with start.bat first.")
        return 1

    return 0 if run["status"] == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
