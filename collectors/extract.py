"""Conservative structured extraction from accessible official HTML advertisement pages.

Never infer dates or qualifications from site navigation. Only capture explicitly
labeled fields; ambiguous dates are left blank. PDF extraction requires a separate
source-specific adapter and is not attempted here.
"""
import re
from datetime import datetime, timezone, timedelta, time
from html.parser import HTMLParser

class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style","nav","footer"):
            self.skip+=1
        if tag in ("p","li","h1","h2","h3","div","tr","br"):
            self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style","nav","footer") and self.skip:
            self.skip-=1
        if tag in ("p","li","h1","h2","h3","div","tr"):
            self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)

def page_lines(html):
    p=PageText();p.feed(html)
    return [" ".join(line.split()) for line in "".join(p.parts).splitlines() if line.strip()]

def parse_date(value):
    """Only unambiguous YYYY-MM-DD or DD Month YYYY dates."""
    value=value.strip().rstrip(" .")
    for fmt in ("%Y-%m-%d","%d %B %Y","%d %b %Y","%d.%m.%Y","%d/%m/%Y","%d-%m-%Y"):
        try:return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:pass
    return None

def labeled_value(lines,labels,max_length=360):
    for line in lines:
        for label in labels:
            m=re.match(r"^"+re.escape(label)+r"\s*[:\-]\s*(.+)$",line,re.I)
            if m and len(m.group(1))<=max_length:return m.group(1).strip()
    return None


DATE_PATTERN = r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})"
DEADLINE_LABEL = r"(?:last date(?:\s+(?:for|of|to)\s+(?:submission|receipt|apply|application|registration)(?:\s+of\s+(?:online\s+)?applications?)?)?|application deadline|closing date|submission deadline|apply by|deadline for submission|extended (?:last date|deadline))"
def deadline_fields(text, indian=False):
    """Date-only deadlines are retained through the stated calendar day."""
    text = " ".join(text.split())
    matches = []
    for m in re.finditer(DEADLINE_LABEL+r"\s*(?:is|on|:|-|up to|has been extended to|extended to)?\s*("+DATE_PATTERN+r")", text, re.I):
        raw=m.group(1)
        if not indian and re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}",raw):
            continue
        parsed=parse_date(raw)
        if parsed:matches.append((parsed,m.end()))
    if matches:
        day,end=max(matches)
        tail=text[end:end+70]
        clock=re.match(r"\s*(?:,|at|by|up to|\()?\s*(\d{1,2}):(\d{2})\s*(am|pm)?\s*(IST|UTC|GMT)\b",tail,re.I)
        zone=timezone(timedelta(hours=5,minutes=30)) if indian else timezone.utc
        cutoff=time(23,59,59)
        if clock:
            h,minute=int(clock[1]),int(clock[2])
            if clock[3]:h=h%12+(12 if clock[3].lower()=="pm" else 0)
            if h<24 and minute<60:
                cutoff=time(h,minute)
                zone=timezone(timedelta(hours=5,minutes=30)) if clock[4].upper()=="IST" else timezone.utc
        return {"deadline_at":datetime.combine(datetime.fromisoformat(day).date(),cutoff,zone).isoformat()}
    if re.search(r"\b(?:rolling (?:advertisement|recruitment|applications?|basis|call)|open until filled|until positions? (?:are|is) filled)\b",text,re.I):
        return {"description":"Rolling recruitment (explicitly stated in notice)."}
    return {}

def extract(html, indian=False):
    lines=page_lines(html)
    data={}
    mappings={
        "eligibility":("Eligibility","Eligibility criteria"),
        "qualifications":("Qualifications","Essential qualifications","Educational qualification"),
        "experience_required":("Experience required","Minimum experience","Experience"),
        "pay_details":("Pay scale","Pay level","Salary","Remuneration"),
        "location":("Job location","Place of posting","Location"),
    }
    for field,labels in mappings.items():
        value=labeled_value(lines,labels)
        if value:data[field]=value
    published=labeled_value(lines,("Publication date","Date of publication","Advertisement date"),50)
    if published:
        parsed=parse_date(published)
        if parsed:data["published_at"]=parsed
    data.update(deadline_fields(" ".join(lines), indian))
    return data
