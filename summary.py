"""Read a CSV of spending and print a monthly report, in text or as an HTML page.

The CSV needs a date and an amount column; category and note are optional.
Bad rows are reported by line number and skipped, never silently dropped.
"""

import argparse
import csv
import html
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

CURRENCY_JUNK = re.compile(r"[^0-9.\-]")
REQUIRED_COLUMNS = ("date", "amount")


class BadRow(ValueError):
    """One row cannot be read, and the message says which value and why."""


def parse_amount(text):
    """'1,250.50', '₹1250' and '-300' are amounts; 'abc' is not."""
    cleaned = CURRENCY_JUNK.sub("", str(text))
    if cleaned in ("", "-", ".", "-."):
        raise BadRow(f"amount {text!r} is not a number")
    try:
        return round(float(cleaned), 2)
    except ValueError:
        raise BadRow(f"amount {text!r} is not a number") from None


def parse_date(text):
    try:
        return date.fromisoformat(str(text).strip())
    except ValueError:
        raise BadRow(f"date {text!r} is not a real date written YYYY-MM-DD") from None


def read_rows(source):
    """Read the CSV. Returns (rows, problems) and never raises for a bad row."""
    if hasattr(source, "read"):
        reader = csv.DictReader(source)
    else:
        reader = csv.DictReader(Path(source).open(newline="", encoding="utf-8"))
    missing = [column for column in REQUIRED_COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise BadRow("the CSV needs a " + " and a ".join(missing) + " column")

    rows, problems = [], []
    for number, raw in enumerate(reader, start=2):
        try:
            when = parse_date(raw.get("date", ""))
            rows.append(
                {
                    "line": number,
                    "date": when.isoformat(),
                    "month": when.strftime("%Y-%m"),
                    "amount": parse_amount(raw.get("amount", "")),
                    "category": (raw.get("category") or "").strip() or "uncategorised",
                    "note": (raw.get("note") or "").strip(),
                }
            )
        except BadRow as error:
            problems.append(f"line {number}: {error}")
    return rows, problems


def monthly(rows):
    """One entry per month, newest last, with its own category totals."""
    months = {}
    for row in rows:
        month = months.setdefault(row["month"], {"month": row["month"], "total": 0.0, "count": 0, "categories": defaultdict(float)})
        month["total"] = round(month["total"] + row["amount"], 2)
        month["count"] += 1
        month["categories"][row["category"]] = round(month["categories"][row["category"]] + row["amount"], 2)
    report = []
    for month in sorted(months.values(), key=lambda m: m["month"]):
        categories = dict(sorted(month["categories"].items(), key=lambda item: item[1], reverse=True))
        report.append({**month, "categories": categories, "top": next(iter(categories.items()), None)})
    return report


def overall(rows):
    totals = defaultdict(float)
    for row in rows:
        totals[row["category"]] += row["amount"]
    categories = dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))
    total = round(sum(row["amount"] for row in rows), 2)
    return {
        "total": total,
        "count": len(rows),
        "average": round(total / len(rows), 2) if rows else None,
        "categories": categories,
        "top_category": next(iter(categories.items()), None),
    }


def bar(value, biggest, width=24):
    """A block bar scaled to the biggest value in the table."""
    if biggest <= 0 or value <= 0:
        return ""
    filled = max(1, round(value / biggest * width))
    return "█" * filled


def text_report(rows, problems):
    if not rows:
        return "No rows to report.\n" + problems_text(problems)

    totals = overall(rows)
    lines = [f"{totals['count']} entries, total {totals['total']:.2f}", ""]
    biggest = max(month["total"] for month in monthly(rows))
    for month in monthly(rows):
        top = f"{month['top'][0]} {month['top'][1]:.2f}" if month["top"] else "-"
        lines.append(f"{month['month']}  {month['total']:9.2f}  {bar(month['total'], biggest)}  {month['count']:3d} entries  top: {top}")
    lines.append("")
    lines.append("By category")
    for name, value in totals["categories"].items():
        lines.append(f"  {name:<20} {value:9.2f}")
    return "\n".join(lines) + "\n" + problems_text(problems)


def problems_text(problems):
    if not problems:
        return ""
    return "\n".join(["", "Skipped rows:"] + [f"  {problem}" for problem in problems]) + "\n"


def html_report(rows, problems):
    totals = overall(rows)
    biggest = max((month["total"] for month in monthly(rows)), default=0)
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Spending by month</title>",
        "<style>",
        "body{font:16px/1.5 system-ui,sans-serif;max-width:44rem;margin:0 auto;padding:2.5rem 1.25rem;color:#1c1c1c;background:#fdfcfa}",
        "h1{font-size:1.6rem;margin:0 0 .25rem}",
        "p.sub{color:#666;margin:0 0 2rem}",
        "table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}",
        "th,td{padding:.45rem .6rem;border-bottom:1px solid #e6e1d8;text-align:right}",
        "th:first-child,td:first-child{text-align:left}",
        "th{font-weight:600;font-size:.8rem;text-transform:uppercase;letter-spacing:.05em;color:#666}",
        ".bar{color:#b45309;letter-spacing:-1px}",
        "h2{font-size:1rem;margin:2rem 0 .5rem}",
        ".problem{color:#b91c1c;font-size:.9rem}",
        "</style>",
        "</head>",
        "<body>",
        "<h1>Spending by month</h1>",
        f'<p class="sub">{totals["count"]} entries, total {totals["total"]:.2f}</p>',
        "<table>",
        "<thead><tr><th>Month</th><th>Total</th><th>Entries</th><th>Top category</th><th></th></tr></thead>",
        "<tbody>",
    ]
    for month in monthly(rows):
        top = f"{month['top'][0]} ({month['top'][1]:.2f})" if month["top"] else "-"
        parts.append(
            "<tr>"
            f"<td>{html.escape(month['month'])}</td>"
            f"<td>{month['total']:.2f}</td>"
            f"<td>{month['count']}</td>"
            f"<td>{html.escape(top)}</td>"
            f'<td class="bar">{html.escape(bar(month["total"], biggest, 16))}</td>'
            "</tr>"
        )
    parts += ["</tbody>", "</table>", "<h2>By category</h2>", "<table><tbody>"]
    for name, value in totals["categories"].items():
        parts.append(f"<tr><td>{html.escape(name)}</td><td>{value:.2f}</td></tr>")
    parts += ["</tbody>", "</table>"]
    if problems:
        parts.append('<h2>Rows skipped</h2>')
        parts += [f'<p class="problem">{html.escape(problem)}</p>' for problem in problems]
    parts += ["</body>", "</html>"]
    return "\n".join(parts) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarise a CSV of spending by month and category.")
    parser.add_argument("csv", help="the CSV to read")
    parser.add_argument("--html", help="write an HTML page to this file instead of text")
    args = parser.parse_args(argv)

    try:
        rows, problems = read_rows(args.csv)
    except (BadRow, OSError) as error:
        print(error, file=sys.stderr)
        return 1

    if args.html:
        Path(args.html).write_text(html_report(rows, problems), encoding="utf-8")
        print(f"wrote {args.html}")
    else:
        sys.stdout.write(text_report(rows, problems))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
