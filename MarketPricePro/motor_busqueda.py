"""
Motor centralizado de consultas SQL, analitica estadistica y limpieza ETL
para MarketPrice Pro. Utiliza indices compuestos y tablas resumen pre-agregadas
en modo de solo lectura (?mode=ro) para respuestas en milisegundos.
"""

import io
import math
import sqlite3
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RUTA_DB = Path(__file__).resolve().parent / "marketprice.db"
PRECIO_MIN_CANASTA = 350.0
PRECIO_MAX_CANASTA = 2500.0
UMBRAL_Z = 1.5


class BuscadorLocal:
    def __init__(self, ruta_db=RUTA_DB):
        self.ruta_db = Path(ruta_db).resolve()
        if not self.ruta_db.exists():
            raise FileNotFoundError(f"No se encontro la base de datos: {self.ruta_db}")

    def _conectar(self) -> sqlite3.Connection:
        uri = f"{self.ruta_db.as_uri()}?mode=ro"
        con = sqlite3.connect(uri, uri=True, check_same_thread=False)
        con.execute("PRAGMA cache_size = -64000;")
        con.execute("PRAGMA temp_store = MEMORY;")
        con.execute("PRAGMA mmap_size = 268435456;")
        return con

    def _consultar(self, sql: str, params=()) -> pd.DataFrame:
        with self._conectar() as con:
            return pd.read_sql_query(sql, con, params=params)

    def _existe_tabla(self, nombre_tabla: str) -> bool:
        with self._conectar() as con:
            fila = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (nombre_tabla,),
            ).fetchone()
            return fila is not None

    def esta_optimizada(self) -> bool:
        return (
            self._existe_tabla("resumen_municipios")
            and self._existe_tabla("resumen_tiendas_municipio")
            and self._existe_tabla("resumen_nacional_estados")
            and self._existe_tabla("resumen_general_bd")
        )

    def listar_entidades(self) -> list:
        if self._existe_tabla("resumen_municipios"):
            df = self._consultar("SELECT DISTINCT entidad FROM resumen_municipios ORDER BY entidad ASC")
        else:
            df = self._consultar("SELECT DISTINCT entidad FROM sucursales ORDER BY entidad ASC")
        return df["entidad"].tolist()

    def listar_municipios(self, entidad: str) -> list:
        if self._existe_tabla("resumen_municipios"):
            df = self._consultar(
                "SELECT DISTINCT municipio FROM resumen_municipios WHERE entidad = ? ORDER BY municipio ASC",
                (entidad,),
            )
        else:
            df = self._consultar(
                "SELECT DISTINCT municipio FROM sucursales WHERE entidad = ? ORDER BY municipio ASC",
                (entidad,),
            )
        return df["municipio"].tolist()

    def obtener_kpis_municipio(self, entidad: str, municipio: str) -> dict:
        if self._existe_tabla("resumen_municipios"):
            df = self._consultar(
                """
                SELECT min_precio, min_cadena, max_precio, max_cadena,
                       diferencia, promedio, total_sucursales, total_registros, fecha_ultima
                FROM resumen_municipios
                WHERE entidad = ? AND municipio = ?
                """,
                (entidad, municipio),
            )
            if not df.empty:
                r = df.iloc[0]
                return {
                    "min_precio": float(r["min_precio"]),
                    "min_cadena": str(r["min_cadena"]),
                    "max_precio": float(r["max_precio"]),
                    "max_cadena": str(r["max_cadena"]),
                    "diferencia": float(r["diferencia"]),
                    "promedio": float(r["promedio"]),
                    "total_sucursales": int(r["total_sucursales"]),
                    "total_registros": int(r["total_registros"]),
                    "fecha_ultima": str(r["fecha_ultima"]),
                }
        return calcular_kpis(self.sucursales_municipio(entidad, municipio))

    def sucursales_municipio(self, entidad: str, municipio: str) -> pd.DataFrame:
        if self._existe_tabla("resumen_tiendas_municipio"):
            df = self._consultar(
                """
                SELECT cadena,
                       domicilio,
                       fecha,
                       precio,
                       precio_promedio_hist,
                       precio_min_hist,
                       precio_max_hist,
                       muestras_hist
                FROM resumen_tiendas_municipio
                WHERE entidad = ? AND municipio = ?
                ORDER BY precio ASC, cadena ASC
                """,
                (entidad, municipio),
            )
            if not df.empty:
                df["fecha"] = pd.to_datetime(df["fecha"])
            return df

        df = self._consultar(
            """
            WITH suc_mun AS (
                SELECT id_sucursal, id_cadena, domicilio
                FROM sucursales
                WHERE entidad = ? AND municipio = ?
            ),
            ultimas AS (
                SELECT ph.id_sucursal, MAX(ph.fecha) AS max_fecha
                FROM precios_historicos ph
                JOIN suc_mun sm ON ph.id_sucursal = sm.id_sucursal
                WHERE ph.precio BETWEEN ? AND ?
                GROUP BY ph.id_sucursal
            )
            SELECT c.nombre AS cadena, sm.domicilio, ph.fecha, ph.precio
            FROM precios_historicos ph
            JOIN ultimas u ON ph.id_sucursal = u.id_sucursal AND ph.fecha = u.max_fecha
            JOIN suc_mun sm ON ph.id_sucursal = sm.id_sucursal
            JOIN cadenas c ON sm.id_cadena = c.id_cadena
            WHERE ph.precio BETWEEN ? AND ?
            ORDER BY ph.precio ASC
            """,
            (
                entidad,
                municipio,
                PRECIO_MIN_CANASTA,
                PRECIO_MAX_CANASTA,
                PRECIO_MIN_CANASTA,
                PRECIO_MAX_CANASTA,
            ),
        )
        if not df.empty:
            df = df.drop_duplicates(subset=["cadena", "domicilio"], keep="first").reset_index(drop=True)
            df["fecha"] = pd.to_datetime(df["fecha"])
        return df

    def obtener_serie_historica(self, entidad: str, municipio: str) -> pd.DataFrame:
        df = self._consultar(
            """
            WITH suc_mun AS (
                SELECT id_sucursal
                FROM sucursales
                WHERE entidad = ? AND municipio = ?
            )
            SELECT MIN(ph.fecha) AS fecha,
                   AVG(ph.precio) AS precio_promedio,
                   MIN(ph.precio) AS precio_min,
                   MAX(ph.precio) AS precio_max
            FROM precios_historicos ph
            JOIN suc_mun sm ON ph.id_sucursal = sm.id_sucursal
            WHERE ph.precio BETWEEN ? AND ?
            GROUP BY strftime('%Y-%W', ph.fecha)
            ORDER BY fecha ASC
            """,
            (entidad, municipio, PRECIO_MIN_CANASTA, PRECIO_MAX_CANASTA),
        )
        if not df.empty:
            df["fecha"] = pd.to_datetime(df["fecha"])
        return df

    def resumen_nacional_estados(self) -> pd.DataFrame:
        if self._existe_tabla("resumen_nacional_estados"):
            return self._consultar(
                """
                SELECT entidad, sucursales, municipios,
                       precio_promedio, precio_min, precio_max
                FROM resumen_nacional_estados
                ORDER BY precio_promedio ASC
                """
            )
        return self._consultar(
            """
            WITH ultimas AS (
                SELECT id_sucursal, MAX(fecha) AS max_fecha
                FROM precios_historicos
                WHERE precio BETWEEN ? AND ?
                GROUP BY id_sucursal
            )
            SELECT s.entidad AS entidad,
                   COUNT(DISTINCT s.id_sucursal) AS sucursales,
                   COUNT(DISTINCT s.municipio) AS municipios,
                   ROUND(AVG(ph.precio), 2) AS precio_promedio,
                   ROUND(MIN(ph.precio), 2) AS precio_min,
                   ROUND(MAX(ph.precio), 2) AS precio_max
            FROM precios_historicos ph
            JOIN ultimas u ON ph.id_sucursal = u.id_sucursal AND ph.fecha = u.max_fecha
            JOIN sucursales s ON ph.id_sucursal = s.id_sucursal
            WHERE ph.precio BETWEEN ? AND ?
            GROUP BY s.entidad
            ORDER BY precio_promedio ASC
            """,
            (PRECIO_MIN_CANASTA, PRECIO_MAX_CANASTA, PRECIO_MIN_CANASTA, PRECIO_MAX_CANASTA),
        )

    def obtener_resumen_general(self) -> dict:
        if self._existe_tabla("resumen_general_bd"):
            df = self._consultar("SELECT * FROM resumen_general_bd WHERE id = 1")
            if not df.empty:
                r = df.iloc[0]
                return {
                    "total_precios": int(r["total_precios"]),
                    "total_sucursales": int(r["total_sucursales"]),
                    "total_cadenas": int(r["total_cadenas"]),
                    "total_productos": int(r["total_productos"]),
                    "total_entidades": int(r["total_entidades"]),
                    "total_municipios": int(r["total_municipios"]),
                    "anio_min": str(r["anio_min"]),
                    "anio_max": str(r["anio_max"]),
                    "precio_promedio_global": float(r["precio_promedio_global"]),
                }
        with self._conectar() as con:
            n_pre = con.execute("SELECT COUNT(*) FROM precios_historicos").fetchone()[0]
            n_suc = con.execute("SELECT COUNT(*) FROM sucursales").fetchone()[0]
            n_cad = con.execute("SELECT COUNT(*) FROM cadenas").fetchone()[0]
            n_pro = con.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
            n_est = con.execute("SELECT COUNT(DISTINCT entidad) FROM sucursales").fetchone()[0]
            n_mun = con.execute("SELECT COUNT(DISTINCT entidad || '|' || municipio) FROM sucursales").fetchone()[0]
            anios = con.execute(
                "SELECT MIN(SUBSTR(fecha, 1, 4)), MAX(SUBSTR(fecha, 1, 4)) FROM precios_historicos"
            ).fetchone()
            prom = con.execute(
                "SELECT ROUND(AVG(precio), 2) FROM precios_historicos WHERE precio BETWEEN ? AND ?",
                (PRECIO_MIN_CANASTA, PRECIO_MAX_CANASTA),
            ).fetchone()[0]
        return {
            "total_precios": int(n_pre),
            "total_sucursales": int(n_suc),
            "total_cadenas": int(n_cad),
            "total_productos": int(n_pro),
            "total_entidades": int(n_est),
            "total_municipios": int(n_mun),
            "anio_min": str(anios[0] or "2015"),
            "anio_max": str(anios[1] or "2026"),
            "precio_promedio_global": float(prom or 0.0),
        }


def calcular_kpis(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {
            "min_precio": np.nan,
            "min_cadena": "",
            "max_precio": np.nan,
            "max_cadena": "",
            "diferencia": np.nan,
            "promedio": np.nan,
            "total_sucursales": 0,
        }
    d = df.dropna(subset=["precio"])
    if d.empty:
        return {
            "min_precio": np.nan,
            "min_cadena": "",
            "max_precio": np.nan,
            "max_cadena": "",
            "diferencia": np.nan,
            "promedio": np.nan,
            "total_sucursales": 0,
        }
    imin, imax = d["precio"].idxmin(), d["precio"].idxmax()
    return {
        "min_precio": float(d.loc[imin, "precio"]),
        "min_cadena": str(d.loc[imin, "cadena"]),
        "max_precio": float(d.loc[imax, "precio"]),
        "max_cadena": str(d.loc[imax, "cadena"]),
        "diferencia": float(d.loc[imax, "precio"] - d.loc[imin, "precio"]),
        "promedio": float(d["precio"].mean()),
        "total_sucursales": int(len(d)),
    }


def analizar_municipio(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(
            columns=["cadena", "domicilio", "precio", "z_score", "es_anomalia", "segmento", "fecha"]
        )

    out = df.copy()
    precios = out["precio"].astype(float)
    std = precios.std(ddof=0)
    z = (precios - precios.mean()) / std if std > 0 else pd.Series(0.0, index=out.index)
    out["z_score"] = z.round(3)
    out["es_anomalia"] = z.abs() > UMBRAL_Z

    segmentos = pd.Series("Económica", index=out.index)
    validos = precios.notna()
    k = min(3, precios[validos].nunique())
    if k >= 2:
        from sklearn.cluster import KMeans

        X = precios[validos].to_numpy(dtype=float).reshape(-1, 1)
        modelo = KMeans(n_clusters=k, n_init=10, random_state=42).fit(X)
        etiquetas = ["Económica", "Alta"] if k == 2 else ["Económica", "Media", "Alta"]
        orden = np.argsort(modelo.cluster_centers_.ravel())
        mapa = {int(c): etiquetas[i] for i, c in enumerate(orden)}
        segmentos.loc[validos] = [mapa[int(c)] for c in modelo.labels_]
    out["segmento"] = segmentos
    return out


def _features(fechas, origen):
    dias = (fechas - origen).dt.days.to_numpy(dtype=float)
    sem = fechas.dt.isocalendar().week.to_numpy(dtype=float)
    return np.column_stack([dias, np.sin(2 * np.pi * sem / 52), np.cos(2 * np.pi * sem / 52)])


def predecir_precios_supervisado(df_hist: pd.DataFrame, semanas: int = 4) -> dict:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error, r2_score

    h = df_hist.dropna(subset=["precio_promedio"]).sort_values("fecha").reset_index(drop=True)
    vacio = pd.DataFrame(columns=["fecha", "pred_lineal", "pred_rf"])
    if len(h) < 3:
        h = h.assign(pred_lineal=np.nan, pred_rf=np.nan)
        return {
            "df_hist": h,
            "df_futuro": vacio,
            "r2_lineal": np.nan,
            "r2_rf": np.nan,
            "mae_rf": np.nan,
            "tendencia": "Datos insuficientes",
        }

    h["fecha"] = pd.to_datetime(h["fecha"])
    origen = h["fecha"].iloc[0]
    X, y = _features(h["fecha"], origen), h["precio_promedio"].to_numpy(dtype=float)

    def nuevo_rf():
        return RandomForestRegressor(n_estimators=80, random_state=42)

    if len(h) >= 10:
        corte = int(len(h) * 0.8)
        lin_e = LinearRegression().fit(X[:corte, :1], y[:corte])
        rf_e = nuevo_rf().fit(X[:corte], y[:corte])
        Xt, yt = X[corte:], y[corte:]
        p_lin, p_rf = lin_e.predict(Xt[:, :1]), rf_e.predict(Xt)
    else:
        p_lin = LinearRegression().fit(X[:, :1], y).predict(X[:, :1])
        p_rf = nuevo_rf().fit(X, y).predict(X)
        yt = y

    r2_lin, r2_rf = float(r2_score(yt, p_lin)), float(r2_score(yt, p_rf))
    mae_rf = float(mean_absolute_error(yt, p_rf))

    lineal = LinearRegression().fit(X[:, :1], y)
    rf = nuevo_rf().fit(X, y)
    h["pred_lineal"] = lineal.predict(X[:, :1])
    h["pred_rf"] = rf.predict(X)

    fechas_f = pd.Series(pd.date_range(h["fecha"].iloc[-1], periods=semanas + 1, freq="7D")[1:])
    Xf = _features(fechas_f, origen)
    futuro = pd.DataFrame(
        {
            "fecha": fechas_f,
            "pred_lineal": lineal.predict(Xf[:, :1]),
            "pred_rf": rf.predict(Xf),
        }
    )

    cambio = (futuro["pred_lineal"].iloc[-1] - y[-1]) / y[-1] if y[-1] else 0.0
    tendencia = "Alcista" if cambio > 0.01 else "Bajista" if cambio < -0.01 else "Estable"

    return {
        "df_hist": h,
        "df_futuro": futuro,
        "r2_lineal": r2_lin,
        "r2_rf": r2_rf,
        "mae_rf": mae_rf,
        "tendencia": tendencia,
    }


def _valor_fila(fila, columnas, default=None):
    for col in columnas:
        if col in fila.index and pd.notna(fila[col]):
            return fila[col]
    return default


def _fecha_iso(valor):
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return None
    if hasattr(valor, "strftime"):
        return valor.strftime("%Y-%m-%d")
    return str(valor)


def recomendar_por_presupuesto(df_municipio: pd.DataFrame, presupuesto: float) -> dict:
    sin_datos = {
        "alcanza": False,
        "mejor_opcion": None,
        "alternativas_viables": pd.DataFrame(),
        "tabla_completa": pd.DataFrame(),
        "recomendaciones": ["No hay datos disponibles para este municipio."],
    }

    if df_municipio is None or df_municipio.empty:
        return sin_datos

    col_precio = "precio_canasta" if "precio_canasta" in df_municipio.columns else "precio"
    if col_precio not in df_municipio.columns:
        return sin_datos

    presupuesto = float(presupuesto)
    df = df_municipio.copy()
    df[col_precio] = pd.to_numeric(df[col_precio], errors="coerce")
    df = df.dropna(subset=[col_precio])
    if df.empty:
        return sin_datos

    if "z_score" not in df.columns or "segmento" not in df.columns:
        analizado = analizar_municipio(df.assign(precio=df[col_precio]))
        for col in ("z_score", "es_anomalia", "segmento"):
            df[col] = analizado[col].values

    df_ordenado = df.sort_values(col_precio, ascending=True).reset_index(drop=True)
    precios = df_ordenado[col_precio].astype(float)

    df_ordenado["diferencia"] = (presupuesto - precios).round(2)
    df_ordenado["porcentaje_uso"] = (
        ((precios / presupuesto) * 100).round(2) if presupuesto > 0 else 0.0
    )
    df_ordenado["viabilidad"] = np.where(
        precios <= presupuesto, "Dentro de presupuesto", "Excede presupuesto"
    )

    alcanza = bool((df_ordenado[col_precio] <= presupuesto).any())

    mejor = df_ordenado.iloc[0]
    mejor_opcion = {
        "cadena": _valor_fila(mejor, ["cadena", "nombre_cadena"], "Sin dato"),
        "sucursal": _valor_fila(mejor, ["sucursal", "domicilio", "formato"], "Sin dato"),
        "domicilio": _valor_fila(mejor, ["domicilio"], "Sin dato"),
        "precio": float(mejor[col_precio]),
        "diferencia": float(mejor["diferencia"]),
        "porcentaje_uso": float(mejor["porcentaje_uso"]),
        "segmento": str(mejor["segmento"]),
        "z_score": float(mejor["z_score"]),
        "fecha": _fecha_iso(_valor_fila(mejor, ["fecha", "ultima_fecha"])),
    }

    viables = df_ordenado[df_ordenado[col_precio] <= presupuesto]
    alternativas_viables = viables.iloc[1:].reset_index(drop=True) if len(viables) > 1 else viables.iloc[0:0]

    cadena = mejor_opcion["cadena"]
    precio_min = mejor_opcion["precio"]
    diferencia = mejor_opcion["diferencia"]
    porcentaje_uso = mejor_opcion["porcentaje_uso"]
    z_score = mejor_opcion["z_score"]
    promedio = float(precios.mean())
    mas_cara = df_ordenado.iloc[-1]
    precio_max = float(mas_cara[col_precio])
    cadena_max = _valor_fila(mas_cara, ["cadena", "nombre_cadena"], "la opción más cara")

    recomendaciones = []
    if alcanza:
        recomendaciones.append(
            f"Con tu presupuesto de ${presupuesto:,.2f} te sobran ${diferencia:,.2f} comprando en "
            f"{cadena.title()} por ${precio_min:,.2f} (usas el {porcentaje_uso:.1f}% de tu dinero)."
        )
        ahorro = precio_max - precio_min
        if ahorro > 0:
            recomendaciones.append(
                f"Ahorras ${ahorro:,.2f} frente a la sucursal más cara del municipio "
                f"({cadena_max.title()}, ${precio_max:,.2f})."
            )
        if z_score < -1.0:
            recomendaciones.append(
                f"Oferta atípica favorable: Z-Score de {z_score:.2f}, muy por debajo del promedio "
                f"municipal (${promedio:,.2f})."
            )
        else:
            recomendaciones.append(
                f"Precio estable dentro del rango habitual del municipio (Z-Score {z_score:.2f}, "
                f"promedio municipal ${promedio:,.2f})."
            )
        n_alt = len(alternativas_viables)
        if n_alt > 0:
            recomendaciones.append(
                f"Tienes {n_alt} alternativa(s) adicional(es) dentro de tu presupuesto si prefieres "
                "otra ubicación."
            )
    else:
        faltante = abs(diferencia)
        minimo = float(math.ceil(precio_min))
        recomendaciones.append(
            f"Tu presupuesto de ${presupuesto:,.2f} no alcanza: te faltan ${faltante:,.2f} para cubrir "
            f"la opción más económica ({cadena.title()}, ${precio_min:,.2f})."
        )
        recomendaciones.append(
            f"Presupuesto mínimo recomendado: ${minimo:,.2f} para comprar en {cadena.title()}."
        )
        recomendaciones.append(
            f"El precio promedio de la canasta en este municipio es de ${promedio:,.2f}."
        )

    return {
        "alcanza": alcanza,
        "mejor_opcion": mejor_opcion,
        "alternativas_viables": alternativas_viables,
        "tabla_completa": df_ordenado,
        "recomendaciones": recomendaciones,
    }


COLUMNAS_REQUERIDAS = ["fecha", "entidad", "municipio", "cadena", "producto", "precio"]
CLAVES_DEDUP = ["entidad", "municipio", "cadena", "producto", "fecha"]
COLUMNAS_TEXTO = ["entidad", "municipio", "cadena", "producto"]
PRECIO_MAX = 10000.0

ALIAS_TEXTO = {
    "CIUDAD DE MEXICO": "CIUDAD DE MÉXICO",
    "CDMX": "CIUDAD DE MÉXICO",
    "ESTADO DE MEXICO": "ESTADO DE MÉXICO",
    "MEXICO": "ESTADO DE MÉXICO",
    "MICHOACAN": "MICHOACÁN",
    "NUEVO LEON": "NUEVO LEÓN",
    "QUERETARO": "QUERÉTARO",
    "SAN LUIS POTOSI": "SAN LUIS POTOSÍ",
    "YUCATAN": "YUCATÁN",
    "BENITO JUAREZ": "BENITO JUÁREZ",
    "ATIZAPAN": "ATIZAPÁN",
    "LEON": "LEÓN",
    "MERIDA": "MÉRIDA",
    "COYOACAN": "COYOACÁN",
    "CUAUHTEMOC": "CUAUHTÉMOC",
    "ALVARO OBREGON": "ÁLVARO OBREGÓN",
    "NEZAHUALCOYOTL": "NEZAHUALCÓYOTL",
    "TULTITLAN": "TULTITLÁN",
    "CUAUTITLAN IZCALLI": "CUAUTITLÁN IZCALLI",
    "NICOLAS ROMERO": "NICOLÁS ROMERO",
    "CANASTA BASICA 24 PRODUCTOS": "CANASTA BÁSICA 24 PRODUCTOS",
}


def _sin_acentos(texto: str) -> str:
    nfd = unicodedata.normalize("NFD", texto)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def normalizar_texto(texto: str) -> str:
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    limpio = " ".join(str(texto).strip().upper().split())
    clave = _sin_acentos(limpio)
    return ALIAS_TEXTO.get(clave, limpio)


def _normalizar_serie_texto(serie: pd.Series) -> pd.Series:
    unicos = serie.dropna().unique()
    mapa = {val: normalizar_texto(val) for val in unicos}
    return serie.map(mapa).fillna("")


def _limpiar_espacios_serie(serie: pd.Series, valor_default: str) -> pd.Series:
    rellena = serie.fillna(valor_default)
    unicos = rellena.unique()
    mapa = {val: " ".join(str(val).strip().upper().split()) for val in unicos}
    return rellena.map(mapa)


def limpiar_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).replace("﻿", "").strip().lower() for c in df.columns]

    faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in df.columns]
    if faltantes:
        raise ValueError(f"Faltan columnas requeridas: {faltantes}")

    df["precio"] = pd.to_numeric(df["precio"], errors="coerce").astype(float)
    df = df.dropna(subset=["precio"])
    df = df[(df["precio"] > 0) & (df["precio"] <= PRECIO_MAX)]

    fechas = pd.to_datetime(df["fecha"], errors="coerce", dayfirst=True, format="mixed")
    df = df.assign(fecha=fechas.dt.strftime("%Y-%m-%d")).dropna(subset=["fecha"])

    for col in COLUMNAS_TEXTO:
        df[col] = _normalizar_serie_texto(df[col])

    if "fecha_registro" not in df.columns:
        df["fecha_registro"] = df["fecha"]
    else:
        df["fecha_registro"] = df["fecha_registro"].fillna(df["fecha"]).astype(str)

    for col, valor in (("sucursal", "SUCURSAL GENERAL"), ("domicilio", "SIN DOMICILIO")):
        if col not in df.columns:
            df[col] = valor
        else:
            df[col] = _limpiar_espacios_serie(df[col], valor)

    if "formato" in df.columns:
        df["formato"] = _limpiar_espacios_serie(df["formato"], "")

    df = df.drop_duplicates(subset=CLAVES_DEDUP, keep="first")
    return df.reset_index(drop=True)


def leer_archivo_usuario(archivo_bytes, nombre_archivo: str) -> pd.DataFrame:
    if hasattr(archivo_bytes, "read"):
        archivo_bytes = archivo_bytes.read()
    nombre = nombre_archivo.lower().strip()

    if nombre.endswith(".csv"):
        df = None
        for codificacion in ("utf-8", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(archivo_bytes), encoding=codificacion)
                break
            except UnicodeDecodeError:
                continue
        if df is None:
            raise ValueError("No se pudo decodificar el CSV con utf-8 ni latin-1.")
    elif nombre.endswith(".json"):
        df = pd.read_json(io.BytesIO(archivo_bytes))
    elif nombre.endswith(".xlsx"):
        try:
            df = pd.read_excel(io.BytesIO(archivo_bytes))
        except ImportError as exc:
            raise ValueError("Para leer archivos .xlsx instala openpyxl o sube el archivo en formato .csv.") from exc
    else:
        raise ValueError(f"Formato no soportado: {nombre_archivo}. Usa .csv, .json o .xlsx.")

    return limpiar_dataframe(df)


PRODUCTO_CANASTA = "Canasta Básica 24 Productos"


def _clave_texto(texto: str) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or "").strip().upper())
    return " ".join("".join(c for c in nfd if unicodedata.category(c) != "Mn").split())


def guardar_en_sqlite(df: pd.DataFrame, db_path: str = "marketprice.db") -> dict:
    if df is None or df.empty:
        return {"insertados": 0, "duplicados_omitidos": 0}

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA cache_size = -64000")
        cur = conn.cursor()
        try:
            cur.execute("ALTER TABLE precios_historicos ADD COLUMN fecha TEXT")
        except sqlite3.OperationalError:
            pass

        trabajo = df.copy()

        suc_validas = {
            r[0] for r in cur.execute("SELECT id_sucursal FROM sucursales").fetchall()
        }
        id_suc_resuelto = pd.Series(pd.NA, index=trabajo.index, dtype="Int64")

        if "id_sucursal" in trabajo.columns:
            cand = pd.to_numeric(trabajo["id_sucursal"], errors="coerce")
            mask_valido = cand.notna() & cand.isin(suc_validas)
            id_suc_resuelto.loc[mask_valido] = cand.loc[mask_valido].astype("int64")

        mask_pendiente = id_suc_resuelto.isna()
        if mask_pendiente.any():
            cadenas_db = {
                str(nom).strip().upper(): cid
                for cid, nom in cur.execute("SELECT id_cadena, nombre FROM cadenas").fetchall()
            }
            suc_dom_db = {}
            suc_first_db = {}
            for sid, cid, ent, mun, dom in cur.execute(
                "SELECT id_sucursal, id_cadena, UPPER(entidad), UPPER(municipio), UPPER(COALESCE(domicilio, '')) "
                "FROM sucursales ORDER BY id_sucursal ASC"
            ).fetchall():
                suc_dom_db[(cid, ent, mun, dom)] = sid
                if (cid, ent, mun) not in suc_first_db:
                    suc_first_db[(cid, ent, mun)] = sid

            pend = trabajo.loc[mask_pendiente]
            cad_col = pend["nombre_cadena"].fillna("").astype(str).str.strip().str.upper()
            ent_col = pend["entidad"].fillna("").astype(str).str.strip().str.upper()
            mun_col = pend["municipio"].fillna("").astype(str).str.strip().str.upper()
            dom_col = (
                pend["domicilio"].fillna("SIN DOMICILIO").astype(str).str.strip().str.upper()
                if "domicilio" in pend.columns
                else pd.Series("SIN DOMICILIO", index=pend.index)
            )
            fmt_col = (
                pend["formato"].fillna("").astype(str).str.strip().str.upper()
                if "formato" in pend.columns
                else cad_col
            )

            combos = pd.DataFrame(
                {"cad": cad_col, "ent": ent_col, "mun": mun_col, "dom": dom_col, "fmt": fmt_col},
                index=pend.index,
            )
            mapa_combo = {}
            for row in combos.drop_duplicates(subset=["cad", "ent", "mun", "dom"]).itertuples(index=False):
                clave = (row.cad, row.ent, row.mun, row.dom)
                if row.cad not in cadenas_db:
                    cur.execute("INSERT INTO cadenas (nombre) VALUES (?)", (row.cad,))
                    cadenas_db[row.cad] = cur.lastrowid
                cid = cadenas_db[row.cad]

                sid = None
                if row.dom and row.dom != "SIN DOMICILIO":
                    sid = suc_dom_db.get((cid, row.ent, row.mun, row.dom))
                if sid is None:
                    sid = suc_first_db.get((cid, row.ent, row.mun))
                if sid is None:
                    fmt_val = row.fmt if row.fmt else row.cad
                    cur.execute(
                        "INSERT INTO sucursales (id_cadena, entidad, municipio, domicilio, formato) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (cid, row.ent, row.mun, row.dom, fmt_val),
                    )
                    sid = cur.lastrowid
                    suc_dom_db[(cid, row.ent, row.mun, row.dom)] = sid
                    suc_first_db[(cid, row.ent, row.mun)] = sid
                mapa_combo[clave] = sid

            claves_pend = list(zip(combos["cad"], combos["ent"], combos["mun"], combos["dom"]))
            id_suc_resuelto.loc[mask_pendiente] = [mapa_combo[k] for k in claves_pend]

        trabajo["_id_suc"] = id_suc_resuelto.astype("int64")

        prods_db = {
            str(nom).strip().upper(): pid
            for pid, nom in cur.execute("SELECT id_producto, nombre FROM productos").fetchall()
        }
        tiene_prod_1 = 1 in prods_db.values()
        prod_series = (
            trabajo["nombre_producto"].fillna(PRODUCTO_CANASTA).astype(str).str.strip()
            if "nombre_producto" in trabajo.columns
            else pd.Series(PRODUCTO_CANASTA, index=trabajo.index)
        )
        mapa_prod = {}
        for p_orig in prod_series.unique():
            clave_p = _clave_texto(p_orig)
            if clave_p in {_clave_texto(PRODUCTO_CANASTA), "CANASTA BASICA", "CANASTA BASICA 24 PRODUCTOS"} and tiene_prod_1:
                mapa_prod[p_orig] = 1
            elif p_orig.upper() in prods_db:
                mapa_prod[p_orig] = prods_db[p_orig.upper()]
            else:
                marca_val = trabajo["marca"].iloc[0] if "marca" in trabajo.columns else None
                cur.execute("INSERT INTO productos (nombre, marca) VALUES (?, ?)", (p_orig, marca_val))
                pid = cur.lastrowid
                prods_db[p_orig.upper()] = pid
                mapa_prod[p_orig] = pid

        trabajo["_id_prod"] = prod_series.map(mapa_prod).astype("int64")

        if pd.api.types.is_datetime64_any_dtype(trabajo["fecha"]):
            trabajo["_fecha_iso"] = trabajo["fecha"].dt.strftime("%Y-%m-%d")
        else:
            s_fecha = trabajo["fecha"].astype(str)
            if s_fecha.str.match(r"^\d{4}-\d{2}-\d{2}$").all():
                trabajo["_fecha_iso"] = s_fecha
            else:
                trabajo["_fecha_iso"] = pd.to_datetime(s_fecha, dayfirst=True, format="mixed").dt.strftime("%Y-%m-%d")

        antes_dedup = len(trabajo)
        trabajo = trabajo.drop_duplicates(subset=["_id_prod", "_id_suc", "_fecha_iso"], keep="first")
        duplicados_internos = antes_dedup - len(trabajo)

        fechas_unicas = sorted(trabajo["_fecha_iso"].unique().tolist())
        existentes = set()
        for i in range(0, len(fechas_unicas), 500):
            lote = fechas_unicas[i : i + 500]
            placeholders = ",".join("?" for _ in lote)
            filas = cur.execute(
                f"SELECT id_producto, id_sucursal, fecha FROM precios_historicos WHERE fecha IN ({placeholders})",
                lote,
            ).fetchall()
            existentes.update(filas)

        if existentes:
            llaves = list(zip(trabajo["_id_prod"], trabajo["_id_suc"], trabajo["_fecha_iso"]))
            mask_nuevo = [k not in existentes for k in llaves]
            duplicados_bd = int(len(mask_nuevo) - sum(mask_nuevo))
            trabajo_nuevo = trabajo.loc[mask_nuevo]
        else:
            duplicados_bd = 0
            trabajo_nuevo = trabajo

        duplicados = duplicados_internos + duplicados_bd
        insertados = len(trabajo_nuevo)

        if insertados > 0:
            fecha_reg_col = (
                trabajo_nuevo["fecha_registro"].fillna(trabajo_nuevo["_fecha_iso"]).astype(str)
                if "fecha_registro" in trabajo_nuevo.columns
                else trabajo_nuevo["_fecha_iso"]
            )
            registros = list(
                zip(
                    trabajo_nuevo["_id_prod"].tolist(),
                    trabajo_nuevo["_id_suc"].tolist(),
                    trabajo_nuevo["precio"].astype(float).tolist(),
                    fecha_reg_col.tolist(),
                    trabajo_nuevo["_fecha_iso"].tolist(),
                )
            )
            cur.executemany(
                "INSERT INTO precios_historicos (id_producto, id_sucursal, precio, fecha_registro, fecha) "
                "VALUES (?, ?, ?, ?, ?)",
                registros,
            )

        conn.commit()
    finally:
        conn.close()

    if insertados > 0:
        try:
            from optimizar_bd import optimizar_base_datos

            optimizar_base_datos(Path(db_path))
        except Exception:
            pass

    return {"insertados": insertados, "duplicados_omitidos": duplicados}
