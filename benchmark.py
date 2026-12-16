"""Run from the Vritti project folder. Only synthetic PDFs are processed."""
from pathlib import Path
import sys, time, datetime, json, hashlib, re, statistics, urllib.request
import pymupdf as pdf
import xlsxwriter
root=Path.cwd()
import extraction
app=Path(extraction.__file__)
ns=vars(extraction)
model='qwen2.5:3b'
live='--rules-only' not in sys.argv
method=['Rules','AI','V9'] if live else ['Rules']
if live:
    try:
        with urllib.request.urlopen('http://127.0.0.1:11434/api/tags',timeout=5) as r:
            installed=[v['name'] for v in json.load(r)['models']]
    except Exception: sys.exit('Open Ollama on your Mac, wait for it to start, then repeat the command.')
    if model not in installed: sys.exit('Run ollama pull '+model+' and retry.')
data="""Rhea Menon|Brookpine Foods|Quality Analyst|M.Sc.|Inspected incoming batches and logged temperature deviations.
Neil Dutta|Mossgate Studios|Content Editor|B.A.|Edited product guides and maintained the publication schedule.
Sara Iyer|Cloudrush Freight|Dispatch Manager|MBA|Planned driver shifts and investigated delayed deliveries.
Ian Lewis|Briarhill Solar|Field Engineer|B.Tech.|Coordinated installation surveys and tracked site readiness.
Nisha Jain|Riverlark Media|Graphic Designer|B.Des.|Prepared print artwork and reviewed colour proofs.
Aman Gill|Copperlane Tools|Sales Executive|B.Com.|Prepared distributor quotations and managed renewals.
Anya Bose|Larkwick Retail|Demand Planner|MBA|Forecast weekly unit sales for seasonal collections.
Vikram Dev|Hazelpeak Data|Software Developer|MCA|Maintained client dashboards and wrote automated tests.
Rina Patel|Embervale Textiles|Sourcing Lead|B.Sc.|Audited material suppliers and negotiated delivery schedules.
Noah Singh|Fieldglass Grove|Accounts Analyst|B.Com.|Reconciled monthly payments and followed up on disputed invoices.
Diya Rao|Limecrest Studio|Design Intern|B.Des.|Created wireframes and observed usability sessions.
Eli Roy|Quartzfield Works|Site Manager|B.E.|Managed site access and scheduled contractor inspections.
Maya Ali|Wrenfield Press|Managing Editor|M.A.|Reviewed copy and supervised a team of four editors.
Kiran Shah|Hillnest Networks|Network Engineer|M.Tech.|Monitored branch connectivity and documented network changes.
Lina Paul|Woodcrest Labs|Research Associate|M.Sc.|Prepared survey summaries and checked data quality.
Arun Nair|Goldfern Travel|Operations Manager|MBA|Tracked booking requests and managed group itineraries.
Priya John|Daybrook Design|UX Researcher|B.A.|Conducted customer interviews and mapped onboarding issues.
Ben Ray|Ivyhill Health|Data Engineer|B.Tech.|Built scheduled reporting jobs and validated daily imports.""".splitlines()
fields=['name','phone','email','company','designation','qualification']
layouts=['Title at employer','Labels','Table','Employer first','Sidebar','Narrative']
def case(i):
    name,co,title,degree,summary=data[i].split('|')
    email=name.replace(' ','.').lower()+'@example.org'
    phone=('+1 202 555 01'+str(61+i)) if i!=10 else ''
    j=i%6
    doc=pdf.open()
    page=doc.new_page(width=595,height=842)
    def put(x,y,s,size=11,b=False):
        font='hebo' if b else 'helv'
        while pdf.get_text_length(s,fontname=font,fontsize=size)>562-x: size-=.5
        page.insert_text((x,y),s,fontsize=size,fontname=font,color=(.03,.32,.34) if b else (.12,.18,.26))
    put(42,76,name,27,True)
    page.draw_line((42,95),(552,95),color=(.1,.43,.44))
    if j==4:
        put(405,138,'CONTACT',11,True)
        put(405,165,email,10)
        put(405,187,phone)
    else: put(42,128,'     |     '.join(filter(None,[email,phone])))
    put(42,187,'SUMMARY',11,True)
    put(42,215,summary)
    put(42,279,'WORK EXPERIENCE',11,True)
    end='Present' if i%4 else '09/2026'
    date='03/2024 - '+end
    job=[title+' at '+co,date]
    if j==1: job=['Company: '+co,'Role: '+title,date]
    if j==2: job=['Period','Employer','Position',date,co,title]
    if j==3: job=[co+'                  Pune',title+'          Mar 2024 - '+end]
    if j==4: job=[title,date,co]
    if j==5: job=['Currently associated with '+co+' as '+title+'.',date] if end=='Present' else [title+' at '+co,date]
    for k,line in enumerate(job):
        if j==2: put([42,204,400][k%3],315+32*(k//3),line,11,k<3)
        else: put(42,315+k*23,line,12,k==0)
    put(42,400,'Prepared weekly progress notes and documented handovers for the team.')
    if i!=10:
        put(42,455,'Operations Assistant at Slatepath Services',12,True)
        put(42,478,'07/2021 - 02/2024')
        put(42,510,'Coordinated office requests and maintained supplier records.')
    put(42,580,'EDUCATION',11,True)
    put(42,617,degree,15,True)
    put(42,641,'Willowbank College, '+('2023' if i==10 else '2021'))
    if i in (3,9,17): put(42,675,'MBA - ongoing, expected 2028')
    put(42,751,'SKILLS',11,True)
    put(42,778,'Excel, documentation, scheduling and stakeholder communication')
    put(42,817,'Synthetic evaluation sample  /  %02d'%(i+1),9)
    return doc.tobytes(no_new_id=True),dict(zip(fields,[name,phone,email,co,title,degree]))
def norm(f,s):
    s=' '.join(s.casefold().split())
    if f=='phone':return re.sub(r'\D','',s)
    if f=='qualification':return re.sub(r'[. ]','',s)
    return s
folder=root/('Vritti_Test_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
folder.mkdir()
print('Output:',folder,flush=True)
scores=[]; timings=[]
clock=time.perf_counter
audit=[]
def capture(m,fn):
    def called(*args):
        start=clock()
        try:
            value=fn(*args)
            pred[m]=value.model_dump()
            return value
        except Exception as exc:
            errors[m]=type(exc).__name__
            raise
        finally:
            times[m]=clock()-start
    return called
for m,fn in [('Rules','checked_baseline'),('AI','local_ai')]:
    ns[fn]=capture(m,ns[fn])

for i in range(len(data)):
    raw,truth=case(i)
    (folder/f'CV_{i+1:02}.pdf').write_bytes(raw)
    print(f'{i+1}/{len(data)}  {layouts[i%6]}',flush=True)
    start=clock()
    try: source=ns['layout_text'](raw); err=''
    except Exception as ex: err=type(ex).__name__
    parse=clock()-start
    pred={}; times={}; errors={}
    start=clock()
    flags=[]
    fallback=''
    try:
        if err: raise ValueError(err)
        if live:
            pred['V9'],flags,fallback=ns['extract_one'](source,model)
        else: ns['checked_baseline'](source)
    except Exception as exc:
        for m in method:
            if m not in pred: errors.setdefault(m,err or type(exc).__name__)
    times['V9']=clock()-start
    audit.append([i+1,layouts[i%6],fallback or errors.get('V9',''),len(flags),', '.join(f['Field'] for f in flags)])
    for m in method:
        elapsed=parse+times.get(m,0)
        timings.append([m,i+1,round(elapsed,4),errors.get(m,'OK')])
        for f in fields:
            a=truth[f]; b=pred.get(m,{}).get(f,'')
            status='Failed' if m in errors else 'Correct' if norm(f,a)==norm(f,b) else 'Missing' if not b else 'Unexpected' if not a else 'Incorrect'
            scores.append([m,i+1,layouts[i%6],f,a,b,status])
    if live and i==0 and 'AI' in errors: print('First AI call failed:',errors['AI'],flush=True)
    if live and i>=2 and all(t[3]!='OK' for t in timings if t[0]=='AI'):sys.exit('Three AI failures. Check Ollama and rerun. No final score generated.')
path=folder/('Vritti_V9_Results.xlsx' if live else 'Rules_Only.xlsx')
book=xlsxwriter.Workbook(path,{'strings_to_formulas':False,'strings_to_urls':False})
head=book.add_format({'bold':True,'bg_color':'#104B55','font_color':'white'})
bad=book.add_format({'bg_color':'#FCE5D4'})
def tab(name,header,rows,widths):
    sh=book.add_worksheet(name);sh.freeze_panes(1,1);sh.hide_gridlines(2)
    sh.write_row(0,0,header,head);sh.set_row(0,25)
    for k,w in enumerate(widths):sh.set_column(k,k,w)
    for k,row in enumerate(rows,1):sh.write_row(k,0,row,bad if name=='Fields' and row[-1]!='Correct' else None)
    sh.autofilter(0,0,len(rows),len(header)-1)
summary=[]; breakdown=[]
for m in method:
    rows=[x for x in scores if x[0]==m]
    correct=[x for x in rows if x[-1]=='Correct']
    perfect=sum(all(x[-1]=='Correct' for x in rows if x[1]==i+1) for i in range(len(data)))
    durations=[x[2] for x in timings if x[0]==m and x[-1]=='OK']
    summary.append([m,len(correct),len(rows),round(100*len(correct)/len(rows),2),perfect,len(data)-len(durations),round(statistics.mean(durations),3) if durations else 'n/a'])
    print(m,len(correct),'/',len(rows),'fields correct;',perfect,'perfect PDFs')
    for f in fields:breakdown.append([m,f,sum(x[3]==f for x in correct),len(data)])
tab('Results',['Method','Correct','Fields','Accuracy %','Perfect PDFs','Failed PDFs','Mean sec per success'],summary,[16,13,12,16,17,17,26])
tab('By field',['Method','Field','Correct','Total'],breakdown,[16,24,14,12])
tab('Fields',['Method','PDF','Layout','Field','Expected','Extracted','Status'],scores,[13,8,22,19,36,48,17])
tab('Timing',['Method','PDF','Seconds','Status'],timings,[16,10,15,30])
tab('Review',['PDF','Layout','Fallback or error','Flag count','Fields flagged'],audit,[10,22,25,16,100])
print('PDFs with review flags:',sum(bool(r[3]) for r in audit))
print('Rules fallback or error:',sum(bool(r[2]) for r in audit))
print('V9 mean seconds per success:',summary[-1][-1] if live else 'n/a')
tab('Protocol',['Setting','Value'],[['Set','18 fictional PDFs, six templates. One absent phone. No manual edits.'],['Model',model if live else 'Rules only'],['Score','Case and spacing ignored. Phone digits only. Degree dots and spaces ignored.'],['Errors','Failed method calls count as six misses. Matching blanks count as correct.'],['Latency','Includes parsing. V9 reuses the same rules and AI calls. Excludes UI and PDF creation.'],['Scope','Synthetic benchmark only. Do not infer accuracy on real hiring data.'],['Extraction SHA256',hashlib.sha256(app.read_bytes()).hexdigest()],['Core SHA256',hashlib.sha256((root/'core.py').read_bytes()).hexdigest()]],[22,105])
book.close()
print(path)
