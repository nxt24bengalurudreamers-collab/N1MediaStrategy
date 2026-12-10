"""Prints what each container is configured to use, without printing any secret value.

Usage (from the repository root): .venv\\Scripts\\python.exe platform_svc\\tools\\check_environment.py
"""
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
SECRET_MARKERS = ("KEY", "PASSWORD", "SECRET", "TOKEN", "DSN")
SHOW = ("PLATFORM_PORT", "STRATEGY_PORT", "OPTIMIZATION_PORT", "FRONTEND_PORT", "DATABASE_URL", "OBJECT_STORE_BASE_URI",
        "LLM_PROVIDER", "LLM_FALLBACK_PROVIDER", "LLM_MODEL", "GCP_PROJECT_ID", "AWS_REGION")


def main() -> None:
    for service in ("platform_svc", "strategy_svc", "optimization_svc", "frontend_svc"):
        env_file = ROOT / service / ".env"
        print(f"== {service}")
        if not env_file.exists():
            print("   .env is missing (start.bat creates it)")
            continue
        values = dotenv_values(env_file)
        for key in SHOW:
            if key in values:
                print(f"   {key} = {values[key] or '(blank)'}")
        for key, value in values.items():
            if key.startswith("LLM_API_KEY") or key.startswith("GCP_SERVICE_ACCOUNT"):
                state = "set" if value else "not set"
                print(f"   {key} = ({state}; value not shown)")
        if service in ("strategy_svc", "optimization_svc"):
            print(f"   provider is taken from this file only: {values.get('LLM_PROVIDER') or 'mock (default)'}")


if __name__ == "__main__":
    main()
