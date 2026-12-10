"""Playbook text for the prompt (decision D-062). The whole playbook is given to the model.

A .pptx is read slide by slide with the standard library (no extra package). A .md or .txt file is read as is.
The text is cached per file path and modification time.
"""
from __future__ import annotations

import re
import zipfile
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from platform_svc.common.helpers import ApiError

from .config import resolve

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _pptx_text(path: Path) -> tuple[str, int]:
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
        names.sort(key=lambda n: int(re.findall(r"\d+", n)[0]))
        blocks = []
        for number, name in enumerate(names, start=1):
            root = ET.fromstring(z.read(name))
            paras = []
            for para in root.iter(_A + "p"):
                text = "".join(t.text or "" for t in para.iter(_A + "t")).strip()
                if text:
                    paras.append(text)
            if paras:
                blocks.append(f"Slide {number}:\n" + "\n".join(paras))
    return "\n\n".join(blocks), len(names)


@lru_cache(maxsize=4)
def _load(path_text: str, mtime: float) -> tuple[str, int]:
    path = Path(path_text)
    if path.suffix.lower() == ".pptx":
        return _pptx_text(path)
    text = path.read_text(encoding="utf-8")
    return text, text.count("\nSlide ") + (1 if text.startswith("Slide ") else 0)


def load_playbook(playbook_file: str) -> dict:
    path = resolve(playbook_file)
    if not path.exists():
        raise ApiError(500, "PLAYBOOK_MISSING", "the playbook file set in STRATEGY_PLAYBOOK_FILE was not found")
    text, slides = _load(str(path), path.stat().st_mtime)
    return {"file": path.name, "slides": slides, "chars": len(text), "text": text}
