"""Flow 1: client brief workbook -> extracted brief JSON -> LLM strategy JSON checked against playbook guardrails."""

import argparse
import json
import math
import os
import re
import statistics
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

import channels
from sources import HIGHER_IS_BETTER, cents, excel_date, fields, table, workbook

HERE = Path(__file__).resolve().parent
GUIDE = json.loads((HERE / "playbook_guide.json").read_text(encoding="utf-8"))
LLM_SCHEMA = json.loads((HERE / "schemas" / "llm_strategy.schema.json").read_text(encoding="utf-8"))
RULE_IDS = {rule["id"] for rule in GUIDE["rules"]}
SCHEMA_VERSION = "1.0"
PROMPT_VERSION = "flow1-v1"
MAX_UNZIPPED_BYTES = 50 * 2 ** 20
LLM_TIMEOUT_SECONDS = 90
# Brief lines whose KPI can supply the target for the objective's primary KPI.
KPI_SOURCES = {"CPM": {"CPM", "vCPM"}, "CPA": {"CPA"}, "ROAS": {"ROAS"}, "CPL": {"CPL", "CPA"},
               "CPC": {"CPC"}, "CPI": {"CPI"}, "CPV": {"CPV"}}
EXCLUSION_RULES = {"available": ["PB-13-MARKET", "PB-12-AVAIL"], "quality": ["PB-23-QUALITY", "PB-11-VIEW"],
                   "evidence": ["PB-12-AVAIL"], "planner": ["PB-12-AVAIL"]}

Responder = Callable[[list[dict], dict], tuple[dict, str, str]]


class LLMError(RuntimeError):
    """The LLM could not be reached or returned something that is not a JSON object."""


class LLMNotConfigured(LLMError):
    pass


# ---------- 1. Extract the brief ----------

def extract_brief(path: Path, source_name: str) -> dict:
    try:
        with ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_UNZIPPED_BYTES:
                raise ValueError("The workbook is too large to read.")
        sheets = workbook(path)
        if "IO Summary" in sheets:
            brief = dv_brief(sheets)
        elif "Campaign Brief" in sheets:
            brief = social_brief(sheets)
        else:
            raise ValueError("Unrecognised template: expected an 'IO Summary' (DV360) or 'Campaign Brief' (social) sheet.")
    except (BadZipFile, ParseError) as error:
        raise ValueError("Upload a valid .xlsx workbook.") from error
    except (KeyError, StopIteration, IndexError) as error:
        raise ValueError(f"The brief is missing a required field or sheet: {error}") from error
    return {**brief, "source_file": source_name}


def primary_kpi(objective: str, lines: list[dict]) -> dict:
    for name in channels.OBJECTIVES[objective]["kpis"]:
        matching = [line for line in lines if line["kpi"] in KPI_SOURCES[name]]
        if matching:
            budget = sum(line["budget"] for line in matching)
            target = sum(line["kpi_target"] * line["budget"] for line in matching) / budget
            kpis = sorted({line["kpi"] for line in matching})
            return {"name": name, "target": round(target, 4), "direction": direction(name),
                    "derived_from": f"Budget-weighted target of {len(matching)} {'/'.join(kpis)} line(s) in the brief"}
    return {"name": channels.OBJECTIVES[objective]["kpis"][0], "target": None,
            "direction": direction(channels.OBJECTIVES[objective]["kpis"][0]),
            "derived_from": "No brief line carries this KPI; a target must be supplied."}


def direction(kpi: str) -> str:
    return "higher_is_better" if kpi in HIGHER_IS_BETTER else "lower_is_better"


def dv_brief(sheets: dict) -> dict:
    info = fields(sheets["IO Summary"])
    currency = info["Currency"]
    objective = channels.DV_OBJECTIVE.get(info["Objective"])
    if objective is None:
        raise ValueError(f"Unsupported DV360 objective {info['Objective']!r}.")
    column = f"Budget ({currency})"
    lines = [{"id": r["Line Item ID"], "name": r["Line Item"], "channel": "DV360", "format": r["Type"],
              "budget": cents(r[column]) / 100, "kpi": r["KPI"], "kpi_target": float(r["KPI target"]),
              "frequency_cap_per_week": int(r["Frequency cap (per week)"])}
             for r in table(sheets["Line Items"])]
    guard = {r["Guardrail"]: float(r["Threshold"]) for r in table(sheets["Guardrails"])}
    return {
        "brief_id": info["Dataset ID"], "template": "DV360 IO", "advertiser": info["Advertiser"],
        "campaign": info.get("Campaign", ""), "vertical": info.get("Vertical", ""), "market": info["Market"],
        "currency": currency, "objective": objective, "objective_label": info["Objective"],
        "flight": {"start": excel_date(info["Flight start"]).isoformat(), "end": excel_date(info["Flight end"]).isoformat()},
        "budget_ceiling": cents(info[f"Total budget ({currency})"]) / 100, "budget_basis": info.get("Budget basis", ""),
        "current_channels": ["DV360"], "primary_kpi": primary_kpi(objective, lines),
        "guardrails": {"viewability_min": guard.get("Viewability (minimum)"),
                       "ivt_max": guard.get("Invalid traffic, IVT (maximum)"),
                       "brand_safety_max": guard.get("Brand-unsafe impressions (maximum)"), "source": "Brief / Guardrails"},
        "lines": lines,
    }


def social_brief(sheets: dict) -> dict:
    info = fields(sheets["Campaign Brief"])
    budget_key = next(key for key in info if key.startswith("Total Budget "))
    objective = channels.SOCIAL_OBJECTIVE.get(info["Objective"])
    if objective is None:
        raise ValueError(f"Unsupported social objective {info['Objective']!r}.")
    rows = table(sheets["Line Items"])
    column = next(key for key in rows[0] if key.startswith("Budget_"))
    lines = [{"id": r["Line_Item_ID"], "name": r["Line_Item_Name"], "channel": r["Platform"], "format": r["Line_Item_Name"],
              "budget": cents(r[column]) / 100, "kpi": r["Primary_KPI"], "kpi_target": float(r["KPI_Target"]),
              "bid_strategy": r.get("Bid_Strategy", "")} for r in rows]
    kpi = info["Primary KPI"]
    if kpi not in channels.OBJECTIVES[objective]["kpis"]:
        raise ValueError(f"{objective} briefs support: {', '.join(channels.OBJECTIVES[objective]['kpis'])}.")
    return {
        "brief_id": info["Campaign ID"], "template": "Social brief", "advertiser": info["Advertiser"],
        "campaign": info["Campaign ID"], "vertical": "", "market": info["Market"],
        "currency": budget_key.removeprefix("Total Budget "), "objective": objective, "objective_label": info["Objective"],
        "flight": {"start": info["Flight Start"], "end": info["Flight End"]},
        "budget_ceiling": cents(info[budget_key]) / 100, "budget_basis": "",
        "current_channels": sorted({line["channel"] for line in lines}),
        "primary_kpi": {"name": kpi, "target": float(info["KPI Target"]), "direction": direction(kpi),
                        "derived_from": "Campaign Brief / Primary KPI"},
        "guardrails": {"viewability_min": channels.QUALITY_LIMITS["viewability"], "ivt_max": channels.QUALITY_LIMITS["ivt"],
                       "brand_safety_max": None, "pacing": info.get("Pacing Guardrail", ""),
                       "source": "Playbook defaults (PB-11-VIEW, PB-11-IVT); the social brief states none"},
        "lines": lines,
    }


# ---------- 2. Advertiser context ----------

def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def rounded(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def exclusion_rules(reason: str) -> list[str]:
    key = ("available" if "not available" in reason else "quality" if "quality" in reason
           else "planner" if "planner" in reason else "evidence")
    return EXCLUSION_RULES[key]


def advertiser_context(records: list[dict], brief: dict, max_share: float) -> dict:
    kpi = brief["primary_kpi"]
    if kpi["target"] is None:
        raise ValueError(f"The brief has no {kpi['name']} target. {kpi['derived_from']}")
    key = norm(brief["advertiser"])
    history: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        if norm(record["advertiser"]) != key:
            continue
        line = record["line"]
        found = channels.finding(record)
        history[record["channel"]].append({
            "campaign": record["campaign"], "objective": record["objective"], "market": record["market"],
            "line": line["name"], "kpi": line["kpi"], "kpi_index": rounded(line["index"]),
            "pacing": rounded(line["pacing"]), "quality_hold": line["quality_hold"], "data_flags": line["flags"],
            "top_finding": found["text"] if found else None,
        })
    baseline = channels.channel_plan(records, brief["objective"], kpi["name"], kpi["target"],
                                     round(brief["budget_ceiling"] * 100), brief["currency"], max_share, [], brief["market"])
    eligible = [{
        "channel": row["channel"], "benchmark_kpi_index": rounded(row["index"]),
        "primary_kpi_index": rounded(row["kpi_index"]), "quality_pass_rate": rounded(row["quality_pass"]),
        "evidence_lines": row["evidence_lines"], "evidence_campaigns": row["campaigns"],
        "rule_based_budget": row["amount_cents"] / 100,
    } for row in baseline["rows"]]
    excluded = [{"channel": row["channel"], "reason": row["reason"], "playbook_refs": exclusion_rules(row["reason"])}
                for row in baseline["excluded"]]
    evidence = sorted({c for item in eligible for c in item["evidence_campaigns"]}
                      | {h["campaign"] for items in history.values() for h in items})
    return {
        "advertiser": brief["advertiser"], "history_found": bool(history),
        "advertiser_history": dict(sorted(history.items())), "eligible_channels": eligible,
        "excluded_channels": excluded, "evidence_ids": evidence, "max_share": baseline["max_share"],
        "minimum_viable_share": GUIDE["parameters"]["minimum_viable_share"],
        "data_as_of": max(r["as_of"] for r in records),
    }


# ---------- 3. Prompt and LLM call ----------

SYSTEM_PROMPT = """You are a senior media strategist. Write a pre-launch cross-channel media strategy for ONE advertiser.
Return a single JSON object that matches output_schema. No prose outside JSON.
Hard rules (a validator rejects violations):
1. Fund only channels in advertiser_context.eligible_channels. Never fund advertiser_context.excluded_channels.
2. Sum of channel budgets <= brief.budget_ceiling. Each channel <= max_share x ceiling and >= minimum_viable_share x ceiling.
3. Every channel cites evidence_refs from advertiser_context.evidence_ids and playbook_refs from playbook_guide.rules. Do not invent campaigns, rules or numbers.
4. Prefer this advertiser's own history (advertiser_history). Where it is missing, thin or conflicts with benchmarks, say so and lower confidence.
5. A good KPI index with a guardrail breach (quality_hold) is not good performance (PB-23-QUALITY); raise it as a risk.
6. Put every assumption you make in assumptions. Do not state projected results; the system computes projections."""


def build_messages(brief: dict, context: dict) -> list[dict]:
    payload = {"brief": brief, "advertiser_context": context, "playbook_guide": GUIDE, "output_schema": LLM_SCHEMA}
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, separators=(",", ":"))}]


def llm_config() -> dict:
    base = os.environ.get("OPENAI_BASE_URL", "").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "")
    return {"configured": bool(base and model and os.environ.get("OPENAI_API_KEY")), "base_url": base, "model": model}


def parse_json_object(text: str) -> dict:
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise LLMError("The LLM response was not valid JSON.") from error
    if not isinstance(value, dict):
        raise LLMError("The LLM response was not a JSON object.")
    return value


def call_llm(messages: list[dict], context: dict) -> tuple[dict, str, str]:
    """OpenAI-compatible chat completions (works with routers that expose /v1/chat/completions)."""
    config = llm_config()
    if not config["configured"]:
        raise LLMNotConfigured("Set OPENAI_BASE_URL, OPENAI_API_KEY and OPENAI_MODEL, then restart the app.")
    body = {"model": config["model"], "messages": messages, "temperature": 0.2,
            "response_format": {"type": "json_object"}}
    request = Request(f"{config['base_url']}/chat/completions", data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json",
                               "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
    try:
        with urlopen(request, timeout=LLM_TIMEOUT_SECONDS) as response:
            payload = json.load(response)
        content = payload["choices"][0]["message"]["content"]
    except HTTPError as error:
        detail = error.read(400).decode("utf-8", "replace")
        raise LLMError(f"LLM endpoint returned HTTP {error.code}: {detail}") from error
    except (URLError, TimeoutError, OSError) as error:
        raise LLMError(f"Could not reach the LLM endpoint: {error}") from error
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        raise LLMError("The LLM endpoint did not return a chat completion.") from error
    return parse_json_object(content), payload.get("model", config["model"]), "llm"


def sample_responder(messages: list[dict], context: dict) -> tuple[dict, str, str]:
    """Offline stand-in for the LLM: restates the rule-based allocation in the LLM response format."""
    funded = [c for c in context["eligible_channels"] if c["rule_based_budget"] > 0]
    own = context["advertiser_history"]
    mix = []
    for rank, c in enumerate(funded):
        mine = own.get(c["channel"], [])
        rationale = (f"Benchmark KPI index {c['benchmark_kpi_index']} with {c['quality_pass_rate']:.0%} of lines passing quality guardrails."
                     + (f" This advertiser already ran {len(mine)} line(s) on {c['channel']}." if mine
                        else f" No {c['channel']} history for this advertiser; benchmark only."))
        mix.append({"channel": c["channel"], "role": "lead" if rank == 0 else "support", "budget": c["rule_based_budget"],
                    "rationale": rationale, "evidence_refs": list(dict.fromkeys([h["campaign"] for h in mine[:1]] + c["evidence_campaigns"]))[:3],
                    "playbook_refs": ["PB-16-TREE", "PB-12-ROLE"],
                    "confidence": "medium" if c["evidence_lines"] >= 6 else "low"})
    risks = [{"risk": f"{c['channel']}: only {c['quality_pass_rate']:.0%} of observed lines pass viewability/IVT guardrails.",
              "mitigation": "Hold incremental spend until viewability >= 70% and IVT <= 2% are confirmed at launch.",
              "playbook_refs": ["PB-23-QUALITY", "PB-11-VIEW"]} for c in funded if c["quality_pass_rate"] < 1]
    return {
        "summary": f"Sample strategy for {context['advertiser']} restating the rule-based channel weights. No LLM was called.",
        "channel_mix": mix, "excluded_channels": [], "assumptions": [], "risks": risks,
    }, "none", "sample"


# ---------- 4. Guardrail check ----------

def schema_errors(value, schema: dict, path: str = "$") -> list[str]:
    kind = schema.get("type")
    checks = {"object": dict, "array": list, "string": str}
    if kind == "number" and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
        return [f"{path} must be a number."]
    if kind in checks and not isinstance(value, checks[kind]):
        return [f"{path} must be a{'n' if kind[0] in 'ao' else ''} {kind}."]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path} must be one of {schema['enum']}.")
    if isinstance(value, str) and len(value.strip()) < schema.get("minLength", 0):
        errors.append(f"{path} must not be empty.")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path} needs at least {schema['minItems']} item(s).")
        for i, item in enumerate(value):
            errors += schema_errors(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        errors += [f"{path}.{key} is required." for key in schema.get("required", []) if key not in value]
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                errors += schema_errors(value[key], sub, f"{path}.{key}")
    return errors


def check_strategy(output: dict, context: dict, brief: dict) -> list[dict]:
    errors = schema_errors(output, LLM_SCHEMA)
    if errors:
        return [{"rule_id": "SCHEMA", "message": message} for message in errors[:20]]
    violations = []
    ceiling = round(brief["budget_ceiling"] * 100)
    eligible = {c["channel"] for c in context["eligible_channels"]}
    hard = {c["channel"]: c for c in context["excluded_channels"]}
    cap = math.ceil(ceiling * context["max_share"] - 1e-9)
    floor = ceiling * context["minimum_viable_share"]
    seen, total = set(), 0
    for item in output["channel_mix"]:
        channel, amount = item["channel"], round(item["budget"] * 100)
        total += amount
        if channel in seen:
            violations.append({"rule_id": "PB-17-MVS", "message": f"{channel} appears more than once."})
        seen.add(channel)
        if channel in hard:
            violations.append({"rule_id": hard[channel]["playbook_refs"][0],
                               "message": f"{channel} is excluded: {hard[channel]['reason']}"})
        elif channel not in eligible:
            violations.append({"rule_id": "PB-12-AVAIL",
                               "message": f"{channel} has no qualifying {brief['objective']} evidence in the supplied data."})
        if amount > cap:
            violations.append({"rule_id": "PB-12-ROLE",
                               "message": f"{channel} exceeds the {context['max_share']:.0%} channel cap."})
        if amount < floor:
            violations.append({"rule_id": "PB-17-MVS",
                               "message": f"{channel} is below minimum viable spend ({context['minimum_viable_share']:.0%} of ceiling)."})
        unknown_rules = sorted(set(item["playbook_refs"]) - RULE_IDS)
        unknown_evidence = sorted(set(item["evidence_refs"]) - set(context["evidence_ids"]))
        if unknown_rules or unknown_evidence:
            violations.append({"rule_id": "CITATION",
                               "message": f"{channel} cites unknown refs: {', '.join(unknown_rules + unknown_evidence)}."})
    if total > ceiling:
        violations.append({"rule_id": "BUDGET-CEILING",
                           "message": f"Allocated {total / 100:,.2f} exceeds the ceiling {ceiling / 100:,.2f}."})
    return violations


# ---------- 5. Assemble the strategy JSON ----------

def median_index(rows: list[dict]) -> float | None:
    values = [r["kpi_index"] for r in rows if r["kpi_index"] is not None and not r["data_flags"]]
    return rounded(statistics.median(values)) if values else None


def assemble(brief: dict, context: dict, output: dict, violations: list[dict], model: str, engine: str) -> dict:
    now = datetime.now(timezone.utc)
    kpi = brief["primary_kpi"]
    ceiling = round(brief["budget_ceiling"] * 100)
    schema_ok = not any(v["rule_id"] == "SCHEMA" for v in violations)
    by_channel = {c["channel"]: c for c in context["eligible_channels"]}
    mix = []
    for item in output["channel_mix"] if schema_ok else []:
        amount = round(item["budget"] * 100)
        bench = by_channel.get(item["channel"], {})
        own = context["advertiser_history"].get(item["channel"], [])
        projection = channels.project(kpi["name"], kpi["target"], amount, bench.get("primary_kpi_index"), brief["currency"])
        mix.append({
            **item, "budget": amount / 100, "share_pct": round(100 * amount / ceiling, 2),
            "observed": {"advertiser_kpi_index": median_index(own), "advertiser_lines": len(own),
                         "advertiser_quality_holds": sum(r["quality_hold"] for r in own),
                         "benchmark_kpi_index": bench.get("benchmark_kpi_index"),
                         "quality_pass_rate": bench.get("quality_pass_rate"),
                         "evidence_campaigns": bench.get("evidence_campaigns", [])},
            "projected": None if projection is None else {
                "metric": projection["unit"], "value": round(projection["value"]),
                "implied_rate": rounded(projection["rate"], 4),
                "basis": f"budget / ({kpi['name']} target / benchmark index); linear, not a forecast"},
        })
    allocated = sum(round(item["budget"] * 100) for item in mix)
    named = {c["channel"] for c in mix} | {c["channel"] for c in context["excluded_channels"]}
    excluded = [{**c, "source": "system"} for c in context["excluded_channels"]]
    if schema_ok:
        excluded += [{**c, "source": "llm"} for c in output["excluded_channels"] if c["channel"] not in named]
        named |= {c["channel"] for c in output["excluded_channels"]}
    excluded += [{"channel": c, "reason": "Eligible but not funded; no reason given.", "playbook_refs": [], "source": "system"}
                 for c in sorted(set(by_channel) - named)]
    system_assumptions = [
        f"Primary KPI {kpi['name']} target {kpi['target']}: {kpi['derived_from']}.",
        f"Channel cap {context['max_share']:.0%} and minimum viable share {context['minimum_viable_share']:.0%} of the ceiling are prototype settings (PB-12-ROLE, PB-17-MVS).",
        "Benchmarks are unit-free KPI indices from synthetic DV360 and social campaigns of all advertisers; spend is never converted across currencies.",
        "Advertiser history comes from the same synthetic period (no earlier flights exist), so it is evidence of fit, not a prior-year baseline.",
        "Projected volumes scale linearly from the target and observed index. They are not a forecast.",
    ] + ([f"Guardrails: {brief['guardrails']['source']}."] if brief["template"] == "Social brief" else [])
    return {
        "schema_version": SCHEMA_VERSION,
        "strategy_id": f"STR-{brief['brief_id']}-{now:%Y%m%dT%H%M%SZ}",
        "generated_at": now.isoformat(timespec="seconds"),
        "generated_by": {"engine": engine, "model": model, "prompt_version": PROMPT_VERSION,
                         "playbook": GUIDE["source"], "data_as_of": context["data_as_of"]},
        "status": "pending_review" if not violations else "blocked_guardrail",
        "brief": {key: brief[key] for key in ("brief_id", "advertiser", "market", "objective", "primary_kpi",
                                               "currency", "budget_ceiling", "flight", "source_file")},
        "summary": output.get("summary") if schema_ok else None,
        "budget_summary": {"currency": brief["currency"], "ceiling": ceiling / 100, "allocated": allocated / 100,
                           "unallocated": (ceiling - allocated) / 100,
                           "max_channel_share_pct": round(100 * context["max_share"], 2)},
        "channel_mix": mix,
        "excluded_channels": excluded,
        "assumptions": ([{"id": f"S{i}", "text": t, "source": "system"} for i, t in enumerate(system_assumptions, 1)]
                        + [{"id": f"L{i}", "text": t, "source": "llm"}
                           for i, t in enumerate(output["assumptions"] if schema_ok else [], 1)]),
        "risks": output["risks"] if schema_ok else [],
        "guardrail_check": {"passed": not violations, "violations": violations,
                            "rules_checked": ["SCHEMA", "PB-12-AVAIL", "PB-13-MARKET", "PB-23-QUALITY", "PB-12-ROLE",
                                              "PB-17-MVS", "BUDGET-CEILING", "CITATION"]},
        "approval": {"required": True, "status": "pending", "approver": "Client lead + Media Director",
                     "playbook_refs": ["PB-12-APPROVAL", "PB-36-GOV"], "applied": False},
        **({"llm_output": output} if not schema_ok else {}),
    }


def generate(brief: dict, records: list[dict], max_share: float | None = None, responder: Responder = call_llm) -> dict:
    share = GUIDE["parameters"]["default_max_channel_share"] if max_share is None else max_share
    context = advertiser_context(records, brief, share)
    output, model, engine = responder(build_messages(brief, context), context)
    return assemble(brief, context, output, check_strategy(output, context, brief), model, engine)


def main() -> None:
    from app import Prototype
    from sources import DV_ROOT, SOCIAL_ROOT
    parser = argparse.ArgumentParser(description="Generate a strategy JSON from a brief workbook.")
    parser.add_argument("brief", type=Path)
    parser.add_argument("--sample", action="store_true", help="Use the offline sample responder instead of the LLM.")
    parser.add_argument("--max-share", type=float, default=None, help="Channel cap as a fraction, e.g. 0.6.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        prototype = Prototype(DV_ROOT, None, Path(scratch) / "audit.sqlite3", SOCIAL_ROOT if SOCIAL_ROOT.is_dir() else None)
    try:
        brief = extract_brief(args.brief, args.brief.name)
        strategy = generate(brief, prototype.records, args.max_share, sample_responder if args.sample else call_llm)
    except (ValueError, LLMError) as error:
        sys.exit(str(error))
    print(json.dumps(strategy, indent=2))


if __name__ == "__main__":
    main()
