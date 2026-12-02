"""Publish only the public opportunity projection; never export personal records."""
import json
from pathlib import Path
from collect import api_request
from source_policy import excluded
ROOT=Path(__file__).resolve().parent.parent
FIELDS="id,title,category,location,description,eligibility,qualifications,experience_required,pay_details,published_at,deadline_at,official_url,source_identifier"
def export(status):
    out=[]
    for offset in range(0,10000,500):
        rows=json.loads(api_request("opportunities?select="+FIELDS+"&status=eq."+status+"&order=created_at.desc,id.asc&limit=500&offset="+str(offset)))
        out.extend({k:r.get(k) for k in FIELDS.split(",")} for r in rows if isinstance(r,dict) and str(r.get("official_url","")).startswith("https://") and not excluded(r["official_url"],r.get("title","")))
        if len(rows)<500:break
    target=ROOT/(status+"-opportunities.json")
    tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({"status":status,"snapshot_count":len(out)}))
if __name__=="__main__":
    export("pending")
    export("verified")
