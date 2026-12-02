"""Separate recruitment provenance and actual application evidence from subject matching."""
import re
from urllib.parse import urlsplit, unquote
from extract import page_lines

BAD=re.compile(r"\b(?:archiv(?:e|ed|es)|archiev(?:e|ed|es)|(?:old|past|previous|closed|expired) (?:vacancies|recruitment|advertisements|openings)|congratulations|congratulates|faculty (?:profiles?|directory|members|manual|research publications|forum|orientation)|staff directory|personal profile|press release|policy for (?:appointment|hiring)|syllabus|shortlisted candidates|selected candidates|provisionally selected|recruitment results|notification of results|declaration of results|interview schedule|announcement of seminar|application form|document template|non faculty|non teaching)\b",re.I)
PORTAL=re.compile(r"(?:recruitment|careers?|job(?:s|portal|feed|search|detail|opening|opportunities)|vacanc(?:y|ies)|current[-_ ]?(?:openings|opportunities)|employment|work[-_ ]?with[-_ ]?us|faculty[-_ ]?positions|facultypositions|special[-_ ]?(?:drive|recruitment)|advertisement|advt|deputation|professor[-_ ]?of[-_ ]?practice)",re.I)
CALLS=re.compile(r"(?:call[-_ ]?for[-_ ]?proposals|funding[-_ ]?opportunities|grants?|fellowships?|procurement|consultancy|business[-_ ]?opportunities|tenders?|announcements|awards?)",re.I)
EXPLICIT={"dst-recruitment-cell","anrf-grants","icssr-special","niti-opportunities","cu-chayan","iimu-faculty","itu-all-openings","itu-professional"}
INVITATION=re.compile(r"\b(?:applications?\s+(?:(?:are|is|hereby|being|now|can be|may be|must be|should be)\s+)*(?:invited|accepted|submitted|received|open)|(?:invites?|inviting|invite)\s+(?:online\s+)?applications?|call for (?:applications|proposals|nominations)|apply (?:online|now|by|before|on or before)|how to apply|application (?:deadline|closing date|end date|procedure)|last date (?:for|of|to)|rolling (?:advertisement|recruitment|applications?|basis)|open until filled|job opening id|vacancy announcement|submission deadline)\b",re.I)

def excluded(url,title=""):
    p=urlsplit(url)
    text=re.sub(r"[-_]+"," ",unquote(p.path)+" "+str(title or ""))
    return bool(BAD.search(text) or re.search(r"(?:^|/)(?:profiles?|faculty-directory|faculty_directory|people|biography|bio|staff-directory|team)(?:/|$)",p.path,re.I) or re.search(r"(?:^|[?&])(?:uid|facultyid|faculty_id|profileid)=",p.query,re.I) or re.search(r"document_template|/chatbot|/world-bank-group-values|/facfor/|/archiv|archiev",url,re.I) or str(title).startswith(("https://","http://","/content/")))

def portal(url,category,source_id=""):
    if excluded(url):return False
    p=urlsplit(url)
    return bool(PORTAL.search(p.path+"?"+p.query) or re.match(r"^(?:jobs|careers|career|recruitment|recruit|vacancy|employment)\.",p.hostname or "") or source_id in EXPLICIT or (category in {"research","consultancy","awards"} and CALLS.search(p.path)))

def excluded_heading(html):
    for m in re.finditer(r"<(?:title|h1)\b[^>]*>(.*?)</(?:title|h1)>",html,re.I|re.S):
        if excluded("https://example.invalid/"," ".join(page_lines(m[1]))):return True
    return False

def application_evidence(html,fields):
    return not excluded_heading(html) and bool(fields.get("deadline_at") or fields.get("description") or INVITATION.search(" ".join(page_lines(html))))

def scoped_links(html,fallback):
    try:from bs4 import BeautifulSoup
    except ImportError:return fallback
    soup=BeautifulSoup(html,"html.parser")
    result=[]; level=None
    for tag in soup.find_all(["h1","h2","h3","h4","h5","h6","a"]):
        if tag.name!="a":
            n=int(tag.name[1])
            if re.search(r"archiv|archiev|past vacancies|old vacancies",tag.get_text(" ",strip=True),re.I):level=n
            elif level is not None and n<=level:level=None
            continue
        href=tag.get("href")
        if not href or level is not None:continue
        if any(re.search(r"archiv|archiev|faculty[-_ ]directory",str(getattr(parent,"attrs",{})),re.I) for parent in list(tag.parents)[:5]):continue
        result.append((href,tag.get_text(" ",strip=True)))
    return result
