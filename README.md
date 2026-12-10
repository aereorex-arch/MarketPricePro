# MarketPrice Pro — Monitor Inteligente de Canasta Básica

Aplicación web de analítica de datos y monitoreo de precios de la canasta básica en México (~1.2 millones de registros históricos distribuidos en los 32 estados y sus municipios), desarrollada en Python con **Streamlit**, **SQLite3**, **Pandas**, **NumPy**, **Scikit-Learn** y **Matplotlib**.

---

## Estructura del Repositorio

- `.gitattributes`: Configuración de rastreo Git LFS para `marketprice.db`.
- `README.md`: Documentación técnica e instrucciones de ejecución.
- `MarketPricePro/`: Código fuente de la aplicación:
  - `.streamlit/config.toml`: Configuración de tema e interfaz de Streamlit.
  - `app_web.py`: Punto de entrada, interfaz web, vistas analíticas y control de sesión.
  - `motor_busqueda.py`: Motor SQL en modo solo lectura, modelos de aprendizaje supervisado, ETL y analítica estadística.
  - `optimizar_bd.py`: Script de indexación compuesta y pre-agregación en SQLite.
  - `panel_desarrollador.py`: Consola SQL segura, auditoría ETL y benchmarks de rendimiento.
  - `marketprice.db`: Base de datos SQLite (~184 MB, alojada mediante Git LFS).
  - `requirements.txt`: Dependencias de Python.

---

## Requisitos Previos

- **Python:** 3.10 o superior.
- **Git y Git LFS:** Obligatorio para descargar correctamente el archivo `marketprice.db` (~184 MB).

---

## Instalación y Ejecución

### 1. Clonar el repositorio y descargar la base de datos (Git LFS)
> **Importante:** Si se clona sin `git-lfs`, el archivo `marketprice.db` se descargará únicamente como un puntero de texto y la aplicación arrojará un error de base de datos corrupta o no encontrada.

    git lfs install
    git clone [https://github.com/aereorex-arch/MarketPricePro.git](https://github.com/aereorex-arch/MarketPricePro.git)
    cd MarketPricePro
    git lfs pull

### 2. Crear un entorno virtual e instalar dependencias
Accede a la carpeta del proyecto (`MarketPricePro/`) e instala las librerías requeridas:

    cd MarketPricePro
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
Desde la carpeta `MarketPricePro/` con el entorno virtual activo:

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
