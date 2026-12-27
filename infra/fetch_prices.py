import os
from datetime import date
import requests
import psycopg2
from dotenv import load_dotenv

# Carga las variables del archivo .env
load_dotenv()

def get_fiat_rates():
    res = requests.get("https://open.er-api.com/v6/latest/USD", timeout=15)
    res.raise_for_status()
    rates = res.json()["rates"]
    usd_cop = rates["COP"]
    eur_usd = 1.0 / rates["EUR"]
    eur_cop = eur_usd * usd_cop
    return {
        "USD": (round(usd_cop, 4), 1.0, "open.er-api.com"),
        "EUR": (round(eur_cop, 4), round(eur_usd, 6), "open.er-api.com"),
    }

def get_crypto_rates():
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": "ethereum,dogecoin", "vs_currencies": "usd,cop"}
    res = requests.get(url, params=params, timeout=15)
    res.raise_for_status()
    data = res.json()
    return {
        "ETH": (data["ethereum"]["cop"], data["ethereum"]["usd"], "coingecko"),
        "DOGE": (data["dogecoin"]["cop"], data["dogecoin"]["usd"], "coingecko"),
    }

def main():
    hoy = date.today()
    todos = {**get_fiat_rates(), **get_crypto_rates()}

    conn = psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
    )
    cur = conn.cursor()

    for simbolo, (cop, usd, fuente) in todos.items():
        cur.execute("SELECT id FROM activos WHERE simbolo = %s;", (simbolo,))
        activo_id = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO precios_diarios (activo_id, fecha, precio_cop, precio_usd, fuente)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (activo_id, fecha)
            DO UPDATE SET
                precio_cop = EXCLUDED.precio_cop,
                precio_usd = EXCLUDED.precio_usd,
                fuente = EXCLUDED.fuente,
                registrado_en = NOW();
            """,
            (activo_id, hoy, cop, usd, fuente),
        )
        print(f"[OK] {simbolo} ({hoy}): ${cop:,.2f} COP | ${usd:,.4f} USD")

    conn.commit()
    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
