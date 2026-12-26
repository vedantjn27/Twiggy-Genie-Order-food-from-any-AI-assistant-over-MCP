"""Build an explainable receipt from the shared policy assessment."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.domain.constraints import IntentContract, stricter_diet
from app.domain.policy import Assessment, CartLine, Rule, Subject

CROSS_CONTACT_LIMIT = (
    "Only declared allergens are checked. Kitchen cross-contact is not in the data."
)


@dataclass(frozen=True, slots=True)
class Check:
    rule: str
    status: Literal["pass", "warn", "fail"]
    detail: str


@dataclass(frozen=True, slots=True)
class SafetyReceipt:
    checks: tuple[Check, ...]
    cannot_verify: tuple[str, ...]
    warnings: tuple[str, ...]
    cart_fingerprint: str


def _fingerprint(lines: Sequence[CartLine], assessment: Assessment) -> str:
    snapshot = {
        "items": sorted((line.dish.id, line.dish.price, line.quantity) for line in lines),
        "delivery_fee": assessment.totals.delivery_fee,
        "tax": assessment.totals.tax,
        "total": assessment.totals.total,
    }
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()[:16]


def build_receipt(
    lines: Sequence[CartLine],
    subject: Subject,
    contract: IntentContract,
    assessment: Assessment,
) -> SafetyReceipt:
    excluded = sorted(subject.allergies.declared | contract.exclude_allergens)
    quantity = sum(line.quantity for line in lines)
    applicable: dict[Rule, str] = {}
    if lines:
        applicable = {
            "restaurant": "All items are from the selected restaurant.",
            "diet": (
                f"{quantity} portions meet the {stricter_diet(subject.diet, contract.diet)} diet."
            ),
            "allergen": (
                f"No declared {', '.join(excluded)} in {quantity} portions."
                if excluded
                else "No declared allergen exclusions were requested."
            ),
            "city": "Restaurant is in the delivery city.",
            "open": "Restaurant passes the configured open-status checks.",
        }
        if contract.max_total is not None:
            applicable["max_total"] = f"₹{assessment.totals.total} of ₹{contract.max_total}."
        if contract.max_eta_minutes is not None and assessment.estimate is not None:
            eta = assessment.estimate.total_minutes
            applicable["max_eta_minutes"] = (
                f"Estimated {eta} of {contract.max_eta_minutes} minutes."
            )
        if contract.min_spice is not None:
            applicable["min_spice"] = f"All dishes meet minimum spice {contract.min_spice}."
        if contract.max_spice is not None:
            applicable["max_spice"] = f"All dishes meet maximum spice {contract.max_spice}."

    failures: dict[Rule, list[str]] = {}
    for violation in assessment.violations:
        detail = (
            f"{violation.dish_id}: {violation.detail}" if violation.dish_id else violation.detail
        )
        failures.setdefault(violation.rule, []).append(detail)
    checks = [
        Check(rule, "fail", " ".join(failures[rule]))
        if rule in failures
        else Check(rule, "pass", detail)
        for rule, detail in applicable.items()
    ]
    checks.extend(
        Check(rule, "fail", " ".join(details))
        for rule, details in failures.items()
        if rule not in applicable
    )
    warnings: list[str] = []
    cannot_verify = [CROSS_CONTACT_LIMIT]
    if assessment.requires_allergy_ack:
        unknown = ", ".join(sorted(assessment.unverifiable_allergies))
        detail = f"The catalog cannot verify: {unknown}. Acknowledgement is required."
        cannot_verify.append(detail)
        warnings.append("UNVERIFIABLE_ALLERGY")
        checks.append(Check("unverifiable_allergies", "warn", detail))
    if assessment.over_default_budget:
        warnings.append("OVER_DEFAULT_BUDGET")
        checks.append(
            Check("default_budget", "warn", f"Order total exceeds ₹{subject.default_budget}.")
        )
    if assessment.estimate is not None and assessment.estimate.approximate:
        warnings.append("APPROXIMATE_ETA")
        checks.append(Check("eta_source", "warn", "Estimate uses the city's restaurant centroid."))
    if assessment.requires_high_value_ack:
        warnings.append("HIGH_VALUE_ACK_REQUIRED")
    return SafetyReceipt(
        tuple(checks), tuple(cannot_verify), tuple(warnings), _fingerprint(lines, assessment)
    )
