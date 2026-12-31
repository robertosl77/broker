import json, urllib.request, urllib.parse, time
from pathlib import Path
ROOT=Path(__file__).parent
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Broker public research (one-off validation; Python urllib)","Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=15) as f:
        return json.load(f)
def safe_get(url):
    try: return get(url)
    except Exception as e: return {"error":f"{type(e).__name__}: {e}"}
def search(q):
    url="https://www.wikidata.org/w/api.php?"+urllib.parse.urlencode({"action":"wbsearchentities","search":q,"language":"en","format":"json","limit":5})
    return safe_get(url)
tickers = safe_get("https://www.sec.gov/files/company_tickers.json")
if 'error' in tickers: print("SEC index:",tickers,flush=True)
else: print("SEC index:",len(tickers),"entries",flush=True)
ticker_map={v["ticker"]:v for v in tickers.values() if isinstance(v,dict) and 'ticker'in v}
samples={"EDN":"Edenor","YPF":"YPF","ALUA":"Aluar","NVDA":"Nvidia","MSFT":"Microsoft","TSM":"TSMC","GGAL":"Grupo Financiero Galicia"}
out={}
for sym,name in samples.items():
    sec=ticker_map.get(sym)
    row={'symbol':sym,'query':name}
    if sec:
        cik=str(sec["cik_str"]).zfill(10)
        d=safe_get(f"https://data.sec.gov/submissions/CIK{cik}.json")
        row["sec"]={k:d.get(k) for k in ("name","cik","sic","sicDescription","description","website","tickers","exchanges","stateOfIncorporationDescription","error") if k in d}
        recent=d.get("filings",{}).get("recent",{})
        row["sec"]["latest_annual"]=next(({"form":f,"date":recent["filingDate"][i],"doc":recent["primaryDocument"][i],"accession":recent["accessionNumber"][i]} for i,f in enumerate(recent.get("form",[])) if f in ("10-K","20-F","40-F")),None)
    else: row["sec"]={"not_in_index":True}
    q=search(name)
    row["wd_candidates"]=[{k:a.get(k) for k in ("id","label","description")} for a in q.get("search",[])]
    row["wd_error"]=q.get("error")
    out[sym]=row
    print(json.dumps(row,ensure_ascii=False),flush=True)
    time.sleep(.4)
(ROOT/"probe_results.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
