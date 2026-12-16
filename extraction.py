import hashlib


from core import LABELS, Profile, baseline, read_pdf, local_ai

import re


import pymupdf

def layout_text(data):
    original = read_pdf(data)
    pages = []
    changed = False
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            blocks = [b for b in page.get_text("blocks") if b[6]==0 and b[4].strip()]
            for x in sorted({b[0] for b in blocks if .27 < b[0]/page.rect.width < .78}):
                left = [b for b in blocks if b[2] < x-8]
                right = [b for b in blocks if b[0]>=x]
                if len(left)+len(right)==len(blocks) and min(len(left),len(right))>=4:
                    pages.append("\n".join(b[4].strip() for col in (left,right) for b in sorted(col,key=lambda b:b[1])))
                    changed=True
                    break
            else:
                pages.append(page.get_text(sort=True))
    return repair_layout("\n".join(pages).strip() if changed else original)

def dated_roles(text):
    lines=[v.strip() for v in text.splitlines() if v.strip()]
    active=False
    for i,v in enumerate(lines):
        if re.fullmatch(r"(?:work |professional |employment )?experience:?",v,re.I):
            active=True
        elif re.fullmatch(r"education|skills|projects|certifications|languages|internships?|key achievements",v,re.I):
            active=False
        m=re.fullmatch(r"(0?[1-9]|1[012])/(\d{4})\s*[-–—]\s*(?:(0?[1-9]|1[012])/(\d{4})|present|current)",v,re.I)
        if active and m and i and i+1<len(lines):
            title,company=lines[i-1],lines[i+1]
            if not re.search(r"\b(engineer|supervisor|representative|developer|analyst|manager|consultant|intern|designer|executive|specialist|associate|director|counsel|officer)\b",title,re.I):
                continue
            start=int(m[2])*12+int(m[1])
            end=int(m[4])*12+int(m[3]) if m[4] else 999999
            yield start,end,title,company,v



def current_job(text):
    prev = ""
    work = False
    for line in map(str.strip, text.splitlines()):
        if not line or not line.strip("_- "):
            continue
        if re.fullmatch(r"(?:work |professional )?experience|career history", line, re.I):
            work = True
            prev = ""
            continue
        if re.fullmatch(r"education|skills|projects|certifications", line, re.I):
            work = False
        m = re.fullmatch(r"(.+?)\s{2,}(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\s*[-–—]\s*(?:present|current|now)", line, re.I)
        if work and m and prev and re.search(r"\b(manager|engineer|director|analyst|consultant|lead|specialist)\b", m[1], re.I):
            parts = re.split(r"\s{2,}", prev, maxsplit=1)
            company = re.split(r"\s*\(payroll\b", parts[0], flags=re.I)[0].strip()
            if len(parts)==2 and 1 <= len(company.split()) <= 10 and not re.search(r"[•:]|\d{4}",company):
                return company, m[1].strip(), prev
        prev = line

def checked_baseline(text):
    result = old_baseline(text)
    job = current_job(text)
    if job:
        result.company, result.designation = job[:2]
    return result

def old_baseline(text):
    return baseline(re.sub(r"(?i)\bmaster\s+diploma\b","Diploma",text))

def normalize(field, value):
    value = value.lower().strip()
    if field == 'phone':
        return re.sub(r'\D', '', value)
    if field == 'qualification':
        return re.sub(r'[.\s]', '', value)
    return ' '.join(value.split())

def repair_layout(text):
    text = re.sub(r"(?m)^([ \t]*\+[\d ()-]{9,22}\d)(?=[A-Z][a-z])",r"\1\n",text)
    return re.sub(r"(?im)^[ \t]*((?:work |professional )?experience|employment history|education)[ \t]{2,}(?=\S)",r"\1\n",text)

def hybrid(text, rules, ai):
    # Leave missing AI fields blank for review. Never mix jobs across methods.
    return {f:ai[f].strip() for f in LABELS}

def extract_one(source, model):
    rules = checked_baseline(source).model_dump()
    fallback = ""
    try:
        ai = local_ai(source, model).model_dump()
    except Exception as error:
        fallback = type(error).__name__
        ai = Profile().model_dump()
    chosen = rules.copy() if fallback else hybrid(source,rules,ai)
    conflicts = []
    for f in LABELS:
        value = normalize(f, chosen[f])
        evidence = normalize(f,source)
        reasons = []
        if fallback:
            reasons.append("Rules only")
        elif normalize(f, rules[f]) != value:
            reasons.append("Methods differ")
        if not value:
            reasons.append("Missing")
        elif value not in evidence:
            reasons.append("No exact text match")
        if reasons:
            conflicts.append({"Field": LABELS[f], "Check": ", ".join(reasons),
                "AI": ai[f] or "—", "Rules": rules[f] or "—", "Draft": chosen[f] or "—"})
    return Profile.model_validate(chosen).model_dump(), conflicts, fallback

def run_batch(items, model, saved, drafts, progress):
    report = []
    seen = set()
    for n, (name, data) in enumerate(items, 1):
        k = hashlib.sha256(data).hexdigest()
        progress((n-1)/len(items), text=f"{n} of {len(items)} · {name}")
        if k in seen:
            status = "Duplicate PDF"
        elif k in saved:
            status = "Already saved"
        elif k in drafts:
            status = "Rules only · retry AI" if drafts[k][2] else "Draft ready"
        else:
            try:
                drafts[k] = extract_one(layout_text(data), model)
                status = "Rules only · retry AI" if drafts[k][2] else "Ready for review"
            except Exception as exc:
                status = f"Failed ({type(exc).__name__}) · retry or review manually"
        seen.add(k)
        report.append({"PDF":name, "Status":status})
    progress(1.0, text="Batch complete")
    return report

