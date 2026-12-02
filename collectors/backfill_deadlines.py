"""Backfill missing deadlines from existing official advertisements.
Only explicit dates or rolling statements are accepted; never guess a date.
"""
import json
import re
import time
from datetime import datetime, timezone
from io import BytesIO
from html import escape
from pathlib import Path
from urllib.parse import urlparse, urljoin, urldefrag, quote
from urllib.request import Request, urlopen

from collect import api_request, permitted, Links, USER_AGENT
from extract import deadline_fields, page_lines, explicitly_closed
from manage_sources import disabled_url, enabled
from rendering import pdf_html, rendered_html

ROOT=Path(__file__).resolve().parent.parent

def read_notice(url):
    if urlparse(url).scheme!="https" or not permitted(url):
        return None
    with urlopen(Request(url,headers={"User-Agent":USER_AGENT}),timeout=12) as response:
        raw=response.read(10_000_001)
        kind=response.headers.get("Content-Type","")
    if len(raw)>10_000_000:return None
    if raw.startswith(b"%PDF") or "application/pdf" in kind:
        return pdf_html(raw)
    if "html" in kind or raw.lstrip().startswith(b"<"):
        html=raw.decode("utf-8",errors="replace")
        if len(" ".join(page_lines(html)))<400:
            try:html=rendered_html(url,USER_AGENT,permitted) or html
            except Exception:pass
        return html
    return None

def find_deadline(url,title):
    indian=(urlparse(url).hostname or "").endswith(".in")
    html=read_notice(url)
    if not html:raise ValueError("Notice could not be read")
    fields=deadline_fields(" ".join(page_lines(html)),indian)
    if not fields:
        parser=Links()
        parser.feed(html)
        host=(urlparse(url).hostname or "").removeprefix("www.")
        pdfs=set()
        for href,label in parser.links:
            link=urldefrag(urljoin(url,href))[0]
            p=urlparse(link)
            if p.scheme!="https" or (p.hostname or "").removeprefix("www.")!=host:continue
            if not p.path.lower().endswith(".pdf"):continue
            if re.search(r"application form|shortlist|interview|result|syllabus|guidelines|instructions",label,re.I):continue
            if re.search(r"advertisement|advt|recruitment notice|detailed notice|faculty recruitment|vacancy circular",label+" "+p.path,re.I):
                pdfs.add(link)
        # Avoid mixing dates from distinct notices on a multi-advertisement page.
        if len(pdfs)==1:
            doc=read_notice(next(iter(pdfs)))
            if doc:fields=deadline_fields(" ".join(page_lines(doc)),indian)
    if not fields:fields=deadline_fields(title,indian)
    if fields.get("deadline_at") and (urlparse(url).hostname or "").lower()=="careers.un.org":
        from zoneinfo import ZoneInfo
        from datetime import time as clock_time
        fields["deadline_at"]=datetime.combine(datetime.fromisoformat(fields["deadline_at"]).date(),clock_time(23,59,59),ZoneInfo("America/New_York")).isoformat()
    if explicitly_closed(html):fields["closed"]=True
    return fields

def main():
    path=ROOT/"collection-health.json"
    try:health=json.loads(path.read_text())
    except (OSError,ValueError):health={"sources":{},"notices":{}}
    notices=health.setdefault("notices",{})
    rows=json.loads(api_request("opportunities?select=id,title,official_url,description,deadline_at,status,source_identifier&status=in.(pending,verified)&order=created_at.desc&limit=1000"))
    sources=json.loads((ROOT/"collectors/sources.json").read_text())
    disabled_ids={s["id"] for s in sources if not enabled(s)}
    started=time.monotonic()
    checked=updated=0
    # Prefer records without previous evidence, then least recently checked.
    rows.sort(key=lambda r:(notices.get(r["official_url"],{}).get("last_attempt_at",notices.get(r["official_url"],{}).get("checked_at","")),bool(r.get("deadline_at"))))
    for row in rows:
        if time.monotonic()-started>480:break
        url=row["official_url"]
        if not url or not url.startswith("https://") or row.get("source_identifier") in disabled_ids or disabled_url(url,sources):continue
        try:
            fields=find_deadline(url,row["title"])
            now=datetime.now(timezone.utc)
            checked+=1
            ev={"checked_at":now.isoformat(),"evidence":"Official advertisement deadline review"}
            if fields.get("deadline_at"):
                day=fields["deadline_at"]
                ev.update(deadline_at=day,state="closed" if fields.get("closed") or datetime.fromisoformat(day)<now else "open")
                api_request("opportunities?id=eq."+quote(str(row["id"]),safe="")+"&status=in.(pending,verified)",method="PATCH",payload={"deadline_at":day})
                updated+=1
            elif fields.get("closed"):ev["state"]="closed"
            elif fields.get("description"):ev["state"]="rolling"
            else:ev["state"]="unknown"
            previous=notices.get(url,{})
            if ev["state"]=="unknown" and previous.get("state") in ("closed","open","rolling"):
                previous["last_attempt_at"]=now.isoformat()
            else:
                notices[url]={**previous,**ev}
        except Exception as exc:
            notices.setdefault(url,{})["last_attempt_at"]=datetime.now(timezone.utc).isoformat()
            print(json.dumps({"deadline_review_error":url,"error":str(exc)[:200]}))
        time.sleep(0.4)
    health["deadline_review"]={"checked":checked,"dates_backfilled":updated,"completed_at":datetime.now(timezone.utc).isoformat()}
    path.write_text(json.dumps(health,indent=2)+"\n")
    print(json.dumps(health["deadline_review"]))

if __name__=="__main__":
    main()
