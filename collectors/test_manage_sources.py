import unittest
from manage_sources import change, enabled, disabled_url

class SourcesTests(unittest.TestCase):
    def test_add_disable_enable(self):
        rows=[]
        change(rows,"add","test-srd","Test Institute","https://example.edu/srd","academic")
        self.assertTrue(enabled(rows[0]))
        change(rows,"disable","test-srd")
        self.assertTrue(disabled_url("https://example.edu/notice",rows))
        change(rows,"enable-domain","example.edu")
        self.assertFalse(disabled_url("https://example.edu/notice",rows))
    def test_duplicate_and_invalid(self):
        rows=[]
        change(rows,"add","test","Test","https://example.edu/","academic")
        with self.assertRaises(ValueError):change(rows,"add","test2","Test","https://example.edu","academic")
        with self.assertRaises(ValueError):change(rows,"add","test3","Test","http://example.edu","academic")
    def test_shared_domain(self):
        rows=[]
        change(rows,"add","test-a","Test","https://example.edu/a","academic")
        change(rows,"add","test-b","Test","https://example.edu/b","academic")
        change(rows,"disable","test-a")
        self.assertFalse(disabled_url("https://example.edu/notice",rows))
        change(rows,"disable-domain","example.edu")
        self.assertTrue(disabled_url("https://example.edu/notice",rows))
