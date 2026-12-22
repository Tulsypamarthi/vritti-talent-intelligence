from hiring import db_open, details, enrich, inputs, save_extra, hiring
import hashlib
from pathlib import Path
import streamlit as st
from core import LABELS, visible, Profile, Reviewed, baseline, read_pdf, local_ai, records, excel

import base64
from extraction import layout_text, current_job, dated_roles, run_batch, checked_baseline, extract_one

st.set_page_config(page_title="Vritti | Talent Intelligence",layout="wide")
st.markdown("""
<style>
.block-container {max-width:1440px;padding-top:3.6rem}
.vh {display:flex;align-items:center;gap:26px;flex-wrap:wrap;background:#18467f;color:#effdf7;padding:24px 30px;border-radius:16px;border-left:6px solid #ff5055;margin-bottom:8px}
.vh small {color:#a1ebcd;font-weight:650;letter-spacing:2px;font-size:11px}
.vh strong {display:block;font:500 clamp(27px,3.2vw,43px) Georgia,serif;letter-spacing:-1px;margin:7px 0}
.vh span {font-size:14px;color:#e0edff}
[data-testid="stMetric"] {padding:11px 16px;border:1px solid #899e993f;border-radius:12px;background:#60aa950c}
[data-testid="stMetricValue"] {font-size:26px}
[data-testid="stFormSubmitButton"] button {background:#11634f;color:white;border-color:#11634f}
</style>
<div class="vh"><img alt="Vritti Headhunters — It’s time to grow" width="190" style="max-width:100%;height:auto" src="data:image/jpeg;base64,LOGO_DATA"><div>
<strong>Talent Intelligence</strong><span>Review résumés and manage your candidate directory.</span></div></div>
""".replace("LOGO_DATA",base64.b64encode(Path(__file__).with_name("logo.jpg").read_bytes()).decode()),unsafe_allow_html=True)
stats=st.empty()
drafts=st.session_state.setdefault("v9_drafts",{})
def status(k):
    if k in drafts:
        _,issues,err=drafts[k]
        if err: return "Rules only"
        if issues: return f"{len(issues)} flagged"
        return "Ready"
    return "Saved" if k in rows else "New"

rows = records()
with st.sidebar:
    st.caption("WORKSPACE   /   V11")
    st.header("Résumé intake")
    files = st.file_uploader("Upload résumés",type="pdf",accept_multiple_files=True)
    demo = st.checkbox("Use fictional samples",value=False)
    model = st.text_input("Local Ollama model", "qwen2.5:3b")
    st.caption("Rules run automatically. AI runs only when requested. Check every field before saving.")
batch = [(f.name,f.getvalue()) for f in files]
if demo:
    batch.extend((p.name,p.read_bytes()) for p in sorted(Path("samples").glob("*.pdf")))
ids = [hashlib.sha256(b).hexdigest() for _, b in batch]
db = db_open()
review, directory, roles = st.tabs(["Review queue","Saved candidates","Recruitment"])
with review:
    if st.session_state.pop("confirmed",False): st.success("Saved locally.")
    if batch:
        signature = tuple(zip(ids,[name for name,_ in batch]))
        st.caption("Process new PDFs one at a time. Saved records and ready drafts are skipped. Save manual edits before switching PDFs or starting a batch.")
        if st.button("Run batch extraction"):
            bar = st.progress(0)
            report = run_batch(batch, model, rows, drafts, bar.progress)
            st.session_state["last_batch"] = signature, report
            for k in set(ids):
                if k in drafts and k not in rows:
                    for field,value in drafts[k][0].items():
                        st.session_state[k+field] = value
        previous, report = st.session_state.get("last_batch", (None, []))
        if previous == signature:
            with st.expander("Last batch report",expanded=any(r["Status"].startswith("Failed") for r in report)):
                st.dataframe(report, hide_index=True)
        flagged=[i for i,k in enumerate(ids) if k in drafts and drafts[k][1]]
        only=st.checkbox("Show flagged drafts only",key="flagged_only")
        if only and not flagged:
            st.caption("No flagged drafts left. Showing all PDFs.")
        choices=flagged if only and flagged else list(range(len(batch)))
        index = st.selectbox("Select a résumé",choices,format_func=lambda i:f"{i+1} · {batch[i][0]} · {status(ids[i])}")
        filename,data = batch[index]
        key = hashlib.sha256(data).hexdigest()
        try:
            source = layout_text(data)
        except Exception as error:
            st.error(str(error))
        else:
            left,right = st.columns(2,gap="large")
            left.subheader("Source text")
            with left.container(height=580):
                st.text(source)
            with right:
                info = current_job(source)
                if info and "payroll" in info[2].lower():
                    st.warning("Check the payroll employer before saving. Source: " + info[2])
                for start,end,title,company,dates in dated_roles(source):
                    if end < start:
                        st.warning(f"Check {title} at {company}. The dates {dates} end before they start. Verify the latest job before saving.")
                st.subheader("Candidate details")
                if key in rows:
                    st.info("Saved previously. Check company, designation and qualification before updating older records.")
                draft = rows.get(key,checked_baseline(source).model_dump())
                if key in drafts:
                    draft, conflicts, fallback = drafts[key]
                    if key not in rows:
                        st.info("Draft ready. Verify all six fields before saving.")
                if st.button("Run AI extraction",help="Replaces unsaved fields for this PDF"):
                    try:
                        with st.spinner("Checking local AI against résumé text…"):
                            fields, conflicts, fallback = extract_one(source, model)
                        drafts[key] = fields, conflicts, fallback
                        for field, value in fields.items():
                            st.session_state[key + field] = value
                    except Exception as error:
                        detail = type(error).__name__
                        if hasattr(error, "code"):
                            detail += f" (HTTP {error.code})"
                        if detail == "ValidationError":
                            issues = error.errors(include_input=False)
                            detail += " " + ", ".join(
                                f"{issue['loc']} {issue['type']}" for issue in issues[:5]
                            )
                        st.error(f"Extraction failed: {detail}. The fields below may contain previous values.")
                    else:
                        if not fallback: st.success("AI draft ready. Review before saving.")
                if key in drafts:
                    _, conflicts, fallback = drafts[key]
                    if fallback:
                        st.warning(f"AI unavailable ({fallback}). Rules only. Retry with Run AI extraction or check every field manually.")
                    if conflicts:
                            st.warning("Check flagged fields against the PDF. An exact match alone cannot confirm the latest job.")
                            for issue in conflicts:
                                st.write(issue["Field"], " · ",issue["Check"])
                                st.caption("AI  /  "+issue["AI"]+"    ·    Rules  /  "+issue["Rules"])
                with st.form(key):
                    values = {}
                    for field in Profile.model_fields:
                        widget = st.text_input
                        if key+field not in st.session_state:
                            st.session_state[key+field] = draft[field]
                        values[field] = widget(LABELS[field],key=key+field).strip()
                    st.caption("Verify the suggested skills, dates, pay and availability. Leave unknown values blank.")
                    inferred = enrich(source)
                    inferred.update(details(db).get(key,{}))
                    more = inputs(inferred,"new"+key)
                    if st.form_submit_button("Save reviewed record",type="primary"):
                        try:
                            rows = records(key,Reviewed(**values))
                            save_extra(db,key,more)
                            drafts.pop(key, None)
                            st.session_state["confirmed"]=True
                            st.rerun()
                        except ValueError:
                            st.error("Enter a name and a valid email or leave email blank.")
    else:
        st.info("Upload PDFs or enable the fictional samples in the sidebar.")
with directory:
    st.subheader(f"{len(rows)} saved records")
    query = st.text_input("Search by name, phone, email, company, designation or qualification").casefold()
    matches = [r for r in rows.values() if query in " ".join(r.values()).casefold()]
    if matches:
        st.dataframe([visible(row) for row in matches],hide_index=True)
        st.download_button("Export visible records to Excel",excel(matches),"Vritti.xlsx")

    else:
        st.info("No matching candidates." if rows else "Saved candidates will appear here.")
with stats.container():
    unique=set(ids)
    pending=unique.intersection(drafts)
    for col,(label,count) in zip(st.columns(4),[
        ("Unique PDFs",len(unique)),("Drafts",len(pending)),
        ("Flagged drafts",sum(bool(drafts[k][1]) for k in pending)),
        ("Saved candidates",len(rows))]):
        col.metric(label,count)

with roles:
    hiring(db,rows)
db.close()
