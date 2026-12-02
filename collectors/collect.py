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
    srd=bool(SRD.search(label+' '+href.replace('-',' ').replace('_',' ')))
    if re.search(r"interview schedule|announcement of seminar|shortlisted candidates|list of shortlisted|application form|result of recruitment",lower):
        return None
    if source["category"] == "academic" and (ACADEMIC_EXCLUDE.search(label) or (not ACADEMIC_TEACHING.search(label) and not srd)):
        return None
    if lower in GENERIC_LABELS or lower.startswith(("http://", "https://", "/content/")):
        return None
    if not srd and not any(term in lower for term in source["include"]):
        return None
    url = urldefrag(urljoin(source["url"], href))[0]
    parsed = urlparse(url)
    host = (urlparse(source["url"]).hostname or "").lower()
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    if parsed.hostname.lower().removeprefix("www.") != host.removeprefix("www.") and not parsed.hostname.lower().endswith("." + host.removeprefix("www.")):
        return None
    path = parsed.path.casefold()
    if any(part in path for part in BAD_PATH_PARTS):
        return None
    if url.rstrip("/") == source["url"].rstrip("/"):
        return None
    # Specific recruitment notices only; broad "jobs" and "career" are insufficient.
    specific = any(term in lower for term in ROLE_TERMS)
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

def discover(source):
    page = source["url"]
    if not permitted(page):
        raise URLError("Source access not permitted or robots.txt unavailable")
    parser = Links()
    landing_html=get(page)
    parser.feed(landing_html)
    found = {}
    for href, label in parser.links:
        candidate = candidate_link(href, label, source)
        if candidate:
            found[candidate["official_url"]] = candidate
    if source.get("follow_recruitment"):
        host=urlparse(page).hostname.removeprefix("www.")
        visited={page.rstrip("/")}
        for href,label in sorted(parser.links,key=lambda pair:not bool(SRD.search(pair[1]))):
            if not re.search(r"faculty|career|recruitment|vacanc|job|special recruitment|backlog|\bsrd\b",label,re.I):
                continue
            sub=urldefrag(urljoin(page,href))[0]
            parsed=urlparse(sub)
            if parsed.scheme!="https" or (parsed.hostname or "").removeprefix("www.")!=host or sub.rstrip("/") in visited or parsed.path.lower().endswith(DOCUMENT_SUFFIXES):
                continue
            if len(visited)>=5:break
            visited.add(sub.rstrip("/"))
            try:
                if not permitted(sub):continue
                child=Links()
                child.feed(get(sub))
                for h,l in child.links:
                    candidate=candidate_link(urljoin(sub,h),l,{**source,"url":sub})
                    if candidate:found[candidate["official_url"]]=candidate
            except (HTTPError,URLError,TimeoutError,ValueError):continue
    # A self-contained recruitment page can be an advertisement without a PDF.
    landing_fields=extract(landing_html,(urlparse(page).hostname or "").endswith(".in"))
    heading=re.search(r"<h1\b[^>]*>(.*?)</h1>",landing_html,re.I|re.S)
    if heading and (landing_fields.get("deadline_at") or landing_fields.get("description")) and (landing_fields.get("qualifications") or landing_fields.get("eligibility")):
        title=" ".join(page_lines(heading.group(1)))
        if relevant(title,source["category"]," ".join(page_lines(landing_html))) and not explicitly_closed(landing_html):
            found[page]={"title":title,"category":source["category"],"official_url":page,"status":"pending","source_identifier":source["id"],**landing_fields}
    candidates = sorted(found.values(),key=lambda item:not bool(SRD.search(item["title"]+" "+item["official_url"].replace("-"," "))))[:40]
    indian = (urlparse(page).hostname or "").endswith(".in")
    for item in candidates:
        item.update(deadline_fields(item["title"], indian))
    # Enrich a small number of same-host HTML notices; never assume PDF contents.
    for item in candidates[:20]:
        url = item["official_url"]
        try:
            if not permitted(url):
                continue
            if urlparse(url).path.lower().endswith(".pdf"):
                from pypdf import PdfReader
                with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as response:
                    raw=response.read(10_000_001)
                if len(raw)>10_000_000: continue
                pdf=PdfReader(BytesIO(raw))
                html="<div>"+"</div><div>".join(escape(line) for page in pdf.pages[:12] for line in (page.extract_text() or "").splitlines())+"</div>"
            elif urlparse(url).path.lower().endswith(DOCUMENT_SUFFIXES):
                continue
            else:
                html=get(url)
            if explicitly_closed(html):
                item['_irrelevant']=True
                continue
            item.update(extract(html, indian))
            if SRD.search(item["title"]+" "+url.replace("-"," ")) and source["category"]=="academic" and not ACADEMIC_TEACHING.search(item["title"]):
                if ACADEMIC_TEACHING.search(" ".join(page_lines(html))):
                    item["title"]="Faculty recruitment – "+item["title"]
                else:
                    item["_irrelevant"]=True
            if not relevant(item["title"], item["category"], " ".join(page_lines(html))):
                item["_irrelevant"]=True
            else:
                item["_relevant_evidence"]=True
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
    return [item for item in candidates if not (item.get("deadline_at") and datetime.fromisoformat(item["deadline_at"]) < datetime.now(timezone.utc)) and not item.pop("_irrelevant",False) and (item.pop("_relevant_evidence",False) or relevant(item["title"],item["category"],item.get("description",""),item.get("qualifications",""),item.get("eligibility","")))]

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
    sources = json.loads((ROOT / "sources.json").read_text())
    if not args.dry_run and not all(os.getenv(k) for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")):
        sys.exit("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY")
    if not args.dry_run:
        # Check DB permissions before contacting external sources.
        api_request("collection_runs?select=id&limit=1")
    failures = 0
    source_errors = 0
    for source in sources:
        if source["category"] not in ALLOWED_CATEGORIES:
            raise ValueError("Unknown category")
        try:
            candidates = discover(source)
            print(json.dumps({"source": source["id"], "candidate_count": len(candidates), "candidates": candidates[:5]}))
            if not args.dry_run:
                inserted = persist(candidates)
                record_run(source, "completed", len(candidates), inserted)
        except (HTTPError, URLError, TimeoutError) as exc:
            # Individual official sites can be temporarily unreachable from GitHub runners.
            source_errors += 1
            print(f"Source temporarily unavailable: {source['id']}: {exc}", file=sys.stderr)
            if not args.dry_run:
                record_run(source, "failed", error=f"Source unreachable: {exc}")
        except Exception as exc:
            # Database, parsing, or unexpected errors still fail the workflow.
            failures += 1
            print(f"Collector {source['id']} failed: {exc}", file=sys.stderr)
            if not args.dry_run:
                try:
                    record_run(source, "failed", error=str(exc))
                except Exception as log_exc:
                    print(f"Logging failed: {log_exc}", file=sys.stderr)
        time.sleep(1)
    print(json.dumps({"source_unavailable": source_errors, "unexpected_failures": failures}))
    if failures:
        sys.exit(f"{failures} collector(s) failed")

if __name__ == "__main__":
    main()
