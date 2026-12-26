"""Affirmations must match the entire message, never a substring."""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field


class ConsentRules(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    affirmations: list[str] = Field(min_length=1)
    allergy_acknowledgements: list[str] = Field(min_length=1)


@dataclass(frozen=True)
class Consent:
    yes: bool
    amount: int | None = None
    allergy_ack: bool = False


def classify(message: str, rules: ConsentRules) -> Consent:
    text = " ".join(message.casefold().split()).removesuffix(".")
    if text in rules.allergy_acknowledgements:
        return Consent(False, allergy_ack=True)
    if text in rules.affirmations:
        return Consent(True)
    match = re.fullmatch(r"(.+?)(?:,\s*|\s+)(?:₹|rs\.?\s*)?([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", text)
    if match and match[1] in rules.affirmations and len(match[2]) <= 18:
        return Consent(True, int(match[2].replace(",", "")))
    return Consent(False)
