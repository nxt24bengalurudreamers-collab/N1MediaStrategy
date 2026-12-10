"""Start one container on localhost from its own .env file. The run_*.bat files in each container call this.

The container's .env decides every setting. Variables that its .env.example declares are cleared from the process
first, so a machine-level value (for example a DATABASE_URL that belongs to another project) cannot leak in.
Usage: .venv\\Scripts\\python.exe scripts\\run_service.py <platform_svc|strategy_svc|optimization_svc|frontend_svc>
"""
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
CONTAINERS = {
    "platform_svc": ("platform_svc.main:app", "PLATFORM_PORT"),
    "strategy_svc": ("strategy_svc.main:app", "STRATEGY_PORT"),
    "optimization_svc": ("optimization_svc.main:app", "OPTIMIZATION_PORT"),
}
SOURCE_DIRS = ("platform_svc/src", "strategy_svc/src", "optimization_svc/src")


def load_env(service: str) -> None:
    env_file = ROOT / service / ".env"
    template = ROOT / service / ".env.example"
    if not env_file.exists():
        sys.exit(f"{env_file} is missing. Run start.bat (it creates the env files) or scripts\\setup_local.ps1.")
    for key in dotenv_values(template):
        os.environ.pop(key, None)
    for key, value in dotenv_values(env_file).items():
        if value is not None:
            os.environ[key] = value


def main() -> None:
    if len(sys.argv) != 2 or (sys.argv[1] not in CONTAINERS and sys.argv[1] != "frontend_svc"):
        sys.exit("usage: run_service.py platform_svc|strategy_svc|optimization_svc|frontend_svc")
    service = sys.argv[1]
    load_env(service)
    if service == "frontend_svc":
        sys.exit(subprocess.call("npm run dev", cwd=ROOT / service, shell=True, env=os.environ))
    module, port_variable = CONTAINERS[service]
    for part in SOURCE_DIRS:
        sys.path.insert(0, str(ROOT / part))
    import uvicorn
    uvicorn.run(module, host="127.0.0.1", port=int(os.environ[port_variable]), log_level="info")


if __name__ == "__main__":
    main()
