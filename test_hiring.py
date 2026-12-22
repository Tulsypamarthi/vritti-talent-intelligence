import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from streamlit.testing.v1 import AppTest
from core import Reviewed, records
from hiring import IST, db_open, enrich, experience, schedule, ics, coverage, terms


class HiringTests(unittest.TestCase):
    def test_fields(self):
        row = enrich(
            "Skills: Python, SQL\nCurrent CTC: 10 LPA | Expected CTC: 14 LPA\nNotice period: 30 days\nLocation: Delhi"
        )
        self.assertEqual(
            [row[k] for k in ("current", "expected", "notice", "location")],
            ["10 LPA", "14 LPA", "30 days", "Delhi"],
        )
        self.assertEqual(enrich("Engineer")["expected"], "")
        self.assertEqual(coverage(terms("Python, SQL, Java"), row)["Coverage"], "2/3")
        self.assertEqual(
            coverage(["java"], {"skills": "JavaScript"})["Coverage"], "0/1"
        )

    def test_overlap(self):
        self.assertEqual(
            experience(
                "Experience\nJan 2020 - Dec 2022\n06/2022 - 12/2023\nEducation\n01/2014 - 05/2018"
            ),
            "4.00",
        )
        self.assertEqual(experience("Total experience: 5 years"), "5")

    def test_schedule(self):
        db = db_open(":memory:")
        t = datetime.now(IST) + timedelta(days=3)
        schedule(db, 1, "a", t, 30, "office")
        with self.assertRaises(ValueError):
            schedule(db, 2, "b", t, 30, "office")
        schedule(db, 2, "b", t + timedelta(minutes=30), 30, "office")
        self.assertIn(
            b"LOCATION:Room\\, 1",
            ics("test", t, t + timedelta(minutes=30), "Interview", "Room, 1"),
        )
        db.close()

    def test_workflow(self):
        app = Path(__file__).resolve().with_name("app.py")
        with tempfile.TemporaryDirectory() as d:
            old = os.getcwd()
            try:
                os.chdir(d)
                records("old", Reviewed(name="Test Person",email=""))
                a = AppTest.from_file(str(app)).run()

                def widget(group, label):
                    return next(x for x in group if x.label == label)

                widget(a.text_input, "Skills (comma separated)").set_value(
                    "Python, SQL"
                )
                widget(a.button, "Update details").click().run()
                widget(a.text_input, "Role and client").set_value("Developer")
                widget(a.text_area, "Job description").set_value("Python and SQL")
                a.run()
                widget(a.button, "Save role").click().run()
                widget(a.selectbox, "Recruitment stage").select("Shortlisted")
                widget(a.button, "Save stage and notes").click().run()
                widget(a.button, "Reserve local slot").click().run()
                self.assertFalse(a.exception)
                db = db_open()
                self.assertEqual(
                    db.execute("SELECT stage FROM pipeline").fetchone()[0],
                    "Shortlisted",
                )
                self.assertEqual(
                    db.execute("SELECT count(*) FROM interviews").fetchone()[0], 1
                )
                self.assertEqual(records()["old"]["name"], "Test Person")
                db.close()
            finally:
                os.chdir(old)
