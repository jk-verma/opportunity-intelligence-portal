"""UN official feed adapter. Read explicit IDs, titles, and per-notice deadlines."""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from html import unescape
from urllib.parse import urlparse
from extract import deadline_fields, page_lines, labeled_value
from relevance import relevant

def un_rows(html,source):
    records={}
    def add(title,body,jobid):
        title=" ".join(title.split()).strip()
        if not title or len(title)>250 or not relevant(title,"international",body):return
        fields=deadline_fields(body)
        if not fields.get("deadline_at"):return
        day=datetime.fromisoformat(fields["deadline_at"]).date()
        closing=datetime.combine(day,time(23,59,59),ZoneInfo("America/New_York"))
        if closing<datetime.now(timezone.utc):return
        lines=page_lines(body)
        url="https://careers.un.org/jobSearchDescription/"+jobid
        row={"title":title,"category":"international","official_url":url,"status":"pending","source_identifier":source["id"],"deadline_at":closing.isoformat()}
        for field,labels in {"location":("Duty Station",),"pay_details":("Category and Level","Category and grade")}.items():
            value=labeled_value(lines,labels)
            if value:row[field]=value
        family=labeled_value(lines,("Job Family",))
        if family:row["description"]="Job family: "+family
        records[url]=row
    try:
        root=ET.fromstring(html)
        for entry in root.iter():
            if entry.tag.split("}")[-1] not in ("item","entry"):continue
            fields={c.tag.split("}")[-1]:c for c in entry}
            title=fields.get("title")
            link=fields.get("link")
            description=fields.get("description")
            if description is None:description=fields.get("summary")
            if title is None or description is None or link is None:continue
            href=link.get("href") or link.text or ""
            p=urlparse(href)
            if p.hostname!="careers.un.org":continue
            m=re.search(r"/jobSearchDescription/(\d+)",p.path,re.I)
            if m:add("".join(title.itertext()),unescape("".join(description.itertext())),m[1])
    except ET.ParseError:
        pass
    if records:return list(records.values())
    # Rendered feed cards may contain a job ID instead of a navigable href.
    # Keep only a smallest enclosing block with exactly one job ID and deadline.
    try:from bs4 import BeautifulSoup
    except ImportError:return []
    soup=BeautifulSoup(html,"html.parser")
    for tag in soup.find_all(string=re.compile(r"Job (?:Opening )?ID\s*:",re.I)):
        for parent in list(tag.parents)[:7]:
            content=parent.get_text("\n",strip=True)
            ids=set(re.findall(r"\bJob (?:Opening )?ID\s*:\s*(\d+)",content,re.I))
            if len(ids)!=1:break
            if not re.search(r"\bDeadline\s*:",content,re.I):continue
            heading=parent.find(["h2","h3","h4","h5"])
            link=parent.find("a",href=re.compile(r"jobSearchDescription/\d+",re.I))
            title=(heading or link).get_text(" ",strip=True) if (heading or link) else ""
            if not title or title.lower() in ("view job description","view","apply now"):continue
            add(title,content,next(iter(ids)))
            break
    return list(records.values())
