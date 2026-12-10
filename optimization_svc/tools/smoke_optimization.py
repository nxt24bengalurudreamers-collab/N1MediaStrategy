#!/usr/bin/env python
"""Smoke test for the optimization V1 flow against a running stack (platform and optimization services over HTTP).

Usage, from the repo root, with both services started (start.bat or scripts/run_service.py):
    .venv\\Scripts\\python.exe optimization_svc\\tools\\smoke_optimization.py

The password comes from the environment variable named by --password-env. If that variable is not set, the
KEY=VALUE line with the same name is read from platform_svc/.env (git-ignored). The password is never printed.
Exit code 0 when the run succeeds, 1 on any failure.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FILE = (ROOT / "doc" / "data" / "CH031_DV360_Synthetic_Datasets" / "CH031_DV360_Synthetic_Datasets"
                / "DS01_NorthwindSnacks_US_Awareness" / "01_DV360_Standard_Daily_LineItem.csv")
DEFAULT_USE_CASE = "optimization_ds01_northwind_us_awareness"
ACTIVE_STATUSES = ("queued", "running")


def read_env_file_value(name: str) -> str | None:
    """Value of NAME in platform_svc/.env (KEY=VALUE lines, # comments allowed). None when missing."""
    env_file = ROOT / "platform_svc" / ".env"
    if not env_file.exists():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        if key.strip() == name:
            return value.strip().strip("\"'")
    return None


def resolve_password(name: str) -> str:
    value = os.environ.get(name) or read_env_file_value(name)
    if not value:
        sys.exit(f"error: {name} is not set in the environment or in platform_svc/.env")
    return value


def error_text(response: httpx.Response) -> str:
    """The error code and message from the standard envelope. Request bodies are never echoed."""
    try:
        error = response.json().get("error", {})
        return f"HTTP {response.status_code} {error.get('code')}: {error.get('message')}"
    except ValueError:
        return f"HTTP {response.status_code}"


def print_stages(run: dict) -> None:
    print("stages:")
    for stage in run["stages"]:
        print(f"  {stage['name']:<20} {stage['status']:<8} {stage.get('detail') or ''}")


def print_plan(plan: dict) -> None:
    print(f"plan version {plan['plan_meta']['version']}, within budget: {plan['budget']['within_budget']}")
    print("diagnosis:")
    for line in plan["diagnosis"]:
        print(f"  {line['line_item_id']} {line['name']}: pacing {line['pacing_pct']}% ({line['pace_status']}), "
              f"KPI index {line['kpi_index']} ({line['kpi_status']}), quadrant {line['quadrant']}, "
              f"tracking break {'yes' if line['tracking_break'] else 'no'}")
    print("actions:")
    for action in plan["actions"]:
        print(f"  {action['action_id']} {action['line_item_id']} {action['action_type']}: "
              f"{action['from_amount']:,.2f} -> {action['to_amount']:,.2f} ({action['change_pct']:+.2f}%)")
    for warning in plan["validation"].get("warnings", []):
        print(f"warning: {warning}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the optimization flow over HTTP and print the result.")
    parser.add_argument("--platform-url", default="http://127.0.0.1:8100")
    parser.add_argument("--optimization-url", default="http://127.0.0.1:8102")
    parser.add_argument("--user", default="nike.planner")
    parser.add_argument("--password-env", default="SEED_PASSWORD_NIKE_PLANNER",
                        help="name of the environment variable that holds the password")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help="DV360 daily file (CSV)")
    parser.add_argument("--use-case", default=DEFAULT_USE_CASE)
    parser.add_argument("--timeout", type=float, default=300.0, help="seconds to wait for the run")
    parser.add_argument("--poll", type=float, default=1.0, help="seconds between status checks")
    args = parser.parse_args(argv)

    if not args.file.exists():
        print(f"error: daily file not found: {args.file}")
        return 1
    password = resolve_password(args.password_env)
    platform = args.platform_url.rstrip("/") + "/api/platform/v1"
    optimization = args.optimization_url.rstrip("/") + "/api/optimization/v1"
    try:
        return run_flow(args, password, platform, optimization)
    except httpx.TransportError as exc:
        print(f"error: cannot reach the services ({type(exc).__name__}); start the platform and optimization services")
        return 1


def run_flow(args: argparse.Namespace, password: str, platform: str, optimization: str) -> int:
    with httpx.Client(timeout=60.0) as client:
        login = client.post(f"{platform}/auth/login", json={"username": args.user, "password": password})
        if login.status_code != 200:
            print(f"login failed: {error_text(login)}")
            return 1
        headers = {"Authorization": f"Bearer {login.json()['token']}"}
        print(f"signed in as {args.user}")

        with args.file.open("rb") as handle:
            uploaded = client.post(f"{platform}/uploads", headers=headers,
                                   files={"file": (args.file.name, handle, "text/csv")},
                                   data={"use_case_id": args.use_case})
        if uploaded.status_code != 201:
            print(f"upload failed: {error_text(uploaded)}")
            return 1
        upload_id = uploaded.json()["upload_id"]
        print(f"uploaded {args.file.name} as {upload_id}")

        started = client.post(f"{optimization}/runs", headers=headers,
                              json={"upload_id": upload_id, "use_case_id": args.use_case})
        if started.status_code != 202:
            print(f"run not started: {error_text(started)}")
            return 1
        run_id = started.json()["run_id"]
        print(f"run {run_id} started")

        deadline = time.monotonic() + args.timeout
        run = client.get(f"{optimization}/runs/{run_id}", headers=headers).json()
        while run["status"] in ACTIVE_STATUSES:
            if time.monotonic() > deadline:
                print(f"timeout: run {run_id} is still {run['status']} after {args.timeout:g} seconds")
                return 1
            time.sleep(args.poll)
            run = client.get(f"{optimization}/runs/{run_id}", headers=headers).json()

        print(f"status: {run['status']}")
        print_stages(run)
        if run.get("error"):
            print(f"error: {run['error']['code']}: {run['error']['message']}")
        if run["current_version"] >= 1:
            plan = client.get(f"{optimization}/runs/{run_id}/plan", headers=headers).json()
            print_plan(plan)
        summary = client.get(f"{optimization}/runs/{run_id}/analysis-summary", headers=headers)
        if summary.status_code == 200:
            print(f"quadrant counts: {summary.json()['quadrant_counts']}")

    return 0 if run["status"] == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
