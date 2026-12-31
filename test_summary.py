import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import summary

GOOD = """date,amount,category,note
2026-11-02,1200,food,lunch
2026-11-15,"₹800.50",travel,bus
2026-12-01,"1,250.50",rent,december
2026-12-04,-200,food,refund
"""

MIXED = GOOD + """bad-date,100,food,oops
2026-12-05,abc,food,typo
"""


class AmountTests(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(summary.parse_amount("1200"), 1200.0)

    def test_commas_and_currency_symbols_are_stripped(self):
        self.assertEqual(summary.parse_amount("1,250.50"), 1250.5)
        self.assertEqual(summary.parse_amount("₹800"), 800.0)

    def test_a_refund_is_negative(self):
        self.assertEqual(summary.parse_amount("-200"), -200.0)

    def test_nonsense_is_refused_with_the_value_in_the_message(self):
        with self.assertRaises(summary.BadRow) as caught:
            summary.parse_amount("abc")
        self.assertIn("'abc'", str(caught.exception))


class DateTests(unittest.TestCase):
    def test_a_real_date(self):
        self.assertEqual(summary.parse_date("2026-12-01").isoformat(), "2026-12-01")

    def test_a_date_in_another_format_is_refused(self):
        with self.assertRaises(summary.BadRow) as caught:
            summary.parse_date("01/12/2026")
        self.assertIn("YYYY-MM-DD", str(caught.exception))


class ReadTests(unittest.TestCase):
    def test_a_missing_column_stops_the_read(self):
        with self.assertRaises(summary.BadRow) as caught:
            summary.read_rows(io.StringIO("date,category\n2026-01-01,food\n"))
        self.assertIn("amount", str(caught.exception))

    def test_bad_rows_are_skipped_by_line_and_good_rows_kept(self):
        rows, problems = summary.read_rows(io.StringIO(MIXED))
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(problems), 2)
        self.assertTrue(problems[0].startswith("line 6:"))
        self.assertTrue(problems[1].startswith("line 7:"))

    def test_a_row_without_a_category_is_uncategorised(self):
        rows, _ = summary.read_rows(io.StringIO("date,amount\n2026-01-01,50\n"))
        self.assertEqual(rows[0]["category"], "uncategorised")

    def test_each_row_knows_its_month(self):
        rows, _ = summary.read_rows(io.StringIO(GOOD))
        self.assertEqual([row["month"] for row in rows], ["2026-11", "2026-11", "2026-12", "2026-12"])


class GroupingTests(unittest.TestCase):
    def setUp(self):
        self.rows, _ = summary.read_rows(io.StringIO(GOOD))

    def test_months_come_back_in_order_with_their_totals(self):
        months = summary.monthly(self.rows)
        self.assertEqual([month["month"] for month in months], ["2026-11", "2026-12"])
        self.assertEqual(months[0]["total"], 2000.5)
        self.assertEqual(months[1]["total"], 1050.5)

    def test_each_month_names_its_biggest_category(self):
        months = summary.monthly(self.rows)
        self.assertEqual(months[0]["top"], ("food", 1200.0))
        self.assertEqual(months[1]["top"], ("rent", 1250.5))

    def test_the_overall_total_and_average(self):
        totals = summary.overall(self.rows)
        self.assertEqual(totals["total"], 3051.0)
        self.assertEqual(totals["count"], 4)
        self.assertEqual(totals["average"], 762.75)

    def test_categories_are_sorted_biggest_first(self):
        self.assertEqual(
            list(summary.overall(self.rows)["categories"].items()),
            [("rent", 1250.5), ("food", 1000.0), ("travel", 800.5)],
        )

    def test_no_rows_means_no_average(self):
        self.assertIsNone(summary.overall([])["average"])


class BarTests(unittest.TestCase):
    def test_the_biggest_value_fills_the_bar(self):
        self.assertEqual(summary.bar(100, 100, width=10), "█" * 10)

    def test_a_small_value_still_gets_one_block(self):
        self.assertEqual(summary.bar(1, 10000, width=10), "█")

    def test_zero_and_negative_draw_nothing(self):
        self.assertEqual(summary.bar(0, 100), "")
        self.assertEqual(summary.bar(-5, 100), "")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.rows, _ = summary.read_rows(io.StringIO(GOOD))

    def test_the_text_report_names_every_month_and_the_total(self):
        report = summary.text_report(self.rows, [])
        self.assertIn("2026-11", report)
        self.assertIn("2026-12", report)
        self.assertIn("3051.00", report)

    def test_an_empty_file_says_so(self):
        self.assertIn("No rows to report.", summary.text_report([], []))

    def test_skipped_rows_appear_at_the_end_of_the_text_report(self):
        rows, problems = summary.read_rows(io.StringIO(MIXED))
        report = summary.text_report(rows, problems)
        self.assertIn("Skipped rows:", report)
        self.assertIn("line 7:", report)

    def test_the_html_report_has_one_row_per_month(self):
        page = summary.html_report(self.rows, [])
        self.assertEqual(page.count("<tr><td>2026-"), 2)
        self.assertTrue(page.startswith("<!doctype html>"))

    def test_a_category_name_cannot_inject_html(self):
        rows, _ = summary.read_rows(io.StringIO('date,amount,category\n2026-01-01,10,<script>x</script>\n'))
        page = summary.html_report(rows, [])
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.csv = os.path.join(self.dir.name, "spend.csv")
        with open(self.csv, "w", encoding="utf-8") as handle:
            handle.write(GOOD)

    def tearDown(self):
        self.dir.cleanup()

    def test_it_writes_an_html_file_when_asked(self):
        target = os.path.join(self.dir.name, "report.html")
        with redirect_stdout(io.StringIO()) as out:
            code = summary.main([self.csv, "--html", target])
        self.assertEqual(code, 0)
        self.assertIn("wrote", out.getvalue())
        self.assertIn("Spending by month", Path(target).read_text(encoding="utf-8"))

    def test_it_prints_text_by_default(self):
        with redirect_stdout(io.StringIO()) as out:
            code = summary.main([self.csv])
        self.assertEqual(code, 0)
        self.assertIn("2026-11", out.getvalue())

    def test_a_missing_file_is_an_error_not_a_traceback(self):
        with redirect_stderr(io.StringIO()) as err:
            code = summary.main([os.path.join(self.dir.name, "nope.csv")])
        self.assertEqual(code, 1)
        self.assertTrue(err.getvalue().strip())


if __name__ == "__main__":
    unittest.main()
