#!/usr/bin/env python3
"""
Daily stock restock checker.

Reads a warehouse stock CSV, flags items at or below their reorder
threshold, and produces a console report, simulated email alert, and
restock_report.csv for the morning warehouse team.
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path
from typing import Any


# Target stock level = threshold * this factor (healthy buffer above minimum).
HEALTHY_STOCK_MULTIPLIER = 2.0
CRITICAL_RATIO = 0.25  # Critical when quantity < 25% of threshold


def parse_int(value: str | None, field: str, row_num: int) -> int | None:
    """Parse a non-negative integer; return None if missing or invalid."""
    if value is None:
        print(f"  [skip row {row_num}] missing {field}", file=sys.stderr)
        return None
    text = value.strip()
    if not text:
        print(f"  [skip row {row_num}] empty {field}", file=sys.stderr)
        return None
    try:
        number = int(text)
    except ValueError:
        print(
            f"  [skip row {row_num}] invalid {field}={value!r} (expected integer)",
            file=sys.stderr,
        )
        return None
    if number < 0:
        print(
            f"  [skip row {row_num}] negative {field}={number}",
            file=sys.stderr,
        )
        return None
    return number


def load_stock(csv_path: Path) -> list[dict[str, Any]]:
    """
    Read stock.csv into a list of dictionaries.

    Each dict: item_name (str), quantity (int), reorder_threshold (int).
    Malformed or incomplete rows are skipped with a stderr warning.
    """
    items: list[dict[str, Any]] = []

    if not csv_path.exists():
        raise FileNotFoundError(f"Stock file not found: {csv_path}")

    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"item_name", "quantity", "reorder_threshold"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError(
                "CSV must include columns: item_name, quantity, reorder_threshold"
            )

        for row_num, row in enumerate(reader, start=2):
            name = (row.get("item_name") or "").strip()
            if not name:
                print(f"  [skip row {row_num}] missing item_name", file=sys.stderr)
                continue

            quantity = parse_int(row.get("quantity"), "quantity", row_num)
            if quantity is None:
                continue
            threshold = parse_int(
                row.get("reorder_threshold"), "reorder_threshold", row_num
            )
            if threshold is None:
                continue
            if threshold == 0:
                print(
                    f"  [skip row {row_num}] reorder_threshold cannot be 0 for {name}",
                    file=sys.stderr,
                )
                continue

            items.append(
                {
                    "item_name": name,
                    "quantity": quantity,
                    "reorder_threshold": threshold,
                }
            )

    return items


def classify_priority(quantity: int, threshold: int) -> str:
    """Critical if below 25% of threshold; otherwise Low when at/below threshold."""
    if quantity < threshold * CRITICAL_RATIO:
        return "Critical"
    return "Low"


def suggest_reorder_qty(quantity: int, threshold: int) -> int:
    """
    Units to order so stock reaches a healthy level (2x threshold).

    Always at least enough to get back to the threshold.
    """
    target = int(threshold * HEALTHY_STOCK_MULTIPLIER)
    return max(threshold - quantity, target - quantity, 0)


def find_restock_needed(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return items at or below threshold, enriched with priority and reorder qty."""
    flagged: list[dict[str, Any]] = []

    for item in items:
        quantity = item["quantity"]
        threshold = item["reorder_threshold"]

        if quantity <= threshold:
            priority = classify_priority(quantity, threshold)
            reorder_qty = suggest_reorder_qty(quantity, threshold)
            flagged.append(
                {
                    **item,
                    "priority": priority,
                    "reorder_qty": reorder_qty,
                }
            )

    # Critical first, then Low; within each group, lowest stock first.
    priority_rank = {"Critical": 0, "Low": 1}
    flagged.sort(
        key=lambda row: (priority_rank[row["priority"]], row["quantity"], row["item_name"])
    )
    return flagged


def format_console_report(flagged: list[dict[str, Any]], report_date: date) -> str:
    """Human-readable restock report for a warehouse manager."""
    lines = [
        "=" * 64,
        f"  RESTOCK NEEDED REPORT — {report_date.isoformat()}",
        "=" * 64,
        "",
    ]

    if not flagged:
        lines.extend(
            [
                "All items are above their reorder thresholds.",
                "No restock action required today.",
                "",
                "=" * 64,
            ]
        )
        return "\n".join(lines)

    critical = sum(1 for item in flagged if item["priority"] == "Critical")
    low = len(flagged) - critical
    lines.extend(
        [
            f"Items needing restock: {len(flagged)}  "
            f"(Critical: {critical}, Low: {low})",
            "",
            f"{'Priority':<10} {'Item':<18} {'Qty':>6} {'Threshold':>10} {'Reorder':>8}",
            "-" * 64,
        ]
    )

    for item in flagged:
        lines.append(
            f"{item['priority']:<10} {item['item_name']:<18} "
            f"{item['quantity']:>6} {item['reorder_threshold']:>10} "
            f"{item['reorder_qty']:>8}"
        )

    lines.extend(
        [
            "-" * 64,
            "",
            "Priority guide:",
            "  Critical — stock below 25% of reorder threshold (order immediately)",
            "  Low      — at or below threshold but not critical",
            "",
            "Reorder = units suggested to reach a healthy level (2× threshold).",
            "=" * 64,
        ]
    )
    return "\n".join(lines)


def format_email_alert(flagged: list[dict[str, Any]], report_date: date) -> str:
    """Simulate a restock-alert email (subject + body) printed to console."""
    subject = (
        f"[Restock Alert] {len(flagged)} item(s) need restocking — {report_date.isoformat()}"
        if flagged
        else f"[Restock Alert] No action needed — {report_date.isoformat()}"
    )

    body_lines = [
        "To: warehouse-ops@example.com",
        "From: stock-monitor@example.com",
        f"Subject: {subject}",
        "",
        "Good morning,",
        "",
    ]

    if not flagged:
        body_lines.extend(
            [
                "Overnight stock check completed. All items are above their",
                "reorder thresholds. No restock orders are required today.",
                "",
                "— Automated Stock Monitor",
            ]
        )
    else:
        critical = [i for i in flagged if i["priority"] == "Critical"]
        body_lines.extend(
            [
                "Overnight stock check found the following items at or below",
                "their reorder thresholds. Please review and place orders.",
                "",
            ]
        )
        if critical:
            body_lines.append("CRITICAL (order immediately):")
            for item in critical:
                body_lines.append(
                    f"  • {item['item_name']}: {item['quantity']} on hand "
                    f"(threshold {item['reorder_threshold']}) — "
                    f"suggest ordering {item['reorder_qty']} units"
                )
            body_lines.append("")

        low = [i for i in flagged if i["priority"] == "Low"]
        if low:
            body_lines.append("LOW (schedule reorder soon):")
            for item in low:
                body_lines.append(
                    f"  • {item['item_name']}: {item['quantity']} on hand "
                    f"(threshold {item['reorder_threshold']}) — "
                    f"suggest ordering {item['reorder_qty']} units"
                )
            body_lines.append("")

        body_lines.extend(
            [
                "A detailed CSV is attached as restock_report.csv.",
                "",
                "— Automated Stock Monitor",
            ]
        )

    return "\n".join(body_lines)


def write_csv_report(flagged: list[dict[str, Any]], output_path: Path) -> None:
    """Export flagged items to restock_report.csv."""
    fieldnames = [
        "priority",
        "item_name",
        "quantity",
        "reorder_threshold",
        "reorder_qty",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for item in flagged:
            writer.writerow({key: item[key] for key in fieldnames})


def run(stock_path: Path, report_path: Path) -> int:
    print(f"Reading stock file: {stock_path}")
    items = load_stock(stock_path)
    print(f"Loaded {len(items)} valid item(s).\n")

    flagged = find_restock_needed(items)
    today = date.today()

    print(format_console_report(flagged, today))
    print()
    print("-" * 64)
    print("SIMULATED EMAIL ALERT")
    print("-" * 64)
    print(format_email_alert(flagged, today))
    print()

    write_csv_report(flagged, report_path)
    print(f"CSV report written to: {report_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Flag warehouse stock items that need restocking."
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=Path("stock.csv"),
        help="Path to stock CSV (default: stock.csv)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("restock_report.csv"),
        help="Path for restock CSV report (default: restock_report.csv)",
    )
    args = parser.parse_args()

    try:
        return run(args.input, args.output)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
