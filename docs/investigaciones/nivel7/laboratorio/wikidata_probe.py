import urllib.request, urllib.parse, json
from pathlib import Path
d=Path(__file__).parent
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Broker public research (one-off validation)","Accept":"application/json"}), timeout=30) as f:
        return json.load(f)
def wb(ids,props):
    return get("https://www.wikidata.org/w/api.php?"+urllib.parse.urlencode({"action":"wbgetentities","ids":"|".join(ids),"props":props,"languages":"en|es","format":"json"}))["entities"]
comp={"EDN":"Q2843192","YPF":"Q2006989","ALUA":"Q2840527","NVDA":"Q182477","MSFT":"Q2283","TSM":"Q713418","GGAL":"Q3118234"}
props={"P452":"industry","P1056":"product/service","P17":"country","P414":"exchange","P249":"ticker","P749":"parent","P355":"subsidiary","P127":"owner","P856":"website","P5531":"CIK","P1278":"LEI","P159":"hq"}
entities=wb(list(comp.values()),"labels|claims")
def val(s):
    value=s.get("mainsnak",{}).get("datavalue",{}).get("value")
    if isinstance(value,dict): return value.get("id",str(value))
    return value
ids=set()
for ent in entities.values():
    for p in props:
        for s in ent.get("claims",{}).get(p,[]):
            v=val(s)
            if isinstance(v,str) and v.startswith("Q") and v[1:].isdigit(): ids.add(v)
labels={}
sids=sorted(ids)
for i in range(0,len(sids),40):
    for k,v in wb(sids[i:i+40],"labels").items():
        labels[k]=v.get("labels",{}).get("es",v.get("labels",{}).get("en",{})).get("value",k)
out={}
for sym,q in comp.items():
    claims=entities[q]["claims"]
    row={}
    for p,name in props.items():
        row[name]=[{"v":labels.get(val(s),val(s)),"id":val(s),"refs":len(s.get("references",[])),"rank":s.get("rank"),"until":next((v.get("datavalue",{}).get("value",{}).get("time") for v in s.get("qualifiers",{}).get("P582",[])),None)} for s in claims.get(p,[])]
    out[sym]=row
    print(sym, " | ".join(f"{p}={[(v['v'],v['refs'],v['until']) for v in row[p]]}" for p in ['industry','product/service','country','parent','CIK','LEI']),flush=True)
print("coverage", {p:sum(bool(row[p]) for row in out.values()) for p in props.values()},flush=True)
(d/"wd_details.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
