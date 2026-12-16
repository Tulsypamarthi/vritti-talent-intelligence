import unittest
from pathlib import Path
from unittest.mock import patch
import extraction as ex
from core import Profile, excel

class Tests(unittest.TestCase):
    def test_disagreement(self):
        with patch.object(ex, "local_ai", return_value=Profile(company="New Co")):
            draft, flags, error = ex.extract_one("Sample Person\nNew Co", "test")
            self.assertEqual(draft["company"], "New Co")
            self.assertTrue(flags)
            self.assertFalse(error)

    def test_offline_and_duplicate(self):
        raw = Path("samples/CV_01.pdf").read_bytes()
        drafts = {}
        with patch.object(ex, "local_ai", side_effect=TimeoutError):
            report = ex.run_batch([("a",raw),("b",raw)],"test",{},drafts,lambda *a,**kw:None)
        self.assertEqual(len(drafts),1)
        self.assertIn("Duplicate",report[1]["Status"])
        self.assertEqual(next(iter(drafts.values()))[2],"TimeoutError")

    def test_export(self):
        self.assertTrue(excel([Profile(name="Example").model_dump()]).startswith(b"PK"))
