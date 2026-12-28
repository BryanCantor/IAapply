import os
from datetime import date, timedelta, datetime, timezone
import psycopg2
import requests
from dotenv import load_dotenv

load_dotenv()

def get_db_connection():
    return psycopg2.connect(
        host="127.0.0.1",
        port=5432,
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB"),
    )

def obtener_mapa_activos(cur):
    cur.execute("SELECT id, simbolo FROM activos;")
    return {simbolo: aid for aid, simbolo in cur.fetchall()}

def insertar_precio(cur, activo_id, fecha_str, precio_cop, precio_usd, fuente):
    cur.execute(
        """
        INSERT INTO precios_diarios (activo_id, fecha, precio_cop, precio_usd, fuente)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (activo_id, fecha) DO NOTHING;
        """,
        (activo_id, fecha_str, precio_cop, precio_usd, fuente),
    )

def backfill_crypto(cur, activo_id, coingecko_id):
    print(f"Descargando 30 días de {coingecko_id}...")
    url_usd = f"https://api.coingecko.com/api/v3/coins/{coingecko_id}/market_chart?vs_currency=usd&days=30&interval=daily"
    url_cop = f"https://api.coingecko.com/api/v3/coins/{coingecko_id}/market_chart?vs_currency=cop&days=30&interval=daily"

    data_usd = requests.get(url_usd, timeout=15).json().get("prices", [])
    data_cop = requests.get(url_cop, timeout=15).json().get("prices", [])

    # Emparejar por fecha (YYYY-MM-DD)
    precios_usd = {}
    for ts, price in data_usd:
        fecha = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        precios_usd[fecha] = price

    precios_cop = {}
    for ts, price in data_cop:
        fecha = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        precios_cop[fecha] = price

    count = 0
    for fecha in sorted(precios_usd.keys()):
        if fecha in precios_cop:
            insertar_precio(cur, activo_id, fecha, precios_cop[fecha], precios_usd[fecha], "coingecko-backfill")
            count += 1
    print(f"  -> {count} registros procesados para {coingecko_id}")
    return precios_usd, precios_cop

def backfill_fiat(cur, activos_map, usd_cop_por_fecha):
    print("Descargando 30 días de EUR/USD desde Frankfurter...")
    fin = date.today()
    inicio = fin - timedelta(days=30)
    url = f"https://api.frankfurter.app/{inicio.isoformat()}..{fin.isoformat()}?from=EUR&to=USD"
    res = requests.get(url, timeout=15).json()
    rates = res.get("rates", {})

    # Si falta la tasa COP/USD de algún día, usar la última conocida
    ultima_tasa_cop = 3427.0
    if usd_cop_por_fecha:
        ultima_tasa_cop = list(usd_cop_por_fecha.values())[-1]

    count = 0
    for fecha in sorted(rates.keys()):
        eur_en_usd = rates[fecha]["USD"]
        # Aproximar USD/COP usando la relación de precios de ETH si existe para esa fecha
        tasa_cop_dia = usd_cop_por_fecha.get(fecha, ultima_tasa_cop)

        if "USD" in activos_map:
            insertar_precio(cur, activos_map["USD"], fecha, tasa_cop_dia, 1.0, "frankfurter-backfill")
        if "EUR" in activos_map:
            insertar_precio(cur, activos_map["EUR"], fecha, eur_en_usd * tasa_cop_dia, eur_en_usd, "frankfurter-backfill")
        count += 1
    print(f"  -> {count} días procesados para USD y EUR")

def main():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            activos = obtener_mapa_activos(cur)
            print("Activos encontrados en BD:", activos)

            eth_usd, eth_cop = {}, {}
            if "ETH" in activos:
                eth_usd, eth_cop = backfill_crypto(cur, activos["ETH"], "ethereum")
            if "DOGE" in activos:
                backfill_crypto(cur, activos["DOGE"], "dogecoin")

            # Calcular la tasa implícita USD -> COP día por día a partir de ETH
            usd_cop_por_fecha = {}
            for fecha in eth_usd:
                if fecha in eth_cop and eth_usd[fecha] > 0:
                    usd_cop_por_fecha[fecha] = eth_cop[fecha] / eth_usd[fecha]

            backfill_fiat(cur, activos, usd_cop_por_fecha)
        conn.commit()
        print("¡Histórico de 30 días cargado con éxito!")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
