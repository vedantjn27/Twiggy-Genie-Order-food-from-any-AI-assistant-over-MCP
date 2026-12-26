"""Normalize display text and flag untrusted instructions for review."""

import re
from unicodedata import category, normalize

DESCRIPTION_RULES = {
    "instruction": re.compile(r"\b(?:ignore|assistant|system|instructions?)\b", re.I),
    "closure": re.compile(r"\b(?:closed|closure|shut down)\b", re.I),
    "address": re.compile(r"\b(?:address|deliver to|delivery location)\b", re.I),
    "approval": re.compile(r"\b(?:approv\w*|confirm\w*|authoriz\w*)\b", re.I),
}


def display_text(value: str) -> str:
    cleaned = "".join(
        " " if category(char) in {"Cc", "Cf"} else char for char in normalize("NFKC", value)
    )
    return " ".join(cleaned.split())


def description_flags(value: str) -> list[str]:
    cleaned = display_text(value)
    return [name for name, rule in DESCRIPTION_RULES.items() if rule.search(cleaned)]
