import os
import re
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

# Carga las variables del .env que está en la raíz del proyecto
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# Creamos la instancia del servidor MCP con un nombre descriptivo
mcp = MCPServer("IAapply-Data-Analyst")

def get_db_connection():
    return psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
        cursor_factory=RealDictCursor,
    )

@mcp.tool()
def listar_activos() -> list[dict]:
    """Devuelve la lista de activos (monedas y criptomonedas) disponibles en la base de datos."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT simbolo, nombre, tipo FROM activos ORDER BY simbolo;")
            return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()

@mcp.tool()
def ver_precios_recientes(simbolo: str, limite: int = 7) -> list[dict]:
    """Devuelve los últimos precios diarios registrados para un activo (ej: USD, EUR, ETH, DOGE)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.simbolo, p.fecha::text, p.precio_cop::float, p.precio_usd::float, p.fuente
                FROM precios_diarios p
                JOIN activos a ON a.id = p.activo_id
                WHERE UPPER(a.simbolo) = UPPER(%s)
                ORDER BY p.fecha DESC
                LIMIT %s;
                """,
                (simbolo, limite),
            )
            return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()

@mcp.tool()
def ejecutar_consulta_sql(query: str) -> list[dict] | str:
    """Ejecuta una consulta SQL de solo lectura (SELECT) en PostgreSQL y devuelve los resultados."""
    query_limpia = query.strip()

    # Validación de seguridad: solo permitir SELECT o WITH (CTEs)
    if not re.match(r"^(SELECT|WITH)\b", query_limpia, re.IGNORECASE):
        return "ERROR: Por seguridad, solo se permiten consultas de lectura que empiecen por SELECT o WITH."

    # Bloquear palabras clave destructivas incluso dentro de subconsultas
    prohibidas = r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE)\b"
    if re.search(prohibidas, query_limpia, re.IGNORECASE):
        return "ERROR: La consulta contiene palabras clave no permitidas."

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(query_limpia)
            rows = cur.fetchall()
            # Convertimos fechas/decimales a texto o float para que JSON los entienda bien
            resultado = []
            for row in rows:
                fila = {}
                for k, v in row.items():
                    fila[k] = str(v) if not isinstance(v, (int, float, bool, type(None))) else v
                resultado.append(fila)
            return resultado
    except Exception as e:
        return f"ERROR SQL: {str(e)}"
    finally:
        conn.close()

if __name__ == "__main__":
    # Ejecuta el servidor usando el transporte estándar (stdio)
    mcp.run()
