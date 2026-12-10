"""Campaign folder: list, hash, read and scan the files of one campaign (decision D-052,
doc/data/optimization_campaign_folder_v1.md section 2).

A campaign folder holds one media brief (*Media_Brief*.xlsx) and flat CSV files. Every CSV becomes a pandas DataFrame.
A DV360 report ends with a blank line and metadata: that tail is cut, and rows whose Date is not a date (totals) are
dropped. The folder named _answer_key is never read (decision D-017).
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from pathlib import Path

import pandas as pd

from platform_svc.common.helpers import ApiError
from platform_svc.services.brief import parse_brief
from platform_svc.services.pii import scan_table

BRIEF_PATTERN = "*Media_Brief*.xlsx"
DATE_PATTERN = r"^\d{4}[/-]\d{2}[/-]\d{2}$"
# Office lock files (~$name.xlsx) are skipped wherever the brief is looked up.
_FOLDER_ID = re.compile(r"^(DS\d+)_")


def folder_id_of(name: str) -> str:
    match = _FOLDER_ID.match(name)
    return match.group(1) if match else name


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_brief(folder: Path) -> Path | None:
    matches = sorted(p for p in folder.glob(BRIEF_PATTERN) if p.is_file() and not p.name.startswith("~$"))
    if len(matches) > 1:
        raise ApiError(422, "BRIEF_INVALID", "the folder holds more than one media brief",
                       {"files": [m.name for m in matches]})
    return matches[0] if matches else None


def list_folders(root: Path) -> list[Path]:
    """Campaign folders under the data root that hold a media brief. _answer_key and other _ folders are skipped."""
    if not root.is_dir():
        return []
    folders = []
    for path in sorted(root.iterdir()):
        if not path.is_dir() or path.name.startswith("_"):
            continue
        if any(p.is_file() and not p.name.startswith("~$") for p in path.glob(BRIEF_PATTERN)):
            folders.append(path)
    return folders


def csv_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".csv")


def manifest(folder: Path) -> dict:
    """Every file with its sha256, and one sha256 over all of them (the manifest)."""
    brief = find_brief(folder)
    files = []
    for path in csv_files(folder) + ([brief] if brief else []):
        data = path.read_bytes()
        files.append({"file_name": path.name, "sha256": sha256_of(data), "size_bytes": len(data),
                      "kind": "brief" if brief and path == brief else "csv"})
    listing = "\n".join(f"{f['file_name']}:{f['sha256']}" for f in sorted(files, key=lambda f: f["file_name"]))
    return {"folder_name": folder.name, "folder_id": folder_id_of(folder.name),
            "brief_file": brief.name if brief else None, "files": files,
            "manifest_sha256": sha256_of(listing.encode("utf-8")),
            "size_bytes": sum(f["size_bytes"] for f in files)}


def read_csv_table(data: bytes, name: str = "file") -> tuple[pd.DataFrame, int]:
    """The table of one CSV, as text cells. Returns (DataFrame, rows skipped as footer or total)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ApiError(422, "DATA_INVALID", f"{name} is not UTF-8 text") from None
    lines = text.splitlines()
    cut = next((i for i, line in enumerate(lines) if i > 0 and not line.strip()), len(lines))
    reader = list(csv.reader(lines[:cut]))
    if not reader:
        raise ApiError(422, "DATA_INVALID", f"{name} is empty")
    header = [h.strip() for h in reader[0]]
    body = []
    for cells in reader[1:]:
        if not any(c.strip() for c in cells):
            continue
        body.append((cells + [""] * len(header))[:len(header)])
    frame = pd.DataFrame(body, columns=header, dtype=object)
    skipped = len(lines) - cut
    if "Date" in header and len(frame):
        keep = frame["Date"].astype(str).str.strip().str.match(DATE_PATTERN)
        skipped += int((~keep).sum())
        frame = frame[keep].reset_index(drop=True)
    return frame, skipped


def pii_findings(data: bytes, name: str) -> list[dict]:
    """PII scan of one CSV (the same rule as the upload gate). Empty list when clean."""
    text = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    return scan_table(rows[0], rows[1:])


def load_frames(folder: Path, exclude: tuple[str, ...] = ()) -> dict[str, dict]:
    """Every CSV of the folder as {file name: {"df", "sha256", "size_bytes", "footer_rows_skipped", "bytes"}}.
    Files in exclude (for example files the PII scan flagged at selection) are never read."""
    frames = {}
    for path in csv_files(folder):
        if path.name in exclude:
            continue
        data = path.read_bytes()
        frame, skipped = read_csv_table(data, path.name)
        frames[path.name] = {"df": frame, "sha256": sha256_of(data), "size_bytes": len(data),
                             "footer_rows_skipped": skipped, "bytes": data}
    return frames


def read_brief(folder: Path) -> tuple[dict, bytes, str]:
    """The brief facts (platform parser), the brief bytes and the brief file name."""
    brief_path = find_brief(folder)
    if brief_path is None:
        raise ApiError(422, "BRIEF_INVALID", "the folder has no media brief", {"folder": folder.name})
    data = brief_path.read_bytes()
    return parse_brief(data), data, brief_path.name


def frame_csv(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8")


def find_file(folder: Path, pattern: str) -> Path | None:
    """The first CSV of the folder matching a glob pattern (case as on disk), or None."""
    matches = sorted(p for p in folder.glob(pattern) if p.is_file())
    return matches[0] if matches else None


SDF_LI_FIELDS = ("Bid Strategy Type", "Bid Strategy Unit", "Bid Strategy Value", "Frequency Exposures",
                 "Frequency Period", "Pacing", "Pacing Rate", "Creative Assignments", "Geography Targeting - Include",
                 "Viewability Targeting Active View", "Inventory Source Targeting - Include",
                 "Audience Targeting - Include", "Brand Safety Custom Settings", "Status")
SDF_IO_FIELDS = ("Status", "Pacing", "Pacing Rate", "Kpi Type", "Kpi Value", "Frequency Exposures", "Frequency Period",
                 "Budget Segments", "Auto Budget Allocation")


def sdf_settings(frame: pd.DataFrame | None, id_column: str, fields: tuple[str, ...]) -> dict[str, dict]:
    """{id: {field: value}} for the SDF settings the model may change (bid, frequency, targeting). Empty if no file."""
    if frame is None or id_column not in frame.columns:
        return {}
    out = {}
    for record in frame.to_dict(orient="records"):
        key = str(record.get(id_column, "")).strip().replace(".0", "")
        if key:
            out[key] = {f: str(record[f]).strip() for f in fields if f in record and str(record[f]).strip()}
    return out
