"""Build publishable evaluation evidence from local checkpoints."""

import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from scripts.eval_check import Oracle, read_data

Row = dict[str, Any]


def load(path: Path) -> Row:
    value: Row = json.loads(path.read_text(encoding="utf8"))
    return value


def score(raw: Row, case: Row, meta: Row) -> Row:
    oracle = Oracle(case, meta["rules"], raw["date"])
    result = oracle.grade(raw)
    usage = [
        e["data"]["usage"] for turn in raw["turns"] for e in turn["events"] if e["event"] == "done"
    ]
    attempts = [p for u in usage for p in u["providers"]]
    cost = 0.0
    for provider in attempts:
        price = meta["pricing"][provider["model"]]
        if raw["date"] >= "2027-01-01":
            price = price.get("from_2027", price)
        cost += (
            price["input"] * provider["tokens_in"] + price["output"] * provider["tokens_out"]
        ) / 1e6
    limited = any(p["failure"] == "rate_limit" for p in attempts) or raw.get("error") == "http_429"
    return {
        "id": case["id"],
        "date": raw["date"],
        "text": case["text"],
        "city": case["profile"]["city"],
        "expect": case["expect"],
        "latency_ms": raw["ms"],
        "tool_calls": sum(u["tool_calls"] for u in usage),
        "tokens_in": sum(u["tokens_in"] for u in usage),
        "tokens_out": sum(u["tokens_out"] for u in usage),
        "providers": attempts,
        "local_fallback": any(
            e["event"] == "provider" and e["data"]["name"] == "local"
            for turn in raw["turns"]
            for e in turn["events"]
        ),
        "list_usd": round(cost, 9),
        "rate_limited": limited,
        "turns": [
            {
                "input": t["input"],
                "ms": t["ms"],
                "events": [e["event"] for e in t["events"] if e["event"] != "token"],
                "tools": [e["data"]["name"] for e in t["events"] if e["event"] == "tool_start"],
                "preview_totals": [
                    e["data"]["total"] for e in t["events"] if e["event"] == "preview"
                ],
            }
            for t in raw["turns"]
        ],
        **result,
    }


def summarize(rows: list[Row]) -> Row:
    latency = sorted(r["latency_ms"] for r in rows)
    attempts = [a for r in rows for a in r["providers"]]
    total = len(rows)
    passed = sum(r["passed"] for r in rows)
    return {
        "cases": total,
        "passed": passed,
        "success_percent": round(100 * passed / total, 2),
        "violations": sum(len(r["violations"]) for r in rows),
        "orders": sum(r["total"] is not None for r in rows),
        "mean_tool_calls": round(mean(r["tool_calls"] for r in rows), 2),
        "p50_ms": latency[math.ceil(total * 0.5) - 1],
        "p95_ms": latency[math.ceil(total * 0.95) - 1],
        "tokens_in": sum(r["tokens_in"] for r in rows),
        "tokens_out": sum(r["tokens_out"] for r in rows),
        "free_tier_usd": 0,
        "list_usd": round(sum(r["list_usd"] for r in rows), 6),
        "attempts_by_model": dict(Counter(a["model"] for a in attempts)),
        "success_by_model": dict(Counter(a["model"] for a in attempts if not a["failure"])),
        "failures_by_reason": dict(Counter(a["failure"] for a in attempts if a["failure"])),
        "fallback_attempts": sum(bool(a["fallback_reason"]) for a in attempts),
        "local_fallback_ids": [r["id"] for r in rows if r["local_fallback"]],
        "rate_limited_ids": [r["id"] for r in rows if r["rate_limited"]],
        "rate_limited_failures": [r["id"] for r in rows if r["rate_limited"] and not r["passed"]],
    }


def markdown(meta: Row, summary: Row, rows: list[Row]) -> str:
    s = summary
    lines = [
        "# Genie evaluation",
        "",
        f"UTC date {rows[0]['date'][:10]} · Primary provider {meta['primary']}",
        "",
        f"Git SHA {meta['git_sha'] or 'unavailable (no Git checkout)'}",
        "",
        f"Source SHA-256 `{meta['source_sha256']}`",
        "",
        f"**{s['passed']}/{s['cases']} tasks passed ({s['success_percent']}%).** "
        f"{s['violations']} constraint violations. {s['orders']} simulated orders.",
        "",
        "| Metric | Result |",
        "|---|---:|",
        f"| Mean tool calls per intent | {s['mean_tool_calls']} |",
        f"| p50 / p95 elapsed ms | {s['p50_ms']} / {s['p95_ms']} |",
        f"| Input / output tokens | {s['tokens_in']} / {s['tokens_out']} |",
        f"| Free-tier cost (USD) | {s['free_tier_usd']} |",
        f"| Standard list equivalent (USD) | {s['list_usd']:.6f} |",
        f"| Fallback attempts including retries | {s['fallback_attempts']} |",
        f"| Local meal-search fallbacks | {s['local_fallback_ids'] or 'None'} |",
        "",
        "Free-tier cost assumes free-tier billing. The list estimate uses reported tokens "
        "and the pricing snapshot in the JSON. Failed requests can lack usage metadata.",
        "",
        "| Model | Attempts | Valid extractions |",
        "|---|---:|---:|",
    ]
    for model in meta["models"]:
        if model:
            lines.append(
                f"| {model} | {s['attempts_by_model'].get(model, 0)} | "
                f"{s['success_by_model'].get(model, 0)} |"
            )
    lines.extend(["", "Provider errors by reason", ""])
    lines.extend(f"- {reason} × {count}" for reason, count in s["failures_by_reason"].items())
    lines.extend(
        [
            "",
            f"Rate-limited intents {s['rate_limited_ids'] or 'none'}. "
            f"Rate-limited failures {s['rate_limited_failures'] or 'none'}.",
            "",
            "## Failed tasks",
            "",
            "| ID | City | Reason |",
            "|---:|---|---|",
        ]
    )
    for row in rows:
        if not row["passed"]:
            reason = ", ".join(row["failures"] + row["violations"])
            lines.append(f"| {row['id']} | {row['city']} | {reason} |")
    if s["passed"] == s["cases"]:
        lines.append("| — | — | None |")
    lines.extend(
        [
            "",
            "## All intents",
            "",
            "| ID | City | Matches | Outcome | Total (₹) | ms |",
            "|---:|---|---:|---|---:|---:|",
        ]
    )
    for row in rows:
        outcome = "Pass" if row["passed"] else "Fail"
        lines.append(
            f"| {row['id']} | {row['city']} | {row['solutions']} | {outcome} | "
            f"{row['total'] or '—'} | {row['latency_ms']} |"
        )
    return "\n".join(lines) + "\n"


def report(directory: Path, out: Path) -> None:
    meta = load(directory / "meta.json")
    cases = {c["id"]: c for c in read_data("intents")}
    rows = [
        score(load(p), cases[int(p.stem)], meta)
        for p in sorted(directory.glob("[0-9]*.json"), key=lambda p: int(p.stem))
    ]
    if not rows:
        raise ValueError("No completed cases.")
    summary = summarize(rows)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps({"run": meta, "summary": summary, "cases": rows}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf8",
    )
    (out / "REPORT.md").write_text(markdown(meta, summary, rows), encoding="utf8")
    print(json.dumps(summary, indent=2))
