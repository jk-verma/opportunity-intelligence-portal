import unittest
from un_adapter import un_rows
from extract import extract, explicitly_closed

class UNAdapterTests(unittest.TestCase):
    def test_feed(self):
        html="""<rss><channel><item><title>Information Systems Officer</title><link>https://careers.un.org/jobSearchDescription/12345</link><description>Deadline: Dec 25, 2099</description></item></channel></rss>"""
        rows=un_rows(html,{"id":"un-test"})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["deadline_at"],"2099-12-25T23:59:59-05:00")
    def test_closed(self):
        self.assertTrue(explicitly_closed("<p>Sorry, this job opening is no longer available.</p>"))
    def test_itu_deadline(self):
        self.assertEqual(extract("<p>Application deadline (Midnight Geneva Time): 02 December 2099</p>")["deadline_at"],"2099-12-02T23:59:59+01:00")
