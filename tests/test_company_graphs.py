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
