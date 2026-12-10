"""Campaign folder reading: DV360 footer cut, totals dropped, file roles, PII exclusion, listing (ingest/campaign_folder.py)."""
from __future__ import annotations

from pathlib import Path

from optimization_svc.ingest import campaign_folder as cf

DV360 = (
    "Date,Partner,Line Item ID,Impressions,Clicks\n"
    "2026-11-15,DV360,L1,1000,10\n"
    "2026-11-16,DV360,L1,2000,20\n"
    ",,,3000,30\n"
    "\n"
    "Report Time,2026-12-01\n"
    "Advertiser,Northwind\n"
).encode("utf-8")


def test_footer_and_totals_are_dropped_and_counted():
    frame, skipped = cf.read_csv_table(DV360, "daily.csv")
    assert len(frame) == 2
    assert list(frame["Line Item ID"]) == ["L1", "L1"]
    assert skipped >= 3  # totals row, blank line and the metadata lines


def test_a_file_without_a_date_column_keeps_every_row():
    frame, skipped = cf.read_csv_table(b"Name,Value\nA,1\nB,2\n", "sdf.csv")
    assert len(frame) == 2 and skipped == 0


def test_pii_scan_flags_contact_data_and_passes_clean_files():
    flagged = cf.pii_findings(b"Date,Changed By\n2026-11-15,anna.example@mail.com\n", "history.csv")
    clean = cf.pii_findings(DV360, "daily.csv")
    assert flagged and flagged[0]["column"] == "Changed By"
    assert clean == []


def test_listing_takes_folders_with_a_brief_and_skips_answer_keys(tmp_path: Path):
    good = tmp_path / "DS09_Test_US_Awareness"
    good.mkdir()
    (good / "00_Media_Brief_IO.xlsx").write_bytes(b"x")
    (tmp_path / "_answer_key").mkdir()
    (tmp_path / "_answer_key" / "00_Media_Brief_IO.xlsx").write_bytes(b"x")
    (tmp_path / "no_brief").mkdir()
    listed = cf.list_folders(tmp_path)
    assert [p.name for p in listed] == ["DS09_Test_US_Awareness"]
    assert cf.folder_id_of(listed[0].name) == "DS09"


def test_manifest_hashes_every_csv_and_the_brief(tmp_path: Path):
    folder = tmp_path / "DS09_Test_US_Awareness"
    folder.mkdir()
    (folder / "00_Media_Brief_IO.xlsx").write_bytes(b"brief")
    (folder / "01_daily.csv").write_bytes(DV360)
    info = cf.manifest(folder)
    assert info["brief_file"] == "00_Media_Brief_IO.xlsx"
    assert {f["file_name"] for f in info["files"]} == {"00_Media_Brief_IO.xlsx", "01_daily.csv"}
    assert len(info["manifest_sha256"]) == 64


def test_load_frames_never_reads_an_excluded_file(tmp_path: Path):
    folder = tmp_path / "DS09_Test_US_Awareness"
    folder.mkdir()
    (folder / "00_Media_Brief_IO.xlsx").write_bytes(b"brief")
    (folder / "01_daily.csv").write_bytes(DV360)
    (folder / "12_history.csv").write_bytes(b"Changed By\nanna.example@mail.com\n")
    frames = cf.load_frames(folder, exclude=("12_history.csv",))
    assert set(frames) == {"01_daily.csv"}