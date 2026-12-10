"""Local readers for the CH031 synthetic workbooks and report exports."""

import csv
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile


DV_ROOT = Path.home() / "Downloads" / "CH031_DV360_Synthetic_Datasets"
SET_A_ROOT = Path.home() / "Downloads" / "CH031_Set_A_Contracts_and_Media_Briefs"
SOCIAL_ROOT = Path.home() / "Downloads" / "Social_Media_Hackathon_Synthetic_Data 3"
CASE_IDS = ("DS01", "DS02", "DS03", "DS04", "DS05")
BRIEF = "00_Media_Brief_IO.xlsx"
SETTINGS = "00_SDF-LineItems.csv"
DAILY = "01_DV360_Standard_Daily_LineItem.csv"
SUPPLY = "03_DV360_Exchange_InventorySource.csv"
FLOODLIGHT = "10_DV360_Floodlight_Activity.csv"
VERIFY = "11_3P_Verification_BrandSafety_IVT.csv"
CHANGES = "12_DV360_Change_History.csv"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def cents(value: str) -> int:
    amount = Decimal(value) * 100
    if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
        raise ValueError(f"Expected a non-negative amount with at most two decimals, got {value!r}.")
    return int(amount)


def workbook(path: Path) -> dict[str, list[list[str]]]:
    with ZipFile(path) as archive:
        shared = (
            ["".join(el.text or "" for el in entry.findall(".//s:t", NS))
             for entry in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
            if "xl/sharedStrings.xml" in archive.namelist() else []
        )
        relationships = {el.attrib["Id"]: el.attrib["Target"]
                         for el in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
        summary = ET.fromstring(archive.read("xl/workbook.xml"))
        sheets = {}
        for sheet in summary.findall("s:sheets/s:sheet", NS):
            target = relationships[sheet.attrib[REL_ID]]
            target = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            rows = []
            for row in ET.fromstring(archive.read(target)).findall("s:sheetData/s:row", NS):
                values: list[str] = []
                for cell in row:
                    column = 0
                    for letter in cell.attrib["r"].rstrip("0123456789"):
                        column = column * 26 + ord(letter) - ord("A") + 1
                    values.extend([""] * (column - len(values) - 1))
                    value = cell.findtext("s:v", default="", namespaces=NS)
                    if cell.get("t") == "s":
                        value = shared[int(value)]
                    elif cell.get("t") == "inlineStr":
                        value = "".join(el.text or "" for el in cell.findall(".//s:t", NS))
                    values.append(value)
                rows.append(values)
            sheets[sheet.attrib["name"]] = rows
        return sheets


def table(rows: list[list[str]]) -> list[dict[str, str]]:
    return [dict(zip(rows[0], row)) for row in rows[1:] if row and row[0]]


def fields(rows: list[list[str]]) -> dict[str, str]:
    return {row[0]: row[1] for row in rows[1:] if len(row) >= 2 and row[0]}


def csv_rows(path: Path, dated: bool = False) -> list[dict[str, str]]:
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if dated and not row["Date"]:
                break
            rows.append(row)
    return rows


def report_date(value: str) -> date:
    return date.fromisoformat(value.replace("/", "-"))


def excel_date(value: str) -> date:
    return date(1899, 12, 30) + timedelta(days=int(Decimal(value)))


@dataclass(frozen=True)
class Line:
    id: str
    name: str
    io_id: str
    channel: str
    budget: int
    kpi: str
    target: float
    higher: bool
    frequency: int
    audience: str
    geo: str
    deal: str


@dataclass(frozen=True)
class Campaign:
    id: str
    folder: str
    advertiser: str
    objective: str
    market: str
    currency: str
    basis: str
    budget: int
    start: date
    end: date
    as_of: date
    stage: str
    conversion: str
    quality_limits: dict[str, float]
    kpi_floor: float
    io_budgets: dict[str, int]
    lines: tuple[Line, ...]
    daily: list[dict[str, str]]
    verification: list[dict[str, str]]
    floodlight: list[dict[str, str]]
    supply: list[dict[str, str]]
    changes: list[dict[str, str]]


def load_campaign(path: Path, campaign_id: str) -> Campaign:
    sheets = workbook(path / BRIEF)
    brief = fields(sheets["IO Summary"])
    currency = brief["Currency"]
    budget_column = f"Budget ({currency})"
    budget = cents(brief[f"Total budget ({currency})"])
    ios = {row["IO ID"]: cents(row[budget_column]) for row in table(sheets["Insertion Orders"])}
    settings = {row["Line Item Id"]: row for row in csv_rows(path / SETTINGS)}
    lines = []
    start, end, as_of = (excel_date(brief[k]) for k in (
        "Flight start", "Flight end", "As-of date (data available to)"))
    changes = [r for r in csv_rows(path / CHANGES) if report_date(r["Date/Time (UTC)"][:10]) <= as_of]
    for row in table(sheets["Line Items"]):
        id_ = row["Line Item ID"]
        setting = settings[id_]
        targeting = ("Audience Targeting - Include", "Geography Targeting - Include")
        # A settings export may be newer than the report. Logged changes take precedence.
        config = {key: setting[key] for key in targeting}
        for change in sorted(changes, key=lambda change: change["Date/Time (UTC)"]):
            if change["Entity ID"] == id_ and change["Field"] in config:
                config[change["Field"]] = change["New Value"]
        lines.append(Line(id_, row["Line Item"], row["IO ID"], row["Type"],
                          cents(row[budget_column]), row["KPI"], float(row["KPI target"]),
                          row["KPI direction"] == "higher is better", int(row["Frequency cap (per week)"]),
                          config[targeting[0]], config[targeting[1]],
                          setting["Private Deal Group Targeting Include"]))
    if brief["Dataset ID"] != campaign_id or not start <= as_of <= end:
        raise ValueError(f"{campaign_id}: invalid signed IO identity or flight dates.")
    if (budget != sum(ios.values()) or set(ios) != {line.io_id for line in lines}
        or any(amount != sum(line.budget for line in lines if line.io_id == id_)
               for id_, amount in ios.items())):
        raise ValueError(f"{campaign_id}: signed campaign, IO and line budgets do not reconcile.")
    guardrails = {r["Guardrail"]: float(r["Threshold"]) for r in table(sheets["Guardrails"])}

    def report(name: str) -> list[dict[str, str]]:
        return [r for r in csv_rows(path / name, dated=True)
                if start <= report_date(r["Date"]) <= as_of]

    return Campaign(
        campaign_id, path.name, brief["Advertiser"], brief["Objective"], brief["Market"],
        currency, brief["Budget basis"], budget, start, end, as_of, brief["Stage at as-of date"],
        brief["Conversion counting"].partition(": ")[2],
        {"viewability": guardrails["Viewability (minimum)"],
         "ivt": guardrails["Invalid traffic, IVT (maximum)"],
         "brand_safety": guardrails["Brand-unsafe impressions (maximum)"]},
        float(brief["Good performance if KPI index is at least"]), ios, tuple(lines),
        report(DAILY), report(VERIFY), report(FLOODLIGHT), report(SUPPLY), changes)


def load_campaigns(root: Path) -> dict[str, Campaign]:
    manifest = {r["dataset_id"]: r["folder"] for r in csv_rows(root / "datasets_manifest.csv")}
    return {id_: load_campaign(root / manifest[id_], id_) for id_ in CASE_IDS}


SOCIAL_FILES = {
    "settings": "00_Campaign_LineItems.csv", "brief": BRIEF, "daily": "01_Social_Daily_Performance.csv",
    "placement": "03_Social_Placement_Performance.csv", "conversion": "09_Social_Conversion_Events.csv",
    "changes": "10_Social_Change_History.csv",
}
HIGHER_IS_BETTER = {"ROAS"}


@dataclass(frozen=True)
class SocialLine:
    id: str
    name: str
    budget: int
    kpi: str
    target: float
    higher: bool
    audience: str
    frequency: int
    bid: str


@dataclass(frozen=True)
class SocialCampaign:
    id: str
    campaign_id: str
    folder: str
    advertiser: str
    market: str
    platform: str
    objective: str
    unit: str
    budget: int
    start: date
    end: date
    as_of: date
    lines: tuple[SocialLine, ...]
    daily: list[dict[str, str]]
    placements: list[dict[str, str]]
    conversions: list[dict[str, str]]
    changes: list[dict[str, str]]


def money_column(row: dict[str, str], prefix: str) -> str:
    """The pack labels money columns with a market-derived code (e.g. Spend_INR, Spend_USR)."""
    matches = [key for key in row if key.startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one {prefix}* column, found {matches}.")
    return matches[0]


def load_social_campaign(path: Path) -> SocialCampaign:
    key = f"SOC-{path.name[:4]}"
    brief = fields(workbook(path / BRIEF)["Campaign Brief"])
    budget_key = next(k for k in brief if k.startswith("Total Budget "))
    unit = budget_key.removeprefix("Total Budget ")
    settings = csv_rows(path / SOCIAL_FILES["settings"])
    budget_column = money_column(settings[0], "Budget_")
    start, end, as_of = (date.fromisoformat(brief[k]) for k in ("Flight Start", "Flight End", "As Of Date"))
    lines = tuple(SocialLine(
        r["Line_Item_ID"], r["Line_Item_Name"], cents(r[budget_column]), r["Primary_KPI"], float(r["KPI_Target"]),
        r["Primary_KPI"] in HIGHER_IS_BETTER, r["Audience"], int(r["Frequency_Cap"]), r["Bid_Strategy"],
    ) for r in settings)
    budget = cents(brief[budget_key])
    if (budget != sum(line.budget for line in lines) or not start <= as_of <= end
            or {r["Campaign_ID"] for r in settings} != {brief["Campaign ID"]}
            or {r["Platform"] for r in settings} != {brief["Platform"]}):
        raise ValueError(f"{key}: brief, line budgets, platform or flight dates do not reconcile.")

    def report(name: str) -> list[dict[str, str]]:
        return [r for r in csv_rows(path / SOCIAL_FILES[name], dated=True)
                if start <= report_date(r["Date"]) <= as_of]

    daily = report("daily")
    if {r["Platform"] for r in daily} != {brief["Platform"]}:
        raise ValueError(f"{key}: daily report mixes platforms.")
    # Rows written by the data generator name the injected issue; they are answer-key leakage, not ops history.
    changes = [r for r in csv_rows(path / SOCIAL_FILES["changes"])
               if r["Changed_By"] != "synthetic.system" and report_date(r["Timestamp"][:10]) <= as_of]
    return SocialCampaign(
        key, brief["Campaign ID"], path.name, brief["Advertiser"], brief["Market"], brief["Platform"],
        brief["Objective"], unit, budget, start, end, as_of, lines, daily,
        report("placement"), report("conversion"), changes)


def load_social(root: Path) -> dict[str, SocialCampaign]:
    folders = sorted(p for p in root.iterdir() if p.is_dir() and re.fullmatch(r"DS\d{2}_.+", p.name))
    return {c.id: c for c in map(load_social_campaign, folders)}


def load_planning_example(root: Path) -> dict:
    folder = "A04_Cobalt_Mobile_FR"
    path = root / folder / f"{folder}_Media_Brief.xlsx"
    sheets = workbook(path)
    brief = fields(sheets["Brief Summary"])
    if brief["Brief status"] != "Ready for planning":
        raise ValueError("A04: the worked brief is not ready for planning.")
    audience = fields(sheets["Audience & Markets"])
    budget_sheet = sheets["Budget"]
    budget = fields(budget_sheet)
    headline = {r[0]: r[2] for r in budget_sheet if len(r) > 2}
    currency = headline["Total gross budget (contract)"]
    gross = cents(budget["Total gross budget (contract)"])
    working = cents(budget["Working media budget"])
    commission = Decimal(budget["Agency commission rate (inside the amount)"])
    tech = Decimal(budget["Technology fee rate (inside the amount)"])
    if Decimal(gross) * (1 - commission) * (1 - tech) != working:
        raise ValueError("A04: working media does not reconcile with the stated fee basis.")
    costs = {r[0]: (cents(r[7]), cents(r[9]), r[10]) for r in budget_sheet
             if r and re.fullmatch(r"L\d+", r[0])}
    lines = []
    for r in table(sheets["Channel Plan"]):
        signed, net, line_currency = costs[r["Line"]]
        if line_currency != currency:
            raise ValueError(f"A04: unexpected currency on {r['Line']}.")
        lines.append({
            "id": r["Line"], "channel": r["Channel"], "platform": r["Platform"],
            "role": r["Funnel role"], "placement": r["Format / placement"], "gross_cents": signed,
            "working_cents": net, "buy": r["Buying model"], "rate": float(r["Rate"]),
            "units": r["Unit type"], "source": f"{path.name} / Budget and Channel Plan / {r['Line']}",
        })
    if sum(r["gross_cents"] for r in lines) != gross or sum(r["working_cents"] for r in lines) != working:
        raise ValueError("A04: platform lines do not reconcile to the worked brief totals.")
    kpi = next(r for r in table(sheets["Objectives & KPIs"]) if r["Level"] == "Primary")
    return {
        "id": "A04", "advertiser": brief["Advertiser"], "objective": brief["Objective"],
        "goal": brief["Business objective"], "market": brief["Market"],
        "start": excel_date(brief["Flight start"]).isoformat(), "end": excel_date(brief["Flight end"]).isoformat(),
        "status": brief["Brief status"], "audience": audience["Primary audience"],
        "regions": audience["Regions"], "exclusions": audience["Exclusions"],
        "currency": currency, "gross_cents": gross, "working_cents": working,
        "basis": budget["Budget basis"], "outside_fees": budget["Fees billed outside the amount"],
        "measurement": f"{kpi['KPI']} target {currency} {kpi['Target']}. {kpi['Measurement source']}",
        "lines": lines, "source": path.name,
    }
