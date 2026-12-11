"""Smart UTM Tracking Checker (value-addition sub-service, standalone).

Pipeline: load rules + URLs -> parse each URL -> row checks -> cross-row checks -> build corrected URL
-> score -> four-layer summary -> write CSV, JSON and HTML report.

Rule-based and deterministic: no LLM call, no network call, no database. Standard library only, so it
cannot affect the stable services. Settings come from CLI flags or environment variables:
    UTM_RULES_PATH   naming-rules JSON      (default: ../config/naming_rules.json)
    UTM_INPUT_PATH   CSV of URLs            (default: ../sample_data/campaign_urls.csv)
    UTM_OUTPUT_DIR   where outputs go       (default: ../output)

Usage:
    python utm_checker.py                       # run on the sample CSV
    python utm_checker.py --input my_urls.csv   # run on another CSV (needs a destination_url column)
    python utm_checker.py --url "https://..." --platform "Google Ads"   # check one pasted URL
"""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import html
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote_plus, urlencode, urlsplit, urlunsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UTM_ORDER = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "utm_id"]

# Why each issue matters. Shown in the "justified" layer and in the report.
ISSUE_CATALOG = {
    "URL_INVALID": ("error", "URL cannot be parsed (no scheme or host), so the click cannot be tracked at all."),
    "DOMAIN_NOT_APPROVED": ("error", "Destination domain is not on the client's approved list; traffic may land on a site the analytics tag does not cover."),
    "HTTP_NOT_HTTPS": ("warning", "Plain http may redirect and drop query parameters on some browsers; approved rule is https."),
    "UTM_IN_FRAGMENT": ("error", "UTM tags after '#' are never sent to the server; analytics ignores them and the session shows as direct."),
    "MISSING_REQUIRED": ("error", "A required UTM tag is missing; the session falls into (not set) or the wrong channel group."),
    "DUPLICATE_PARAM": ("error", "The same UTM tag appears twice with different values; analytics keeps only one, unpredictably."),
    "CASE_MISMATCH": ("error", "UTM values are case-sensitive in analytics: 'Google' and 'google' become two separate rows in reports."),
    "SPACES_OR_SYMBOLS": ("error", "Spaces or symbols are encoded differently by each platform and split the same campaign into several rows."),
    "ALIAS_NOT_STANDARD": ("error", "A known alias (for example 'fb' or 'ppc') is used instead of the approved value; reports split by source or medium."),
    "VALUE_NOT_APPROVED": ("error", "Value is not in the approved list for this tag; it will not map to the right channel group."),
    "PLATFORM_MISMATCH": ("error", "The tag contradicts the platform that serves the ad (for example a Meta ad tagged utm_source=google), so spend and sessions do not reconcile."),
    "CAMPAIGN_PATTERN": ("error", "utm_campaign does not follow the naming pattern, so it cannot be joined back to the media plan."),
    "CAMPAIGN_NAME_DIFFERS": ("warning", "utm_campaign differs from the campaign name in the platform export; joins between cost and sessions will miss."),
    "CAMPAIGN_INCONSISTENT": ("error", "The same platform campaign is tagged with more than one utm_campaign value across ads."),
    "CONTENT_MISSING": ("warning", "utm_content is recommended so ad-level performance can be read in analytics."),
    "CONTENT_NOT_AD_NAME": ("warning", "utm_content does not match the ad name, so ad-level sessions cannot be tied to ad-level cost."),
    "CONTENT_COLLISION": ("warning", "Two different ads in the same campaign share one utm_content value; their results merge."),
    "DUPLICATE_ROW": ("info", "The same ad and URL appear more than once in the upload; counted once in the summary."),
    "PLATFORM_UNKNOWN": ("info", "No platform rule set exists for this platform; only generic checks were run."),
}


@dataclass
class Issue:
    code: str
    severity: str
    param: str
    found: str
    expected: str
    fix: str  # auto | suggested | manual | none
    message: str


@dataclass
class RowResult:
    row_id: str
    platform: str
    campaign_name: str
    ad_name: str
    original_url: str
    suggested_url: str = ""
    status: str = "pass"
    score: int = 100
    issues: list[Issue] = field(default_factory=list)
    changed_params: list[str] = field(default_factory=list)
    needs_manual_review: bool = False


# ---------------------------------------------------------------- helpers
def slug(value: str) -> str:
    value = unquote_plus(value or "").strip().lower()
    value = re.sub(r"[^a-z0-9_\-]+", "_", value)
    return re.sub(r"_+", "_", value).strip("_")


def env_path(flag: str | None, env: str, default: Path) -> Path:
    return Path(flag or os.environ.get(env) or default)


def load_rules(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if rows and "destination_url" not in rows[0]:
        raise SystemExit("Input CSV needs a 'destination_url' column (UTM errors cannot be found from CTR or CPM data alone).")
    for i, row in enumerate(rows, start=1):
        row.setdefault("row_id", f"R{i:03d}")
        row["row_id"] = row.get("row_id") or f"R{i:03d}"
    return rows


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------- row checks
def normalise_value(tag: str, raw: str, rules: dict, platform_rule: dict | None, add) -> str:
    """Return the approved value for one tag and record every issue found on the way."""
    value = raw
    decoded = unquote_plus(raw)
    if re.search(r"[A-Z]", decoded) and slug(decoded) == decoded.lower().strip():
        add("CASE_MISMATCH", tag, raw, decoded.lower(), "auto")
    elif not re.fullmatch(rules["value_pattern"], decoded):
        add("SPACES_OR_SYMBOLS", tag, raw, slug(decoded), "auto")
    value = slug(decoded)

    if tag in ("utm_source", "utm_medium"):
        allowed = rules["allowed_sources"] if tag == "utm_source" else rules["allowed_mediums"]
        aliases = rules["source_aliases"] if tag == "utm_source" else rules["medium_aliases"]
        if value in aliases:
            add("ALIAS_NOT_STANDARD", tag, value, aliases[value], "auto")
            value = aliases[value]
        elif value not in allowed:
            close = difflib.get_close_matches(value, allowed, n=1, cutoff=rules.get("fuzzy_match_cutoff", 0.75))
            if close:
                add("VALUE_NOT_APPROVED", tag, value, close[0], "suggested")
                value = close[0]
            elif platform_rule:
                default = platform_rule["default_source" if tag == "utm_source" else "default_medium"]
                add("VALUE_NOT_APPROVED", tag, value, default, "suggested")
                value = default
            else:
                add("VALUE_NOT_APPROVED", tag, value, "one of: " + ", ".join(allowed), "manual")
    return value


def check_row(row: dict, rules: dict) -> RowResult:
    res = RowResult(row["row_id"], row.get("platform", ""), row.get("campaign_name", ""), row.get("ad_name", ""),
                    (row.get("destination_url") or "").strip())

    def add(code, param="", found="", expected="", fix="none"):
        severity, why = ISSUE_CATALOG[code]
        res.issues.append(Issue(code, severity, param, str(found), str(expected), fix, why))

    platform_rule = rules["platform_expectations"].get(res.platform)
    if res.platform and not platform_rule:
        add("PLATFORM_UNKNOWN", "platform", res.platform, "a platform listed in naming_rules.json", "none")

    parts = urlsplit(res.original_url)
    if not parts.scheme or not parts.netloc:
        add("URL_INVALID", "url", res.original_url, "https://<approved-domain>/...", "manual")
        res.needs_manual_review = True
        return res

    scheme = parts.scheme
    if rules.get("require_https") and scheme == "http":
        add("HTTP_NOT_HTTPS", "scheme", "http", "https", "auto")
        scheme = "https"
    if parts.netloc.lower() not in rules["allowed_domains"]:
        add("DOMAIN_NOT_APPROVED", "domain", parts.netloc, " or ".join(rules["allowed_domains"]), "manual")
        res.needs_manual_review = True

    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    fragment = parts.fragment
    if "utm_" in fragment:
        add("UTM_IN_FRAGMENT", "fragment", "#" + fragment[:40], "tags in the ?query part", "auto")
        query_pairs += parse_qsl(fragment, keep_blank_values=True)
        fragment = ""

    other_params = [(k, v) for k, v in query_pairs if not k.lower().startswith("utm_")]
    utm_values: dict[str, list[str]] = defaultdict(list)
    for k, v in query_pairs:
        if k.lower().startswith("utm_"):
            utm_values[k.lower()].append(v)

    expected_campaign = slug(res.campaign_name)
    fixed: dict[str, str] = {}
    for tag, values in utm_values.items():
        if len(set(values)) > 1:
            keep = next((v for v in values if re.fullmatch(rules["campaign_pattern"], slug(v))), values[0]) \
                if tag == "utm_campaign" else values[0]
            add("DUPLICATE_PARAM", tag, " | ".join(values), keep, "suggested")
            values = [keep]
        fixed[tag] = normalise_value(tag, values[0], rules, platform_rule, add) if tag in UTM_ORDER[:3] + ["utm_content"] \
            else slug(values[0])

    # Missing required tags: infer from the platform row, else ask for manual input.
    for tag in rules["required_params"]:
        if tag in fixed and fixed[tag]:
            continue
        guess = ""
        if tag == "utm_campaign":
            guess = expected_campaign
        elif platform_rule:
            guess = platform_rule["default_source" if tag == "utm_source" else "default_medium"]
        add("MISSING_REQUIRED", tag, "(missing)", guess or "value needed", "suggested" if guess else "manual")
        if guess:
            fixed[tag] = guess
        else:
            res.needs_manual_review = True

    # Platform consistency: a Meta ad must not say utm_source=google.
    if platform_rule:
        if fixed.get("utm_source") and fixed["utm_source"] not in platform_rule["sources"]:
            add("PLATFORM_MISMATCH", "utm_source", fixed["utm_source"], platform_rule["default_source"], "suggested")
            fixed["utm_source"] = platform_rule["default_source"]
        if fixed.get("utm_medium") and fixed["utm_medium"] not in platform_rule["mediums"]:
            add("PLATFORM_MISMATCH", "utm_medium", fixed["utm_medium"], platform_rule["default_medium"], "suggested")
            fixed["utm_medium"] = platform_rule["default_medium"]

    # Campaign naming.
    camp = fixed.get("utm_campaign", "")
    pattern_ok_expected = bool(re.fullmatch(rules["campaign_pattern"], expected_campaign))
    if camp and not re.fullmatch(rules["campaign_pattern"], camp):
        target = expected_campaign if pattern_ok_expected else rules["campaign_pattern_hint"]
        add("CAMPAIGN_PATTERN", "utm_campaign", camp, target, "suggested" if pattern_ok_expected else "manual")
        if pattern_ok_expected:
            fixed["utm_campaign"] = expected_campaign
        else:
            res.needs_manual_review = True
    elif camp and pattern_ok_expected and camp != expected_campaign:
        add("CAMPAIGN_NAME_DIFFERS", "utm_campaign", camp, expected_campaign, "suggested")
        fixed["utm_campaign"] = expected_campaign

    # Ad-level content tag.
    ad_slug = slug(res.ad_name)
    if "utm_content" in rules.get("recommended_params", []):
        if not fixed.get("utm_content"):
            add("CONTENT_MISSING", "utm_content", "(missing)", ad_slug or "ad name", "auto" if ad_slug else "manual")
            if ad_slug:
                fixed["utm_content"] = ad_slug
        elif ad_slug and fixed["utm_content"] != ad_slug:
            add("CONTENT_NOT_AD_NAME", "utm_content", fixed["utm_content"], ad_slug, "suggested")
            fixed["utm_content"] = ad_slug

    # Rebuild: other params first (kept as-is), then UTM tags in a fixed order.
    ordered = [(k, fixed[k]) for k in UTM_ORDER if fixed.get(k)] + \
              [(k, v) for k, v in fixed.items() if k not in UTM_ORDER and v]
    query = urlencode(other_params + ordered, quote_via=quote, safe="_-")
    res.suggested_url = urlunsplit((scheme, parts.netloc.lower(), parts.path or "/", query, fragment))
    original_utm = {k: slug(v[0]) for k, v in utm_values.items()}
    res.changed_params = [k for k, _ in ordered if original_utm.get(k) != fixed[k] or k not in utm_values
                          or utm_values[k][0] != fixed[k]]
    return res


# ---------------------------------------------------------------- cross-row checks
def cross_row_checks(results: list[RowResult], rows: list[dict]) -> None:
    by_id = {r.row_id: r for r in results}

    def add(res: RowResult, code, param, found, expected, fix):
        severity, why = ISSUE_CATALOG[code]
        res.issues.append(Issue(code, severity, param, found, expected, fix, why))

    # Exact duplicate rows (same ad, same URL).
    seen: dict[tuple, str] = {}
    for row in rows:
        key = (row.get("platform"), row.get("ad_name"), (row.get("destination_url") or "").strip())
        if key in seen:
            add(by_id[row["row_id"]], "DUPLICATE_ROW", "row", row["row_id"], f"same as {seen[key]}", "none")
        else:
            seen[key] = row["row_id"]

    # One platform campaign tagged with several utm_campaign values (original values).
    camp_values: dict[str, set] = defaultdict(set)
    for row in rows:
        q = dict(parse_qsl(urlsplit(row.get("destination_url", "")).query))
        if q.get("utm_campaign"):
            camp_values[row.get("campaign_name", "")].add(q["utm_campaign"])
    for row in rows:
        values = camp_values.get(row.get("campaign_name", ""), set())
        q = dict(parse_qsl(urlsplit(row.get("destination_url", "")).query))
        if len(values) > 1 and q.get("utm_campaign") and q["utm_campaign"] != slug(row.get("campaign_name", "")):
            add(by_id[row["row_id"]], "CAMPAIGN_INCONSISTENT", "utm_campaign", q["utm_campaign"],
                f"{len(values)} values seen for {row.get('campaign_name')}", "suggested")

    # Two different ads in one campaign sharing utm_content (original values).
    content_ads: dict[tuple, set] = defaultdict(set)
    for row in rows:
        q = dict(parse_qsl(urlsplit(row.get("destination_url", "")).query))
        if q.get("utm_content"):
            content_ads[(row.get("campaign_name"), q["utm_content"])].add(row.get("ad_name"))
    for row in rows:
        q = dict(parse_qsl(urlsplit(row.get("destination_url", "")).query))
        ads = content_ads.get((row.get("campaign_name"), q.get("utm_content")), set())
        if q.get("utm_content") and len(ads) > 1 and q["utm_content"] != slug(row.get("ad_name", "")):
            add(by_id[row["row_id"]], "CONTENT_COLLISION", "utm_content", q["utm_content"],
                "unique per ad: " + ", ".join(sorted(ads)), "suggested")


def score(results: list[RowResult], rules: dict) -> None:
    penalty = rules["score_penalty"]
    for res in results:
        sev = Counter(i.severity for i in res.issues)
        res.score = max(0, 100 - sum(penalty.get(s, 0) * n for s, n in sev.items()))
        res.status = "fail" if sev["error"] else "warn" if sev["warning"] else "pass"


# ---------------------------------------------------------------- four-layer summary
def build_summary(results: list[RowResult], rules: dict, input_path: Path | None, run_at: str) -> dict:
    unique = [r for r in results if not any(i.code == "DUPLICATE_ROW" for i in r.issues)]
    status = Counter(r.status for r in results)
    codes = Counter(i.code for r in results for i in r.issues if i.severity != "info")
    platform = defaultdict(list)
    for r in results:
        platform[r.platform or "(none)"].append(r)
    fixes = Counter(i.fix for r in results for i in r.issues if i.severity != "info")
    health = round(sum(r.score for r in unique) / len(unique), 1) if unique else 0.0
    manual = [r.row_id for r in results if r.needs_manual_review]
    to_fix = [r for r in results if r.status != "pass"]
    return {
        "service": "utm_tracking_checker",
        "version": "v0.1-sample",
        "run_at_utc": run_at,
        "observed": {
            "input_file": input_path.name if input_path else "(pasted URL)",
            "input_sha256": sha256_of(input_path) if input_path else None,
            "rules_version": rules["rules_version"],
            "rows_read": len(results),
            "unique_ad_urls": len(unique),
            "row_ids": [r.row_id for r in results],
            "platforms": sorted(platform),
        },
        "analysed": {
            "tracking_health_score": health,
            "status_counts": {k: status.get(k, 0) for k in ("pass", "warn", "fail")},
            "issue_counts": dict(codes.most_common()),
            "by_platform": {p: {"urls": len(rs), "fail": sum(r.status == "fail" for r in rs),
                                "avg_score": round(sum(r.score for r in rs) / len(rs), 1)} for p, rs in sorted(platform.items())},
            "fix_type_counts": dict(fixes),
        },
        "proposed": {
            "urls_to_fix": len(to_fix),
            "auto_fixable_issues": fixes.get("auto", 0),
            "suggested_fixes_to_confirm": fixes.get("suggested", 0),
            "manual_review_rows": manual,
            "fixes": [{"row_id": r.row_id, "status": r.status, "changed_params": r.changed_params,
                       "suggested_url": r.suggested_url} for r in to_fix],
        },
        "justified": {
            "why_each_issue_matters": {c: ISSUE_CATALOG[c][1] for c in codes},
            "assumptions": [
                "ASSUMPTION: the approved naming rules file is the single source of truth for allowed values.",
                "ASSUMPTION: the platform column is correct, so a tag that contradicts it is the error.",
                "ASSUMPTION: utm_content should equal the ad name so ad cost and ad sessions can be joined.",
            ],
            "confidence": "high for auto fixes (deterministic rules); medium for suggested fixes (alias, fuzzy or platform inference); none for manual rows",
            "risks": [
                "Changing live URLs resets platform learning on some ad types; apply fixes at the next creative refresh where possible.",
                "Fuzzy matches (for example 'linkdin' -> 'linkedin') must be confirmed by a person.",
            ],
            "what_would_change_the_answer": [
                "A different naming-rules file (new allowed values or campaign pattern).",
                "A corrected platform column in the export.",
            ],
            "human_approval": "Suggested URLs are not pushed to any ad platform. A person copies or approves them.",
        },
    }


# ---------------------------------------------------------------- outputs
def write_csv(results: list[RowResult], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["row_id", "platform", "campaign_name", "ad_name", "status", "score", "issue_codes",
                    "issues", "changed_params", "needs_manual_review", "original_url", "suggested_url"])
        for r in results:
            w.writerow([r.row_id, r.platform, r.campaign_name, r.ad_name, r.status, r.score,
                        ";".join(i.code for i in r.issues),
                        " | ".join(f"{i.param}: '{i.found}' -> '{i.expected}' ({i.severity}, {i.fix})" for i in r.issues),
                        ";".join(r.changed_params), r.needs_manual_review, r.original_url, r.suggested_url])


def highlight_url(url: str, changed: list[str]) -> str:
    out = html.escape(url)
    for key in changed:
        out = re.sub(rf"({re.escape(key)}=[^&]*)", r"<mark>\1</mark>", out)
    return out


def write_html(results: list[RowResult], summary: dict, path: Path) -> None:
    a, p, o = summary["analysed"], summary["proposed"], summary["observed"]
    sc = a["status_counts"]
    max_issue = max(a["issue_counts"].values(), default=1)
    issue_bars = "".join(
        f'<div class="bar-row"><span class="bar-label">{html.escape(code.replace("_", " ").title())}</span>'
        f'<span class="bar-track"><span class="bar" style="width:{n / max_issue * 100:.0f}%"></span></span>'
        f'<span class="bar-n">{n}</span></div>' for code, n in a["issue_counts"].items())
    plat_rows = "".join(
        f"<tr><td>{html.escape(pf)}</td><td class=num>{d['urls']}</td><td class=num>{d['fail']}</td>"
        f"<td class=num><span class='pill {('ok' if d['avg_score'] >= 80 else 'warn' if d['avg_score'] >= 50 else 'bad')}'>{d['avg_score']:.0f}</span></td></tr>"
        for pf, d in a["by_platform"].items())
    body = []
    for r in results:
        issues = "".join(
            f"<li class='sev-{i.severity}'><b>{html.escape(i.code.replace('_', ' ').lower())}</b> "
            f"<code>{html.escape(i.param)}</code> {html.escape(i.found)} &rarr; <b>{html.escape(i.expected)}</b> "
            f"<span class='fix'>{i.fix}</span></li>" for i in r.issues) or "<li class='sev-ok'>All checks passed</li>"
        body.append(
            f"<tr class='row-{r.status}'><td><b>{r.row_id}</b><br><span class=muted>{html.escape(r.platform)}</span></td>"
            f"<td>{html.escape(r.ad_name)}<br><span class=muted>{html.escape(r.campaign_name)}</span></td>"
            f"<td><span class='status {r.status}'>{r.status}</span><div class=score>{r.score}</div></td>"
            f"<td><ul class=issues>{issues}</ul></td>"
            f"<td class=url><div class='orig{' keep' if r.status == 'pass' else ''}'>{html.escape(r.original_url)}</div>"
            f"<div class=sugg>{highlight_url(r.suggested_url, r.changed_params) if r.status != 'pass' else '<span class=muted>No change</span>'}</div></td></tr>")
    why = "".join(f"<li><b>{html.escape(c.replace('_', ' ').title())}:</b> {html.escape(t)}</li>"
                  for c, t in summary["justified"]["why_each_issue_matters"].items())
    assumptions = "".join(f"<li>{html.escape(t)}</li>" for t in summary["justified"]["assumptions"])
    risks = "".join(f"<li>{html.escape(t)}</li>" for t in summary["justified"]["risks"])
    health = a["tracking_health_score"]
    ring = 2 * 3.14159 * 42
    doc = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>UTM Tracking Checker report</title>
<style>{REPORT_CSS}</style></head><body>
<header><div><h1>UTM Tracking Checker</h1><p>Rules <code>{html.escape(o['rules_version'])}</code> &middot; input <code>{html.escape(o['input_file'])}</code> &middot; run {summary['run_at_utc']} UTC</p></div>
<span class=tag>Sample output &middot; rule-based &middot; not wired to the platform</span></header>
<main>
<section class=kpis>
 <div class="kpi hero"><svg viewBox="0 0 100 100" width=96 height=96><circle cx=50 cy=50 r=42 class=ring-bg /><circle cx=50 cy=50 r=42 class=ring style="stroke-dasharray:{ring * health / 100:.1f} {ring:.1f}"/><text x=50 y=56 text-anchor=middle>{health:.0f}</text></svg><div><div class=k-label>Tracking health</div><div class=k-sub>average URL score out of 100</div></div></div>
 <div class=kpi><div class=k-label>URLs checked</div><div class=k-val>{o['rows_read']}</div><div class=k-sub>{o['unique_ad_urls']} unique ad URLs</div></div>
 <div class="kpi ok"><div class=k-label>Pass</div><div class=k-val>{sc['pass']}</div></div>
 <div class="kpi warn"><div class=k-label>Warnings</div><div class=k-val>{sc['warn']}</div></div>
 <div class="kpi bad"><div class=k-label>Fail</div><div class=k-val>{sc['fail']}</div></div>
 <div class=kpi><div class=k-label>Auto-fixable issues</div><div class=k-val>{p['auto_fixable_issues']}</div><div class=k-sub>{p['suggested_fixes_to_confirm']} to confirm &middot; {len(p['manual_review_rows'])} manual</div></div>
</section>
<section class=grid2>
 <div class=panel><h2><span class="layer analysed">Analysed</span> Issues found</h2>{issue_bars}</div>
 <div class=panel><h2><span class="layer analysed">Analysed</span> Health by platform</h2><table><thead><tr><th>Platform</th><th class=num>URLs</th><th class=num>Fail</th><th class=num>Score</th></tr></thead><tbody>{plat_rows}</tbody></table></div>
</section>
<section class=panel><h2><span class="layer proposed">Proposed</span> URL-by-URL results and suggested fixes</h2>
<p class=muted>Highlighted parts of the suggested URL are the tags that changed. Fix type: <b>auto</b> deterministic, <b>suggested</b> inferred (confirm), <b>manual</b> needs a person.</p>
<table class=results><thead><tr><th>Row</th><th>Ad / campaign</th><th>Status</th><th>Issues</th><th>Original &rarr; suggested URL</th></tr></thead><tbody>{''.join(body)}</tbody></table></section>
<section class=panel><h2><span class="layer justified">Justified</span> Why these fixes</h2><div class=grid2><div><h3>Why each issue matters</h3><ul>{why}</ul></div><div><h3>Assumptions</h3><ul>{assumptions}</ul><h3>Risks</h3><ul>{risks}</ul><h3>Confidence</h3><p>{html.escape(summary['justified']['confidence'])}</p><h3>Approval</h3><p>{html.escape(summary['justified']['human_approval'])}</p></div></div></section>
</main></body></html>"""
    path.write_text(doc, encoding="utf-8")


REPORT_CSS = """
:root{--brand:#2f5597;--ink:#1f2937;--muted:#5b6474;--line:#dbe4f0;--bg:#f4f6fa;--ok:#2e7d32;--okbg:#e3f2e5;--warn:#9a6b00;--warnbg:#fff4d6;--bad:#b3261e;--badbg:#fde4e2}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg)}
header{display:flex;justify-content:space-between;align-items:center;padding:20px 28px;background:linear-gradient(120deg,#1e3a6e,#2f5597 60%,#4a74c9);color:#fff}
header h1{margin:0;font-size:22px}header p{margin:4px 0 0;opacity:.85}header code{background:rgba(255,255,255,.15);padding:1px 6px;border-radius:4px}
.tag{background:rgba(255,255,255,.18);padding:6px 12px;border-radius:999px;font-size:12px}
main{padding:20px 28px;display:flex;flex-direction:column;gap:16px;max-width:1500px;margin:0 auto}
.kpis{display:grid;grid-template-columns:2fr repeat(5,1fr);gap:12px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-shadow:0 1px 2px rgba(16,24,40,.05)}
.kpi.hero{display:flex;gap:14px;align-items:center}.k-label{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.k-val{font-size:28px;font-weight:700;margin-top:4px}.k-sub{font-size:12px;color:var(--muted)}
.kpi.ok{border-top:4px solid var(--ok)}.kpi.warn{border-top:4px solid #e0a800}.kpi.bad{border-top:4px solid var(--bad)}
.ring-bg{fill:none;stroke:#e6ecf5;stroke-width:10}.ring{fill:none;stroke:var(--brand);stroke-width:10;stroke-linecap:round;transform:rotate(-90deg);transform-origin:50% 50%}
svg text{font-size:24px;font-weight:700;fill:var(--ink)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:0 1px 2px rgba(16,24,40,.05)}
h2{font-size:15px;margin:0 0 12px;display:flex;gap:8px;align-items:center}h3{font-size:13px;margin:10px 0 4px}
.layer{font-size:10px;text-transform:uppercase;letter-spacing:.06em;padding:2px 8px;border-radius:999px;color:#fff}
.layer.observed{background:#2f5597}.layer.analysed{background:#3f6b2a}.layer.proposed{background:#6b4a8a}.layer.justified{background:#7a5a0c}.layer.projected{background:#666}
.bar-row{display:grid;grid-template-columns:180px 1fr 32px;gap:10px;align-items:center;margin:6px 0}
.bar-label{font-size:12px}.bar-track{background:#eef2f8;border-radius:999px;height:10px;overflow:hidden}.bar{display:block;height:100%;background:var(--brand);border-radius:999px}.bar-n{font-weight:600;text-align:right}
table{width:100%;border-collapse:collapse}th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);border-bottom:1px solid var(--line);padding:8px}
td{padding:8px;border-bottom:1px solid #eef2f8;vertical-align:top}.num{text-align:right}
.pill{padding:2px 10px;border-radius:999px;font-weight:600}.pill.ok{background:var(--okbg);color:var(--ok)}.pill.warn{background:var(--warnbg);color:var(--warn)}.pill.bad{background:var(--badbg);color:var(--bad)}
.status{display:inline-block;padding:2px 10px;border-radius:999px;font-size:11px;font-weight:700;text-transform:uppercase}
.status.pass{background:var(--okbg);color:var(--ok)}.status.warn{background:var(--warnbg);color:var(--warn)}.status.fail{background:var(--badbg);color:var(--bad)}
.score{font-size:18px;font-weight:700;margin-top:4px}.muted{color:var(--muted);font-size:12px}
.row-fail td:first-child{box-shadow:inset 3px 0 0 var(--bad)}.row-warn td:first-child{box-shadow:inset 3px 0 0 #e0a800}.row-pass td:first-child{box-shadow:inset 3px 0 0 var(--ok)}
ul.issues{margin:0;padding-left:16px;font-size:12px}ul.issues li{margin:2px 0}.sev-error b{color:var(--bad)}.sev-warning b{color:var(--warn)}.sev-info b{color:var(--muted)}.sev-ok{color:var(--ok)}
.fix{font-size:10px;background:#eef2f8;border-radius:4px;padding:0 5px;color:var(--muted)}
td.url{max-width:520px;font-family:Consolas,monospace;font-size:11px;word-break:break-all}.orig{color:var(--muted);text-decoration:line-through;text-decoration-color:#c9a3a0}.sugg{margin-top:4px;color:var(--ink)}.orig.keep{text-decoration:none;color:var(--ink)}
mark{background:#d7f0db;color:#14532d;border-radius:3px;padding:0 2px}
@media(max-width:1000px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2{grid-template-columns:1fr}}
"""


# ---------------------------------------------------------------- entry points
def run(rows: list[dict], rules: dict, out_dir: Path, input_path: Path | None) -> dict:
    results = [check_row(row, rules) for row in rows]
    cross_row_checks(results, rows)
    score(results, rules)
    run_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    summary = build_summary(results, rules, input_path, run_at)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(results, out_dir / "utm_check_results.csv")
    (out_dir / "utm_check_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out_dir / "utm_check_row_details.json").write_text(
        json.dumps([asdict(r) for r in results], indent=2), encoding="utf-8")
    write_html(results, summary, out_dir / "utm_check_report.html")
    return summary


def check_single_url(url: str, platform: str, campaign_name: str, ad_name: str, rules: dict) -> dict:
    """Paste-one-URL mode (the API a future UI tab would call)."""
    row = {"row_id": "PASTE", "platform": platform, "campaign_name": campaign_name, "ad_name": ad_name,
           "destination_url": url}
    res = check_row(row, rules)
    score([res], rules)
    return asdict(res)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input")
    ap.add_argument("--rules")
    ap.add_argument("--out")
    ap.add_argument("--url", help="check one pasted URL instead of a CSV")
    ap.add_argument("--platform", default="")
    ap.add_argument("--campaign-name", default="")
    ap.add_argument("--ad-name", default="")
    args = ap.parse_args(argv)
    rules = load_rules(env_path(args.rules, "UTM_RULES_PATH", ROOT / "config" / "naming_rules.json"))
    if args.url:
        print(json.dumps(check_single_url(args.url, args.platform, args.campaign_name, args.ad_name, rules), indent=2))
        return 0
    input_path = env_path(args.input, "UTM_INPUT_PATH", ROOT / "sample_data" / "campaign_urls.csv")
    out_dir = env_path(args.out, "UTM_OUTPUT_DIR", ROOT / "output")
    summary = run(load_rows(input_path), rules, out_dir, input_path)
    a = summary["analysed"]
    print(f"Checked {summary['observed']['rows_read']} URLs | health {a['tracking_health_score']} | "
          f"pass {a['status_counts']['pass']} warn {a['status_counts']['warn']} fail {a['status_counts']['fail']}")
    print(f"Outputs in {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
