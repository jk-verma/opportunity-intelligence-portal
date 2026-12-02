"""Bounded, optional public-page rendering and scanned-document extraction."""
import os, re, shutil, subprocess, tempfile
from pathlib import Path
from urllib.parse import urlsplit
from html import escape
from io import BytesIO

def rendered_html(url,user_agent,allowed):
    if not os.getenv("ENABLE_BROWSER") or not allowed(url):return None
    from playwright.sync_api import sync_playwright
    host=(urlsplit(url).hostname or "").removeprefix("www.")
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            context=browser.new_context(user_agent=user_agent,accept_downloads=False,service_workers="block")
            def route(r):
                u=urlsplit(r.request.url)
                h=(u.hostname or "").removeprefix("www.")
                if u.scheme!="https" or not (h==host or h.endswith("."+host)) or r.request.resource_type in ("image","font","media"):
                    r.abort()
                else:r.continue_()
            context.route("**/*",route)
            page=context.new_page()
            response=page.goto(url,wait_until="domcontentloaded",timeout=15000)
            if response and response.status>=400:return None
            page.wait_for_timeout(1800)
            return page.content()[:2_000_000]
        finally:browser.close()

def pdf_html(raw):
    from pypdf import PdfReader
    reader=PdfReader(BytesIO(raw))
    lines=[line for page in reader.pages[:30] for line in (page.extract_text() or "").splitlines()]
    if len("".join(lines).strip())<100 and os.getenv("ENABLE_OCR") and shutil.which("pdftoppm") and shutil.which("tesseract"):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"notice.pdf"
            path.write_bytes(raw)
            try:
                subprocess.run(["pdftoppm","-f","1","-l","4","-r","180","-png",str(path),str(Path(d)/"page")],check=True,timeout=25,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for image in sorted(Path(d).glob("page-*.png")):
                    try:
                        result=subprocess.run(["tesseract",str(image),"stdout","-l","eng"],capture_output=True,text=True,timeout=15,check=True)
                        lines.extend(result.stdout.splitlines())
                    except (subprocess.SubprocessError,OSError):continue
            except (subprocess.SubprocessError,OSError):pass
    return "<div>"+"</div><div>".join(escape(line) for line in lines)+"</div>"
