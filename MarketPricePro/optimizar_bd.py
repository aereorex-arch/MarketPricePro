"""
Optimizacion de rendimiento para marketprice.db (~1.2 millones de registros).
Crea indices compuestos, tablas resumen pre-agregadas y ejecuta ANALYZE
para reducir el tiempo de consulta a milisegundos.
"""

import sqlite3
import time
from pathlib import Path

RUTA_DB = Path(__file__).resolve().parent / "marketprice.db"
PRECIO_MIN_CANASTA = 350.0
PRECIO_MAX_CANASTA = 2500.0


def optimizar_base_datos(ruta_db=RUTA_DB) -> dict:
    ruta_db = Path(ruta_db)
    if not ruta_db.exists():
        raise FileNotFoundError(f"No se encontro la base de datos: {ruta_db}")

    t0 = time.perf_counter()
    con = sqlite3.connect(str(ruta_db))
    try:
        con.execute("PRAGMA synchronous = NORMAL;")
        con.execute("PRAGMA temp_store = MEMORY;")
        con.execute("PRAGMA cache_size = -64000;")

        # 1. Indices compuestos para busquedas binarias O(log n)
        con.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_sucursales_ent_mun_cad
                ON sucursales (entidad, municipio, id_cadena);

            CREATE INDEX IF NOT EXISTS idx_precios_suc_fecha_precio
                ON precios_historicos (id_sucursal, fecha, precio);

            CREATE INDEX IF NOT EXISTS idx_precios_prod_suc_precio
                ON precios_historicos (id_producto, id_sucursal, precio);
            """
        )

        # 2. Tabla resumen pre-agregada por tienda/sucursal dentro de cada municipio
        con.executescript(
            """
            DROP TABLE IF EXISTS resumen_tiendas_municipio;

            CREATE TABLE resumen_tiendas_municipio (
                entidad TEXT NOT NULL,
                municipio TEXT NOT NULL,
                id_sucursal INTEGER PRIMARY KEY,
                cadena TEXT NOT NULL,
                domicilio TEXT,
                formato TEXT,
                precio REAL NOT NULL,
                fecha TEXT NOT NULL,
                precio_promedio_hist REAL NOT NULL,
                precio_min_hist REAL NOT NULL,
                precio_max_hist REAL NOT NULL,
                muestras_hist INTEGER NOT NULL
            );
            """
        )

        con.execute(
            """
            WITH ultimas AS (
                SELECT id_sucursal, MAX(fecha) AS max_fecha
                FROM precios_historicos
                WHERE precio BETWEEN ? AND ?
                GROUP BY id_sucursal
            ),
            hist_suc AS (
                SELECT id_sucursal,
                       ROUND(AVG(precio), 2) AS prom_hist,
                       ROUND(MIN(precio), 2) AS min_hist,
                       ROUND(MAX(precio), 2) AS max_hist,
                       COUNT(*) AS muestras
                FROM precios_historicos
                WHERE precio BETWEEN ? AND ?
                GROUP BY id_sucursal
            ),
            actuales AS (
                SELECT ph.id_sucursal,
                       MIN(ph.precio) AS precio_actual,
                       u.max_fecha AS fecha_actual
                FROM precios_historicos ph
                JOIN ultimas u
                  ON ph.id_sucursal = u.id_sucursal
                 AND ph.fecha = u.max_fecha
                WHERE ph.precio BETWEEN ? AND ?
                GROUP BY ph.id_sucursal, u.max_fecha
            )
            INSERT INTO resumen_tiendas_municipio (
                entidad, municipio, id_sucursal, cadena, domicilio, formato,
                precio, fecha, precio_promedio_hist,
                precio_min_hist, precio_max_hist, muestras_hist
            )
            SELECT s.entidad,
                   s.municipio,
                   s.id_sucursal,
                   c.nombre AS cadena,
                   COALESCE(s.domicilio, 'SIN DOMICILIO') AS domicilio,
                   COALESCE(s.formato, c.nombre) AS formato,
                   a.precio_actual,
                   a.fecha_actual,
                   h.prom_hist,
                   h.min_hist,
                   h.max_hist,
                   h.muestras
            FROM actuales a
            JOIN hist_suc h ON a.id_sucursal = h.id_sucursal
            JOIN sucursales s ON a.id_sucursal = s.id_sucursal
            JOIN cadenas c ON s.id_cadena = c.id_cadena;
            """,
            (
                PRECIO_MIN_CANASTA,
                PRECIO_MAX_CANASTA,
                PRECIO_MIN_CANASTA,
                PRECIO_MAX_CANASTA,
                PRECIO_MIN_CANASTA,
                PRECIO_MAX_CANASTA,
            ),
        )

        con.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_resumen_tiendas_ent_mun
                ON resumen_tiendas_municipio (entidad, municipio, precio ASC);
            """
        )

        # 3. Tabla resumen pre-agregada de KPIs por municipio
        con.executescript(
            """
            DROP TABLE IF EXISTS resumen_municipios;

            CREATE TABLE resumen_municipios (
                entidad TEXT NOT NULL,
                municipio TEXT NOT NULL,
                total_sucursales INTEGER NOT NULL,
                total_registros INTEGER NOT NULL,
                min_precio REAL NOT NULL,
                min_cadena TEXT NOT NULL,
                max_precio REAL NOT NULL,
                max_cadena TEXT NOT NULL,
                diferencia REAL NOT NULL,
                promedio REAL NOT NULL,
                fecha_ultima TEXT NOT NULL,
                PRIMARY KEY (entidad, municipio)
            );
            """
        )

        con.execute(
            """
            WITH agg_mun AS (
                SELECT entidad,
                       municipio,
                       COUNT(*) AS total_sucursales,
                       SUM(muestras_hist) AS total_registros,
                       ROUND(MIN(precio), 2) AS min_precio,
                       ROUND(MAX(precio), 2) AS max_precio,
                       ROUND(MAX(precio) - MIN(precio), 2) AS diferencia,
                       ROUND(AVG(precio), 2) AS promedio,
                       MAX(fecha) AS fecha_ultima
                FROM resumen_tiendas_municipio
                GROUP BY entidad, municipio
            )
            INSERT INTO resumen_municipios (
                entidad, municipio, total_sucursales, total_registros,
                min_precio, min_cadena, max_precio, max_cadena,
                diferencia, promedio, fecha_ultima
            )
            SELECT a.entidad,
                   a.municipio,
                   a.total_sucursales,
                   a.total_registros,
                   a.min_precio,
                   (
                       SELECT rt.cadena
                       FROM resumen_tiendas_municipio rt
                       WHERE rt.entidad = a.entidad
                         AND rt.municipio = a.municipio
                       ORDER BY rt.precio ASC, rt.cadena ASC
                       LIMIT 1
                   ) AS min_cadena,
                   a.max_precio,
                   (
                       SELECT rt.cadena
                       FROM resumen_tiendas_municipio rt
                       WHERE rt.entidad = a.entidad
                         AND rt.municipio = a.municipio
                       ORDER BY rt.precio DESC, rt.cadena ASC
                       LIMIT 1
                   ) AS max_cadena,
                   a.diferencia,
                   a.promedio,
                   a.fecha_ultima
            FROM agg_mun a;
            """
        )

        # 4. Tabla resumen nacional por estado
        con.executescript(
            """
            DROP TABLE IF EXISTS resumen_nacional_estados;

            CREATE TABLE resumen_nacional_estados (
                entidad TEXT PRIMARY KEY,
                sucursales INTEGER NOT NULL,
                municipios INTEGER NOT NULL,
                precio_promedio REAL NOT NULL,
                precio_min REAL NOT NULL,
                precio_max REAL NOT NULL
            );
            """
        )

        con.execute(
            """
            INSERT INTO resumen_nacional_estados (
                entidad, sucursales, municipios,
                precio_promedio, precio_min, precio_max
            )
            SELECT entidad,
                   COUNT(*) AS sucursales,
                   COUNT(DISTINCT municipio) AS municipios,
                   ROUND(AVG(precio), 2) AS precio_promedio,
                   ROUND(MIN(precio), 2) AS precio_min,
                   ROUND(MAX(precio), 2) AS precio_max
            FROM resumen_tiendas_municipio
            GROUP BY entidad
            ORDER BY precio_promedio ASC;
            """
        )

        # 5. Tabla resumen general de catalogo y metricas globales
        con.executescript(
            """
            DROP TABLE IF EXISTS resumen_general_bd;

            CREATE TABLE resumen_general_bd (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                total_precios INTEGER NOT NULL,
                total_sucursales INTEGER NOT NULL,
                total_cadenas INTEGER NOT NULL,
                total_productos INTEGER NOT NULL,
                total_entidades INTEGER NOT NULL,
                total_municipios INTEGER NOT NULL,
                anio_min TEXT NOT NULL,
                anio_max TEXT NOT NULL,
                precio_promedio_global REAL NOT NULL
            );
            """
        )

        con.execute(
            """
            INSERT INTO resumen_general_bd (
                id, total_precios, total_sucursales, total_cadenas,
                total_productos, total_entidades, total_municipios,
                anio_min, anio_max, precio_promedio_global
            )
            SELECT 1,
                   (SELECT COUNT(*) FROM precios_historicos),
                   (SELECT COUNT(*) FROM sucursales),
                   (SELECT COUNT(*) FROM cadenas),
                   (SELECT COUNT(*) FROM productos),
                   (SELECT COUNT(DISTINCT entidad) FROM sucursales),
                   (SELECT COUNT(DISTINCT entidad || '|' || municipio) FROM sucursales),
                   (SELECT COALESCE(MIN(SUBSTR(fecha, 1, 4)), '2015') FROM precios_historicos),
                   (SELECT COALESCE(MAX(SUBSTR(fecha, 1, 4)), '2026') FROM precios_historicos),
                   (SELECT ROUND(AVG(precio), 2) FROM precios_historicos WHERE precio BETWEEN ? AND ?);
            """,
            (PRECIO_MIN_CANASTA, PRECIO_MAX_CANASTA),
        )

        # 6. Actualizar estadisticas del optimizador de SQLite
        con.execute("ANALYZE;")
        con.commit()

        plan = con.execute(
            """
            EXPLAIN QUERY PLAN
            SELECT cadena, domicilio, precio
            FROM resumen_tiendas_municipio
            WHERE entidad = 'ESTADO DE MÉXICO' AND municipio = 'ECATEPEC'
            ORDER BY precio ASC
            """
        ).fetchall()

        n_mun = con.execute("SELECT COUNT(*) FROM resumen_municipios").fetchone()[0]
        n_tiendas = con.execute("SELECT COUNT(*) FROM resumen_tiendas_municipio").fetchone()[0]
    finally:
        con.close()

    ms = (time.perf_counter() - t0) * 1000
    return {
        "duracion_ms": round(ms, 2),
        "municipios_precalculados": int(n_mun),
        "sucursales_precalculadas": int(n_tiendas),
        "query_plan": [str(fila) for fila in plan],
    }


if __name__ == "__main__":
    res = optimizar_base_datos()
    print("Optimizacion de marketprice.db completada.")
    print(f"Tiempo de ejecucion: {res['duracion_ms']} ms")
    print(f"Municipios precalculados: {res['municipios_precalculados']}")
    print(f"Sucursales precalculadas: {res['sucursales_precalculadas']}")
    for paso in res["query_plan"]:
        print(f"  {paso}")
