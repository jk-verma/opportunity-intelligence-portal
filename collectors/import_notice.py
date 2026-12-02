"""Authenticated workflow to extract a single official notice without waiting for discovery."""
import json, os, re
from urllib.parse import urlsplit
from datetime import datetime, timezone
from collect import persist, ALLOWED_CATEGORIES
from extract import extract, page_lines, explicitly_closed
from backfill_deadlines import read_notice, find_deadline

def main():
    url=os.environ["NOTICE_URL"].strip()
    name=os.environ["NOTICE_ORGANIZATION"].strip()
    category=os.environ["NOTICE_CATEGORY"]
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.username or p.password or not name or category not in ALLOWED_CATEGORIES:
        raise ValueError("Supply the public official HTTPS advertisement, organization, and category")
    html=read_notice(url)
    if not html:raise ValueError("Notice is inaccessible or unsupported")
    lines=page_lines(html)
    if not lines:raise ValueError("Notice text unavailable")
    heading=re.search(r"<h[12]\b[^>]*>(.*?)</h[12]>",html,re.I|re.S)
    title=os.getenv("NOTICE_TITLE","").strip() or (" ".join(page_lines(heading[1])) if heading else "")
    if not title or len(title)>240:
        raise ValueError("Supply the exact advertisement title for documents without a clear heading")
    fields=extract(html,p.hostname.endswith(".in"))
    reviewed=find_deadline(url,title)
    if reviewed.get("closed") or explicitly_closed(html):raise ValueError("The official notice is closed")
    fields.update({k:v for k,v in reviewed.items() if k in ("deadline_at","description")})
    if fields.get("deadline_at") and datetime.fromisoformat(fields["deadline_at"])<datetime.now(timezone.utc):
        raise ValueError("Application deadline has passed")
    row={"title":title,"category":category,"official_url":url,"status":"pending","source_identifier":"manual-official-import",**fields}
    if name.lower() not in title.lower():row["title"]=name+" – "+title
    persist([row])
    print(json.dumps(row,ensure_ascii=False))
if __name__=="__main__":main()
