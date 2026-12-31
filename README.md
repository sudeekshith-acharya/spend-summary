# spend-summary

Read a CSV of what you spent, get a monthly report: a total per month, the biggest category in each month, a block bar so the shape is visible at a glance, and totals by category. Text for the terminal, an HTML page for anything you want to look at properly.

Python standard library only. No pandas, no install, no config.

![tests](https://img.shields.io/github/actions/workflow/status/sudeekshith-acharya/spend-summary/tests.yml?branch=main&label=tests)

## Use it

```sh
python3 summary.py example/spend.csv
```

```
9 entries, total 7350.50

2026-10    3650.50  ████████████████████████    3 entries  top: books 2000.50
2026-11    1350.00  █████████    3 entries  top: food 1050.00
2026-12    2350.00  ███████████████    3 entries  top: food 1300.00

By category
  food                   3550.00
  books                  2000.50
  travel                 1350.00
  phone                   450.00
```

Or write the same report as a page:

```sh
python3 summary.py example/spend.csv --html report.html
```

## The CSV

Two columns are required, `date` and `amount`. `category` and `note` are optional.

```csv
date,amount,category,note
2026-12-01,1300,food,monthly groceries
2026-12-06,"₹900",travel,exam trip
2026-12-18,-250,food,refund
```

- `date` has to be a real date written `YYYY-MM-DD`.
- `amount` may carry commas and a currency symbol (`1,250.50`, `₹900`). A negative amount is a refund and counts against its category.
- A row with no category is counted under `uncategorised`.

A row that cannot be read is **not** dropped quietly: it is skipped and reported by line number at the end of the report, so you know the totals are missing something.

```
Skipped rows:
  line 6: date 'bad-date' is not a real date written YYYY-MM-DD
  line 7: amount 'abc' is not a number
```

## How the report is built

1. Read the file with `csv.DictReader`, one row at a time, so a large file is not loaded twice.
2. Turn each row into a date, a month, an amount and a category, or a problem with its line number.
3. Group by month, then by category inside each month; sort the months oldest first and the categories biggest first.
4. Draw each bar as a share of the biggest month, so the bars are comparable across the table.

## Tests

26 tests, nothing to install, run on every push in GitHub Actions:

```sh
python3 -m unittest discover -v
```

They cover amount parsing (commas, currency symbols, refunds, nonsense), date validation, missing columns, bad rows being skipped and reported, the month and category grouping, the bar scaling, both report formats, HTML escaping of a category name, and the command line including a missing file.

## Files

| File | What it is |
|---|---|
| `summary.py` | Parsing, grouping, the text report, the HTML report and the command line |
| `test_summary.py` | The 26 tests |
| `example/spend.csv` | A small example to try it on |
| `.github/workflows/tests.yml` | Runs the tests on every push |

## What it does not do

- No budgets, no forecasts, no charts over time. It answers "what did each month cost and where did it go".
- No currency conversion and no decimal handling beyond two places: it is a personal report, not accounting.
- No CSV dialects beyond the default comma and quote, and no Excel `.xlsx` files.

MIT licence.
