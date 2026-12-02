"""Tests for conservative structured extraction."""
import unittest
from extract import extract,parse_date

class ExtractionTests(unittest.TestCase):
    def test_labeled_fields(self):
        html="<html><body><h1>Faculty recruitment notice</h1><p>Eligibility: PhD in a relevant discipline</p><p>Pay level: Level 12</p><p>Publication date: 15 November 2026</p></body></html>"
        result=extract(html)
        self.assertEqual(result["eligibility"],"PhD in a relevant discipline")
        self.assertEqual(result["pay_details"],"Level 12")
        self.assertEqual(result["published_at"],"2026-11-15")
    def test_deadline_not_invented(self):
        result=extract("<p>Last date to apply: 30 November 2026</p>")
        self.assertEqual(result["deadline_at"],"2026-11-30T23:59:59+00:00")
        self.assertNotIn("deadline_at",extract("<p>Published 30 November 2026</p>"))
    def test_ambiguous_date(self):
        self.assertIsNone(parse_date("11/12/2026"))
        self.assertEqual(parse_date("11/12/2026",True),"2026-12-11")
        self.assertEqual(extract("<p>Deadline : Dec 25, 2026</p>")["deadline_at"],"2026-12-25T23:59:59+00:00")
        self.assertEqual(extract("<p>Last date: 11/12/2026</p>",True)["deadline_at"],"2026-12-11T23:59:59+05:30")
    def test_additional_deadline_formats(self):
        self.assertEqual(extract("<p>Last date for submission of online application is 21st December 2026</p>",True)["deadline_at"],"2026-12-21T23:59:59+05:30")
        self.assertEqual(extract("<p>Apply on or before 17 December 2026</p>",True)["deadline_at"],"2026-12-17T23:59:59+05:30")
        self.assertEqual(extract("<table><tr><td>Closing date</td><td>December 25, 2026</td></tr></table>")["deadline_at"],"2026-12-25T23:59:59+00:00")
        self.assertNotIn("deadline_at",extract("<p>Advertisement date: 21 December 2026</p>"))
    def test_multiple_unrelated_dates(self):
        self.assertNotIn("deadline_at",extract("<p>Last date: 12 December 2026</p><p>Last date: 20 December 2026</p>",True))
        self.assertEqual(extract("<p>Last date: 12 December 2026</p><p>Extended deadline: 20 December 2026</p>",True)["deadline_at"],"2026-12-20T23:59:59+05:30")
    def test_ignore_navigation(self):
        self.assertNotIn("eligibility",extract("<nav><p>Eligibility: menu item</p></nav>"))

if __name__=="__main__":
    unittest.main()
