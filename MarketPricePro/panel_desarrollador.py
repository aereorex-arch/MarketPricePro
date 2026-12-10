"""
Modulo de autenticacion (Cliente / Desarrollador) y Panel de Desarrollador
para MarketPrice Pro. Incluye visualizador SQLite, consola analitica SELECT,
auditoria ETL/EDA con carga idempotente y benchmark de escalabilidad.
"""

import hashlib
import hmac
import html as html_lib
import io
import re
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from matplotlib.figure import Figure

from motor_busqueda import (
    COLUMNAS_REQUERIDAS,
    PRECIO_MAX,
    BuscadorLocal,
    guardar_en_sqlite,
)

DEV_USER_HASH = hashlib.sha256(b"dev").hexdigest()
DEV_PASS_HASH = hashlib.sha256(b"escom2026").hexdigest()

TABLAS_PERMITIDAS = [
    "precios_historicos",
    "sucursales",
    "cadenas",
    "productos",
    "resumen_municipios",
    "resumen_tiendas_municipio",
    "resumen_nacional_estados",
    "resumen_general_bd",
]

PALABRAS_PROHIBIDAS_SQL = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "CREATE",
    "REPLACE",
    "ATTACH",
    "DETACH",
    "VACUUM",
    "PRAGMA",
}

PRESETS_SQL = {
    "Ranking de cadenas mas baratas": (
        "SELECT c.nombre AS cadena, COUNT(*) AS registros, ROUND(AVG(ph.precio), 2) AS promedio\n"
        "FROM precios_historicos ph\n"
        "JOIN sucursales s ON ph.id_sucursal = s.id_sucursal\n"
        "JOIN cadenas c ON s.id_cadena = c.id_cadena\n"
        "GROUP BY c.nombre\n"
        "ORDER BY promedio ASC;"
    ),
    "Inflacion anual canasta basica": (
        "SELECT SUBSTR(fecha, 1, 4) AS anio,\n"
        "       COUNT(*) AS registros,\n"
        "       ROUND(AVG(precio), 2) AS promedio_anual,\n"
        "       ROUND(MIN(precio), 2) AS minimo,\n"
        "       ROUND(MAX(precio), 2) AS maximo\n"
        "FROM precios_historicos\n"
        "GROUP BY anio\n"
        "ORDER BY anio ASC;"
    ),
    "Top 10 estados mas economicos": (
        "SELECT entidad AS estado,\n"
        "       sucursales,\n"
        "       municipios,\n"
        "       precio_promedio AS promedio\n"
        "FROM resumen_nacional_estados\n"
        "ORDER BY promedio ASC\n"
        "LIMIT 10;"
    ),
    "Sucursales con mayor volatilidad": (
        "SELECT cadena, entidad, municipio,\n"
        "       muestras_hist AS muestras,\n"
        "       precio_min_hist AS minimo,\n"
        "       precio_max_hist AS maximo,\n"
        "       ROUND(precio_max_hist - precio_min_hist, 2) AS rango_variacion\n"
        "FROM resumen_tiendas_municipio\n"
        "WHERE muestras_hist >= 10\n"
        "ORDER BY rango_variacion DESC\n"
        "LIMIT 15;"
    ),
}


def _esc(valor) -> str:
    return html_lib.escape("" if valor is None else str(valor))


def _render(contenido: str):
    lineas = [linea.strip() for linea in contenido.strip().splitlines() if linea.strip()]
    st.markdown("\n".join(lineas).replace("$", "&#36;"), unsafe_allow_html=True)


def _card_titulo(titulo: str, subtitulo: str = ""):
    sub_html = f'<div class="mp-card-sub">{_esc(subtitulo)}</div>' if subtitulo else ""
    _render(f'<div class="mp-card-title">{_esc(titulo)}</div>{sub_html}')


def _badge(texto: str, tono: str = "gris") -> str:
    return f'<span class="mp-badge mp-badge-{tono}">{_esc(texto)}</span>'


def _kpi(etiqueta: str, valor: str, sub: str = "", tono: str = "navy") -> str:
    return (
        f'<div class="mp-card mp-kpi-accent-{tono}">'
        f'<div class="mp-kpi-label">{_esc(etiqueta)}</div>'
        f'<div class="mp-kpi-value">{_esc(valor)}</div>'
        f'<div class="mp-kpi-sub">{sub}</div></div>'
    )


def _conectar_ro(db_path: str) -> sqlite3.Connection:
    uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
    con = sqlite3.connect(uri, uri=True, check_same_thread=False)
    con.execute("PRAGMA cache_size = -64000;")
    con.execute("PRAGMA temp_store = MEMORY;")
    con.execute("PRAGMA mmap_size = 268435456;")
    return con


def verificar_credenciales_dev(usuario: str, clave: str) -> bool:
    u_hash = hashlib.sha256(usuario.strip().encode("utf-8")).hexdigest()
    p_hash = hashlib.sha256(clave.encode("utf-8")).hexdigest()
    return hmac.compare_digest(u_hash, DEV_USER_HASH) and hmac.compare_digest(p_hash, DEV_PASS_HASH)


def render_login():
    col_cliente, col_dev = st.columns([1, 1.15], gap="large")

    with col_cliente:
        with st.container(key="card_login_cliente"):
            _card_titulo(
                "Acceso Cliente",
                "Consulta ciudadana de precios de la canasta básica por municipio.",
            )
            _render(
                f"""
                <div style="margin: 10px 0 14px 0;">
                  {_badge("Compra por presupuesto", "verde")}
                  {_badge("Comparador cara a cara", "navy")}
                  {_badge("Clustering K-Means", "ambar")}
                  {_badge("Predicción ML", "gris")}
                </div>
                <p style="font-size:0.92rem; color:#334155; line-height:1.55; margin-bottom:18px;">
                  Explora las sucursales más económicas de tu municipio, calcula tu ahorro anualizado,
                  compara dos municipios cara a cara, visualiza el panorama nacional y revisa proyecciones con Machine Learning.
                </p>
                """
            )
            if st.button("Entrar como Cliente", type="primary", use_container_width=True, key="btn_entrar_cliente"):
                st.session_state["rol"] = "cliente"
                st.rerun()

    with col_dev:
        with st.container(key="card_login_dev"):
            _card_titulo(
                "Acceso Desarrollador",
                "Inicia sesión para administrar SQLite, auditar limpieza ETL y revisar métricas de rendimiento.",
            )
            with st.form("form_login_dev", clear_on_submit=False):
                usuario = st.text_input(
                    "Usuario",
                    placeholder="Ingresa usuario de desarrollador",
                    autocomplete="username",
                    key="dev_login_user",
                )
                clave = st.text_input(
                    "Contraseña",
                    type="password",
                    placeholder="Ingresa contraseña",
                    autocomplete="current-password",
                    key="dev_login_pass",
                )
                enviar = st.form_submit_button(
                    "Iniciar sesión como Desarrollador",
                    type="primary",
                    use_container_width=True,
                )
                if enviar:
                    if verificar_credenciales_dev(usuario, clave):
                        st.session_state["rol"] = "desarrollador"
                        st.session_state["dev_usuario"] = usuario.strip()
                        st.rerun()
                    else:
                        st.error("Credenciales incorrectas. Verifica tu usuario y contraseña.")


def render_barra_sesion(rol: str):
    if rol == "cliente":
        c1, c2 = st.columns([4, 1])
        with c1:
            _render(
                '<div class="mp-context"><b>Modo Cliente</b>'
                '<span>· Consulta pública interactiva de canasta básica (herramientas técnicas ocultas).</span></div>'
            )
        with c2:
            if st.button("Volver al inicio", use_container_width=True, key="btn_salir_cliente"):
                st.session_state["rol"] = None
                st.rerun()
    else:
        usuario = st.session_state.get("dev_usuario", "dev")
        c1, c2 = st.columns([4, 1])
        with c1:
            _render(
                f'<div class="mp-context"><b>Modo Desarrollador</b> · Sesión activa: <b>{_esc(usuario)}</b>'
                f'<span>· Visualizador SQLite, consola analítica, auditoría EDA/ETL y benchmark de escalabilidad.</span></div>'
            )
        with c2:
            if st.button("Cerrar sesión", use_container_width=True, key="btn_salir_dev"):
                st.session_state["rol"] = None
                st.session_state.pop("dev_usuario", None)
                st.rerun()


@st.cache_data(show_spinner=False)
def _cargar_resumen_bd_dev(db_path: str, db_mtime: float) -> dict:
    size_bytes = Path(db_path).stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    with _conectar_ro(db_path) as con:
        existentes = {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        tablas_disp = [t for t in TABLAS_PERMITIDAS if t in existentes]
        conteos = {
            t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in tablas_disp
        }
        indices = pd.read_sql_query(
            "SELECT m.name AS indice, m.tbl_name AS tabla, "
            "COALESCE(s.stat, 'Pendiente ANALYZE') AS estadistica_analyze, "
            "m.sql AS definicion "
            "FROM sqlite_master m "
            "LEFT JOIN sqlite_stat1 s ON m.tbl_name = s.tbl AND m.name = s.idx "
            "WHERE m.type = 'index' AND m.name NOT LIKE 'sqlite_%' "
            "ORDER BY m.tbl_name ASC, m.name ASC",
            con,
        )
    return {
        "size_bytes": size_bytes,
        "size_mb": size_mb,
        "tablas_disp": tablas_disp,
        "conteos": conteos,
        "indices": indices,
    }


@st.cache_data(show_spinner=False)
def _consultar_explorador_tabla(db_path: str, db_mtime: float, tabla: str, filtro: str, limite: int) -> tuple:
    with _conectar_ro(db_path) as con:
        esquema = pd.read_sql_query(f"PRAGMA table_info({tabla})", con)
        esquema = esquema[["cid", "name", "type", "notnull", "pk"]].rename(
            columns={
                "cid": "#",
                "name": "Columna",
                "type": "Tipo",
                "notnull": "NOT NULL",
                "pk": "Llave Primaria",
            }
        )
        cols_texto = [
            r["Columna"]
            for _, r in esquema.iterrows()
            if "TEXT" in str(r["Tipo"]).upper() or "CHAR" in str(r["Tipo"]).upper()
        ]
        pks = esquema.loc[esquema["Llave Primaria"] == 1, "Columna"]
        order_clause = f"ORDER BY {pks.iloc[0]} DESC" if not pks.empty else ""
        txt_filtro = filtro.strip()
        if txt_filtro and cols_texto:
            if tabla == "precios_historicos" and re.match(r"^\d{4}(-\d{2})?(-\d{2})?$", txt_filtro):
                sql = f"SELECT * FROM {tabla} WHERE fecha LIKE ? {order_clause} LIMIT ?"
                df_tabla = pd.read_sql_query(sql, con, params=(f"{txt_filtro}%", int(limite)))
            else:
                patron = f"%{txt_filtro}%"
                where = " OR ".join(f"CAST({col} AS TEXT) LIKE ?" for col in cols_texto)
                params = [patron] * len(cols_texto) + [int(limite)]
                sql = f"SELECT * FROM {tabla} WHERE {where} {order_clause} LIMIT ?"
                df_tabla = pd.read_sql_query(sql, con, params=params)
        else:
            df_tabla = pd.read_sql_query(
                f"SELECT * FROM {tabla} {order_clause} LIMIT ?",
                con,
                params=(int(limite),),
            )
    return esquema, df_tabla


def _leer_crudo(archivo_bytes: bytes, nombre_archivo: str) -> pd.DataFrame:
    nombre = nombre_archivo.lower().strip()
    if nombre.endswith(".csv"):
        for cod in ("utf-8", "latin-1"):
            try:
                return pd.read_csv(io.BytesIO(archivo_bytes), encoding=cod)
            except UnicodeDecodeError:
                continue
        raise ValueError("No se pudo decodificar el archivo CSV en UTF-8 ni Latin-1.")
    if nombre.endswith(".json"):
        return pd.read_json(io.BytesIO(archivo_bytes))
    if nombre.endswith(".xlsx"):
        try:
            return pd.read_excel(io.BytesIO(archivo_bytes))
        except ImportError as exc:
            raise ValueError("Para leer archivos .xlsx instala openpyxl o utiliza formato .csv.") from exc
    raise ValueError(f"Formato no soportado: {nombre_archivo}")


def _auditar_etl(archivo_bytes: bytes, nombre_archivo: str, db_path: str) -> dict:
    from motor_busqueda import (
        CLAVES_DEDUP,
        COLUMNAS_TEXTO,
        _limpiar_espacios_serie,
        _normalizar_serie_texto,
    )

    df_crudo = _leer_crudo(archivo_bytes, nombre_archivo)
    total_crudo = len(df_crudo)

    nulos_crudo = pd.DataFrame(
        {
            "Columna": df_crudo.columns,
            "Tipo": [str(t) for t in df_crudo.dtypes],
            "Valores nulos": [int(df_crudo[c].isna().sum()) for c in df_crudo.columns],
            "% Nulos": [round(float(df_crudo[c].isna().mean() * 100), 2) if total_crudo else 0.0 for c in df_crudo.columns],
            "Valores únicos": [int(df_crudo[c].nunique(dropna=True)) for c in df_crudo.columns],
        }
    )

    df_trabajo = df_crudo.copy()
    df_trabajo.columns = [str(c).replace("\ufeff", "").strip().lower() for c in df_trabajo.columns]

    faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in df_trabajo.columns]
    if faltantes:
        raise ValueError(f"Faltan columnas requeridas: {faltantes}")

    precios_num = pd.to_numeric(df_trabajo["precio"], errors="coerce").astype(float)
    mask_precio_ok = precios_num.notna() & (precios_num > 0) & (precios_num <= PRECIO_MAX)
    descartados_precio = int((~mask_precio_ok).sum())
    df_trabajo = df_trabajo.loc[mask_precio_ok].copy()
    df_trabajo["precio"] = precios_num.loc[mask_precio_ok]

    fechas_dt = pd.to_datetime(df_trabajo["fecha"], errors="coerce", dayfirst=True, format="mixed")
    mask_fecha_ok = fechas_dt.notna()
    descartados_fecha = int((~mask_fecha_ok).sum())
    df_trabajo = df_trabajo.loc[mask_fecha_ok].copy()
    df_trabajo["fecha"] = fechas_dt.loc[mask_fecha_ok].dt.strftime("%Y-%m-%d")

    normalizaciones = 0
    for col in COLUMNAS_TEXTO:
        originales = df_trabajo[col].fillna("").astype(str)
        norm = _normalizar_serie_texto(originales)
        normalizaciones += int((originales != norm).sum())
        df_trabajo[col] = norm

    if "fecha_registro" not in df_trabajo.columns:
        df_trabajo["fecha_registro"] = df_trabajo["fecha"]
    else:
        df_trabajo["fecha_registro"] = df_trabajo["fecha_registro"].fillna(df_trabajo["fecha"]).astype(str)

    for col, valor in (("sucursal", "SUCURSAL GENERAL"), ("domicilio", "SIN DOMICILIO")):
        if col not in df_trabajo.columns:
            df_trabajo[col] = valor
        else:
            df_trabajo[col] = _limpiar_espacios_serie(df_trabajo[col], valor)

    if "formato" in df_trabajo.columns:
        df_trabajo["formato"] = _limpiar_espacios_serie(df_trabajo["formato"], "")

    antes_dedup = len(df_trabajo)
    df_limpio = df_trabajo.drop_duplicates(subset=CLAVES_DEDUP, keep="first").reset_index(drop=True)
    duplicados_internos = int(antes_dedup - len(df_limpio))

    ya_en_bd = 0
    nuevos_estimados = len(df_limpio)
    if Path(db_path).exists() and not df_limpio.empty:
        fechas_unicas = sorted(df_limpio["fecha"].unique().tolist())
        with _conectar_ro(db_path) as con:
            claves_bd = set()
            for i in range(0, len(fechas_unicas), 500):
                lote = fechas_unicas[i : i + 500]
                placeholders = ",".join("?" for _ in lote)
                filas = con.execute(
                    f"""
                    SELECT UPPER(s.entidad), UPPER(s.municipio), UPPER(c.nombre), ph.fecha
                    FROM precios_historicos ph
                    JOIN sucursales s ON ph.id_sucursal = s.id_sucursal
                    JOIN cadenas c ON s.id_cadena = c.id_cadena
                    WHERE ph.fecha IN ({placeholders})
                    """,
                    lote,
                ).fetchall()
                claves_bd.update(filas)
        if claves_bd:
            claves_csv = list(
                zip(
                    df_limpio["entidad"].str.upper(),
                    df_limpio["municipio"].str.upper(),
                    df_limpio["cadena"].str.upper(),
                    df_limpio["fecha"],
                )
            )
            ya_en_bd = sum(1 for k in claves_csv if k in claves_bd)
            nuevos_estimados = len(df_limpio) - ya_en_bd

    return {
        "df_crudo": df_crudo,
        "df_limpio": df_limpio,
        "nulos_crudo": nulos_crudo,
        "total_crudo": total_crudo,
        "descartados_precio": descartados_precio,
        "descartados_fecha": descartados_fecha,
        "duplicados_internos": duplicados_internos,
        "normalizaciones": normalizaciones,
        "validos": len(df_limpio),
        "ya_en_bd": ya_en_bd,
        "nuevos_estimados": nuevos_estimados,
    }


def _grafica_sql_auto(df: pd.DataFrame):
    if df.empty or len(df.columns) < 2:
        return None
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat_cols = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
    if not num_cols:
        return None

    y_col = num_cols[-1]
    x_col = cat_cols[0] if cat_cols else df.columns[0]
    d = df.head(20).copy()
    etiquetas = d[x_col].astype(str).str.slice(0, 22).tolist()
    valores = pd.to_numeric(d[y_col], errors="coerce").fillna(0.0).to_numpy(dtype=float)

    fig = Figure(figsize=(9.5, 3.6), facecolor="#FFFFFF")
    ax = fig.subplots()
    ax.set_facecolor("#FFFFFF")
    for b in ("top", "right"):
        ax.spines[b].set_visible(False)
    for b in ("left", "bottom"):
        ax.spines[b].set_color("#CBD5E1")
    ax.grid(axis="y", color="#E2E8F0", linewidth=1, zorder=0)
    ax.set_axisbelow(True)

    es_serie = any(k in x_col.lower() for k in ("anio", "año", "fecha", "mes"))
    x = np.arange(len(d))
    if es_serie and len(d) > 2:
        ax.plot(x, valores, color="#1E3A5F", marker="o", linewidth=2.2, zorder=3)
        ax.fill_between(x, valores, float(np.min(valores)) * 0.96, color="#1E3A5F", alpha=0.12)
    else:
        ax.bar(x, valores, width=0.58, color="#1E3A5F", zorder=3)

    tope = float(np.max(valores)) if len(valores) else 1.0
    for xi, val in zip(x, valores):
        ax.text(xi, val + tope * 0.02, f"{val:,.2f}", ha="center", va="bottom", fontsize=7.5, color="#0F172A")

    ax.set_xticks(x)
    ax.set_xticklabels(
        etiquetas,
        rotation=35 if len(d) > 6 else 0,
        ha="right" if len(d) > 6 else "center",
        fontsize=8,
        color="#0F172A",
    )
    ax.set_ylim(0, tope * 1.18 if tope > 0 else 1.0)
    ax.set_ylabel(y_col, fontsize=8.5, color="#475569")
    fig.tight_layout()
    return fig


def _grafica_eda_etl(df_limpio: pd.DataFrame):
    fig = Figure(figsize=(10, 3.6), facecolor="#FFFFFF")
    ax1, ax2 = fig.subplots(1, 2)

    for ax in (ax1, ax2):
        ax.set_facecolor("#FFFFFF")
        for b in ("top", "right"):
            ax.spines[b].set_visible(False)
        for b in ("left", "bottom"):
            ax.spines[b].set_color("#CBD5E1")
        ax.grid(axis="y", color="#E2E8F0", linewidth=1, zorder=0)
        ax.set_axisbelow(True)

    precios = pd.to_numeric(df_limpio["precio"], errors="coerce").dropna()
    if not precios.empty:
        ax1.hist(precios, bins=25, color="#1E3A5F", edgecolor="#FFFFFF", zorder=3)
        med = float(precios.median())
        ax1.axvline(med, color="#0F766E", linestyle="--", linewidth=1.6, label=f"Mediana: \${med:,.2f}")
        ax1.legend(frameon=False, fontsize=8)
    ax1.set_title("Distribución de precios limpios ($ MXN)", fontsize=9.5, fontweight="bold", color="#0F172A")
    ax1.tick_params(labelsize=8, colors="#475569")

    anios = df_limpio["fecha"].astype(str).str.slice(0, 4).value_counts().sort_index()
    if not anios.empty:
        x = np.arange(len(anios))
        ax2.bar(x, anios.values, width=0.55, color="#334155", zorder=3)
        ax2.set_xticks(x)
        ax2.set_xticklabels(anios.index.tolist(), rotation=30, fontsize=8, color="#0F172A")
    ax2.set_title("Registros válidos por año", fontsize=9.5, fontweight="bold", color="#0F172A")
    ax2.tick_params(labelsize=8, colors="#475569")

    fig.tight_layout()
    return fig


def _grafica_benchmark_escalabilidad(tiempos_ms: list, etiquetas: list):
    fig = Figure(figsize=(9.5, 3.3), facecolor="#FFFFFF")
    ax = fig.subplots()
    ax.set_facecolor("#FFFFFF")
    for b in ("top", "right"):
        ax.spines[b].set_visible(False)
    for b in ("left", "bottom"):
        ax.spines[b].set_color("#CBD5E1")
    ax.grid(axis="x", color="#E2E8F0", linewidth=1, zorder=0)
    ax.set_axisbelow(True)

    y = np.arange(len(etiquetas))
    colores = ["#0F766E", "#1E3A5F", "#B45309", "#334155", "#64748B"][: len(etiquetas)]
    ax.barh(y, tiempos_ms, height=0.52, color=colores, zorder=3)
    xmax = max(tiempos_ms) * 1.25 if tiempos_ms and max(tiempos_ms) > 0 else 10.0
    ax.set_xlim(0, xmax)
    for yi, ms in zip(y, tiempos_ms):
        ax.text(ms + xmax * 0.015, yi, f"{ms:.2f} ms", va="center", ha="left", fontsize=8.5, fontweight="bold", color="#0F172A")

    ax.set_yticks(y)
    ax.set_yticklabels(etiquetas, fontsize=8.5, color="#0F172A")
    ax.invert_yaxis()
    ax.set_xlabel("Tiempo de ejecución real en este equipo (ms)", fontsize=8.5, color="#475569")
    fig.tight_layout()
    return fig


def _vista_visualizador_bd(db_path: str):
    if not Path(db_path).exists():
        st.error("No se encontró el archivo marketprice.db.")
        return

    db_mtime = Path(db_path).stat().st_mtime
    info_bd = _cargar_resumen_bd_dev(db_path, db_mtime)
    size_bytes = info_bd["size_bytes"]
    size_mb = info_bd["size_mb"]
    conteos = info_bd["conteos"]
    indices = info_bd["indices"]
    tablas_disp = info_bd["tablas_disp"]

    _render(
        f"""
        <div class="mp-kpi-grid">
          {_kpi("Tamaño SQLite", f"{size_mb:.2f} MB", f"{size_bytes:,} bytes en disco", "navy")}
          {_kpi("Precios históricos", f"{conteos.get('precios_historicos', 0):,}", "Tabla precios_historicos", "verde")}
          {_kpi("Sucursales", f"{conteos.get('sucursales', 0):,}", f"{conteos.get('cadenas', 0)} cadenas registradas", "ambar")}
          {_kpi("Índices activos", str(len(indices)), "Búsqueda binaria O(log n)", "navy")}
        </div>
        """
    )

    with st.container(key="card_db_explorer"):
        _card_titulo(
            "Explorador de Tablas (marketprice.db)",
            "Inspecciona registros reales, filtra por texto y revisa el esquema de tablas base y tablas resumen.",
        )
        c1, c2, c3 = st.columns([1.2, 1.8, 0.8])
        tabla = c1.selectbox("Tabla", tablas_disp, key="dev_tabla_sel")
        filtro = c2.text_input("Filtrar registros (texto)", placeholder="Ej. ECATEPEC, WALMART, 2026...", key="dev_tabla_filtro")
        limite = c3.selectbox("Filas a mostrar", [25, 50, 100, 250], index=1, key="dev_tabla_limite")

        esquema, df_tabla = _consultar_explorador_tabla(db_path, db_mtime, tabla, filtro, int(limite))

        col_b1, col_b2 = st.columns([3, 1.2])
        with col_b1:
            _render(
                f"<div style='margin-bottom:8px;'>"
                f"{_badge(f'Total en {tabla}: {conteos.get(tabla, 0):,} registros', 'navy')}"
                f"{_badge(f'Mostrando: {len(df_tabla)} filas', 'gris')}"
                f"</div>"
            )
        with col_b2:
            if size_mb <= 150.0:
                with open(db_path, "rb") as f_db:
                    db_bytes = f_db.read()
                st.download_button(
                    "Respaldar marketprice.db",
                    data=db_bytes,
                    file_name="marketprice_respaldo.db",
                    mime="application/x-sqlite3",
                    use_container_width=True,
                    key="btn_backup_db",
                )
        st.dataframe(df_tabla, width="stretch", hide_index=True)

    col_esq, col_idx = st.columns(2, gap="medium")
    with col_esq:
        with st.container(key="card_db_schema"):
            _card_titulo(f"Estructura de {tabla}", "Metadatos obtenidos mediante PRAGMA table_info.")
            st.dataframe(esquema, width="stretch", hide_index=True)
    with col_idx:
        with st.container(key="card_db_indexes"):
            _card_titulo("Índices y Estadísticas ANALYZE", "Índices compuestos registrados en sqlite_master y sqlite_stat1.")
            st.dataframe(indices, width="stretch", hide_index=True)

    with st.container(key="card_db_sql"):
        _card_titulo(
            "Consola SQL Analítica (Solo Lectura)",
            "Selecciona una consulta rápida o escribe tu propio SELECT; genera tabla y gráfica automática.",
        )
        preset_nombres = list(PRESETS_SQL.keys())
        cols_p = st.columns(len(preset_nombres))
        for idx_p, nombre_p in enumerate(preset_nombres):
            if cols_p[idx_p].button(nombre_p, use_container_width=True, key=f"btn_preset_sql_{idx_p}"):
                st.session_state["dev_sql_query"] = PRESETS_SQL[nombre_p]
                st.session_state["dev_sql_autorun"] = True

        if "dev_sql_query" not in st.session_state:
            st.session_state["dev_sql_query"] = PRESETS_SQL[preset_nombres[0]]

        sql_usuario = st.text_area("Consulta SQL (SELECT)", height=135, key="dev_sql_query")
        ejecutar_click = st.button("Ejecutar consulta", type="primary", key="btn_dev_sql")
        auto_run = st.session_state.pop("dev_sql_autorun", False)

        if ejecutar_click or auto_run:
            limpia = sql_usuario.strip().rstrip(";")
            tokens = set(re.findall(r"[A-Z_]+", limpia.upper()))
            if not (limpia.upper().startswith("SELECT") or limpia.upper().startswith("WITH")):
                st.error("Solo se permiten consultas de lectura que inicien con SELECT o WITH.")
            elif tokens & PALABRAS_PROHIBIDAS_SQL:
                st.error("Consulta bloqueada: contiene instrucciones de modificación o administración.")
            else:
                try:
                    t0 = time.perf_counter()
                    with _conectar_ro(db_path) as con:
                        res_sql = pd.read_sql_query(limpia, con)
                    ms = (time.perf_counter() - t0) * 1000
                    st.success(f"Consulta ejecutada en {ms:.2f} ms · {len(res_sql)} fila(s) devueltas.")
                    fig_sql = _grafica_sql_auto(res_sql)
                    if fig_sql is not None:
                        st.pyplot(fig_sql)
                    st.dataframe(res_sql, width="stretch", hide_index=True)
                except Exception as err:
                    st.error(f"Error en la consulta SQL: {err}")


def _vista_etl_limpieza(db_path: str, columnas_bd: dict):
    aviso = st.session_state.pop("dev_aviso_etl", None)
    if aviso:
        st.success(aviso)

    with st.container(key="card_dev_etl"):
        _card_titulo(
            "Pipeline ETL: Auditoría, Perfilado EDA y Carga en SQLite",
            "Sube un archivo CSV, JSON o XLSX para auditar su calidad estadística antes de insertarlo.",
        )
        _render(
            f"<div style='margin-bottom:8px;'>"
            f"{_badge('Columnas obligatorias: fecha, entidad, municipio, cadena, producto, precio', 'gris')}"
            f"{_badge(f'Rango válido: $0.01 – ${PRECIO_MAX:,.0f} MXN', 'navy')}"
            f"</div>"
        )
        archivo = st.file_uploader(
            "Selecciona archivo de precios (ej. marketprice_demo_2010_2015.csv)",
            type=["csv", "json", "xlsx"],
            key="dev_uploader_etl",
        )

        if archivo is None:
            st.info("Sube un archivo para ejecutar el diagnóstico de limpieza, perfilado EDA y vista previa.")
            return

        db_mtime = Path(db_path).stat().st_mtime if Path(db_path).exists() else 0.0
        cache_key = (archivo.name, archivo.size, db_mtime)
        if st.session_state.get("dev_etl_cache_key") != cache_key:
            try:
                with st.spinner("Auditando y normalizando registros..."):
                    st.session_state["dev_etl_cache_val"] = _auditar_etl(archivo.getvalue(), archivo.name, db_path)
                    st.session_state["dev_etl_cache_key"] = cache_key
                    st.session_state.pop("dev_etl_csv_bytes", None)
            except Exception as err:
                st.error(f"Error al procesar el archivo: {err}")
                return
        auditoria = st.session_state["dev_etl_cache_val"]

    descartados_totales = (
        auditoria["descartados_precio"]
        + auditoria["descartados_fecha"]
        + auditoria["duplicados_internos"]
    )
    _render(
        f"""
        <div class="mp-kpi-grid">
          {_kpi("Filas leídas", f"{auditoria['total_crudo']:,}", "Archivo original", "navy")}
          {_kpi("Normalizaciones", f"{auditoria['normalizaciones']:,}", "Mayúsculas, acentos y alias", "ambar")}
          {_kpi("Filas depuradas", f"{descartados_totales:,}", f"{auditoria['duplicados_internos']} duplicados internos", "rojo")}
          {_kpi("Listos para SQLite", f"{auditoria['nuevos_estimados']:,}", f"{auditoria['ya_en_bd']} ya existen en BD", "verde")}
        </div>
        """
    )

    with st.container(key="card_dev_etl_preview"):
        _card_titulo(
            "Comparativa de Limpieza, Perfilado EDA y Carga Idempotente",
            "Revisa la distribución estadística, descarga el CSV limpio o insértalos en marketprice.db.",
        )
        col_btn1, col_btn2 = st.columns([1.2, 1])
        with col_btn1:
            if st.button(
                "Guardar registros nuevos en marketprice.db",
                type="primary",
                use_container_width=True,
                disabled=auditoria["df_limpio"].empty,
                key="btn_dev_guardar_sqlite",
            ):
                try:
                    res = guardar_en_sqlite(
                        auditoria["df_limpio"].rename(columns=columnas_bd),
                        db_path,
                    )
                except Exception as err:
                    st.error(f"Error al insertar en SQLite: {err}")
                else:
                    st.cache_data.clear()
                    st.session_state.pop("dev_etl_cache_key", None)
                    st.session_state["dev_aviso_etl"] = (
                        f"Carga completada ({archivo.name}): {res['insertados']} registros nuevos insertados, "
                        f"{res['duplicados_omitidos']} duplicados omitidos y tablas resumen actualizadas."
                    )
                    st.rerun()
        with col_btn2:
            if "dev_etl_csv_bytes" not in st.session_state:
                st.session_state["dev_etl_csv_bytes"] = auditoria["df_limpio"].to_csv(index=False).encode("utf-8")
            csv_limpio = st.session_state["dev_etl_csv_bytes"]
            st.download_button(
                "Descargar dataset limpio (.csv)",
                data=csv_limpio,
                file_name=f"limpio_{Path(archivo.name).stem}.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_dev_descargar_csv",
            )

        sub_eda, sub_limpio, sub_crudo = st.tabs(
            ["Perfilado Exploratorio (EDA)", "Datos limpios (normalizados)", "Datos crudos (originales)"]
        )
        with sub_eda:
            if not auditoria["df_limpio"].empty:
                st.pyplot(_grafica_eda_etl(auditoria["df_limpio"]))
            st.markdown("**Diagnóstico de calidad y valores nulos del archivo original:**")
            st.dataframe(auditoria["nulos_crudo"], width="stretch", hide_index=True)
        with sub_limpio:
            st.dataframe(auditoria["df_limpio"].head(100), width="stretch", hide_index=True)
        with sub_crudo:
            st.dataframe(auditoria["df_crudo"].head(100), width="stretch", hide_index=True)


@st.cache_data(show_spinner=False)
def _ejecutar_benchmark_bd(db_path: str, db_mtime: float) -> dict:
    size_bytes = Path(db_path).stat().st_size
    size_mb = size_bytes / (1024 * 1024)

    with _conectar_ro(db_path) as con:
        total_reg = con.execute("SELECT COUNT(*) FROM precios_historicos").fetchone()[0]

        t0 = time.perf_counter()
        _ = pd.read_sql_query(
            "SELECT id_sucursal, COUNT(*) AS n, AVG(precio) AS prom FROM precios_historicos GROUP BY id_sucursal",
            con,
        )
        ms_agg_global = (time.perf_counter() - t0) * 1000

        t_join = time.perf_counter()
        _ = pd.read_sql_query(
            "SELECT c.nombre, AVG(ph.precio) FROM precios_historicos ph "
            "JOIN sucursales s ON ph.id_sucursal = s.id_sucursal "
            "JOIN cadenas c ON s.id_cadena = c.id_cadena GROUP BY c.nombre",
            con,
        )
        ms_join_3 = (time.perf_counter() - t_join) * 1000

    buscador = BuscadorLocal(db_path)
    t_kpi = time.perf_counter()
    _ = buscador.obtener_kpis_municipio("ESTADO DE MÉXICO", "ECATEPEC")
    ms_kpi_resumen = (time.perf_counter() - t_kpi) * 1000

    t1 = time.perf_counter()
    _ = buscador.sucursales_municipio("ESTADO DE MÉXICO", "ECATEPEC")
    ms_consulta_mun = (time.perf_counter() - t1) * 1000

    t2 = time.perf_counter()
    _ = buscador.obtener_serie_historica("ESTADO DE MÉXICO", "ECATEPEC")
    ms_serie_hist = (time.perf_counter() - t2) * 1000

    return {
        "size_bytes": size_bytes,
        "size_mb": size_mb,
        "total_reg": int(total_reg),
        "ms_kpi_resumen": ms_kpi_resumen,
        "ms_consulta_mun": ms_consulta_mun,
        "ms_serie_hist": ms_serie_hist,
        "ms_agg_global": ms_agg_global,
        "ms_join_3": ms_join_3,
    }


def _vista_diagnostico_escalabilidad(db_path: str):
    if not Path(db_path).exists():
        st.error("No se encontró marketprice.db.")
        return

    db_mtime = Path(db_path).stat().st_mtime
    b = _ejecutar_benchmark_bd(db_path, db_mtime)
    size_bytes = b["size_bytes"]
    size_mb = b["size_mb"]
    total_reg = b["total_reg"]

    bytes_por_fila = size_bytes / max(1, total_reg)
    filas_100mb = int((100 * 1024 * 1024) / bytes_por_fila)
    filas_1gb = int((1024 * 1024 * 1024) / bytes_por_fila)

    _render(
        f"""
        <div class="mp-kpi-grid">
          {_kpi("KPIs pre-agregados", f"{b['ms_kpi_resumen']:.2f} ms", "Tabla resumen_municipios", "verde")}
          {_kpi("Consulta municipal", f"{b['ms_consulta_mun']:.2f} ms", "Índice compuesto O(log n)", "navy")}
          {_kpi("Densidad en disco", f"{bytes_por_fila:.1f} B/fila", f"Total: {size_mb:.2f} MB ({total_reg:,} filas)", "ambar")}
          {_kpi("Umbral efectivo Spark", f"{filas_100mb:,}+", "Registros (~100 MB+)", "navy")}
        </div>
        """
    )

    with st.container(key="card_dev_bench_graf"):
        _card_titulo(
            "Benchmark de Consultas Reales en SQLite Indexado y Pre-agregado",
            "Tiempos medidos en vivo sobre tu archivo marketprice.db en modo de solo lectura.",
        )
        st.pyplot(
            _grafica_benchmark_escalabilidad(
                [
                    b["ms_kpi_resumen"],
                    b["ms_consulta_mun"],
                    b["ms_serie_hist"],
                    b["ms_agg_global"],
                    b["ms_join_3"],
                ],
                [
                    "KPIs municipales (tabla resumen)",
                    "Ranking sucursales (índice compuesto)",
                    "Serie histórica semanal (municipio)",
                    f"Agregación global ({total_reg:,} filas)",
                    "JOIN 3 tablas (precios + sucursal + cadena)",
                ],
            )
        )

    with st.container(key="card_dev_spark_bench"):
        _card_titulo(
            "Criterio Técnico: SQLite + Pandas vs. Apache Spark",
            "Cálculo basado en el peso promedio real por registro de marketprice.db.",
        )
        tabla_esc = pd.DataFrame(
            [
                {
                    "Escenario": "Base actual (MarketPrice Pro)",
                    "Registros estimados": f"{total_reg:,}",
                    "Tamaño aproximado": f"{size_mb:.2f} MB",
                    "Motor recomendado": "SQLite indexado + Tablas resumen + Pandas",
                    "Justificación técnica": "Consultas en ~1 ms sin latencia de JVM ni clúster.",
                },
                {
                    "Escenario": "Punto de inflexión local (1 equipo)",
                    "Registros estimados": f"{filas_100mb:,} – 2,000,000",
                    "Tamaño aproximado": "100 MB – 250 MB",
                    "Motor recomendado": "PySpark Local / DuckDB",
                    "Justificación técnica": "Empieza a convenir si se ejecutan agregaciones masivas repetitivas.",
                },
                {
                    "Escenario": "Big Data distribuido (Clúster)",
                    "Registros estimados": f"{filas_1gb:,}+",
                    "Tamaño aproximado": "1 GB o más",
                    "Motor recomendado": "Apache Spark (Clúster)",
                    "Justificación técnica": "Particionado distribuido en memoria supera la capacidad de un solo nodo.",
                },
            ]
        )
        st.dataframe(tabla_esc, width="stretch", hide_index=True)


def render_panel_desarrollador(db_path: str, columnas_bd: dict):
    tab_bd, tab_etl, tab_diag = st.tabs(
        [
            "Visualizador de Base de Datos",
            "ETL y Limpieza de Datos",
            "Diagnóstico & Escalabilidad",
        ]
    )
    with tab_bd:
        _vista_visualizador_bd(db_path)
    with tab_etl:
        _vista_etl_limpieza(db_path, columnas_bd)
    with tab_diag:
        _vista_diagnostico_escalabilidad(db_path)
