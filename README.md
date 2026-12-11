# MarketPrice Pro — Monitor Inteligente de Canasta Básica

Aplicación web de analítica de datos y monitoreo de precios de la canasta básica en México (~1.2 millones de registros históricos distribuidos en los 32 estados y sus municipios), desarrollada en Python con **Streamlit**, **SQLite3**, **Pandas**, **NumPy**, **Scikit-Learn** y **Matplotlib**.

---

## Estructura del Repositorio

- `.streamlit/config.toml`: Configuración de tema e interfaz de Streamlit.
- `.gitattributes`: Configuración de rastreo Git LFS para `marketprice.db`.
- `app_web.py`: Punto de entrada, interfaz web, vistas analíticas y control de sesión.
- `motor_busqueda.py`: Motor SQL en modo solo lectura, modelos de aprendizaje supervisado, ETL y analítica estadística.
- `optimizar_bd.py`: Script de indexación compuesta y pre-agregación en SQLite.
- `panel_desarrollador.py`: Consola SQL segura, auditoría ETL y benchmarks de rendimiento.
- `marketprice.db`: Base de datos SQLite (~184 MB, alojada mediante Git LFS).
- `requirements.txt`: Dependencias de Python.
- `README.md`: Documentación técnica e instrucciones de ejecución.

---

## Requisitos Previos

- **Python:** 3.10 o superior.
- **Git y Git LFS:** Obligatorio para descargar correctamente el archivo `marketprice.db` (~184 MB).

---

## Instalación y Ejecución

### 1. Clonar el repositorio y descargar la base de datos (Git LFS)
> **Importante:** Si se clona sin `git-lfs`, el archivo `marketprice.db` se descargará únicamente como un puntero de texto y la aplicación arrojará un error de base de datos corrupta o no encontrada.

    git lfs install
    git clone https://github.com/aereorex-arch/MarketPricePro.git
    cd MarketPricePro
    git lfs pull

### 2. Crear un entorno virtual e instalar dependencias
En la raíz del proyecto, crea un entorno virtual e instala las librerías requeridas:

    python -m venv venv

    # En Linux / macOS:
    source venv/bin/activate

    # En Windows (PowerShell):
    # .\venv\Scripts\Activate.ps1

    pip install -r requirements.txt

*(Opcional: ejecuta `pip install pydeck` para habilitar la capa cartográfica 3D adicional).*

### 3. (Opcional) Verificar u optimizar índices de la base de datos
La base de datos incluida ya cuenta con tablas pre-agregadas e índices compuestos. Si deseas reconstruir los índices o ejecutar `ANALYZE` desde cero:

    python optimizar_bd.py

### 4. Ejecutar la aplicación web
Con el entorno virtual activo en la raíz del proyecto:

    streamlit run app_web.py

La aplicación se abrirá automáticamente en el navegador en `http://localhost:8501`.

---

## Guía de Uso y Roles del Sistema

Al iniciar `app_web.py`, el sistema presenta una pantalla de selección de perfil con dos modos de operación:

### 1. Modo Consulta Ciudadana (Cliente)
Acceso abierto sin contraseña diseñado para consumidores y analistas:
- **Explorador Municipal:** Selección jerárquica por Entidad Federativa y Municipio con KPIs instantáneos (precio mínimo, máximo, diferencial de ahorro, promedio municipal y conteo de sucursales).
- **Comparativa de Cadenas y Sucursales:** Ranking detallado de establecimientos comerciales con precios vigentes y estadísticas históricas (`min`, `max`, `promedio`, `muestras`).
- **Analítica Estadística y Detección de Anomalías:** Identificación de valores atípicos mediante puntaje Z (`UMBRAL_Z = 1.5`) dentro del rango validado de canasta básica ($350.00 – $2,500.00 MXN).
- **Predicción Supervisada y Recomendador:** Proyección de tendencia de precios mediante modelos de aprendizaje supervisado (`scikit-learn`) y sugerencia de puntos de compra según presupuesto.
- **Panorama Nacional:** Mapa y comparativa interestatal de precios promedio en las 32 entidades de la República Mexicana.

### 2. Panel de Desarrollador
Acceso restringido para auditoría técnica y administración de datos:
- **Credenciales de acceso:** Usuario `dev` / Contraseña `escom2026`
- **Visualizador SQLite:** Inspección segura de las tablas del esquema (`precios_historicos`, `sucursales`, `cadenas`, `productos`, `resumen_municipios`, `resumen_tiendas_municipio`, `resumen_nacional_estados`, `resumen_general_bd`).
- **Consola SQL Analítica:** Ejecución de consultas personalizadas con sanitización estricta (bloqueo de sentencias DDL/DML como `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `PRAGMA`) y consultas predefinidas.
- **Auditoría ETL / EDA:** Carga idempotente de nuevos lotes de datos con validación de esquema y limpieza.
- **Benchmark de Escalabilidad:** Medición de tiempos de respuesta en milisegundos comparando consultas directas contra tablas resumen pre-agregadas.

---

## Arquitectura Técnica y Optimización de Rendimiento

1. **Conexión en Modo Solo Lectura (`?mode=ro`):** `BuscadorLocal` (`motor_busqueda.py`) abre SQLite mediante URI de solo lectura con `PRAGMA mmap_size = 268435456` (256 MB de memoria mapeada) y `PRAGMA cache_size = -64000`, evitando bloqueos concurrentes en Streamlit.
2. **Índices Compuestos O(log n):** Índices sobre `(entidad, municipio, id_cadena)`, `(id_sucursal, fecha, precio)` y `(id_producto, id_sucursal, precio)`.
3. **Materialización de Tablas Resumen (`optimizar_bd.py`):** Pre-calcula mediante CTEs (`WITH ultimas`, `hist_suc`, `actuales`) las métricas agregadas por sucursal, municipio y estado, reduciendo consultas de ~1.2 millones de filas a lecturas de milisegundos.



---

## Resultados Clave y Documentación Académica

### Métricas del Sistema y Rendimiento
- **Cobertura histórica:** `1,215,410` registros (`192.34 MB` en SQLite) distribuidos en **30 entidades federativas** (sin registros de Colima ni Nayarit), **63 municipios**, **343 sucursales** y **14 cadenas comerciales**.
- **Latencia de consulta (`marketprice.db`):**
  - KPIs municipales (`resumen_municipios`): **~0.16 ms**
  - Ranking de sucursales (`resumen_tiendas_municipio`): **~0.12 ms**
  - Serie histórica semanal por municipio: **40 – 50 ms**
  - `JOIN` completo sobre 3 tablas (`1.21M` filas): **~268 ms**
- **Decisiones de arquitectura:**
  - **Pipeline ETL por lotes vs. Web Scraping:** Se ingieren archivos tabulares (`.csv`, `.json`, `.xlsx`) validados con llave compuesta `(id_producto, id_sucursal, fecha)`, descartando *web scraping* en tiempo real por la naturaleza heterogénea de los boletines PDF estáticos y para evitar dependencias externas.
  - **SQLite Optimizado vs. Apache Spark:** Para `192.34 MB`, la combinación de índices compuestos B-Tree, `ANALYZE`, `PRAGMA mmap_size = 256 MB` y `@st.cache_data` evita la sobrecarga de inicialización de JVM y responde en fracciones de milisegundo.

### Hallazgos Analíticos y Esfuerzo Salarial (2026)
- **Segmentación y anomalías:** Clasificación no supervisada con **K-Means** (`k=3`, `n_init=10`, `random_state=42`) en segmentos *Económica*, *Media* y *Alta*, combinada con detección de valores atípicos mediante **Z-Score** (`|Z| > 1.5`).
- **Caso de referencia (Ecatepec, Estado de México):** Brecha semanal de **$194.41 MXN** entre la opción más económica (**$748.50 MXN**, Bodega Aurrera, `Z = -1.566`) y la más costosa (**$942.91 MXN**, Chedraui), proyectando un ahorro potencial anualizado de hasta **$10,109.32 MXN**.
- **Contraste frente al Salario Mínimo 2026** (`$315.04 MXN/día` Zona General vs. `$440.87 MXN/día` Zona Libre de la Frontera Norte):

| Entidad / Municipio | Canasta Semanal Promedio | Salario Mínimo Diario | Días de Trabajo | % del Ingreso Mensual |
| :--- | :---: | :---: | :---: | :---: |
| **Aguascalientes** (Zona General) | $795.83 MXN | $315.04 MXN | 2.53 días | 33.2% |
| **Ecatepec de Morelos, Edo. Méx.** | $848.94 MXN | $315.04 MXN | 2.69 días | 35.4% |
| **Baja California** (ZLFN) | $829.05 MXN | $440.87 MXN | 1.88 días | 24.7% |
| **Ciudad de México** (Zona General) | $887.22 MXN | $315.04 MXN | 2.82 días | 37.0% |

### Documentación y Material de Exposición
- **Memoria Técnica del Proyecto:** [`MarketPrice Pro_Proyecto.pdf`](./MarketPrice%20Pro_Proyecto.pdf) — Documentación completa (ESCOM - IPN, Licenciatura en Ciencia de Datos, Grupo 4AM1).
- **Notebook Interactivo de Exposición:** [`Presentacion_MarketPrice_Pro.ipynb`](./Presentacion_MarketPrice_Pro.ipynb) — Ejecución en vivo de benchmarks, clustering K-Means, detección Z-Score y pronóstico ML.
