import calendar
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import streamlit as st

IST = ZoneInfo("Asia/Kolkata")
STAGES = [
    "Sourced",
    "Shortlisted",
    "Contacted",
    "Submitted",
    "Interview",
    "Offer",
    "Joined",
    "On hold",
    "Closed",
]
FIELDS = {
    "skills": "Skills (comma separated)",
    "years": "Total experience (years)",
    "current": "Current CTC",
    "expected": "Expected CTC",
    "notice": "Notice period",
    "location": "Location",
}
VOCAB = """Python, SQL, Excel, Tableau, Power BI, Java, JavaScript, C++, C#, .NET, React, Node.js, AWS, Azure, Docker, Kubernetes, Terraform, Linux, Git, PyTorch, TensorFlow, Machine Learning, NLP, Pandas, Spark, GCP, TypeScript, Figma, SAP, AutoCAD, Revit, Project Management, Recruitment, Sourcing, Payroll, Sales, Marketing, SEO, Accounting, Tally, Salesforce, CRM, Procurement, Operations, Logistics, Financial Modeling, Contract Management, Litigation, Arbitration, Facility Management, Data Analysis, Data Science, Deep Learning, RAG, LLM, FastAPI, Django, PostgreSQL, MySQL, MongoDB, REST APIs"""


def terms(raw):
    return list(
        dict.fromkeys(
            t.strip().casefold() for t in re.split(r"[,;|\n]", raw) if t.strip()
        )
    )


def contains(text, term):
    return bool(re.search(r"(?<![\w+#])" + re.escape(term) + r"(?![\w+#])", text, re.I))


def detect(text):
    return [s for s in VOCAB.split(", ") if contains(text, s)]


def experience(text):
    declared = re.search(
        r"(?i)(?:total(?: work)? experience\s*[:=-]?\s*|\b)(\d{1,2}(?:\.\d+)?\+?)\s*(?:years?|yrs?)\b(?:\s+of\s+(?:work |professional )?experience)",
        text,
    )
    declared = declared or re.search(
        r"(?i)total(?: work)? experience\s*[:=-]?\s*(\d{1,2}(?:\.\d+)?\+?)\s*(?:years?|yrs?)",
        text,
    )
    if declared:
        return declared[1]
    today = datetime.now(IST)
    now = today.year * 12 + today.month

    def month(value):
        if value.casefold() in ("present", "current", "ongoing", "now"):
            return now
        m, y = re.split(r"[ ./-]+", value)
        n = int(m) if m.isdigit() else list(calendar.month_abbr).index(m[:3].title())
        return int(y) * 12 + n

    token = r"(?:0?[1-9]|1[012]|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*)[ ./-]+(?:19|20)\d{2}"
    active = False
    months = set()
    for line in text.splitlines():
        heading = line.strip().lower().rstrip(":")
        if heading in (
            "experience",
            "work experience",
            "professional experience",
            "employment history",
            "career history",
            "employment",
            "work history",
        ):
            active = True
        elif heading in (
            "skills",
            "education",
            "projects",
            "certifications",
            "qualifications",
            "training",
            "academic background",
        ):
            active = False
        if active:
            for a, b in re.findall(
                r"\b("
                + token
                + r")\s*(?:[-–—]|to)\s*("
                + token
                + r"|present|current|ongoing|now)\b",
                line,
                re.I,
            ):
                first, last = month(a), month(b)
                if first <= last <= now:
                    months.update(range(first, last + 1))
    return f"{len(months) / 12:.2f}" if months else ""


def enrich(text):
    def field(pattern):
        m = re.search(
            r"(?im)\b(?:" + pattern + r")\b[ \t]*(?:is\b|[:=-])?[ \t]*([^\n|;]+)", text
        )
        if not m:
            return ""
        return re.split(
            r"(?i)\s+(?=(?:expected|current|notice period|location)\b)", m[1]
        )[0].strip(" ,")

    skills = detect(text)
    for s in terms(field("(?:technical |key )?skills")):
        if len(s) < 45 and s not in [v.casefold() for v in skills]:
            skills.append(s)
    return dict(
        skills=", ".join(skills),
        years=experience(text),
        current=field("current (?:ctc|salary|compensation)|present ctc"),
        expected=field("expected (?:ctc|salary|compensation)|desired ctc"),
        notice=field("notice period"),
        location=field("current location|location|based in"),
    )


def db_open(path="vritti.sqlite"):
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS details(digest TEXT PRIMARY KEY, data TEXT);
    CREATE TABLE IF NOT EXISTS vacancies(id INTEGER PRIMARY KEY, title TEXT UNIQUE COLLATE NOCASE, jd TEXT, skills TEXT);
    CREATE TABLE IF NOT EXISTS pipeline(job INTEGER, digest TEXT, stage TEXT, notes TEXT, PRIMARY KEY(job,digest));
    CREATE TABLE IF NOT EXISTS interviews(uid TEXT PRIMARY KEY, job INTEGER, digest TEXT, start TEXT, finish TEXT, place TEXT);
    """)
    return db


def details(db):
    return {k: json.loads(v) for k, v in db.execute("SELECT * FROM details")}


def inputs(values, prefix):
    return {
        k: st.text_input(label, values.get(k, ""), key=prefix + k).strip()
        for k, label in FIELDS.items()
    }


def save_extra(db, k, values):
    with db:
        db.execute(
            "INSERT OR REPLACE INTO details VALUES (?,?)", (k, json.dumps(values))
        )


def coverage(required, profile):
    skills = terms(profile.get("skills", ""))
    found = [s for s in required if s in skills]
    return {
        "Skills found": ", ".join(found),
        "Unverified": ", ".join(s for s in required if s not in found),
        "Coverage": f"{len(found)}/{len(required)}",
    }


def schedule(db, job, k, start, minutes, place):
    end = start + timedelta(minutes=minutes)
    if start <= datetime.now(IST) or minutes <= 0:
        raise ValueError("Choose a future slot.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute(
            "SELECT 1 FROM interviews WHERE start < ? AND finish > ?",
            (end.isoformat(), start.isoformat()),
        ).fetchone():
            raise ValueError(
                "This slot overlaps another interview on the local schedule."
            )
        db.execute(
            "INSERT INTO interviews VALUES (?,?,?,?,?,?)",
            (uuid.uuid4().hex, job, k, start.isoformat(), end.isoformat(), place),
        )


def ics(uid, start, end, title, place):
    def stamp(d):
        return d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def escape(v):
        return (
            v.replace("\\", "\\\\")
            .replace("\r", "")
            .replace("\n", "\\n")
            .replace(",", "\\,")
            .replace(";", "\\;")
        )

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Vritti//Interviews//EN",
        "BEGIN:VEVENT",
        "UID:" + uid + "@vritti.local",
        "DTSTAMP:" + stamp(datetime.now(IST)),
        "DTSTART:" + stamp(start),
        "DTEND:" + stamp(end),
        "SUMMARY:" + escape(title),
        "LOCATION:" + escape(place),
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    out = []
    for line in lines:
        part = ""
        for char in line:
            if len((part + char).encode()) > 75:
                out.append(part)
                part = " "
            part += char
        out.append(part)
    return ("\r\n".join(out) + "\r\n").encode()


def hiring(db, rows):
    extra = details(db)

    def label(k):
        return (
            rows[k]["name"]
            + " · "
            + (rows[k]["company"] or "No employer")
            + " · "
            + k[:6]
        )

    st.subheader("Talent search")
    skills = terms(
        st.text_input(
            "Find candidates with all these skills", placeholder="Python, SQL"
        )
    )
    pool = [
        k for k in rows if set(skills) <= set(terms(extra.get(k, {}).get("skills", "")))
    ]
    if pool:
        st.dataframe(
            [
                {
                    "Candidate": label(k),
                    **{v: extra.get(k, {}).get(f, "") for f, v in FIELDS.items()},
                }
                for k in pool
            ],
            hide_index=True,
        )
        person = st.selectbox("Edit profile", pool, format_func=label)
        with st.expander("Update recruitment details"):
            st.caption(
                "Older records can also be enriched by uploading their original PDF again and saving the review."
            )
            with st.form("edit" + person):
                edited = inputs(extra.get(person, {}), "edit" + person)
                if st.form_submit_button("Update details"):
                    save_extra(db, person, edited)
                    st.rerun()
    else:
        st.info(
            "No matching records. Clear the skills filter or review saved profiles."
        )
    st.subheader("Open roles")
    with st.expander(
        "Create a role", expanded=not db.execute("SELECT 1 FROM vacancies").fetchone()
    ):
        title = st.text_input("Role and client")
        jd = st.text_area("Job description")
        suggested = detect(jd)
        st.caption(
            "Review the detected skills and add any missing requirements. Only confirmed skills count."
        )
        needed = st.text_input(
            "Required skills", ", ".join(suggested), key="required" + str(suggested)
        )
        if st.button("Save role"):
            if title.strip() and terms(needed):
                try:
                    with db:
                        db.execute(
                            "INSERT INTO vacancies(title,jd,skills) VALUES(?,?,?)",
                            (title.strip(), jd, needed),
                        )
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("Use a unique role and client name.")
            else:
                st.error("Enter a role and at least one skill.")
    jobs = {
        i: (t, j, s)
        for i, t, j, s in db.execute("SELECT * FROM vacancies ORDER BY id DESC")
    }
    if not jobs:
        return
    job = st.selectbox("Active role", list(jobs), format_func=lambda i: jobs[i][0])
    role, description, required = jobs[job]
    with st.expander("View job description"):
        st.text(description)
    st.write("Required skills", required)
    pipeline = {
        k: (stage, n)
        for k, stage, n in db.execute(
            "SELECT digest,stage,notes FROM pipeline WHERE job=?", (job,)
        )
    }
    stages = st.multiselect("Filter by stage", STAGES, key=f"filter{job}")
    candidates = [
        k
        for k in pool
        if not stages or pipeline.get(k, ("Unassigned", ""))[0] in stages
    ]
    st.caption(
        "Coverage counts exact skill mentions. Unverified skills may be missing from the record. Recruiters decide who advances."
    )
    if candidates:
        st.dataframe(
            [
                {
                    "Candidate": label(k),
                    "Stage": pipeline.get(k, ("Unassigned", ""))[0],
                    **coverage(terms(required), extra.get(k, {})),
                }
                for k in candidates
            ],
            hide_index=True,
        )
        k = st.selectbox(
            "Candidate for this role",
            candidates,
            format_func=label,
            key=f"candidate{job}",
        )
        stage, notes = pipeline.get(k, ("Sourced", ""))
        tag = f"{job}-{k}"
        with st.form("track" + tag):
            choice = st.selectbox(
                "Recruitment stage",
                STAGES,
                index=STAGES.index(stage),
                key="stage" + tag,
            )
            note = st.text_area(
                "Recruiter notes and next steps", notes, key="notes" + tag
            )
            if st.form_submit_button("Save stage and notes"):
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO pipeline VALUES(?,?,?,?)",
                        (job, k, choice, note),
                    )
                st.rerun()
        with st.expander("Schedule interview"):
            with st.form("book" + tag):
                day = st.date_input(
                    "Interview date",
                    datetime.now(IST).date() + timedelta(days=1),
                    key="day" + tag,
                )
                clock = st.time_input(
                    "Start time (India)",
                    datetime.strptime("10:00", "%H:%M").time(),
                    key="time" + tag,
                )
                duration = st.selectbox("Minutes", [30, 45, 60, 90], key="length" + tag)
                place = st.text_input("Meeting link or venue", key="place" + tag)
                if st.form_submit_button("Reserve local slot"):
                    try:
                        schedule(
                            db,
                            job,
                            k,
                            datetime.combine(day, clock, IST),
                            duration,
                            place,
                        )
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
        name = rows[k]["name"]
        greeting = f"Hi {name},\n\n"
        mention = coverage(terms(required), extra.get(k, {}))["Skills found"]
        templates = {
            "Outreach": greeting
            + f"I’m reaching out from Vritti Headhunters about {role}. Would you be open to a short call this week?",
            "Follow-up": greeting
            + f"Are you still interested in {role}? Please share a convenient time to connect.",
            "Client summary": f"{name} | {role}\n"
            + " · ".join(
                v
                for v in [
                    rows[k]["designation"],
                    rows[k]["company"],
                    rows[k]["qualification"],
                ]
                if v
            )
            + f"\nRecorded skills relevant to the brief — {mention or 'To verify'}",
            "Interview questions": "\n".join(
                f"Describe a project where you used {s}. What did you do and how did you measure the outcome?"
                for s in terms(required)
            ),
        }
        slot = db.execute(
            "SELECT start,place FROM interviews WHERE job=? AND digest=? AND start>? ORDER BY start LIMIT 1",
            (job, k, datetime.now(IST).isoformat()),
        ).fetchone()
        if slot:
            templates["Interview invitation"] = (
                greeting
                + f"Please confirm your availability for {role} on {datetime.fromisoformat(slot[0]):%d %b %Y at %H:%M} IST.\n{slot[1]}"
            )
        kind = st.selectbox("Recruiter draft", list(templates))
        draft = st.text_area(
            "Review before sharing",
            templates[kind],
            key=tag + kind + str(slot) + mention,
        )
        st.download_button("Download draft", draft, "draft.txt")
    st.subheader("Interview calendar · all roles")
    st.caption(
        "Local reservations only. Import the calendar file and invite participants yourself. Removing a slot here does not cancel imported events."
    )
    for uid, j, k, a, b, p in db.execute(
        "SELECT * FROM interviews ORDER BY start"
    ).fetchall():
        if k not in rows or j not in jobs:
            continue
        start, end = map(datetime.fromisoformat, (a, b))
        title = jobs[j][0] + " / " + rows[k]["name"]
        st.text(f"{start:%d %b %Y %H:%M} - {end:%H:%M} IST · {title} · {p}")
        st.download_button(
            "Download calendar event",
            ics(uid, start, end, title, p),
            "interview.ics",
            key=uid,
        )
        if st.checkbox("Remove this local slot", key="remove" + uid) and st.button(
            "Confirm removal", key="confirm" + uid
        ):
            with db:
                db.execute("DELETE FROM interviews WHERE uid=?", (uid,))
            st.rerun()
