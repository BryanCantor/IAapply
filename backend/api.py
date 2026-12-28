import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

load_dotenv()

app = FastAPI(title="Cantoroz API - IAapply")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

FRONTEND_INDEX = os.path.join(os.path.dirname(__file__), "..", "frontend", "index.html")

def get_db_connection():
    return psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
        cursor_factory=RealDictCursor,
    )

@app.get("/")
def root():
    return FileResponse(FRONTEND_INDEX)

@app.get("/api/precios")
def obtener_ultimos_precios():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (a.simbolo)
                    a.simbolo,
                    a.nombre,
                    a.tipo,
                    p.fecha::text,
                    p.precio_cop::float,
                    p.precio_usd::float,
                    p.fuente
                FROM precios_diarios p
                JOIN activos a ON a.id = p.activo_id
                ORDER BY a.simbolo, p.fecha DESC;
                """
            )
            return {"datos": [dict(row) for row in cur.fetchall()]}
    finally:
        conn.close()
