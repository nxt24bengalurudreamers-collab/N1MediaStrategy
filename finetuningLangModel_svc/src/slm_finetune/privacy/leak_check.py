"""S4 — leak gate: re-scan scrubbed text with a looser matcher than the scrubber.

Folds punctuation and checks joined word pairs, so "Crunch-line" or "CRUNCHLINE" still hit "Crunchline".
A hit never reports the matched term, only the rule and the line number.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .denylist import DenyTerm
from .scrubber import compile_patterns

_NON_ALNUM = re.compile(r"[^0-9A-Za-z]+")


def _fold(text: str, keep_case: bool) -> str:
    folded = _NON_ALNUM.sub(" ", text).strip()
    return folded if keep_case else folded.lower()


@dataclass(frozen=True)
class Hit:
    rule: str      # "denylist:<kind>" or "pattern:<name>"
    line_no: int   # 1-based line in the scanned text


class LeakChecker:
    def __init__(self, terms: list[DenyTerm], rules: dict):
        self.patterns = compile_patterns(rules)
        self.terms = [(t, _fold(t.text, t.case_sensitive)) for t in terms]

    def _term_hit(self, line: str, term: DenyTerm, folded_term: str) -> bool:
        folded = _fold(line, term.case_sensitive)
        if f" {folded_term} " in f" {folded} ":
            return True
        if term.case_sensitive:
            return False
        tokens = folded.split()
        joined = folded_term.replace(" ", "")
        return joined in tokens or joined in {a + b for a, b in zip(tokens, tokens[1:])}

    def scan(self, text: str, skip_terms: set[str] | None = None) -> list[Hit]:
        skip = {s.lower() for s in (skip_terms or set())}
        hits: list[Hit] = []
        for line_no, line in enumerate(text.splitlines() or [text], start=1):
            for term, folded_term in self.terms:
                if term.text.lower() in skip:
                    continue
                if self._term_hit(line, term, folded_term):
                    hits.append(Hit(f"denylist:{term.kind}", line_no))
            for name, regex, _ in self.patterns:
                if regex.search(line):
                    hits.append(Hit(f"pattern:{name}", line_no))
        return hits
