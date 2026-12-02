"""Conservative structured extraction from accessible official HTML advertisement pages.

Never infer dates or qualifications from site navigation. Only capture explicitly
labeled fields; ambiguous dates are left blank. PDF extraction requires a separate
source-specific adapter and is not attempted here.
"""
import re
from datetime import datetime, timezone, timedelta, time
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style","nav","footer","header","aside","noscript"):
            self.skip+=1
        if tag in ("p","li","h1","h2","h3","h4","div","tr","br","dt","dd","td","th"):
            self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style","nav","footer","header","aside","noscript") and self.skip:
            self.skip-=1
        if tag in ("p","li","h1","h2","h3","h4","div","tr","dt","dd","td","th"):
            self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)

def page_lines(html):
    p=PageText();p.feed(html)
    return [" ".join(line.split()) for line in "".join(p.parts).splitlines() if line.strip()]

def parse_date(value, indian=False):
    """Only unambiguous YYYY-MM-DD or DD Month YYYY dates."""
    value=re.sub(r"(?<=\d)(?:st|nd|rd|th)\b","",value.strip().rstrip(" ."),flags=re.I)
    value=re.sub(r"\s+"," ",value)
    value=re.sub(r"\s*,\s*",", ",value)
    formats=("%Y-%m-%d","%d %B %Y","%d %b %Y","%b %d, %Y","%B %d, %Y","%d %b, %Y","%d %B, %Y","%b %d %Y","%B %d %Y")
    if indian: formats+=("%d.%m.%Y","%d/%m/%Y","%d-%m-%Y")
    for fmt in formats:
        try:return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:pass
    return None

def labeled_value(lines,labels,max_length=360):
    for i,line in enumerate(lines):
        for label in labels:
            if line.rstrip(": ").casefold()==label.casefold() and i+1<len(lines) and len(lines[i+1])<=max_length:
                return lines[i+1]
            m=re.match(r"^"+re.escape(label)+r"\s*[:\-]\s*(.+)$",line,re.I)
            if m and len(m.group(1))<=max_length:return m.group(1).strip()
    return None


DATE_PATTERN = r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9},?\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})"
DEADLINE_LABEL = r"\b(?:last\s+date(?:\s+(?:for|of|to)\s+(?:submission|receipt|receiving|apply|applying|application|registration)(?:\s+(?:of|for)\s+(?:(?:online|completed|filled[- ]in)\s+)*applications?)?(?:\s+(?:online|applications?))?)?|application\s+(?:deadline|closing date|end date)|closing date(?:\s+for\s+(?:receipt of\s+)?applications?)?|submission deadline|apply (?:on or before|by|before)|deadline for (?:submission|applications?)|deadline|extended (?:last date|deadline)|applications? (?:must be|should be|are to be) (?:received|submitted) (?:on or before|by|before)|applications? (?:will be|are) accepted (?:until|up to|till)|(?:online )?application(?:s)? (?:closes?|ends?))"
def deadline_fields(text, indian=False):
    """Date-only deadlines are retained through the stated calendar day."""
    text = " ".join(text.split())
    matches = []
    for m in re.finditer(DEADLINE_LABEL+r"\s*(?:\([^)]{1,80}\))?\s*(?:(?:is|on|:|–|-|up to|has been extended to|extended to|will be|shall be)\s*){0,3}\s*[\[(]?\s*("+DATE_PATTERN+r")", text, re.I):
        raw=m.group(1)
        if not indian and re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}",raw):
            continue
        parsed=parse_date(raw, indian)
        if parsed:matches.append((parsed,m.end(),bool(re.search(r"extended",m.group(0),re.I))))
    if matches:
        dates={m[0] for m in matches}
        extensions=[m for m in matches if m[2]]
        if len(dates)>1 and not extensions:
            return {}  # Multiple unrelated dates must not be assigned to a single listing.
        day,end,_=max(extensions or matches)
        tail=text[end:end+70]
        clock=re.match(r"\s*(?:,|at|by|up to|\()?\s*(\d{1,2}):(\d{2})\s*(am|pm)?\s*(IST|UTC|GMT)\b",tail,re.I)
        zone=timezone(timedelta(hours=5,minutes=30)) if indian else timezone.utc
        context=text[max(0,end-140):end]
        if re.search(r"midnight geneva time",context,re.I):zone=ZoneInfo("Europe/Zurich")
        elif re.search(r"midnight (?:\(?new york time\)?)",context,re.I):zone=ZoneInfo("America/New_York")
        cutoff=time(23,59,59)
        if clock:
            h,minute=int(clock[1]),int(clock[2])
            if clock[3]:h=h%12+(12 if clock[3].lower()=="pm" else 0)
            if h<24 and minute<60:
                cutoff=time(h,minute)
                zone=timezone(timedelta(hours=5,minutes=30)) if clock[4].upper()=="IST" else timezone.utc
        return {"deadline_at":datetime.combine(datetime.fromisoformat(day).date(),cutoff,zone).isoformat()}
    if re.search(r"\b(?:rolling (?:advertisement|recruitment|applications?|basis|call)|applications? (?:may be submitted|can be submitted|are accepted|are invited) throughout the year|open until filled|until positions? (?:are|is) filled)\b",text,re.I):
        return {"description":"Rolling recruitment (explicitly stated in notice)."}
    return {}

def explicitly_closed(html):
    return bool(re.search(r"\b(?:applications? (?:are|is|have been|has been) closed|application (?:portal|window|process) (?:is|has been) closed|no longer accepting applications|this job opening is no longer available|this vacancy is no longer available|this advertisement (?:is|has been) withdrawn|last date (?:for applications? )?has expired)\b"," ".join(page_lines(html)),re.I))

def extract(html, indian=False):
    lines=page_lines(html)
    data={}
    mappings={
        "eligibility":("Eligibility","Eligibility criteria"),
        "qualifications":("Qualifications","Essential qualifications","Educational qualification","Educational qualifications","Minimum qualifications","Qualification"),
        "experience_required":("Experience required","Minimum experience","Experience"),
        "pay_details":("Pay scale","Pay level","Salary","Remuneration","Pay matrix","Scale of pay","Compensation","Category and Level"),
        "location":("Job location","Place of posting","Location","Duty Station"),
    }
    for field,labels in mappings.items():
        value=labeled_value(lines,labels)
        if value:data[field]=value
    published=labeled_value(lines,("Publication date","Date of publication","Advertisement date","Date posted"),50)
    if published:
        parsed=parse_date(published, indian)
        if parsed:data["published_at"]=parsed
    data.update(deadline_fields(" ".join(lines), indian))
    return data
