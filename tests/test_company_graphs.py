"""I-095: sin cuentas reales, sin consultar fuentes ni motor bursátil."""
from datetime import datetime

import sqlalchemy as sa

from backend import company_graphs as graphs, company_profiles as profiles
from backend.store import company_graph_versions, company_graphs, transaction
from backend.worker import ZONE
from test_broker import login


def stmt(value, refs=True, end=None):
    q = {"mainsnak": {"datavalue": {"value": value}}, "rank": "normal", "references": [{}] if refs else []}
    if end:
        q["qualifiers"] = {"P582": [{"datavalue": {"value": {"time": end}}}]}
    return q


def entity(name, claims):
    return {"labels": {"es": {"value": name}}, "claims": claims}


def mock_sources(monkeypatch):
    monkeypatch.setattr(profiles, "_sec_index", lambda _: ({"ticker": "EDN", "title": "EDENOR", "cik_str": 1395213},))
    def data(url, params=None):
        if url.startswith(profiles.SEC):
            return {"cik": "0001395213", "tickers": ["EDN"], "name": "EDENOR", "sic": "4911", "sicDescription": "Electric Services"}
        if params["action"] == "wbsearchentities":
            return {"search": [{"id": "Q999"}, {"id": "Q2843192"}]}
        all_entities = {"Q2843192": entity("Edenor", {"P5531": [stmt("0001395213")], "P1056": [stmt({"id": "Q1"}, False)], "P749": [stmt({"id": "Q2"}, end="+2021-00-00T00:00:00Z")]}),
                        "Q999": entity("Homónimo", {"P452": [stmt({"id": "Q1"})]}),
                        "Q1": entity("Electricidad", {}), "Q2": entity("Pampa", {})}
        return {"entities": {id: all_entities[id] for id in params["ids"].split("|") if id in all_entities}}
    monkeypatch.setattr(profiles, "get_json", data)


def test_issuer_and_instrument_separate_sources_and_dates(monkeypatch):
    mock_sources(monkeypatch)
    g = profiles.build("EDN", "Edenor", "Acción", now=1798675200)
    assert g["identityVerified"] and g["entity"] == "cik:0001395213" and g["instrument"] == "instrument:BYMA:EDN"
    assert any(x["type"] == "distributes" for x in g["edges"])
    e = next(x for x in g["edges"] if x["to"] == "wikidata:Q1")
    assert e["type"] == "offers" and e["evidence"][0]["status"] == "candidate"
    assert next(x for x in g["edges"] if x["type"] == "parent")["validTo"] == "2021-00-00"
    assert all(x["from"] in {n["id"] for n in g["nodes"]} and x["to"] in {n["id"] for n in g["nodes"]} for x in g["edges"])


def test_homonym_not_matched_by_symbol(monkeypatch):
    mock_sources(monkeypatch)
    g = profiles.build("EDN", "Empresa ficticia", "Acción", now=1798675200)
    assert not g["identityVerified"] and g["entity"] == "candidate:byma:EDN"
    assert len(g["edges"]) == 1


def test_local_profile_seed_and_network_failure(monkeypatch):
    monkeypatch.setattr(profiles, "get_json", lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    g = profiles.build("ALUA", "Aluar", "Acción")
    assert g["identityVerified"] and g["entity"] == "wikidata:Q2840527"
    assert {e["type"] for e in g["edges"]} >= {"uses", "produces", "operates"}
    assert g["warnings"] and g["coverage"] == "partial"


def test_manual_queue_version_and_error_preserves(api, db, monkeypatch):
    mock_sources(monkeypatch)
    login(api)
    path = "/api/companies/graph"
    assert api.get(path+"?symbol=EDN").json()["status"] == "missing"
    assert api.post(path, json={"symbol":"EDN"}).json()["status"] == "pending"
    assert api.post(path, json={"symbol":"EDN"}).json()["status"] == "pending"
    assert graphs.process_one(db)
    saved = api.get(path+"?symbol=EDN").json()
    assert saved["status"] == "partial" and saved["version"] == 1
    assert saved["data"]["identityVerified"]
    assert api.post(path, json={"symbol":"EDN"}).json()["version"] == 1
    assert graphs.process_one(db, lambda *a: (_ for _ in ()).throw(RuntimeError("offline")))
    failed = api.get(path+"?symbol=EDN").json()
    assert failed["status"] == "error" and failed["data"] == saved["data"]
    assert api.post(path, json={"symbol":"EDN"}).status_code == 200
    assert graphs.process_one(db)
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(company_graph_versions)) == 2
    assert api.get(path+"?symbol=UNKNOWN").status_code == 404
    assert api.post(path, json={"symbol":"UNKNOWN"}).status_code == 404


def test_existing_batch_is_idempotent_and_no_fictitious_symbol(api, db):
    login(api)
    assert api.post("/api/companies/add?mode=simulation",json={"symbol":"ZZZZ"}).status_code == 200
    assert api.post("/api/companies/add?mode=simulation",json={"symbol":"ALUA"}).status_code == 200
    with transaction(db) as c:
        assert graphs.publico(c,"ALUA")["status"] == "pending"
        assert graphs.publico(c,"ZZZZ")["status"] == "missing"
        assert graphs.pedir_lista(c) == 5
        assert graphs.pedir_lista(c) == 0
        assert c.scalar(sa.select(sa.func.count()).select_from(company_graphs)) == 6
    assert api.post("/api/companies/graph?mode=simulation",json={"symbol":"ZZZZ"}).status_code == 400


def test_lease_recovery_and_freshness(db):
    with transaction(db) as c:
        graphs.pedir(c,"EDN","Edenor","Acción",now=100)
    x=graphs.claim(db,now=101)
    assert x["symbol"] == "EDN" and graphs.claim(db,now=102) is None
    assert graphs.claim(db,now=101+graphs.LEASE)["lease"] != x["lease"]
    with transaction(db) as c:
        c.execute(company_graphs.update().values(status="partial", updated_at=200))
        assert not graphs.pedir(c,"EDN","Edenor","Acción",now=202)
        assert graphs.publico(c,"EDN",now=200+graphs.MAX_AGE)["stale"]
        assert graphs.pedir(c,"EDN","Edenor","Acción",now=200+graphs.MAX_AGE)


def test_agenda_informative_only(api,db):
    account=login(api)
    view=api.get("/api/status").json()
    for key in ("agenda","realAgenda"):
        labels=[s["key"] for s in view[key]]
        idx=labels.index("company_graphs")
        assert labels[idx-1]=="news" and labels[idx+1]=="open"
    with db.connect() as c:
        p=graphs.paso(c, account, "real", datetime(2026,12,31,9,tzinfo=ZONE))
        assert p["status"]=="warning" and "0/5" in p["detail"]
        assert c.scalar(sa.select(sa.func.count()).select_from(company_graphs))==0


def test_source_credentials_owner_only_masked_and_rename(api, db, monkeypatch):
    from cryptography.fernet import Fernet
    from backend import news, company_source_keys
    from backend.store import company_source_keys as keys
    monkeypatch.setenv("BROKER_SECRETS_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(profiles, "SOURCES", (*profiles.SOURCES, {"id":"test","name":"Prueba","state":"active","key":True}))
    login(api)
    path = "/api/companies/graph/sources"
    body = {"provider":"test","name":"Clave ficticia","key":"key-ficticia-1234567890"}
    assert api.get(path).status_code == 403
    assert api.post(path+"/key",json=body).status_code == 403
    monkeypatch.setattr(news,"is_admin",lambda *_:True)
    assert api.post(path+"/key",json={**body,"provider":"wikidata"}).status_code == 400
    assert api.post(path+"/key",json=body).status_code == 200
    r=api.get(path)
    assert body["key"] not in r.text
    s=next(x for x in r.json()["sources"] if x["id"]=="test")
    assert s["credential"]=={"name":"Clave ficticia","ending":"7890"}
    assert api.post(path+"/key",json={"provider":"test","name":"Renombrada"}).status_code==200
    with db.connect() as c:
        assert body["key"] not in c.scalar(sa.select(keys.c.secret))
        assert company_source_keys.secret(c,"test")==body["key"]
    assert api.post(path+"/key/delete",json={"provider":"test"}).status_code==200
    assert next(x for x in api.get(path).json()["sources"] if x["id"]=="test")["credential"] is None


def _saved(c, symbol, stamp, data, status="partial", requested=None):
    graphs.pedir(c,symbol,symbol,"Acción",now=stamp)
    c.execute(company_graphs.update().where(company_graphs.c.symbol==symbol).values(
        data=data, status=status, version=1, updated_at=stamp, requested_at=stamp if requested is None else requested))


def _profile(root, nodes, edges, identifiers=None):
    return {"entity":root,"identityVerified":True,"identifiers":identifiers or {},
            "nodes":[{"id":i,"label":label,"kind":"entidad"} for i,label in nodes],
            "edges":[{"from":a,"type":typ,"to":b,"validFrom":None,"validTo":end,
                      "evidence":[{"url":"https://example.test/fuente","detail":label,"status":state,"observedAt":100}]}
                     for a,typ,b,end,state,label in edges]}


def test_vecindad_recorre_perfiles_autorizados_y_conserva_fuentes(api,db):
    url="/api/companies/graph/neighbors"
    assert api.get(url,params={"symbol":"EDN","node":"regulator:demo"}).status_code==401
    account=login(api)
    with transaction(db) as c:
        allowed=graphs.catalog(c,account,"real")
        assert "EDN" in allowed and "GGAL" in allowed
        a=_profile("company:a",[("company:a","Empresa A"),("regulator:demo","Regulador")],
                   [("company:a","regulated_by","regulator:demo",None,"documented","A")])
        b=_profile("company:b",[("company:b","Empresa B"),("regulator:demo","Regulador"),("commodity:demo","Insumo")],
                   [("company:b","regulated_by","regulator:demo","2021-00-00","candidate","B"),
                    ("company:b","uses","commodity:demo",None,"documented","insumo"),
                    ("company:a","regulated_by","regulator:demo",None,"documented","segunda fuente")])
        b["nodes"].append({"id":"company:a","label":"Empresa A","kind":"empresa"})
        x=_profile("company:x",[("company:x","Privada"),("regulator:demo","Regulador")],
                   [("company:x","regulated_by","regulator:demo",None,"documented","privada")])
        _saved(c,"EDN",100,a);_saved(c,"GGAL",100,b);_saved(c,"OUTSIDE",100,x)
    r=api.get(url,params={"symbol":"EDN","node":"regulator:demo"}); assert r.status_code==200
    result=r.json()
    assert {n["id"] for n in result["nodes"]}=={"company:a","company:b","regulator:demo"}
    assert len(result["edges"])==2
    merged=next(e for e in result["edges"] if e["from"]=="company:a")
    assert {e["detail"] for e in merged["evidence"]}=={"A","segunda fuente"}
    assert {o["symbol"] for o in merged["origins"]}=={"EDN","GGAL"}
    old=next(e for e in result["edges"] if e["from"]=="company:b")
    assert old["validTo"]=="2021-00-00" and old["evidence"][0]["status"]=="candidate"
    assert {n["id"] for n in api.get(url,params={"symbol":"EDN","node":"company:b"}).json()["nodes"]}=={"company:b","regulator:demo","commodity:demo"}
    assert api.get(url,params={"symbol":"EDN","node":"company:x"}).status_code==404
    assert api.get(url,params={"symbol":"OUTSIDE","node":"regulator:demo"}).status_code==404
    with db.connect() as c:
        assert graphs.publico(c,"EDN")["version"]==1
        assert graphs.publico(c,"GGAL")["data"]==b


def test_vecindad_une_identificadores_verificados_no_nombres(db):
    a=_profile("cik:0000000001",[("cik:0000000001","Emisor"),("activity:a","Actividad A")],
               [("cik:0000000001","operates","activity:a",None,"documented","a")],{"cik":"0000000001","wikidata":"Q123"})
    b=_profile("company:b",[("company:b","Empresa B"),("wikidata:Q123","Emisor"),("wikidata:Q999","Emisor")],
               [("company:b","depends_on","wikidata:Q123",None,"candidate","vínculo"),
                ("company:b","depends_on","wikidata:Q999",None,"candidate","homónimo")])
    with transaction(db) as c:
        _saved(c,"EDN",100,a);_saved(c,"GGAL",100,b)
        result=graphs.neighborhood(c,"EDN","wikidata:Q123",{"EDN","GGAL"})
        assert result["focus"]=="cik:0000000001"
        assert {n["id"] for n in result["nodes"]}=={"cik:0000000001","activity:a","company:b"}
        assert len(result["edges"])==2


def test_renovacion_agenda_una_vez_al_dia_sin_borrar_version(api,db):
    from backend.store import company_graph_renewals
    from datetime import timedelta
    account=login(api)
    now=datetime(2026,12,31,8,50,tzinfo=ZONE)
    stamp=int(now.timestamp()); old=stamp-graphs.MAX_AGE-1
    profile=_profile("company:a",[("company:a","Empresa A")],[])
    with transaction(db) as c:
        symbols=list(graphs.catalog(c,account,"real"))
        expired,fresh,attempted=symbols[:3]
        _saved(c,expired,old,profile)
        _saved(c,fresh,stamp-100,profile)
        _saved(c,attempted,old,profile,status="error",requested=stamp-60)
        _saved(c,"OUTSIDE",old,profile)
        missing=set(graphs.universo(c))-{expired,fresh,attempted}
        queued=1+len(missing)
    assert graphs.renovar_vencidos(db,now-timedelta(minutes=1)) is None
    assert graphs.renovar_vencidos(db,now)==queued
    assert graphs.renovar_vencidos(db,now+timedelta(minutes=1))==queued
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(company_graph_renewals))==1
        assert graphs.publico(c,expired)["status"]=="pending"
        assert all(graphs.publico(c,s)["status"]=="pending" for s in missing)
        assert graphs.paso(c,account,"real",now)["action"] is True  # fallido reintentable manualmente
        assert graphs.publico(c,fresh)["status"]=="partial"
        assert graphs.publico(c,attempted)["status"]=="error"
        assert graphs.publico(c,"OUTSIDE")["status"]=="partial"
        assert graphs.paso(c,account,"real",now)["actual"]=="08:50"
        assert graphs.paso(c,account,"simulation",now,now)["actual"] is None
        assert graphs.publico(c,expired)["data"]==profile
    for _ in range(queued):
        assert graphs.process_one(db,lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    assert graphs.renovar_vencidos(db,now+timedelta(minutes=2))==queued
    with db.connect() as c:
        assert graphs.publico(c,expired)["status"]=="error"
        assert graphs.publico(c,expired)["data"]==profile
    assert graphs.renovar_vencidos(db,now+timedelta(days=2)) is None  # sábado
    assert graphs.renovar_vencidos(db,now+timedelta(days=4))==queued+1


def test_archivadas_se_renuevan_y_aportan_vecindad_sin_reactivar(api, db):
    from backend import listas
    from datetime import timedelta
    account = login(api)
    now = datetime(2026,12,31,8,50,tzinfo=ZONE)
    stamp = int(now.timestamp())
    active = _profile("company:a",[("company:a","Empresa A"),("regulator:demo","Regulador")],
                      [("company:a","regulated_by","regulator:demo",None,"documented","A")])
    archived = _profile("company:b",[("company:b","Empresa B"),("regulator:demo","Regulador")],
                        [("company:b","regulated_by","regulator:demo",None,"documented","B")])
    with transaction(db) as c:
        listas.anotar(c,account,"real","GGAL",False)
        assert "GGAL" not in {x["symbol"] for x in listas.leer(c,account,"real")}
        assert graphs.catalog(c,account,"real")["GGAL"]["archived"]
        _saved(c,"EDN",stamp-100,active)
        _saved(c,"GGAL",stamp-graphs.MAX_AGE-1,archived)
        _saved(c,"OUTSIDE",stamp-graphs.MAX_AGE-1,archived)
        queued=len(graphs.universo(c))-1
    assert graphs.renovar_vencidos(db,now-timedelta(minutes=1)) is None
    assert graphs.renovar_vencidos(db,now)==queued
    assert graphs.renovar_vencidos(db,now+timedelta(minutes=1))==queued
    with db.connect() as c:
        assert graphs.publico(c,"GGAL")["status"]=="pending"
        assert graphs.publico(c,"EDN")["status"]=="partial"
        assert graphs.publico(c,"OUTSIDE")["status"]=="partial"
        assert "GGAL" not in {x["symbol"] for x in listas.leer(c,account,"real")}
        assert "Incluye 1 empresas archivadas" in graphs.paso(c,account,"real",now)["detail"]
    endpoint="/api/companies/graph"
    assert api.get(endpoint,params={"symbol":"GGAL"}).status_code==200
    assert api.get(endpoint,params={"symbol":"OUTSIDE"}).status_code==404
    result=api.get(endpoint+"/neighbors",params={"symbol":"EDN","node":"regulator:demo"}).json()
    assert result["archivedScope"]==1 and result["archivedProfiles"]==1
    assert {n["id"] for n in result["nodes"]}=={"company:a","company:b","regulator:demo"}
    relation=next(e for e in result["edges"] if e["from"]=="company:b")
    assert relation["origins"][0]["archived"] is True
    assert api.get(endpoint+"/neighbors",params={"symbol":"GGAL","node":"regulator:demo"}).status_code==200


def test_reparacion_y_creacion_manual_archivada_sin_simbolo_ficticio(api,db):
    from backend import listas
    account=login(api)
    endpoint="/api/companies/graph"
    with transaction(db) as c:
        listas.anotar(c,account,"real","EDN",False)
    assert api.get(endpoint,params={"symbol":"EDN"}).json()["status"]=="missing"
    assert api.post(endpoint,json={"symbol":"EDN"}).json()["status"]=="pending"
    assert api.post("/api/companies/add?mode=simulation",json={"symbol":"ZZZZ"}).status_code==200
    with transaction(db) as c:
        listas.anotar(c,account,"real","GGAL",False)
        listas.anotar(c,account,"simulation","ZZZZ",False)
        assert graphs.catalog(c,account,"simulation")["ZZZZ"]["archived"]
        assert "ZZZZ" not in graphs.known_catalog(c,account,"simulation")
        n=graphs.pedir_lista(c)
        assert n>0 and graphs.publico(c,"GGAL")["status"]=="pending"
        assert graphs.publico(c,"ZZZZ")["status"]=="missing"
        assert graphs.pedir_lista(c)==0
        assert {"EDN","GGAL"}.issubset({r["symbol"] for r in listas.leer(c,account,"real",activas=False)})
    assert api.post(endpoint+"?mode=simulation",json={"symbol":"ZZZZ"}).status_code==400

def test_batch_manual_completa_ausentes_vencidos_y_errores_sin_repetir(api, db):
    import time
    from backend import listas
    url="/api/companies/graph/batch"
    assert api.post(url).status_code==401
    account=login(api)
    stamp=int(time.time())
    profile=_profile("company:a",[("company:a","Empresa A")],[])
    with transaction(db) as c:
        symbols=list(graphs.catalog(c,account,"real"))
        fresh,expired,failed,running,missing=symbols
        listas.anotar(c,account,"real",missing,False)
        _saved(c,fresh,stamp-1,profile)
        _saved(c,expired,stamp-graphs.MAX_AGE,profile)
        _saved(c,failed,stamp-1,profile,status="error")
        graphs.pedir(c,running,running,"Acción",now=stamp)
        _saved(c,"OUTSIDE",stamp-graphs.MAX_AGE,profile)
        assert graphs.paso(c,account,"real",datetime.now(ZONE))["action"] is True
    assert api.post(url).json()=={"queued":3,"scope":5}
    assert api.post(url).json()=={"queued":0,"scope":5}
    with db.connect() as c:
        assert graphs.publico(c,fresh)["status"]=="partial"
        assert graphs.publico(c,"OUTSIDE")["status"]=="partial"
        assert all(graphs.publico(c,s)["status"]=="pending" for s in (expired,failed,running,missing))
        assert graphs.publico(c,expired)["data"]==profile
        assert missing in {r["symbol"] for r in listas.leer(c,account,"real",activas=False)}
        assert graphs.paso(c,account,"real",datetime.now(ZONE))["action"] is False
    assert api.post("/api/companies/add?mode=simulation",json={"symbol":"ZZZZ"}).status_code==200
    assert api.post(url+"?mode=simulation").status_code==200
    with db.connect() as c:
        assert graphs.publico(c,"ZZZZ")["status"]=="missing"


def test_obtener_grafo_desde_nodo_pampa_y_ampliar_solo_por_identidad(api,db):
    from backend import listas
    from backend.store import watchlist
    account=login(api)
    endpoint="/api/companies/graph"
    params={"symbol":"EDN","node":"wikidata:Q123"}
    a=_profile("company:a",[("company:a","Edenor"),("wikidata:Q123","Pampa Energía"),
               ("regulator:demo","Pampa Energía"),("wikidata:Q999","Empresa desconocida")],
               [("company:a","parent","wikidata:Q123","2021-00-00","candidate","A"),
                ("company:a","regulated_by","regulator:demo",None,"candidate","regulador"),
                ("company:a","depends_on","wikidata:Q999",None,"candidate","otra")])
    for n in a["nodes"]:
        n["kind"]="organismo" if n["id"]=="regulator:demo" else "empresa"
    with transaction(db) as c:
        c.execute(watchlist.update().where(watchlist.c.symbol=="PAMP").values(name="Pampa Energia SA"))
        listas.anotar(c,account,"real","PAMP",False)
        _saved(c,"EDN",100,a)
    view=api.get(endpoint+"/neighbors",params=params).json()
    assert view["target"]=={"symbol":"PAMP","name":"Pampa Energia SA","archived":True,
                            "status":"missing","version":0,"stale":False,"linked":False,"root":None,"match":"name"}
    assert api.get(endpoint+"/neighbors",params={**params,"node":"regulator:demo"}).json()["target"] is None
    assert api.get(endpoint+"/neighbors",params={**params,"node":"wikidata:Q999"}).json()["target"] is None
    assert api.post(endpoint,json={"symbol":"PAMP"}).json()["status"]=="pending"
    assert api.get(endpoint+"/neighbors",params=params).json()["target"]["status"]=="pending"
    b=_profile("candidate:byma:PAMP",[("candidate:byma:PAMP","Pampa Energía"),("activity:demo","Generación")],
               [("candidate:byma:PAMP","operates","activity:demo",None,"candidate","B")])
    b["detail"]="Perfil candidato"; b["identityVerified"]=False
    # Un perfil por nombre jamás renominaliza el nodo original.
    with transaction(db) as c:
        c.execute(company_graphs.update().where(company_graphs.c.symbol=="PAMP").values(
            status="partial",data=b,version=1,updated_at=100))
    v=api.get(endpoint+"/neighbors",params=params).json()
    assert not v["target"]["linked"] and v["target"]["root"]=="candidate:byma:PAMP"
    assert len(v["edges"])==1
    p=api.get(endpoint+"/neighbors",params={**params,"node":"candidate:byma:PAMP"}).json()
    assert any(n["id"]=="activity:demo" for n in p["nodes"])
    # Cuando coinciden los identificadores contrastados, la vecindad sí se amplía.
    b=_profile("cik:0000000001",[("cik:0000000001","Pampa Energía"),("activity:demo","Generación")],
               [("cik:0000000001","operates","activity:demo",None,"documented","B")],
               {"cik":"0000000001","wikidata":"Q123"})
    b["nodes"][0]["kind"]="empresa"; b["detail"]="Perfil contrastado"
    with transaction(db) as c:
        c.execute(company_graphs.update().where(company_graphs.c.symbol=="PAMP").values(
            status="partial",data=b,version=2,updated_at=200))
    v=api.get(endpoint+"/neighbors",params=params).json()
    assert v["target"]["linked"] and v["target"]["symbol"]=="PAMP" and v["target"]["version"]==2
    assert v["focus"]=="cik:0000000001" and len(v["edges"])==2
    assert "activity:demo" in {n["id"] for n in v["nodes"]}
    # Una segunda coincidencia nominal impide ofrecer automáticamente un símbolo.
    with transaction(db) as c:
        c.execute(company_graphs.delete().where(company_graphs.c.symbol=="PAMP"))
        c.execute(watchlist.insert().values(symbol="PAMPX",name="Pampa Energía",kind="Acción",active=True,added_at=0,position=-1))
        listas.anotar(c,account,"real","PAMPX",True)
    assert api.get(endpoint+"/neighbors",params=params).json()["target"] is None
