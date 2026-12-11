"""S3 — scrub learnings text: patterns first (e-mail, URL, money, dates, ids), then deny-list names.

Patterns go first so an e-mail or URL that contains a brand is replaced whole.
"""
from __future__ import annotations

import re
from collections import Counter

from .denylist import DenyTerm

_SEP = r"[\s\-_.&']*"


def term_regex(term: DenyTerm) -> re.Pattern:
    words = [w for w in re.split(r"[\s\-_/&.,']+", term.text) if w]
    body = _SEP.join(re.escape(w) for w in words)
    pattern = rf"(?<![A-Za-z0-9]){body}(?P<poss>['’]s)?(?![A-Za-z0-9])"
    return re.compile(pattern) if term.case_sensitive else re.compile(pattern, re.IGNORECASE)


def compile_patterns(rules: dict) -> list[tuple[str, re.Pattern, str]]:
    return [(p["name"], re.compile(p["regex"]), p["replace"]) for p in rules["patterns"]]


class Scrubber:
    def __init__(self, terms: list[DenyTerm], rules: dict):
        self.patterns = compile_patterns(rules)
        self.replacements = rules["replacements"]
        self.terms = [(t, term_regex(t)) for t in terms]

    def scrub(self, text: str) -> tuple[str, Counter]:
        counts: Counter = Counter()
        for name, regex, replace in self.patterns:
            text, n = regex.subn(replace, text)
            if n:
                counts[f"pattern:{name}"] += n
        for term, regex in self.terms:
            repl = self.replacements[term.kind]

            def _sub(m: re.Match, repl=repl) -> str:
                return repl + ("'s" if m.group("poss") else "")

            text, n = regex.subn(_sub, text)
            if n:
                counts[f"name:{term.kind}"] += n
        return text, counts
