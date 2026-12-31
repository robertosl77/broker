import urllib.request, time, json, re
from pathlib import Path
from lxml import html
root=Path(__file__).parent
probe=json.loads((root/"probe_results.json").read_text())
tests={"EDN":["distribution and sales","purchased a total","ENRE"],"YPF":["refining and transportation of crude oil","exploration and production"],"NVDA":["TSMC","Samsung","foundries"],"MSFT":["Azure"],"TSM":["foundry"],"GGAL":["Banco Galicia"]}
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Broker public research (one-off validation)","Accept":"text/html,application/json"})
    with urllib.request.urlopen(req,timeout=20) as f:
        return f.read()
o={}
for sym,terms in tests.items():
    s=probe[sym]["sec"]
    annual=s["latest_annual"]
    url=f"https://www.sec.gov/Archives/edgar/data/{int(s['cik'])}/{annual['accession'].replace('-','')}/{annual['doc']}"
    try:
        raw=get(url)
        doc=html.fromstring(raw)
        flat=" ".join(doc.text_content().split())
        matches={}
        for term in terms:
            m=re.search(re.escape(term),flat,flags=re.I)
            if m: matches[term]=flat[max(0,m.start()-80):min(len(flat),m.end()+130)]
        o[sym]={"url":url,"bytes":len(raw),"chars":len(flat),"matches":matches}
    except Exception as e: o[sym]={"url":url,"error":str(e)}
    print(sym,json.dumps(o[sym],ensure_ascii=False),flush=True)
    time.sleep(.4)
(root/"filing_results.json").write_text(json.dumps(o,ensure_ascii=False,indent=2))
