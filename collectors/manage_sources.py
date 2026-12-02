"""Authenticated source registry administration. Disable rather than delete history."""
import json, os, re
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parent
CATEGORIES={"academic","government","international","research","consultancy","awards"}
DEFAULT_TERMS=["faculty","professor","recruitment","advertisement","vacancy","special drive","backlog","deputation","scientist","specialist","officer","consultant","research","proposal","fellowship","grant","award","digital","information","technology","data","knowledge"]

def host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")

def enabled(source):
    return source.get("enabled",True) is not False

def disabled_url(url,sources):
    h=host(url)
    matching=[s for s in sources if host(s["url"])==h or h.endswith("."+host(s["url"]))]
    return bool(matching) and not any(enabled(s) for s in matching)

def change(sources,action,target,name="",url="",category="academic"):
    target=target.strip().lower()
    if action=="add":
        name=name.strip()
        url=url.strip()
        p=urlsplit(url)
        if not name or len(name)>150 or p.scheme!="https" or not p.hostname or p.username or p.password or p.fragment or category not in CATEGORIES:
            raise ValueError("Supply organization name, official HTTPS recruitment page and category")
        if any(s["url"].rstrip("/")==url.rstrip("/") for s in sources):
            raise ValueError("URL already exists; enable its existing source instead")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,79}",target) or any(s["id"]==target for s in sources):
            raise ValueError("Use a unique source ID, e.g. institute-srd")
        sources.append({"id":target,"name":name,"url":url,"category":category,"include":DEFAULT_TERMS.copy(),"follow_recruitment":True,"enabled":True})
    elif action in ("disable","enable","disable-domain","enable-domain"):
        by_domain=action.endswith("-domain")
        matching=[s for s in sources if ((host(s["url"])==target or host(s["url"]).endswith("."+target)) if by_domain else s["id"]==target)]
        if not target or not matching:raise ValueError("No matching source ID or domain")
        for s in matching:s["enabled"]=action.startswith("enable")
    else:raise ValueError("Unknown action")
    return sources

def main():
    path=ROOT/"sources.json"
    rows=json.loads(path.read_text())
    change(rows,os.environ["SOURCE_ACTION"],os.environ["SOURCE_TARGET"],os.getenv("SOURCE_NAME",""),os.getenv("SOURCE_URL",""),os.getenv("SOURCE_CATEGORY","academic"))
    path.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+"\n")
    print("Enabled sources:",sum(enabled(s) for s in rows),"of",len(rows))

if __name__=="__main__":
    main()
