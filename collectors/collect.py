"""Conservative official-page link discovery; all findings require manual verification."""
import argparse
from io import BytesIO
from html import escape
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from pathlib import Path
from extract import extract, page_lines, deadline_fields, explicitly_closed
from ai_extract import enrich
from relevance import relevant
from manage_sources import enabled
from rendering import rendered_html, pdf_html
from un_adapter import un_rows
from source_policy import excluded, portal, excluded_heading, application_evidence, scoped_links
SCAN_PARTIAL=set()

USER_AGENT = "OpportunityIntelligencePortal/0.1 (public opportunity discovery; contact via GitHub)"
ROOT = Path(__file__).resolve().parent
ALLOWED_CATEGORIES = {"academic", "government", "international", "research", "consultancy", "awards"}

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.words = []
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.words = []
    def handle_data(self, data):
        if self.href is not None:
            self.words.append(data)
    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            self.links.append((self.href, " ".join(" ".join(self.words).split())))
            self.href = None
            self.words = []

def get(url, headers=None):
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json", **(headers or {})})
    with urlopen(req, timeout=20) as response:
        return response.read(2_000_001).decode("utf-8", errors="replace")

ROBOTS_CACHE = {}
def permitted(url):
    parsed = urlparse(url)
    robots = parsed.scheme + "://" + parsed.netloc + "/robots.txt"
    if robots in ROBOTS_CACHE:
        cached=ROBOTS_CACHE[robots]
        return cached if isinstance(cached,bool) else cached.can_fetch(USER_AGENT,url)
    parser = RobotFileParser()
    try:
        parser.parse(get(robots).splitlines())
        ROBOTS_CACHE[robots]=parser
        return parser.can_fetch(USER_AGENT, url)
    except HTTPError as exc:
        if exc.code in (404, 410):
            ROBOTS_CACHE[robots]=True
            return True  # No robots.txt rules published; ordinary access restrictions still apply.
        print(f"Skipping {url}: robots.txt returned HTTP {exc.code}", file=sys.stderr)
        ROBOTS_CACHE[robots]=False
        return False
    except (URLError, TimeoutError, ValueError) as exc:
        print(f"Skipping {url}: cannot confirm robots.txt permission ({exc})", file=sys.stderr)
        ROBOTS_CACHE[robots]=False
        return False

# Reject generic navigation, informational pages, and unsupported application pages.
GENERIC_LABELS = {
    "careers", "career", "jobs", "vacancies", "recruitment",
    "faculty recruitment", "job opportunities", "apply now",
    "learn more", "read more", "view all", "current openings",
    "call for proposals", "funding opportunities", "opportunities",
}
BAD_PATH_PARTS = (
    "/chatbot", "/values", "/about-us", "/our-values", "/privacy",
    "/terms", "/contact", "/faq", "/login", "/register", "/search",
    "/news", "/events", "/subscribe",
)
ROLE_TERMS = (
    "assistant professor", "associate professor", "professor of",
    "faculty position", "faculty positions", "faculty vacancy",
    "recruitment notification", "vacancy circular", "vacancy notice",
    "advertisement no", "advertisement number", "recruitment advertisement",
    "deputation post", "deputation vacancy", "on deputation", "deputation basis", "lateral entry",
    "scientist", "scientific attache", "senior adviser", "senior advisor",
    "joint director", "deputy director", "mission director", "senior specialist",
    "request for proposal", "expression of interest", "tender notice",
    "call for research proposals", "call for proposals", "research grant",
    "research fellowship", "applications invited", "inviting applications",
    "award nominations", "fellowship applications",
)
DOCUMENT_SUFFIXES = (".pdf", ".doc", ".docx")
ACADEMIC_TEACHING = re.compile(r"\b(professor|faculty|lecturer|teaching|academic associate)\b", re.I)
ACADEMIC_EXCLUDE = re.compile(r"\b(non[- ]teaching|non[- ]academic|administrative|registrar|librarian|accountant|accounts officer|finance officer|office assistant|clerk|stenographer|driver|security guard|security officer|maintenance|technical assistant|junior engineer|executive assistant|placement officer|staff recruitment)\b", re.I)

SRD = re.compile(r"\b(?:srd|special recruitment(?: drive| advertisement)?|backlog (?:vacancies|posts|recruitment)|reserved category recruitment)\b",re.I)
def candidate_link(href, label, source):
    """Return a specific advertisement candidate, never a generic career landing page."""
    label = " ".join(label.split())
    if not 3 <= len(label) <= 220:
        return None
    lower = label.casefold()
    if excluded(urljoin(source['url'],href),label) or not portal(source['url'],source['category'],source['id']):return None
    srd=bool(SRD.search(label+' '+href.replace('-',' ').replace('_',' ')))
    if re.search(r"interview schedule|announcement of seminar|shortlisted candidates|list of shortlisted|application form|result of recruitment",lower):
        return None
    if source["category"] == "academic" and (ACADEMIC_EXCLUDE.search(label) or (not ACADEMIC_TEACHING.search(label) and not srd)):
        return None
    if lower in GENERIC_LABELS or lower.startswith(("http://", "https://", "/content/")):
        return None
    if not srd and not any(term in lower for term in source["include"]) and not relevant(label,source["category"]):
        return None
    url = urldefrag(urljoin(source["url"], href))[0]
    parsed = urlparse(url)
    host = (urlparse(source["url"]).hostname or "").lower()
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    if parsed.hostname.lower().removeprefix("www.") != host.removeprefix("www.") and not parsed.hostname.lower().endswith("." + host.removeprefix("www.")):
        return None
    path = parsed.path.casefold()
    if any(part in path for part in BAD_PATH_PARTS) or re.search(r"archiv|archiev|shortlist",path):
        return None
    if url.rstrip("/") == source["url"].rstrip("/"):
        return None
    # Specific recruitment notices only; broad "jobs" and "career" are insufficient.
    specific = any(term in lower for term in ROLE_TERMS) or (source["category"]=="international" and relevant(label,"international")) or (source["category"]=="international" and bool(re.search(r"/jobsearchdescription/\d+|/job/[^/]+/\d+|/vacancy/\d+",path)))
    numbered = bool(re.search(r"\b(?:advt\.?|advertisement|notification|vacancy|tender|rfp|eoi)\s*(?:no\.?|number|#|[:\-])?\s*[a-z0-9/-]*\d", lower))
    doc = path.endswith(DOCUMENT_SUFFIXES)
    if not (srd or specific or numbered or (doc and any(w in lower for w in ("recruitment", "faculty", "vacancy", "proposal", "fellowship", "award", "tender")))):
        return None
    return {
        "title": label,
        "category": source["category"],
        "official_url": url,
        "status": "pending",
        "source_identifier": source["id"],
    }


NOTICE_STATES={}
def table_states(html,base):
    """Only use explicit status cells on the same row as an advertisement link."""
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>",html,re.I|re.S):
        cells=[" ".join(page_lines(c)).strip().lower() for c in re.findall(r"<td\b[^>]*>(.*?)</td>",tr,re.I|re.S)]
        if not cells:continue
        closed=any(c in ("close","closed","withdrawn","expired") for c in cells)
        opened=any(c in ("open","active","accepting applications") for c in cells)
        fields=deadline_fields(" ".join(cells),(urlparse(base).hostname or "").endswith(".in"))
        if not closed and not opened and not fields:continue
        parser=Links()
        parser.feed(tr)
        for href,label in parser.links:
            if not re.search(r"faculty|professor|recruitment|advertisement|advt|vacancy|special drive",label,re.I):continue
            url=urldefrag(urljoin(base,href))[0]
            if urlparse(url).scheme=="https":
                old=NOTICE_STATES.get(url,{})
                day=fields.get("deadline_at") or old.get("deadline_at")
                state="closed" if closed or (day and datetime.fromisoformat(day)<datetime.now(timezone.utc)) else "rolling" if fields.get("description") else "open" if opened or day else old.get("state","unknown")
                NOTICE_STATES[url]={**old,"state":state,"checked_at":datetime.now(timezone.utc).isoformat(),"evidence":"Official recruitment table row",**({"deadline_at":day} if day else {})}

def discover(source):
    page=source["url"]
    if not permitted(page):
        raise URLError("Source access not permitted or robots.txt unavailable")
    started=time.monotonic()
    def budget():
        if time.monotonic()-started>45:
            SCAN_PARTIAL.add(source['id'])
            return False
        return True
    landing_html=get(page)
    if source.get('render'):
        try:landing_html=rendered_html(page,USER_AGENT,permitted) or landing_html
        except Exception as exc:
            SCAN_PARTIAL.add(source['id'])
            print(f'Browser fallback failed {page}: {exc}',file=sys.stderr)
    cached_pages={page:landing_html}
    found={}
    visited=set()
    queue=[(page,landing_html,0)]
    root_host=(urlparse(page).hostname or "").removeprefix("www.").lower()
    indian=root_host.endswith(".in")
    while queue and len(visited)<10 and budget():
        current,html,depth=queue.pop(0)
        if current.rstrip("/") in visited: continue
        visited.add(current.rstrip("/"))
        cached_pages[current]=html
        parser=Links()
        parser.feed(html)
        is_portal=portal(current,source["category"],source["id"] if current==page else "")
        if is_portal and excluded_heading(html):continue
        if is_portal:table_states(html,current)
        parser.links=scoped_links(html,parser.links)
        if is_portal and root_host=='careers.un.org':
            for row in un_rows(html,source):found[row['official_url']]=row
        # RSS/Atom feeds can provide positions even where HTML is unavailable.
        if html.lstrip().startswith(("<?xml","<rss","<feed")):
            import xml.etree.ElementTree as ET
            try:
                root=ET.fromstring(html)
                for entry in root.iter():
                    if entry.tag.split("}")[-1] not in ("item","entry"): continue
                    fields={c.tag.split("}")[-1]:c for c in entry}
                    link=fields.get("link")
                    title=fields.get("title")
                    if link is not None and title is not None:
                        parser.links.append((link.get("href") or link.text or "",title.text or ""))
            except ET.ParseError as exc:
                print(f"Unable to parse feed {current}: {exc}",file=sys.stderr)
        context={**source,"url":current,"id":source["id"] if current==page else ""}
        for href,label in (parser.links if is_portal else []):
            candidate=candidate_link(href,label,context)
            if candidate:
                candidate["source_identifier"]=source["id"]
                found.setdefault(candidate["official_url"],candidate)
        lines=page_lines(html)
        heading=re.search(r"<h[12]\b[^>]*>(.*?)</h[12]>",html,re.I|re.S)
        fields=extract(html,indian)
        if heading and is_portal:
            title=" ".join(page_lines(heading.group(1)))
            body=" ".join(lines)
            if (fields.get("deadline_at") or fields.get("description")) and (re.search(r"applications?|apply|vacancy|recruitment",body,re.I)) and relevant(title,source["category"],body) and not explicitly_closed(html) and not excluded(current,title):
                found[current]={"title":title,"category":source["category"],"official_url":current,"status":"pending","source_identifier":source["id"],**fields}
        if depth>=2 or not source.get("follow_recruitment"):continue
        links=sorted(parser.links,key=lambda p:(not bool(SRD.search(p[1]+" "+p[0])),not bool(re.search(r"recruitment|vacanc|career|jobs",p[1],re.I))))
        for href,label in links:
            if not budget():break
            sub=urldefrag(urljoin(current,href))[0]
            parsed=urlparse(sub)
            host=(parsed.hostname or "").removeprefix("www.").lower()
            if parsed.scheme!="https" or not (host==root_host or host.endswith("."+root_host)):continue
            if sub.rstrip("/") in visited or any(q[0].rstrip("/")==sub.rstrip("/") for q in queue):continue
            if parsed.path.lower().endswith(DOCUMENT_SUFFIXES) or excluded(sub,label) or re.search(r"interview|shortlist|login|register",sub,re.I):continue
            if not portal(sub,source["category"]):continue
            if len(visited)+len(queue)>=10:break
            try:
                if permitted(sub):queue.append((sub,get(sub),depth+1))
            except (HTTPError,URLError,TimeoutError,ValueError) as exc:
                print(f"Recruitment subpage unavailable {sub}: {exc}",file=sys.stderr)
    if queue or len(found)>20:SCAN_PARTIAL.add(source["id"])
    candidates = sorted(found.values(),key=lambda item:not bool(SRD.search(item["title"]+" "+item["official_url"].replace("-"," "))))[:40]
    indian = (urlparse(page).hostname or "").endswith(".in")
    for item in candidates:
        item.update(deadline_fields(item["title"], indian))
        evidence=NOTICE_STATES.get(item["official_url"],{})
        if evidence.get("deadline_at"):item["deadline_at"]=evidence["deadline_at"]
        # Closure is checked after inspecting the notice, allowing explicit extensions.
        if evidence.get("state")=="rolling" and not item.get("deadline_at"):item.setdefault("description","Rolling recruitment (official recruitment table).")
    # Enrich a small number of same-host HTML notices; never assume PDF contents.
    for item in candidates[:20]:
        if not budget():break
        url = item["official_url"]
        try:
            if not permitted(url):
                continue
            if urlparse(url).path.lower().endswith(".pdf"):
                with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as response:
                    raw=response.read(10_000_001)
                if len(raw)>10_000_000: continue
                html=pdf_html(raw)
            elif urlparse(url).path.lower().endswith(DOCUMENT_SUFFIXES):
                continue
            else:
                html=cached_pages.get(url) or get(url)
                if source.get("render") and len(" ".join(page_lines(html)))<500:
                    html=rendered_html(url,USER_AGENT,permitted) or html
            if excluded_heading(html):
                NOTICE_STATES[url]={**NOTICE_STATES.get(url,{}),"state":"excluded","checked_at":datetime.now(timezone.utc).isoformat(),"evidence":"Non-recruitment or archive heading"}
                item["_irrelevant"]=True
                continue
            if explicitly_closed(html):
                NOTICE_STATES[url]={**NOTICE_STATES.get(url,{}),"state":"closed","checked_at":datetime.now(timezone.utc).isoformat(),"evidence":"Explicit closure statement on notice"}
                item['_irrelevant']=True
                continue
            detail=extract(html, indian)
            if root_host=='careers.un.org' and detail.get('deadline_at'):
                from zoneinfo import ZoneInfo
                from datetime import time as clock_time
                date=datetime.fromisoformat(detail['deadline_at']).date()
                detail['deadline_at']=datetime.combine(date,clock_time(23,59,59),ZoneInfo('America/New_York')).isoformat()
            if not application_evidence(html,detail) and not item.get("deadline_at"):continue
            item["_notice_checked"]=True
            item.update(detail)
            adv=re.search(r"\b(?:advt\.?|advertisement|notification)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9]+(?:[\/_-][A-Z0-9]+)+)", " ".join(page_lines(html)), re.I)
            if adv and re.search(r"\d",adv.group(1)):
                NOTICE_STATES.setdefault(url,{})["advertisement_number"]=adv.group(1)
            if item.get('deadline_at'):
                closed=datetime.fromisoformat(item['deadline_at'])<datetime.now(timezone.utc)
                old=NOTICE_STATES.get(url,{})
                newer=old.get("deadline_at") and datetime.fromisoformat(item["deadline_at"])>datetime.fromisoformat(old["deadline_at"])
                if closed or old.get("state")!="closed" or newer:
                    NOTICE_STATES[url]={**NOTICE_STATES.get(url,{}),'state':'closed' if closed else 'open','deadline_at':item['deadline_at'],'checked_at':datetime.now(timezone.utc).isoformat(),'evidence':'Explicit application deadline'}
            if SRD.search(item["title"]+" "+url.replace("-"," ")) and source["category"]=="academic" and not ACADEMIC_TEACHING.search(item["title"]):
                if ACADEMIC_TEACHING.search(" ".join(page_lines(html))):
                    item["title"]="Faculty recruitment – "+item["title"]
                else:
                    item["_irrelevant"]=True
            if not relevant(item["title"], item["category"], " ".join(page_lines(html))):
                item["_irrelevant"]=True
            else:
                item["_relevant_evidence"]=True
                if not relevant(item["title"],item["category"],item.get("description",""),item.get("qualifications",""),item.get("eligibility","")):
                    from relevance import FOCUS
                    excerpts=[line for line in page_lines(html) if FOCUS.search(line) and len(line)<=500][:3]
                    if excerpts:item["description"]=" ".join(filter(None,[item.get("description"),*excerpts]))
            if os.getenv('OPENAI_API_KEY') or os.getenv('ANTHROPIC_API_KEY'):
                ai_data, provider=enrich('\n'.join(page_lines(html)))
                # Only use AI suggestions that are verbatim present on the official page.
                evidence=' '.join(page_lines(html)).casefold()
                for field,value in ai_data.items():
                    if field in ('deadline_at','published_at'):
                        continue  # Dates require deterministic independent verification.
                    if field not in item and value.casefold() in evidence:
                        item[field]=value
                if provider:print(json.dumps({'ai_enrichment_provider':provider,'url':url}))
        except Exception as exc:
            print(f"Could not inspect advertisement detail {url}: {exc}", file=sys.stderr)
    return [item for item in candidates if item.pop("_notice_checked",False) and NOTICE_STATES.get(item["official_url"],{}).get("state") not in ("closed","excluded") and not (item.get("deadline_at") and datetime.fromisoformat(item["deadline_at"]) < datetime.now(timezone.utc)) and not item.pop("_irrelevant",False) and (item.pop("_relevant_evidence",False) or relevant(item["title"],item["category"],item.get("description",""),item.get("qualifications",""),item.get("eligibility","")))]

def api_request(path, method="GET", payload=None, headers=None):
    base = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"].strip()
    body = json.dumps(payload).encode() if payload is not None else None
    # Legacy service_role JWT uses Bearer auth. New sb_secret_* keys use apikey only.
    auth = {"apikey": key}
    if key.startswith("eyJ"):
        auth["Authorization"] = "Bearer " + key
    request = Request(
        base + "/rest/v1/" + path, data=body, method=method,
        headers={**auth, "Content-Type": "application/json",
                 "Prefer": "return=minimal", **(headers or {})},
    )
    try:
        with urlopen(request, timeout=25) as response:
            return response.read()
    except HTTPError as exc:
        details = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"Supabase HTTP {exc.code}: {details}") from exc

def record_run(source, status, found=0, inserted=0, error=None):
    if not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        return
    api_request("collection_runs", method="POST", payload={
        "collector_name": source["id"], "category": source["category"],
        "run_status": status, "records_found": found,
        "records_inserted": inserted, "error_message": (error or "")[:1000] or None,
        "finished_at": datetime.now(timezone.utc).isoformat()
    })

def persist(rows):
    from urllib.parse import quote
    inserted=0
    for row in rows:
        key=quote(row["official_url"],safe="")
        existing=json.loads(api_request("opportunities?select=id,status&official_url=eq."+key))
        if existing:
            if existing[0]["status"]=="pending":
                patch={k:v for k,v in row.items() if v is not None and v!="" and k not in ("status","official_url")}
                api_request("opportunities?id=eq."+quote(str(existing[0]["id"]),safe="")+"&status=eq.pending",method="PATCH",payload=patch)
        else:
            result=api_request("opportunities?on_conflict=official_url",method="POST",payload=[row],headers={"Prefer":"resolution=ignore-duplicates,return=representation"})
            inserted+=len(json.loads(result))
    return inserted

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Print candidates without writing to Supabase")
    args = ap.parse_args()
    sources = [s for s in json.loads((ROOT / "sources.json").read_text()) if enabled(s)]
    if not args.dry_run and not all(os.getenv(k) for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")):
        sys.exit("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY")
    if not args.dry_run:
        # Check DB permissions before contacting external sources.
        api_request("collection_runs?select=id&limit=1")
    health_path=ROOT.parent/"collection-health.json"
    health={"sources":{},"notices":{}}
    try:
        health=json.loads(health_path.read_text())
        NOTICE_STATES.update(health.get("notices",{}))
    except (OSError,ValueError):pass
    health["sources"]={k:v for k,v in health.get("sources",{}).items() if k in {s["id"] for s in sources}}
    health["started_at"]=datetime.now(timezone.utc).isoformat()
    health["completed_at"]=None
    failures = 0
    source_errors = 0
    sources.sort(key=lambda s:health["sources"].get(s["id"],{}).get("checked_at",""))
    run_start=time.monotonic()
    processed=0
    for source in sources:
        if time.monotonic()-run_start>4200:break
        processed+=1
        if source["category"] not in ALLOWED_CATEGORIES:
            raise ValueError("Unknown category")
        try:
            candidates = discover(source)
            health["sources"][source["id"]]={"status":"partial" if source["id"] in SCAN_PARTIAL else "scanned","count":len(candidates),"checked_at":datetime.now(timezone.utc).isoformat()}
            print(json.dumps({"source": source["id"], "candidate_count": len(candidates), "candidates": candidates[:5]}))
            if not args.dry_run:
                inserted = persist(candidates)
                record_run(source, "completed", len(candidates), inserted)
        except (HTTPError, URLError, TimeoutError) as exc:
            # Individual official sites can be temporarily unreachable from GitHub runners.
            source_errors += 1
            health['sources'][source['id']]={'status':'unavailable','count':None,'checked_at':datetime.now(timezone.utc).isoformat()}
            print(f"Source temporarily unavailable: {source['id']}: {exc}", file=sys.stderr)
            if not args.dry_run:
                try:record_run(source, "failed", error=f"Source unreachable: {exc}")
                except Exception as log_exc:print(f"Logging failed: {log_exc}",file=sys.stderr)
        except Exception as exc:
            # Database, parsing, or unexpected errors still fail the workflow.
            failures += 1
            health['sources'][source['id']]={'status':'failed','count':None,'checked_at':datetime.now(timezone.utc).isoformat()}
            print(f"Collector {source['id']} failed: {exc}", file=sys.stderr)
            if not args.dry_run:
                try:
                    record_run(source, "failed", error=str(exc))
                except Exception as log_exc:
                    print(f"Logging failed: {log_exc}", file=sys.stderr)
        if not args.dry_run:
            health["notices"]=NOTICE_STATES
            health_path.write_text(json.dumps(health,indent=2)+"\n")
        time.sleep(1)
    health["completed_at"]=datetime.now(timezone.utc).isoformat()
    health["configured_count"]=len(sources)
    health["processed_this_run"]=processed
    health["coverage_complete"]=processed==len(sources)
    if not args.dry_run:
        health_path.write_text(json.dumps(health,indent=2)+"\n")
    print(json.dumps({"source_unavailable": source_errors, "unexpected_failures": failures}))
    if failures:
        sys.exit(f"{failures} collector(s) failed")

if __name__ == "__main__":
    main()
