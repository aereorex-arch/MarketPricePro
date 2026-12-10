"""
MarketPrice Pro — Aplicacion Web Principal.
Incluye pantalla de inicio de sesion (Cliente / Desarrollador),
5 vistas analiticas para consulta ciudadana y el Panel de Desarrollador.
"""

import html as html_lib
from pathlib import Path

import matplotlib.dates as mdates
import numpy as np
import pandas as pd
import streamlit as st
from matplotlib.figure import Figure

try:
    import pydeck as pdk
    TIENE_PYDECK = True
except ImportError:
    TIENE_PYDECK = False

from motor_busqueda import (
    RUTA_DB,
    BuscadorLocal,
    analizar_municipio,
    predecir_precios_supervisado,
    recomendar_por_presupuesto,
)
from panel_desarrollador import (
    render_barra_sesion,
    render_login,
    render_panel_desarrollador,
)

st.set_page_config(
    page_title="MarketPrice Pro · Monitor de Canasta Básica",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DB_PATH = str(RUTA_DB)
COLUMNAS_BD = {"cadena": "nombre_cadena", "producto": "nombre_producto"}

COORDS_ESTADOS = {
    "AGUASCALIENTES": (21.88, -102.29),
    "BAJA CALIFORNIA": (30.84, -115.28),
    "BAJA CALIFORNIA SUR": (26.04, -111.67),
    "CAMPECHE": (19.83, -90.53),
    "CHIAPAS": (16.75, -93.12),
    "CHIHUAHUA": (28.63, -106.07),
    "CIUDAD DE MÉXICO": (19.43, -99.13),
    "COAHUILA": (27.06, -101.71),
    "COLIMA": (19.24, -103.72),
    "DURANGO": (24.03, -104.66),
    "ESTADO DE MÉXICO": (19.35, -99.63),
    "GUANAJUATO": (21.02, -101.26),
    "GUERRERO": (17.44, -99.55),
    "HIDALGO": (20.09, -98.76),
    "JALISCO": (20.66, -103.35),
    "MICHOACÁN": (19.57, -101.71),
    "MORELOS": (18.68, -99.10),
    "NAYARIT": (21.75, -104.85),
    "NUEVO LEÓN": (25.59, -99.99),
    "OAXACA": (17.07, -96.73),
    "PUEBLA": (19.04, -98.21),
    "QUERÉTARO": (20.59, -100.39),
    "QUINTANA ROO": (19.18, -88.48),
    "SAN LUIS POTOSÍ": (22.16, -100.99),
    "SINALOA": (25.17, -107.48),
    "SONORA": (29.30, -110.33),
    "TABASCO": (17.84, -92.62),
    "TAMAULIPAS": (24.27, -98.84),
    "TLAXCALA": (19.31, -98.24),
    "VERACRUZ": (19.17, -96.13),
    "YUCATÁN": (20.71, -89.09),
    "ZACATECAS": (22.77, -102.58),
}

ESTILOS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
  --fondo: #F8FAFC;
  --superficie: #FFFFFF;
  --borde: #E2E8F0;
  --borde-fuerte: #CBD5E1;
  --texto: #0F172A;
  --texto-suave: #475569;
  --texto-tenue: #64748B;
  --navy: #1E3A5F;
  --navy-oscuro: #0F172A;
  --verde: #0F766E;
  --verde-fondo: #F0FDFA;
  --verde-borde: #99F6E4;
  --ambar: #B45309;
  --ambar-fondo: #FFFBEB;
  --ambar-borde: #FDE68A;
  --rojo: #B91C1C;
  --rojo-fondo: #FEF2F2;
  --rojo-borde: #FECACA;
}

html, body, [class*="stApp"] {
  font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
  background-color: var(--fondo);
  color: var(--texto);
}

#MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
[data-testid="stSidebar"] { display: none; }

.block-container {
  max-width: 1320px;
  padding: 1.4rem 1.8rem 3rem 1.8rem;
}

.mp-hero {
  background: linear-gradient(135deg, #0F172A 0%, #1E3A5F 100%);
  border-radius: 16px;
  padding: 24px 30px;
  color: #FFFFFF;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 18px;
  box-shadow: 0 10px 26px rgba(15, 23, 42, 0.14);
}
.mp-hero-eyebrow {
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #93C5FD;
  margin-bottom: 4px;
}
.mp-hero-title {
  font-size: 1.65rem;
  font-weight: 800;
  letter-spacing: -0.025em;
  margin: 0 0 4px 0;
  color: #FFFFFF;
}
.mp-hero-sub {
  font-size: 0.90rem;
  color: #CBD5E1;
  margin: 0;
}
.mp-pills { display: flex; gap: 10px; flex-wrap: wrap; }
.mp-pill {
  background: rgba(255, 255, 255, 0.10);
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 10px;
  padding: 8px 14px;
  text-align: right;
}
.mp-pill-label {
  font-size: 0.67rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: #CBD5E1;
}
.mp-pill-val {
  font-size: 1.05rem;
  font-weight: 800;
  color: #FFFFFF;
}

div[class*="st-key-card_"] {
  background: var(--superficie);
  border: 1px solid var(--borde);
  border-radius: 14px;
  padding: 18px 20px 20px 20px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  margin-bottom: 14px;
}

.mp-card {
  background: var(--superficie);
  border: 1px solid var(--borde);
  border-radius: 14px;
  padding: 16px 18px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}
.mp-kpi-accent-navy  { border-top: 4px solid var(--navy); }
.mp-kpi-accent-verde { border-top: 4px solid var(--verde); }
.mp-kpi-accent-ambar { border-top: 4px solid var(--ambar); }
.mp-kpi-accent-rojo  { border-top: 4px solid var(--rojo); }

.mp-card-title {
  font-size: 1.02rem;
  font-weight: 700;
  color: var(--texto);
  margin: 0 0 3px 0;
}
.mp-card-sub {
  font-size: 0.83rem;
  color: var(--texto-tenue);
  margin: 0 0 12px 0;
}

.mp-kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}
@media (max-width: 920px) { .mp-kpi-grid { grid-template-columns: repeat(2, 1fr); } }
.mp-kpi-label {
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--texto-tenue);
}
.mp-kpi-value {
  font-size: 1.50rem;
  font-weight: 800;
  letter-spacing: -0.02em;
  margin: 5px 0 3px 0;
  color: var(--texto);
}
.mp-kpi-sub {
  font-size: 0.80rem;
  color: var(--texto-suave);
}

.mp-badge {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.73rem;
  font-weight: 700;
  margin-right: 6px;
}
.mp-badge-verde { background: var(--verde-fondo); color: var(--verde); border: 1px solid var(--verde-borde); }
.mp-badge-ambar { background: var(--ambar-fondo); color: var(--ambar); border: 1px solid var(--ambar-borde); }
.mp-badge-rojo  { background: var(--rojo-fondo);  color: var(--rojo);  border: 1px solid var(--rojo-borde); }
.mp-badge-navy  { background: #EFF6FF; color: var(--navy); border: 1px solid #BFDBFE; }
.mp-badge-gris  { background: #F1F5F9; color: #334155; border: 1px solid var(--borde); }

.mp-banner-ok, .mp-banner-warn {
  border-radius: 14px;
  padding: 18px 20px;
  margin-bottom: 14px;
}
.mp-banner-ok   { background: var(--verde-fondo); border: 1px solid var(--verde-borde); }
.mp-banner-warn { background: var(--ambar-fondo); border: 1px solid var(--ambar-borde); }
.mp-banner-head {
  font-size: 0.74rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  margin-bottom: 4px;
}
.mp-banner-ok .mp-banner-head   { color: var(--verde); }
.mp-banner-warn .mp-banner-head { color: var(--ambar); }
.mp-banner-main {
  font-size: 1.25rem;
  font-weight: 800;
  color: var(--texto);
  margin-bottom: 4px;
}
.mp-banner-desc {
  font-size: 0.88rem;
  color: var(--texto-suave);
}

.mp-context {
  background: var(--superficie);
  border: 1px solid var(--borde);
  border-left: 4px solid var(--navy);
  border-radius: 10px;
  padding: 10px 16px;
  margin-bottom: 14px;
  font-size: 0.87rem;
  color: var(--texto);
}
.mp-context span { color: var(--texto-suave); margin-left: 6px; }

.mp-tip-list { margin: 8px 0 0 0; padding: 0; list-style: none; }
.mp-tip-list li {
  padding: 8px 12px;
  border-radius: 9px;
  background: #F8FAFC;
  border: 1px solid var(--borde);
  border-left: 3px solid var(--navy);
  margin-bottom: 8px;
  font-size: 0.87rem;
  color: var(--texto-suave);
}

.stTabs [data-baseweb="tab-list"] {
  gap: 8px;
  background: var(--superficie);
  padding: 6px;
  border-radius: 12px;
  border: 1px solid var(--borde);
  margin-bottom: 16px;
}
.stTabs [data-baseweb="tab"] {
  border-radius: 9px;
  padding: 8px 16px;
  font-weight: 600;
  font-size: 0.87rem;
  color: var(--texto-suave);
}
.stTabs [aria-selected="true"] {
  background: var(--navy) !important;
  color: #FFFFFF !important;
}

div[data-testid="stButton"] > button[kind="primary"] {
  background-color: var(--navy);
  border-color: var(--navy);
  font-weight: 700;
  border-radius: 9px;
}
div[data-testid="stButton"] > button[kind="primary"]:hover {
  background-color: #0F172A;
  border-color: #0F172A;
}

div[data-testid="stDataFrame"] {
  border: 1px solid var(--borde);
  border-radius: 12px;
  overflow: hidden;
}
</style>
"""


def _esc(valor) -> str:
    return html_lib.escape("" if valor is None else str(valor))


def render(contenido: str):
    lineas = [linea.strip() for linea in contenido.strip().splitlines() if linea.strip()]
    st.markdown("\n".join(lineas).replace("$", "&#36;"), unsafe_allow_html=True)


def badge(texto: str, tono: str = "gris") -> str:
    return f'<span class="mp-badge mp-badge-{tono}">{_esc(texto)}</span>'


def card_titulo(titulo: str, subtitulo: str = ""):
    sub_html = f'<div class="mp-card-sub">{_esc(subtitulo)}</div>' if subtitulo else ""
    render(f'<div class="mp-card-title">{_esc(titulo)}</div>{sub_html}')


def kpi(etiqueta: str, valor: str, sub: str = "", tono: str = "navy") -> str:
    return (
        f'<div class="mp-card mp-kpi-accent-{tono}">'
        f'<div class="mp-kpi-label">{_esc(etiqueta)}</div>'
        f'<div class="mp-kpi-value">{_esc(valor)}</div>'
        f'<div class="mp-kpi-sub">{sub}</div></div>'
    )


def _db_mtime() -> float:
    p = Path(DB_PATH)
    return p.stat().st_mtime if p.exists() else 0.0


def _motor() -> BuscadorLocal:
    return BuscadorLocal(DB_PATH)


@st.cache_data(show_spinner=False)
def resumen_catalogo(db_mtime: float) -> dict:
    return _motor().obtener_resumen_general()


@st.cache_data(show_spinner=False)
def estados(db_mtime: float) -> list:
    return _motor().listar_entidades()


@st.cache_data(show_spinner=False)
def municipios(db_mtime: float, entidad: str) -> list:
    return _motor().listar_municipios(entidad)


@st.cache_data(show_spinner=False)
def kpis_municipio(db_mtime: float, entidad: str, municipio: str) -> dict:
    return _motor().obtener_kpis_municipio(entidad, municipio)


@st.cache_data(show_spinner=False)
def sucursales(db_mtime: float, entidad: str, municipio: str) -> pd.DataFrame:
    return _motor().sucursales_municipio(entidad, municipio)


@st.cache_data(show_spinner=False)
def analisis(db_mtime: float, entidad: str, municipio: str) -> pd.DataFrame:
    return analizar_municipio(sucursales(db_mtime, entidad, municipio))


@st.cache_data(show_spinner=False)
def serie_historica(db_mtime: float, entidad: str, municipio: str) -> pd.DataFrame:
    return _motor().obtener_serie_historica(entidad, municipio)


@st.cache_data(show_spinner=False)
def panorama_nacional(db_mtime: float) -> pd.DataFrame:
    return _motor().resumen_nacional_estados()


@st.cache_data(show_spinner=False)
def prediccion(db_mtime: float, entidad: str, municipio: str, semanas: int) -> dict:
    return predecir_precios_supervisado(serie_historica(db_mtime, entidad, municipio), semanas=semanas)


def selector_ubicacion(prefijo: str, label_e: str = "Estado", label_m: str = "Municipio", idx_e: int = 0, idx_m: int = 0):
    mtime = _db_mtime()
    lista_e = estados(mtime)
    if not lista_e:
        return None, None
    c1, c2 = st.columns(2)
    ent = c1.selectbox(label_e, lista_e, index=min(idx_e, len(lista_e) - 1), key=f"{prefijo}_e")
    lista_m = municipios(mtime, ent)
    mun = c2.selectbox(label_m, lista_m, index=min(idx_m, max(0, len(lista_m) - 1)), key=f"{prefijo}_m")
    return ent, mun


def _estilo_ejes(ax, grid_eje: str = "y"):
    ax.set_facecolor("#FFFFFF")
    for borde in ("top", "right"):
        ax.spines[borde].set_visible(False)
    for borde in ("left", "bottom"):
        ax.spines[borde].set_color("#CBD5E1")
    ax.grid(axis=grid_eje, color="#E2E8F0", linewidth=1, zorder=0)
    ax.set_axisbelow(True)


def grafica_barras_tiendas(df: pd.DataFrame, presupuesto: float = None):
    d = df.sort_values("precio", ascending=True).reset_index(drop=True)
    colores_seg = {"Económica": "#0F766E", "Media": "#1E3A5F", "Alta": "#B91C1C"}
    colores = [colores_seg.get(s, "#1E3A5F") for s in d["segmento"]]

    fig = Figure(figsize=(8.6, 3.8), facecolor="#FFFFFF")
    ax = fig.subplots()
    _estilo_ejes(ax, "y")

    x = np.arange(len(d))
    etiquetas = [
        f"{str(c).title()[:18]}\n{str(dom)[:18]}"
        for c, dom in zip(d["cadena"], d["domicilio"])
    ]
    ax.bar(x, d["precio"], width=0.55, color=colores, zorder=3)

    tope = max(float(d["precio"].max()), float(presupuesto or 0)) * 1.18
    for xi, precio in zip(x, d["precio"]):
        ax.text(xi, precio + tope * 0.015, f"\${precio:,.0f}", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#0F172A")

    if presupuesto is not None:
        ax.axhline(presupuesto, color="#0F172A", linestyle="--", linewidth=1.6, zorder=4)
        ax.text(
            len(d) - 0.5,
            presupuesto + tope * 0.015,
            f"Presupuesto: \${presupuesto:,.0f}",
            ha="right",
            va="bottom",
            fontsize=8,
            fontweight="bold",
            color="#0F172A",
        )

    ax.set_xticks(x)
    ax.set_xticklabels(etiquetas, fontsize=7.6, color="#0F172A", rotation=22 if len(d) > 6 else 0, ha="right" if len(d) > 6 else "center")
    ax.set_ylim(0, tope)
    ax.set_ylabel("Precio canasta ($ MXN)", fontsize=8.5, color="#475569")
    fig.tight_layout()
    return fig


def grafica_dispersion_zscore(df: pd.DataFrame):
    fig = Figure(figsize=(8.6, 3.5), facecolor="#FFFFFF")
    ax = fig.subplots()
    _estilo_ejes(ax, "both")

    colores_seg = {"Económica": "#0F766E", "Media": "#1E3A5F", "Alta": "#B91C1C"}
    for seg in ("Económica", "Media", "Alta"):
        sub = df[df["segmento"] == seg]
        if not sub.empty:
            ax.scatter(
                sub["precio"],
                sub["z_score"],
                s=75,
                color=colores_seg[seg],
                label=f"Segmento {seg}",
                zorder=4,
                edgecolors="#FFFFFF",
                linewidth=1,
            )

    anomalias = df[df["es_anomalia"]]
    if not anomalias.empty:
        ax.scatter(
            anomalias["precio"],
            anomalias["z_score"],
            s=170,
            facecolors="none",
            edgecolors="#B45309",
            linewidth=1.8,
            label="Anomalía (|Z| > 1.5)",
            zorder=5,
        )

    ax.axhline(1.5, color="#B45309", linestyle="--", linewidth=1.2, alpha=0.8)
    ax.axhline(-1.5, color="#B45309", linestyle="--", linewidth=1.2, alpha=0.8)
    ax.axhline(0, color="#94A3B8", linestyle=":", linewidth=1.1)
    ax.set_xlabel("Precio canasta ($ MXN)", fontsize=8.5, color="#475569")
    ax.set_ylabel("Z-Score", fontsize=8.5, color="#475569")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout()
    return fig


def grafica_comparador_municipios(m1: str, k1: dict, m2: str, k2: dict):
    categorias = ["Más barata", "Promedio", "Más cara"]
    v1 = [k1["min_precio"], k1["promedio"], k1["max_precio"]]
    v2 = [k2["min_precio"], k2["promedio"], k2["max_precio"]]

    fig = Figure(figsize=(8.6, 3.5), facecolor="#FFFFFF")
    ax = fig.subplots()
    _estilo_ejes(ax, "y")

    x = np.arange(len(categorias))
    ancho = 0.34
    ax.bar(x - ancho / 2, v1, width=ancho, color="#1E3A5F", label=m1.title(), zorder=3)
    ax.bar(x + ancho / 2, v2, width=ancho, color="#0F766E", label=m2.title(), zorder=3)

    tope = max(v1 + v2) * 1.18
    for xi, a, b in zip(x, v1, v2):
        ax.text(xi - ancho / 2, a + tope * 0.015, f"\${a:,.0f}", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#0F172A")
        ax.text(xi + ancho / 2, b + tope * 0.015, f"\${b:,.0f}", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#0F172A")

    ax.set_xticks(x)
    ax.set_xticklabels(categorias, fontsize=9, fontweight="bold", color="#0F172A")
    ax.set_ylim(0, tope)
    ax.set_ylabel("Precio canasta ($ MXN)", fontsize=8.5, color="#475569")
    ax.legend(frameon=False, fontsize=8.5)
    fig.tight_layout()
    return fig


def grafica_ranking_estados(df_nac: pd.DataFrame):
    d = df_nac.sort_values("precio_promedio", ascending=True).reset_index(drop=True)
    prom_nac = float(d["precio_promedio"].mean())
    colores = ["#0F766E" if p <= prom_nac else "#B45309" for p in d["precio_promedio"]]

    fig = Figure(figsize=(8.4, max(4.5, len(d) * 0.25)), facecolor="#FFFFFF")
    ax = fig.subplots()
    _estilo_ejes(ax, "x")

    y = np.arange(len(d))
    ax.barh(y, d["precio_promedio"], height=0.62, color=colores, zorder=3)
    ax.axvline(prom_nac, color="#0F172A", linestyle="--", linewidth=1.5, zorder=4)

    xmax = float(d["precio_promedio"].max()) * 1.16
    for yi, p in zip(y, d["precio_promedio"]):
        ax.text(p + xmax * 0.01, yi, f"\${p:,.0f}", va="center", ha="left", fontsize=7.6, color="#0F172A")

    ax.set_yticks(y)
    ax.set_yticklabels([e.title() for e in d["entidad"]], fontsize=8, color="#0F172A")
    ax.invert_yaxis()
    ax.set_xlim(0, xmax)
    ax.set_xlabel(f"Precio promedio ($ MXN) · Promedio nacional: \${prom_nac:,.2f}", fontsize=8.5, color="#475569")
    fig.tight_layout()
    return fig


def grafica_serie_pronostico(res_pred: dict):
    h = res_pred["df_hist"].tail(60)
    f = res_pred["df_futuro"]

    fig = Figure(figsize=(9.6, 3.8), facecolor="#FFFFFF")
    ax = fig.subplots()
    _estilo_ejes(ax, "y")

    ax.fill_between(h["fecha"], h["precio_min"], h["precio_max"], color="#1E3A5F", alpha=0.10, label="Rango mín–máx semanal")
    ax.plot(h["fecha"], h["precio_promedio"], color="#0F172A", linewidth=2, label="Promedio semanal real", zorder=3)
    ax.plot(h["fecha"], h["pred_rf"], color="#0F766E", linewidth=1.4, linestyle=":", label="Ajuste Random Forest", zorder=3)

    if not f.empty:
        ax.plot(f["fecha"], f["pred_rf"], color="#0F766E", marker="o", markersize=4.5, linewidth=2.2, label="Pronóstico Random Forest", zorder=4)
        ax.plot(f["fecha"], f["pred_lineal"], color="#B45309", linestyle="--", linewidth=1.8, label="Tendencia Lineal", zorder=4)

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=25, labelsize=8, colors="#475569")
    ax.tick_params(axis="y", labelsize=8.5, colors="#475569")
    ax.set_ylabel("Precio canasta ($ MXN)", fontsize=8.5, color="#475569")
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    fig.tight_layout()
    return fig


def vista_presupuesto():
    mtime = _db_mtime()
    with st.container(key="card_pres_filtros"):
        card_titulo("Configura tu ubicación y presupuesto", "Encuentra la sucursal más barata y cuánto te sobra o falta.")
        c1, c2 = st.columns([2.2, 1])
        with c1:
            ent, mun = selector_ubicacion("pres", idx_e=10, idx_m=15)
        with c2:
            presupuesto = st.number_input("Tu presupuesto ($ MXN)", min_value=50.0, max_value=20000.0, value=1000.0, step=50.0)

    if not ent or not mun:
        st.warning("No hay entidades o municipios disponibles.")
        return

    df_mun = analisis(mtime, ent, mun)
    if df_mun.empty:
        st.info(f"No se encontraron sucursales con datos recientes en {mun.title()}, {ent.title()}.")
        return

    rec = recomendar_por_presupuesto(df_mun, presupuesto)
    mejor = rec["mejor_opcion"]
    kpis = kpis_municipio(mtime, ent, mun)
    ahorro_anual = (kpis["max_precio"] - mejor["precio"]) * 52

    if rec["alcanza"]:
        render(
            f"""
            <div class="mp-banner-ok">
              <div class="mp-banner-head">Presupuesto viable · Mejor opción encontrada</div>
              <div class="mp-banner-main">Compra en {_esc(mejor['cadena'].title())} por &#36;{mejor['precio']:,.2f} MXN</div>
              <div class="mp-banner-desc">
                Dirección: <b>{_esc(mejor['domicilio'])}</b> · Te sobran <b>&#36;{mejor['diferencia']:,.2f} MXN</b>
                ({100 - mejor['porcentaje_uso']:.1f}% de margen libre).
              </div>
            </div>
            """
        )
    else:
        render(
            f"""
            <div class="mp-banner-warn">
              <div class="mp-banner-head">Presupuesto insuficiente para cubrir la canasta completa</div>
              <div class="mp-banner-main">Te faltan &#36;{abs(mejor['diferencia']):,.2f} MXN para {_esc(mejor['cadena'].title())}</div>
              <div class="mp-banner-desc">
                La opción más económica en {mun.title()} cuesta <b>&#36;{mejor['precio']:,.2f} MXN</b>
                en <b>{_esc(mejor['domicilio'])}</b>.
              </div>
            </div>
            """
        )

    render(
        f"""
        <div class="mp-kpi-grid">
          {kpi("Mejor precio", f"${mejor['precio']:,.2f}", f"{mejor['cadena'].title()}", "verde")}
          {kpi("Saldo / Faltante", f"${mejor['diferencia']:+,.2f}", f"Uso del {mejor['porcentaje_uso']:.1f}% del presupuesto", "navy" if rec["alcanza"] else "ambar")}
          {kpi("Promedio municipal", f"${kpis['promedio']:,.2f}", f"{kpis['total_sucursales']} sucursales activas", "navy")}
          {kpi("Ahorro anual estimado", f"${ahorro_anual:,.0f}", "1 compra semanal vs. tienda más cara", "verde")}
        </div>
        """
    )

    col_izq, col_der = st.columns([1.35, 1], gap="medium")
    with col_izq:
        with st.container(key="card_pres_grafica"):
            card_titulo("Comparativa por sucursal vs. tu presupuesto", "La línea punteada marca tu límite de gasto.")
            st.pyplot(grafica_barras_tiendas(rec["tabla_completa"], presupuesto))

    with col_der:
        with st.container(key="card_pres_consejos"):
            card_titulo("Recomendaciones personalizadas", "Insights generados a partir de precios reales y Z-Score.")
            items = "".join(f"<li>{_esc(tip)}</li>" for tip in rec["recomendaciones"])
            render(f'<ul class="mp-tip-list">{items}</ul>')

    with st.container(key="card_pres_tabla"):
        card_titulo("Todas las sucursales ordenadas por precio", "Incluye estado frente a tu presupuesto y segmento K-Means.")
        tabla = rec["tabla_completa"][["cadena", "domicilio", "precio", "diferencia", "porcentaje_uso", "segmento", "viabilidad"]].copy()
        tabla["cadena"] = tabla["cadena"].str.title()
        tabla["precio"] = tabla["precio"].map(lambda v: f"${v:,.2f}")
        tabla["diferencia"] = tabla["diferencia"].map(lambda v: f"${v:+,.2f}")
        tabla["porcentaje_uso"] = tabla["porcentaje_uso"].map(lambda v: f"{v:.1f}%")
        tabla.columns = ["Cadena", "Domicilio", "Precio Canasta", "Saldo / Faltante", "% Presupuesto", "Segmento", "Estado"]
        st.dataframe(tabla, width="stretch", hide_index=True)


def vista_analisis_municipal():
    mtime = _db_mtime()
    with st.container(key="card_mun_filtros"):
        card_titulo("Selecciona un municipio para auditar sus precios", "Evaluación estadística mediante Z-Score y agrupación K-Means.")
        ent, mun = selector_ubicacion("mun", idx_e=10, idx_m=15)

    if not ent or not mun:
        return

    df_mun = analisis(mtime, ent, mun)
    if df_mun.empty:
        st.info(f"Sin datos recientes para {mun.title()}, {ent.title()}.")
        return

    kpis = kpis_municipio(mtime, ent, mun)
    n_anom = int(df_mun["es_anomalia"].sum())

    render(
        f"""
        <div class="mp-kpi-grid">
          {kpi("Más barata", f"${kpis['min_precio']:,.2f}", kpis["min_cadena"].title(), "verde")}
          {kpi("Más cara", f"${kpis['max_precio']:,.2f}", kpis["max_cadena"].title(), "rojo")}
          {kpi("Brecha de precios", f"${kpis['diferencia']:,.2f}", f"Promedio: ${kpis['promedio']:,.2f}", "ambar")}
          {kpi("Anomalías (|Z| > 1.5)", str(n_anom), f"De {kpis['total_sucursales']} sucursales evaluadas", "navy")}
        </div>
        """
    )

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with st.container(key="card_mun_barras"):
            card_titulo("Precios por sucursal y segmento K-Means", "Verde: Económica · Azul: Media · Rojo: Alta.")
            st.pyplot(grafica_barras_tiendas(df_mun))
    with c2:
        with st.container(key="card_mun_zscore"):
            card_titulo("Detección de precios atípicos (Z-Score)", "Los puntos fuera de ±1.5 desviaciones se marcan como anomalía.")
            st.pyplot(grafica_dispersion_zscore(df_mun))

    with st.container(key="card_mun_tabla"):
        card_titulo("Detalle estadístico de sucursales", "Ordenado de menor a mayor precio de canasta básica.")
        t = df_mun.sort_values("precio", ascending=True)[["cadena", "domicilio", "precio", "z_score", "segmento", "es_anomalia"]].copy()
        t["cadena"] = t["cadena"].str.title()
        t["precio"] = t["precio"].map(lambda v: f"${v:,.2f}")
        t["z_score"] = t["z_score"].map(lambda v: f"{v:+.2f}")
        t["es_anomalia"] = t["es_anomalia"].map(lambda a: "Atípico" if a else "Normal")
        t.columns = ["Cadena", "Domicilio", "Precio Canasta", "Z-Score", "Segmento K-Means", "Diagnóstico"]
        st.dataframe(t, width="stretch", hide_index=True)


def vista_comparador():
    mtime = _db_mtime()
    with st.container(key="card_cmp_filtros"):
        card_titulo("Comparador cara a cara entre dos municipios", "Contrasta el costo de la canasta básica entre dos ubicaciones.")
        col1, col2 = st.columns(2, gap="large")
        with col1:
            render(badge("Municipio A", "navy"))
            e1, m1 = selector_ubicacion("cmp_a", "Estado A", "Municipio A", idx_e=10, idx_m=15)
        with col2:
            render(badge("Municipio B", "verde"))
            e2, m2 = selector_ubicacion("cmp_b", "Estado B", "Municipio B", idx_e=6, idx_m=2)

    if not (e1 and m1 and e2 and m2):
        return

    df1, df2 = analisis(mtime, e1, m1), analisis(mtime, e2, m2)
    if df1.empty or df2.empty:
        st.info("Uno de los municipios seleccionados aún no tiene suficientes registros recientes.")
        return

    k1, k2 = kpis_municipio(mtime, e1, m1), kpis_municipio(mtime, e2, m2)
    diff_prom = abs(k1["promedio"] - k2["promedio"])
    mas_barato = m1 if k1["promedio"] <= k2["promedio"] else m2

    render(
        f"""
        <div class="mp-banner-ok">
          <div class="mp-banner-head">Resultado del comparativo</div>
          <div class="mp-banner-main">{_esc(mas_barato.title())} es &#36;{diff_prom:,.2f} MXN más económico en promedio</div>
          <div class="mp-banner-desc">
            Promedio en <b>{_esc(m1.title())}</b>: &#36;{k1['promedio']:,.2f} ·
            Promedio en <b>{_esc(m2.title())}</b>: &#36;{k2['promedio']:,.2f}.
          </div>
        </div>
        """
    )

    with st.container(key="card_cmp_graf"):
        card_titulo("Comparación directa de precios mínimo, promedio y máximo")
        st.pyplot(grafica_comparador_municipios(m1, k1, m2, k2))

    c1, c2 = st.columns(2, gap="medium")
    for col, ent, mun, df_m, k_m in ((c1, e1, m1, df1, k1), (c2, e2, m2, df2, k2)):
        with col:
            with st.container(key=f"card_cmp_det_{mun[:12]}_{ent[:6]}"):
                card_titulo(f"{mun.title()}, {ent.title()}", f"Mejor tienda: {k_m['min_cadena'].title()} (${k_m['min_precio']:,.2f})")
                sub = df_m.sort_values("precio")[["cadena", "domicilio", "precio", "segmento"]].copy()
                sub["cadena"] = sub["cadena"].str.title()
                sub["precio"] = sub["precio"].map(lambda v: f"${v:,.2f}")
                sub.columns = ["Cadena", "Domicilio", "Precio", "Segmento"]
                st.dataframe(sub, width="stretch", hide_index=True)


def vista_nacional():
    mtime = _db_mtime()
    df_nac = panorama_nacional(mtime)
    if df_nac.empty:
        st.info("No hay datos nacionales disponibles.")
        return

    df_nac = df_nac.copy()
    df_nac["lat"] = df_nac["entidad"].map(lambda e: COORDS_ESTADOS.get(e, (23.6, -102.5))[0])
    df_nac["lon"] = df_nac["entidad"].map(lambda e: COORDS_ESTADOS.get(e, (23.6, -102.5))[1])

    mas_barato = df_nac.iloc[0]
    mas_caro = df_nac.iloc[-1]
    prom_nac = float(df_nac["precio_promedio"].mean())

    render(
        f"""
        <div class="mp-kpi-grid">
          {kpi("Promedio nacional", f"${prom_nac:,.2f}", f"{len(df_nac)} estados monitoreados", "navy")}
          {kpi("Estado más barato", f"${mas_barato['precio_promedio']:,.2f}", mas_barato["entidad"].title(), "verde")}
          {kpi("Estado más caro", f"${mas_caro['precio_promedio']:,.2f}", mas_caro["entidad"].title(), "rojo")}
          {kpi("Cobertura total", f"{int(df_nac['sucursales'].sum()):,}", f"En {int(df_nac['municipios'].sum())} municipios", "ambar")}
        </div>
        """
    )

    c_mapa, c_rank = st.columns([1.05, 1.15], gap="medium")
    with c_mapa:
        with st.container(key="card_nac_mapa"):
            card_titulo("Mapa geográfico por estado", "El tamaño de cada punto representa el precio promedio de la canasta.")
            pmin, pmax = float(df_nac["precio_promedio"].min()), float(df_nac["precio_promedio"].max())
            escala = (df_nac["precio_promedio"] - pmin) / max(1.0, pmax - pmin)
            df_nac["radio"] = 22000 + escala * 38000
            df_nac["color"] = [
                [15, 118, 110, 200] if p <= prom_nac else [180, 83, 9, 200]
                for p in df_nac["precio_promedio"]
            ]
            df_nac["precio_fmt"] = df_nac["precio_promedio"].map(lambda v: f"${v:,.2f}")
            df_nac["entidad_title"] = df_nac["entidad"].str.title()

            if TIENE_PYDECK:
                capa = pdk.Layer(
                    "ScatterplotLayer",
                    data=df_nac,
                    get_position="[lon, lat]",
                    get_radius="radio",
                    get_fill_color="color",
                    pickable=True,
                )
                vista = pdk.ViewState(latitude=23.6, longitude=-102.3, zoom=4.1)
                st.pydeck_chart(
                    pdk.Deck(
                        layers=[capa],
                        initial_view_state=vista,
                        map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
                        tooltip={"text": "{entidad_title}\nPromedio: {precio_fmt}\nSucursales: {sucursales}"},
                    )
                )
            else:
                st.map(df_nac[["lat", "lon"]])

    with c_rank:
        with st.container(key="card_nac_ranking"):
            card_titulo("Ranking estatal de precios", "Verde: por debajo del promedio nacional · Ámbar: por encima.")
            st.pyplot(grafica_ranking_estados(df_nac))


def vista_tendencia():
    mtime = _db_mtime()
    with st.container(key="card_tend_filtros"):
        card_titulo("Evolución histórica y pronóstico con Machine Learning", "Modelos Random Forest y Regresión Lineal sobre series semanales.")
        c1, c2 = st.columns([2.2, 1])
        with c1:
            ent, mun = selector_ubicacion("tend", idx_e=10, idx_m=15)
        with c2:
            semanas = st.slider("Semanas a proyectar", min_value=2, max_value=12, value=4)

    if not ent or not mun:
        return

    hist = serie_historica(mtime, ent, mun)
    if len(hist) < 3:
        st.info("Se necesitan al menos 3 semanas de historial en este municipio para entrenar los modelos.")
        return

    res = prediccion(mtime, ent, mun, semanas)
    fut = res["df_futuro"]
    ultimo_real = float(res["df_hist"]["precio_promedio"].iloc[-1])
    proy_final = float(fut["pred_rf"].iloc[-1]) if not fut.empty else ultimo_real
    var_pct = ((proy_final - ultimo_real) / ultimo_real) * 100 if ultimo_real else 0.0

    tono_tend = "rojo" if res["tendencia"] == "Alcista" else "verde" if res["tendencia"] == "Bajista" else "navy"
    r2_txt = f"{res['r2_rf']:.3f}" if not np.isnan(res["r2_rf"]) else "N/D"
    mae_txt = f"${res['mae_rf']:,.2f}" if not np.isnan(res["mae_rf"]) else "N/D"

    render(
        f"""
        <div class="mp-kpi-grid">
          {kpi("Tendencia proyectada", res["tendencia"], f"Variación esperada: {var_pct:+.2f}%", tono_tend)}
          {kpi("Último promedio real", f"${ultimo_real:,.2f}", f"{len(hist)} semanas registradas", "navy")}
          {kpi(f"Pronóstico (+{semanas} sem)", f"${proy_final:,.2f}", "Modelo Random Forest", "verde")}
          {kpi("Precisión del modelo", f"R² {r2_txt}", f"Error medio (MAE): {mae_txt}", "ambar")}
        </div>
        """
    )

    with st.container(key="card_tend_graf"):
        card_titulo(f"Serie histórica y pronóstico en {mun.title()}, {ent.title()}")
        st.pyplot(grafica_serie_pronostico(res))

    if not fut.empty:
        with st.container(key="card_tend_tabla"):
            card_titulo("Valores proyectados por semana")
            t = fut.copy()
            t["fecha"] = pd.to_datetime(t["fecha"]).dt.strftime("%Y-%m-%d")
            t["pred_rf"] = t["pred_rf"].map(lambda v: f"${v:,.2f}")
            t["pred_lineal"] = t["pred_lineal"].map(lambda v: f"${v:,.2f}")
            t.columns = ["Fecha proyectada", "Pronóstico Random Forest", "Tendencia Lineal"]
            st.dataframe(t, width="stretch", hide_index=True)


def main():
    render(ESTILOS)

    if "rol" not in st.session_state:
        st.session_state["rol"] = None

    mtime = _db_mtime()
    cat = resumen_catalogo(mtime)
    total_precios = cat["total_precios"]
    total_estados = cat["total_entidades"]
    anio_min = cat["anio_min"]
    anio_max = cat["anio_max"]
    rol_actual = st.session_state["rol"]

    if rol_actual == "desarrollador":
        subtitulo_hero = "Panel de Desarrollador · Visualizador SQLite, auditoría ETL y análisis de escalabilidad."
    elif rol_actual == "cliente":
        subtitulo_hero = "Consulta ciudadana de precios · Encuentra dónde rinde más tu presupuesto."
    else:
        subtitulo_hero = "Inteligencia de precios de la canasta básica en México · Selecciona tu perfil de acceso."

    render(
        f"""
        <div class="mp-hero">
          <div>
            <div class="mp-hero-eyebrow">Inteligencia de Precios · Canasta Básica 24 Productos</div>
            <h1 class="mp-hero-title">MarketPrice Pro</h1>
            <p class="mp-hero-sub">{_esc(subtitulo_hero)}</p>
          </div>
          <div class="mp-pills">
            <div class="mp-pill"><div class="mp-pill-label">Registros SQLite</div><div class="mp-pill-val">{total_precios:,}</div></div>
            <div class="mp-pill"><div class="mp-pill-label">Cobertura</div><div class="mp-pill-val">{total_estados} Estados</div></div>
            <div class="mp-pill"><div class="mp-pill-label">Histórico</div><div class="mp-pill-val">{_esc(anio_min)} – {_esc(anio_max)}</div></div>
          </div>
        </div>
        """
    )

    if rol_actual is None:
        render_login()
        return

    render_barra_sesion(rol_actual)

    if rol_actual == "desarrollador":
        render_panel_desarrollador(DB_PATH, COLUMNAS_BD)
        return

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "Compra por Presupuesto",
            "Análisis Municipal & Clustering",
            "Comparador Cara a Cara",
            "Panorama Nacional",
            "Tendencia Histórica & Predicción",
        ]
    )

    with tab1:
        vista_presupuesto()
    with tab2:
        vista_analisis_municipal()
    with tab3:
        vista_comparador()
    with tab4:
        vista_nacional()
    with tab5:
        vista_tendencia()


if __name__ == "__main__":
    main()
