"""Checks the API contract against the real database (needs postgres-kevin running).

Writes only to a throwaway case that it creates and deletes.
"""
from fastapi.testclient import TestClient

from server import app, connect

c = TestClient(app)

d = c.get("/api/dashboard").json()
for key in ("generado", "hoy", "ayer_misma_hora", "por_hora", "pendientes", "revisar", "carga",
            "critico_mas_antiguo", "catalogos", "notificaciones"):
    assert key in d, key
assert all(0 <= r["h"] <= 23 for r in d["por_hora"])
assert set(d["pendientes"]) <= {"critico", "alto", "normal", "bajo", "sin_clasificar"}
assert d["catalogos"]["prioridades"] == ["critico", "alto", "normal", "bajo"]

# Paging: pages don't overlap and the total matches the chip count.
p1 = c.get("/api/casos", params={"size": 5, "pendientes": False}).json()
p2 = c.get("/api/casos", params={"size": 5, "page": 2, "pendientes": False}).json()
assert len(p1["items"]) <= 5 and p1["total"] == p1["conteo"]["todos"]
assert not {m["id"] for m in p1["items"]} & {m["id"] for m in p2["items"]}
crit = c.get("/api/casos", params={"prio": "critico", "pendientes": False}).json()
assert all(m["prio_final"] == "critico" and not m["revisar"] for m in crit["items"])
assert crit["total"] == crit["conteo"].get("critico", 0)
assert c.get("/api/casos", params={"size": 500}).status_code == 422
# Search text goes in as a parameter, never into the SQL.
assert c.get("/api/casos", params={"q": "'; DROP TABLE casos; --"}).json()["total"] == 0

with connect() as db:
    cid = db.execute("""INSERT INTO casos (cliente, correo, asunto, descripcion, prio_final, categoria_final, origen, revisar)
                        VALUES ('zz-test', 'zz@test.example', 'zz', 'zz', 'normal', 'otro', 'sin_ia', true)
                        RETURNING id""").fetchone()["id"]
try:
    r = c.post(f"/api/casos/{cid}/estado", json={"atendido": True}).json()
    assert r["estado"] == "cerrado"
    assert c.post(f"/api/casos/{cid}/estado", json={"atendido": False}).json()["estado"] == "nuevo"

    r = c.put(f"/api/casos/{cid}/clasificacion",
              json={"prio": "critico", "categoria": "seguridad", "resumen": "r", "motivo": "m"}).json()
    assert (r["prio_final"], r["categoria_final"], r["origen"], r["revisar"]) == ("critico", "seguridad", "humano", False)
    with connect() as db:
        h = db.execute("SELECT prio_humana, categoria_humana, corregido_en FROM casos WHERE id = %s", (cid,)).fetchone()
    assert h["prio_humana"] == "critico" and h["categoria_humana"] == "seguridad" and h["corregido_en"]

    assert c.put(f"/api/casos/{cid}/clasificacion", json={"prio": "urgente", "categoria": "otro"}).status_code == 422
finally:
    with connect() as db:
        db.execute("DELETE FROM casos WHERE id = %s", (cid,))

assert c.post("/api/casos/0/estado", json={"atendido": True}).status_code == 404
assert c.post("/api/notificaciones/0/leida").status_code == 404
assert c.get("/").status_code == 200 and c.get("/assets/dashboard.js").status_code == 200
assert c.get("/.env").status_code == 404 and c.get("/server.py").status_code == 404
print("ok", d["hoy"], "hoy,", p1["total"], "casos,", len(d["notificaciones"]), "notificaciones")
