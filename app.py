"""Serve the local CH031 prototype and store human review decisions in SQLite."""

import argparse
import json
import sqlite3
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from zipfile import BadZipFile

import channels
import strategy
from engine import campaign_brief, cross_platform_plan, dv_plan, money_input, review
from sources import (BRIEF, CHANGES, DAILY, DV_ROOT, FLOODLIGHT, SET_A_ROOT, SETTINGS, SOCIAL_FILES,
                     SOCIAL_ROOT, SUPPLY, VERIFY, load_campaigns, load_planning_example, load_social)


HERE = Path(__file__).resolve().parent
MAX_UPLOAD_BYTES = 5 * 2 ** 20
XLSX_TYPES = {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream"}
EVIDENCE_FILES = {BRIEF, CHANGES, DAILY, FLOODLIGHT, SETTINGS, SUPPLY, VERIFY}
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/ui.js": ("ui.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class APIError(ValueError):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Audit:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS drafts (
                    id INTEGER PRIMARY KEY,
                    campaign_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    snapshot TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS decisions (
                    draft_id INTEGER PRIMARY KEY REFERENCES drafts(id),
                    choice TEXT NOT NULL CHECK(choice IN ('approved', 'rejected')),
                    reviewer TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    decided_at TEXT NOT NULL
                );
            """)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def list(self) -> list[dict]:
        with self.connect() as conn:
            records = conn.execute("""
                SELECT d.*, COALESCE(a.choice, 'pending') AS status, a.reviewer, a.reason, a.decided_at
                FROM drafts AS d LEFT JOIN decisions AS a ON a.draft_id = d.id ORDER BY d.id DESC
            """)
            return [{**dict(row), "snapshot": json.loads(row["snapshot"]), "applied": False} for row in records]

    def create(self, case: str, snapshot: dict) -> int:
        with self.connect() as conn:
            cursor = conn.execute("INSERT INTO drafts(campaign_id, created_at, snapshot) VALUES (?, ?, ?)",
                                  (case, utc_now(), json.dumps(snapshot, allow_nan=False)))
            if cursor.lastrowid is None:
                raise RuntimeError("SQLite did not assign a draft ID.")
            return cursor.lastrowid

    def decide(self, id_: int, choice: str, reviewer: str, reason: str) -> None:
        if choice not in {"approved", "rejected"} or not reviewer or not reason:
            raise APIError(HTTPStatus.BAD_REQUEST, "Choose approve/reject and enter both reviewer and reason.")
        with self.connect() as conn:
            if conn.execute("SELECT id FROM drafts WHERE id = ?", (id_,)).fetchone() is None:
                raise APIError(HTTPStatus.NOT_FOUND, "Draft not found.")
            result = conn.execute("""
                INSERT INTO decisions(draft_id, choice, reviewer, reason, decided_at)
                VALUES (?, ?, ?, ?, ?) ON CONFLICT(draft_id) DO NOTHING
            """, (id_, choice, reviewer, reason, utc_now()))
            if not result.rowcount:
                raise APIError(HTTPStatus.CONFLICT, "This draft has already been reviewed; create a new draft for revision.")


class Prototype:
    def __init__(self, dv_root: Path, set_a: Path | None, db: Path, social_root: Path | None = None):
        self.dv_root = dv_root
        self.social_root = social_root
        self.campaigns = load_campaigns(dv_root)
        self.briefs = {id_: campaign_brief(c) for id_, c in self.campaigns.items()}
        self.reports = {id_: review(c) for id_, c in self.campaigns.items()}
        self.cross = load_planning_example(set_a) if set_a is not None else None
        self.cross_file = (set_a / "A04_Cobalt_Mobile_FR" / self.cross["source"]
                           if set_a is not None and self.cross is not None else None)
        with (HERE / "evaluation" / "scenarios.jsonl").open(encoding="utf-8") as file:
            self.scenarios = [json.loads(line) for line in file]
        self.social = load_social(social_root) if social_root is not None else {}
        self.records = channels.records(
            self.campaigns, self.reports, self.social,
            {key: channels.social_review(c) for key, c in self.social.items()})
        self.channel_catalog = channels.catalog(self.records)
        self.audit = Audit(db)
        self.extracted: dict[str, dict] = {}
        self.strategies: dict[str, dict] = {}

    def extract_bundled(self, case: str) -> dict:
        if case not in self.campaigns:
            raise APIError(HTTPStatus.NOT_FOUND, "Unknown DV360 brief.")
        brief = strategy.extract_brief(self.dv_root / self.campaigns[case].folder / BRIEF, BRIEF)
        self.extracted[brief["brief_id"]] = brief
        return brief

    def extract_upload(self, data: bytes, filename: str) -> dict:
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "brief.xlsx"
            path.write_bytes(data)
            brief = strategy.extract_brief(path, filename)
        self.extracted[brief["brief_id"]] = brief
        return brief

    def strategy(self, body: dict) -> dict:
        brief = self.extracted.get(string(body, "brief_id", 40))
        if brief is None:
            raise APIError(HTTPStatus.NOT_FOUND, "Extract or upload the brief first.")
        try:
            max_share = float(string(body, "max_share", 6, "60")) / 100
        except ValueError as error:
            raise APIError(HTTPStatus.BAD_REQUEST, "Enter a numeric maximum channel share.") from error
        engine = string(body, "engine", 8, "llm")
        if engine not in {"llm", "sample"}:
            raise APIError(HTTPStatus.BAD_REQUEST, "Engine must be llm or sample.")
        responder = strategy.call_llm if engine == "llm" else strategy.sample_responder
        try:
            result = strategy.generate(brief, self.records, max_share, responder)
        except strategy.LLMNotConfigured as error:
            raise APIError(HTTPStatus.SERVICE_UNAVAILABLE, str(error)) from error
        except strategy.LLMError as error:
            raise APIError(HTTPStatus.BAD_GATEWAY, str(error)) from error
        self.strategies[result["strategy_id"]] = result
        return result

    def channel_plan(self, body: dict) -> dict:
        currency = string(body, "currency", 3)
        if currency not in self.channel_catalog["currencies"]:
            raise APIError(HTTPStatus.BAD_REQUEST, "Choose a supported currency.")
        excluded = body.get("excluded", [])
        if not isinstance(excluded, list) or not all(isinstance(item, str) for item in excluded) or len(excluded) > 20:
            raise APIError(HTTPStatus.BAD_REQUEST, "Excluded channels must be a list of channel names.")
        market = string(body, "market", 4, "")
        if market and market not in self.channel_catalog["markets"]:
            raise APIError(HTTPStatus.BAD_REQUEST, "Choose a market from the supplied data.")
        try:
            target = float(string(body, "target", 24))
            max_share = float(string(body, "max_share", 6)) / 100
        except ValueError as error:
            raise APIError(HTTPStatus.BAD_REQUEST, "Enter numeric KPI target and maximum share.") from error
        budget = money_input(string(body, "budget", 24), 10 ** 14, currency)
        return channels.channel_plan(self.records, string(body, "objective", 24), string(body, "kpi", 8),
                                     target, budget, currency, max_share, excluded, market)

    def latest_as_of(self) -> str:
        return max(r["as_of"] for r in self.records)

    def plan(self, case: str, raw: str, audience: str) -> dict:
        if case == "A04" and self.cross is not None:
            budget = money_input(raw, self.cross["working_cents"], self.cross["currency"])
            return cross_platform_plan(self.cross, budget)
        campaign = self.campaigns.get(case)
        if campaign is None:
            raise APIError(HTTPStatus.NOT_FOUND, "Unknown planning brief.")
        return dv_plan(campaign, money_input(raw, campaign.budget, campaign.currency), audience)

    def snapshot(self, case: str) -> dict:
        if case not in self.reports:
            raise APIError(HTTPStatus.NOT_FOUND, "Unknown DV360 campaign.")
        data = self.reports[case]
        return {"brief": self.briefs[case], "observed": data, "proposal": data["draft"]}


def string(body: dict, key: str, limit: int, default: str | None = None) -> str:
    value = body.get(key, default)
    if not isinstance(value, str) or len(value) > limit:
        raise APIError(HTTPStatus.BAD_REQUEST, f"Enter a valid {key} (maximum {limit} characters).")
    return value.strip()


class Server(ThreadingHTTPServer):
    def __init__(self, port: int, prototype: Prototype):
        super().__init__(("127.0.0.1", port), Handler)
        self.prototype = prototype


class Handler(BaseHTTPRequestHandler):
    server: Server

    def respond(self, data: bytes, kind: str, status=HTTPStatus.OK, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, payload, status=HTTPStatus.OK) -> None:
        self.respond(json.dumps(payload, allow_nan=False).encode(), "application/json; charset=utf-8", status)

    def guard_host(self) -> None:
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            raise APIError(HTTPStatus.FORBIDDEN, "Use the advertised local prototype URL.")
        if self.command == "POST" and self.headers.get("Origin") not in {None, f"http://{host}"}:
            raise APIError(HTTPStatus.FORBIDDEN, "Review submissions are only accepted from this local app.")

    def do_GET(self) -> None:
        try:
            self.guard_host()
            app = self.server.prototype
            path = urlsplit(self.path).path
            parts = path.strip("/").split("/")
            if path in ASSETS:
                name, kind = ASSETS[path]
                self.respond((HERE / "web" / name).read_bytes(), kind)
            elif path == "/api/catalog":
                self.send_json({"campaigns": list(app.briefs.values()), "cross": app.cross,
                                "channels": app.channel_catalog, "social_count": len(app.social),
                                "llm": {k: v for k, v in strategy.llm_config().items() if k != "base_url"}})
            elif path == "/api/channels":
                objective = parse_qs(urlsplit(self.path).query).get("objective", [""])[0] or None
                try:
                    self.send_json(channels.channel_summary(app.records, objective))
                except ValueError as error:
                    raise APIError(HTTPStatus.BAD_REQUEST, str(error)) from error
            elif path == "/api/audit":
                self.send_json(app.audit.list())
            elif path == "/api/scenarios":
                self.send_json(app.scenarios)
            elif path in {"/evaluation/scenarios.jsonl", "/evaluation/scenarios.csv"}:
                filename = parts[-1]
                kind = "application/x-ndjson" if filename.endswith(".jsonl") else "text/csv; charset=utf-8"
                self.respond((HERE / "evaluation" / filename).read_bytes(), kind, filename=filename)
            elif len(parts) == 3 and parts[:2] == ["api", "strategy"] and parts[2] in app.strategies:
                body = json.dumps(app.strategies[parts[2]], indent=2).encode()
                self.respond(body, "application/json; charset=utf-8", filename=f"{parts[2]}.json")
            elif len(parts) == 3 and parts[:2] == ["api", "campaigns"]:
                self.send_json(app.snapshot(parts[2])["observed"])
            elif len(parts) == 4 and parts[:2] == ["api", "source"]:
                _, _, id_, filename = parts
                if id_ in app.campaigns and filename in EVIDENCE_FILES:
                    file = app.dv_root / app.campaigns[id_].folder / filename
                elif id_ in app.social and filename in SOCIAL_FILES.values() and app.social_root is not None:
                    file = app.social_root / app.social[id_].folder / filename
                elif id_ == "A04" and app.cross_file and filename == app.cross_file.name:
                    file = app.cross_file
                else:
                    raise APIError(HTTPStatus.NOT_FOUND, "Unknown evidence source.")
                kind = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                        if filename.endswith(".xlsx") else "text/csv; charset=utf-8")
                self.respond(file.read_bytes(), kind, filename=filename)
            else:
                raise APIError(HTTPStatus.NOT_FOUND, "Not found.")
        except APIError as error:
            self.send_json({"error": str(error)}, error.status)
        except (OSError, sqlite3.Error) as error:
            self.log_error("GET failed: %s", error)
            self.send_json({"error": "Could not read the local artifact or audit store."}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        try:
            self.guard_host()
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as error:
                raise APIError(HTTPStatus.BAD_REQUEST, "Invalid request length.") from error
            if urlsplit(self.path).path == "/api/brief/upload":
                if self.headers.get_content_type() not in XLSX_TYPES or not 0 < length <= MAX_UPLOAD_BYTES:
                    raise APIError(HTTPStatus.BAD_REQUEST, "Upload an .xlsx brief smaller than 5 MB.")
                filename = Path(unquote(self.headers.get("X-Filename", "brief.xlsx"))).name[:120]
                self.send_json(self.server.prototype.extract_upload(self.rfile.read(length), filename))
                return
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 8192:
                raise APIError(HTTPStatus.BAD_REQUEST, "Send a JSON request smaller than 8 KB.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise APIError(HTTPStatus.BAD_REQUEST, "Send a JSON object.")
            app = self.server.prototype
            path = urlsplit(self.path).path
            parts = path.strip("/").split("/")
            if path == "/api/plan":
                self.send_json(app.plan(string(body, "campaign", 10), string(body, "budget", 24),
                                        string(body, "audience", 240, "")))
            elif path == "/api/brief/extract":
                self.send_json(app.extract_bundled(string(body, "campaign", 10)))
            elif path == "/api/strategy":
                self.send_json(app.strategy(body))
            elif path == "/api/channel-plan":
                self.send_json(app.channel_plan(body))
            elif path == "/api/drafts" and body.get("kind") == "channel_mix":
                # Rebuild the plan server-side so the stored evidence is not client-supplied.
                snapshot = channels.plan_snapshot(app.channel_plan(body), app.latest_as_of())
                id_ = app.audit.create(snapshot["brief"]["id"], snapshot)
                self.send_json({"id": id_, "status": "pending", "applied": False}, HTTPStatus.CREATED)
            elif path == "/api/drafts":
                case = string(body, "campaign", 10)
                id_ = app.audit.create(case, app.snapshot(case))
                self.send_json({"id": id_, "status": "pending", "applied": False}, HTTPStatus.CREATED)
            elif (len(parts) == 4 and parts[:2] == ["api", "drafts"] and parts[-1] == "decision"
                  and parts[2].isascii() and parts[2].isdigit() and len(parts[2]) <= 18):
                app.audit.decide(int(parts[2]), string(body, "choice", 12), string(body, "reviewer", 80),
                                 string(body, "reason", 600))
                self.send_json({"id": int(parts[2]), "status": body["choice"].strip(), "applied": False})
            else:
                raise APIError(HTTPStatus.NOT_FOUND, "Not found.")
        except APIError as error:
            self.send_json({"error": str(error)}, error.status)
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json({"error": "Invalid JSON request."}, HTTPStatus.BAD_REQUEST)
        except ValueError as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except sqlite3.Error as error:
            self.log_error("Audit write failed: %s", error)
            self.send_json({"error": "The review was not saved. Check the local audit store."}, HTTPStatus.INTERNAL_SERVER_ERROR)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dv360-root", type=Path, default=DV_ROOT)
    parser.add_argument("--set-a-root", type=Path, help="Override the optional worked-brief directory.")
    parser.add_argument("--social-root", type=Path, help="Override the optional social media dataset directory.")
    parser.add_argument("--db", type=Path, default=HERE / "state" / "audit.sqlite3")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    set_a = args.set_a_root if args.set_a_root is not None else (SET_A_ROOT if SET_A_ROOT.is_dir() else None)
    social = args.social_root if args.social_root is not None else (SOCIAL_ROOT if SOCIAL_ROOT.is_dir() else None)
    try:
        server = Server(args.port, Prototype(args.dv360_root, set_a, args.db, social))
    except (OSError, ValueError, KeyError, BadZipFile, sqlite3.Error) as error:
        sys.exit(f"Could not start prototype: {error}")
    try:
        print(f"CH031 planner running at http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping local prototype.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
