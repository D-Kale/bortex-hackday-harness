"""Kevin dashboard backend: serves the web and reads the triage data from Postgres."""
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
TZ = "America/Managua"
# Same rule as the web: a case is pending until it is closed.
ABIERTO = "estado <> 'cerrado'"
# Local "today" in Managua, independent of the server clock.
HOY = "(creado_en AT TIME ZONE %(tz)s)::date = (now() AT TIME ZONE %(tz)s)::date"


def connect():
    return psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5467"),
        dbname=os.getenv("PGDATABASE", "kevin"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.environ["POSTGRES_PASSWORD"],
        row_factory=dict_row,
    )


app = FastAPI(title="Kevin")


@app.get("/api/dashboard")
def dashboard():
    p = {"tz": TZ}
    with connect() as db:
        q = lambda sql: db.execute(sql, p).fetchall()
        hoy = q(f"""
            SELECT count(*) FILTER (WHERE {HOY}) AS hoy,
                   count(*) FILTER (WHERE (creado_en AT TIME ZONE %(tz)s)::date
                                          = (now() AT TIME ZONE %(tz)s)::date - 1
                                      AND creado_en <= now() - interval '1 day') AS ayer_misma_hora
            FROM casos""")[0]
        por_hora = q(f"""
            SELECT extract(hour FROM creado_en AT TIME ZONE %(tz)s)::int AS h, count(*)::int AS n
            FROM casos WHERE {HOY} GROUP BY 1 ORDER BY 1""")
        pend = q(f"""
            SELECT CASE WHEN revisar THEN 'sin_clasificar' ELSE coalesce(prio_final, 'sin_clasificar') END AS p,
                   count(*)::int AS n
            FROM casos WHERE {ABIERTO} GROUP BY 1""")
        carga = q(f"""
            SELECT e.nombre, count(c.id)::int AS pendientes
            FROM empleados e LEFT JOIN casos c ON c.empleado_id = e.id AND c.{ABIERTO}
            WHERE e.activo GROUP BY e.id, e.nombre""")
        critico_mas_antiguo = q(f"""
            SELECT min(creado_en) AS t FROM casos
            WHERE {ABIERTO} AND prio_final = 'critico' AND NOT revisar""")[0]["t"]
        prioridades = [r["codigo"] for r in q("SELECT codigo FROM prioridades ORDER BY orden")]
        categorias = [r["codigo"] for r in q("SELECT codigo FROM categorias ORDER BY codigo")]
        notificaciones = q("""
            SELECT n.id, n.caso_id, n.tipo, n.mensaje, e.nombre AS para, n.creada_en AS creada
            FROM notificaciones n LEFT JOIN empleados e ON e.id = n.empleado_id
            WHERE NOT n.leida ORDER BY n.creada_en DESC LIMIT 50""")
    pendientes = {r["p"]: r["n"] for r in pend}
    return {
        "generado": datetime.now(timezone.utc),
        "hoy": hoy["hoy"],
        "ayer_misma_hora": hoy["ayer_misma_hora"],
        "por_hora": por_hora,
        "pendientes": pendientes,
        "revisar": pendientes.get("sin_clasificar", 0),
        "carga": carga,
        "critico_mas_antiguo": critico_mas_antiguo,
        "catalogos": {"prioridades": prioridades, "categorias": categorias},
        "notificaciones": notificaciones,
    }


CASO = """
    SELECT c.id, c.cliente, c.correo, c.asunto, c.descripcion, c.prio_final, c.categoria_final,
           c.resumen, c.motivo, c.origen, c.revisar, c.estado, c.creado_en AS creado,
           e.nombre AS asignado
    FROM casos c LEFT JOIN empleados e ON e.id = c.empleado_id"""
PRIO_UI = "CASE WHEN c.revisar THEN 'revisar' ELSE coalesce(c.prio_final, 'revisar') END"
FILTROS = """
    WHERE (NOT %(pendientes)s OR c.estado <> 'cerrado')
      AND (%(q)s = '' OR concat_ws(' ', c.cliente, c.asunto, c.correo, c.descripcion) ILIKE '%%' || %(q)s || '%%')"""


@app.get("/api/casos")
def casos(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
          prio: str = "todos", q: str = "", pendientes: bool = True):
    p = {"pendientes": pendientes, "q": q.strip(), "prio": prio, "size": size, "offset": (page - 1) * size}
    with connect() as db:
        conteo = {r["p"]: r["n"] for r in db.execute(
            f"SELECT {PRIO_UI} AS p, count(*)::int AS n FROM casos c {FILTROS} GROUP BY 1", p).fetchall()}
        items = db.execute(f"""{CASO} {FILTROS} AND (%(prio)s = 'todos' OR {PRIO_UI} = %(prio)s)
            ORDER BY (c.estado <> 'cerrado') DESC,
                     CASE WHEN c.estado <> 'cerrado' THEN
                       CASE {PRIO_UI} WHEN 'critico' THEN 0 WHEN 'revisar' THEN 1 WHEN 'alto' THEN 2
                                      WHEN 'normal' THEN 3 ELSE 4 END END,
                     c.creado_en DESC, c.id DESC
            LIMIT %(size)s OFFSET %(offset)s""", p).fetchall()
    total = sum(conteo.values()) if prio == "todos" else conteo.get(prio, 0)
    return {"items": items, "total": total, "page": page, "size": size,
            "conteo": {"todos": sum(conteo.values()), **conteo}}


class Estado(BaseModel):
    atendido: bool


class Clasificacion(BaseModel):
    prio: str
    categoria: str
    resumen: str | None = Field(None, max_length=2000)
    motivo: str | None = Field(None, max_length=2000)


def un_caso(db, cid: int):
    return db.execute(f"{CASO} WHERE c.id = %s", (cid,)).fetchone()


@app.post("/api/casos/{cid}/estado")
def cambiar_estado(cid: int, body: Estado):
    with connect() as db:
        # Reopening goes back to 'asignado' when someone owns the case, otherwise to 'nuevo'.
        ok = db.execute("""
            UPDATE casos SET estado = CASE WHEN %(a)s THEN 'cerrado'
                                           WHEN empleado_id IS NULL THEN 'nuevo' ELSE 'asignado' END
            WHERE id = %(id)s RETURNING id""", {"a": body.atendido, "id": cid}).fetchone()
        if not ok:
            raise HTTPException(404, "Caso no encontrado")
        return un_caso(db, cid)


@app.put("/api/casos/{cid}/clasificacion")
def corregir(cid: int, body: Clasificacion):
    """Human correction: becomes the final value and feeds the LLM's few-shot examples."""
    try:
        with connect() as db:
            ok = db.execute("""
                UPDATE casos SET prio_humana = %(prio)s, categoria_humana = %(cat)s, corregido_en = now(),
                                 prio_final = %(prio)s, categoria_final = %(cat)s,
                                 resumen = %(resumen)s, motivo = %(motivo)s, origen = 'humano', revisar = false
                WHERE id = %(id)s RETURNING id""",
                {"prio": body.prio, "cat": body.categoria, "resumen": body.resumen or None,
                 "motivo": body.motivo or None, "id": cid}).fetchone()
            if not ok:
                raise HTTPException(404, "Caso no encontrado")
            return un_caso(db, cid)
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(422, "Prioridad o categoría no válida")


@app.post("/api/notificaciones/{nid}/leida")
def marcar_leida(nid: int):
    with connect() as db:
        if not db.execute("UPDATE notificaciones SET leida = true WHERE id = %s RETURNING id", (nid,)).fetchone():
            raise HTTPException(404, "Notificación no encontrada")
    return {"id": nid, "leida": True}


# Only index.html and assets/ are public; the folder also holds .env and this file.
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(ROOT / "index.html")
