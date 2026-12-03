<div align="center">

<img src="assets/logo_geomatica_ambiental.jpg" alt="Geomática Ambiental" width="440" />

<h3>GeoAmbiental — Plugin SIG para QGIS</h3>
<p><em>Monitoreo ambiental, análisis forestal y procesamiento masivo en la nube con Google Earth Engine (GEE)</em></p>

<!-- Versiones de QGIS y Estado -->
<p>
  <img src="https://img.shields.io/badge/QGIS-3.28%2B%20(Qt5)-1472B8?style=for-the-badge&logo=qgis&logoColor=white" alt="QGIS 3.28+" />
  <img src="https://img.shields.io/badge/QGIS-4.x%20(Qt6)-37A592?style=for-the-badge&logo=qgis&logoColor=white" alt="QGIS 4.x" />
  <img src="https://img.shields.io/badge/Versión-0.4.0-6AB43E?style=for-the-badge" alt="Versión 0.4.0" />
  <img src="https://img.shields.io/badge/Licencia-MIT-1472B8?style=for-the-badge" alt="Licencia MIT" />
</p>

<!-- Librerías y Stack -->
<p>
  <img src="https://img.shields.io/badge/Python-3.10%20|%203.12-1472B8?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/PyQGIS-Processing%20%26%20AuthMgr-37A592?style=flat-square" alt="PyQGIS" />
  <img src="https://img.shields.io/badge/earthengine--api-%3E%3D0.1.380%2C%3C2.0-6AB43E?style=flat-square&logo=googleearth&logoColor=white" alt="earthengine-api" />
  <img src="https://img.shields.io/badge/geopandas-%3E%3D0.12%2C%3C2.0-1472B8?style=flat-square" alt="geopandas" />
  <img src="https://img.shields.io/badge/shapely-%3E%3D2.0%2C%3C3.0-37A592?style=flat-square" alt="shapely" />
  <img src="https://img.shields.io/badge/rasterio-%3E%3D1.3%2C%3C2.0-6AB43E?style=flat-square" alt="rasterio" />
  <img src="https://img.shields.io/badge/pandas-%3E%3D1.5%2C%3C3.0-1472B8?style=flat-square" alt="pandas" />
  <img src="https://img.shields.io/badge/numpy-%3E%3D1.23%2C%3C3.0-37A592?style=flat-square" alt="numpy" />
  <img src="https://img.shields.io/badge/matplotlib-%3E%3D3.6%2C%3C4.0-6AB43E?style=flat-square" alt="matplotlib" />
  <img src="https://img.shields.io/badge/openpyxl-%3E%3D3.1%2C%3C4.0-1472B8?style=flat-square" alt="openpyxl" />
  <img src="https://img.shields.io/badge/requests-%3E%3D2.28%2C%3C3.0-37A592?style=flat-square" alt="requests" />
</p>

<p>
  <a href="#compatibilidad-y-librerías">Compatibilidad</a> •
  <a href="#herramientas-incluidas">Herramientas</a> •
  <a href="#arquitectura-del-proyecto">Arquitectura</a> •
  <a href="#instalación-en-qgis">Instalación</a> •
  <a href="#pruebas-automatizadas">Pruebas</a> •
  <a href="#contacto-y-soporte">Contacto</a>
</p>

</div>

---

## Compatibilidad y librerías

| Componente | Versión / Requisito | Detalle |
| :--- | :--- | :--- |
| **QGIS Desktop** | `3.28` — `4.99` (`supportsQt6=True`) | Compatible con **QGIS 3.x (PyQt5)** y **QGIS 4.x (PyQt6)** vía capa `utils/qt_compat.py` |
| **Plataformas** | Windows · Linux · macOS | Rutas multiplataforma con `pathlib.Path` (sin comandos de shell) |
| **Núcleo GIS** | `PyQGIS`, `QgsProcessing`, `QgsAuthManager`, `GDAL/OGR` | Integrado en QGIS Processing y barra de herramientas nativa |
| **Google Earth Engine** | `earthengine-api >=0.1.380,<2.0` | Instalable desde el propio plugin (`Instalar dependencias GEE`) |
| **Stack geoespacial y tabular** | `geopandas`, `shapely >=2.0`, `rasterio >=1.3`, `pandas`, `numpy`, `matplotlib`, `openpyxl`, `requests` | Declarado en `requirements.txt` y `utils/dependencies.py` |
| **Internacionalización** | `QTranslator` + Qt Linguist (`.ts` / `.qm`) | Contextos `tr()` configurados y plantillas en `i18n/` |

---

## Herramientas incluidas

### 1. Buffer múltiple (lista de distancias)
> **ID en Processing**: `geoambiental:multidistancebuffer` · **Grupo**: *Análisis Espacial Ambiental*

Genera zonas de amortiguamiento e influencia a partir de una lista personalizada de distancias (ejemplo: `15, 25, 30, 40, 50`) con interfaz equivalente a la herramienta nativa **Buffer** de QGIS:

- **Capa de entrada**: puntos, líneas o polígonos (con soporte nativo para *"Solo objetos seleccionados"*).
- **Unidades**: Unidades de la capa, Metros, Kilómetros, Pies o Millas.
- **Tipo de resultado**: *Anillos concéntricos (sin traslape)* (`0 - 15`, `15 - 25`, ...) o *Buffers acumulados (completos)*.
- **Opciones geométricas nativas**: Segmentos, Estilo de terminación (*Redondo, Plano, Cuadrado*), Estilo de unión (*Redondo, Inglete, Bisel*) y Límite de inglete.
- **Disolver resultado** y **Mantener resultados disjuntos separados (avanzado)**.

---

### 2. Precipitación anual acumulada (CHIRPS)
> **ID en Processing**: `geoambiental:chirpsannualprecipitation` · **Grupo**: *Clima y Precipitación (GEE)*

Calcula y exporta la precipitación acumulada anual (`mm`) desde `ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")` (banda `precipitation`):

- **Área de estudio**: capa vectorial poligonal o recuadro dibujado en el canvas de QGIS.
- **Año de análisis (texto)**: rango soportado **`1981 - 2026`** (ejemplo: `2025`, cubriendo `01-01` al `12-31` completos).
- **Resolución espacial de exportación**: fija en **`5566 m`** tanto en descarga directa GeoTIFF (o grilla adaptativa con `gdal:merge`) como en Google Drive / GCS.
- **Simbología y estadísticas**: registra mínimo, máximo, promedio y desviación estándar en el log, y aplica automáticamente la rampa YlGnBu (`#ffffcc` → `#253494`).
- **Fuente oficial**: Funk et al. (2015), *Scientific Data* 2, 150066 — DOI `10.1038/sdata.2015.66`.

---

### 3. Pedido masivo por teselas (GEE)
> **Menú**: *Complementos → GeoAmbiental → Exportación Masiva (GEE) → Pedido masivo por teselas (GEE)*

Diseñado para descargas masivas regionales o nacionales (p. ej. todo el Perú) sin congelar QGIS:

- **Área de estudio**: capa vectorial en QGIS, **límite nacional del Perú** o **subconjunto de departamentos** cargados desde `projects/gee-unas/assets/Departamento_Peru`.
- **Colecciones e índices**: **Sentinel-2 SR Harmonized** (`QA60` + `SCL`) y **Landsat 8/9 C2 L2** (`QA_PIXEL`), rango de fechas, umbral/máscara de nubes, reductor (*Mediana, Promedio, Mosaico*), bandas ópticas e índices (`NDVI`, `NDWI`, `EVI`, `NBR`, `NDMI`), escala, CRS (`EPSG:32717 / 32718 / 32719 / 4326`) y destino (*Google Drive, GCS o Earth Engine Asset*).
- **Vista previa y estimación**: genera la capa temporal `"Grilla_Teselas_GEE"` en QGIS y estima número de teselas, píxeles, tamaño en MB y alerta de cuota mensual.
- **Distribución multi-cuenta y monitoreo en `QgsTask`**: divide automáticamente las teselas entre todas las cuentas GEE guardadas (ej. 9 teselas entre 3 cuentas = 3 por cuenta), controla concurrencia y reintentos transitorios, muestra estado/progreso/`EECU` en vivo, guarda registro JSON reanudable y permite reintentar solo fallidas o cancelar.

---

### 4. Gestor de cuentas GEE
> **Menú**: *Complementos → GeoAmbiental → Gestor de cuentas GEE*

- Selector `QComboBox` con alias, correo y proyecto Cloud, persistiendo la última cuenta activa en `QgsSettings`.
- **Añadir cuenta**: autentica en el navegador (`ee.Authenticate(auth_mode="localhost")`) respaldando y restaurando intacto el archivo global `~/.config/earthengine/credentials`.
- **Almacenamiento cifrado**: guarda `refresh_token` cifrado en **`QgsAuthManager`** y solo metadatos en `<perfil QGIS>/geoambiental/gee_accounts.json`.
- **Operaciones**: editar proyecto, eliminar cuenta (con confirmación), probar conexión (`ee.Number(1).getInfo()`) con aviso en `iface.messageBar()`, e inspección dinámica de constantes `ee.oauth` y diagnóstico claro de errores.

---

### 5. Instalar dependencias GEE y Autenticación rápida
- **Instalar dependencias GEE**: verifica `requirements.txt` e instala paquetes faltantes mediante `QProcess` dentro del perfil activo de QGIS.
- **Autenticación GEE**: diálogo rápido de respaldo para configuración de cuenta y proyecto Cloud.

---

## Arquitectura del proyecto

```text
GeoAmbiental/
├── __init__.py                         # Punto de entrada classFactory(iface)
├── geo_ambiental_plugin.py             # Menú, barra de herramientas, QTranslator y Processing
├── metadata.txt                        # Metadatos oficiales (QGIS 3.28 - 4.99, supportsQt6=True)
├── LICENSE                             # Licencia MIT (compatible con GNU GPLv2+)
├── icon.png                            # Ícono principal 128x128 para el Administrador de complementos
├── requirements.txt                    # Dependencias externas para GEE
├── ee_accounts.py                      # Gestor cifrado de cuentas GEE (QgsAuthManager)
├── ee_tiling.py                        # Grilla, límite Perú/departamentos, estimación y export GEE
├── ee_task_queue.py                    # Cola concurrente multi-cuenta, JSON y monitoreo QgsTask
├── gui/
│   ├── install_deps_dialog.py          # Instalador gráfico de dependencias Python en QGIS
│   └── gee_auth_dialog.py              # Diálogo clásico de autenticación GEE
├── ui/
│   ├── gee_accounts_widget.py          # Widget reutilizable y diálogo del Gestor de cuentas GEE
│   └── tiled_export_dialog.py          # Interfaz completa de Pedido masivo por teselas
├── processing/
│   ├── provider.py                     # Proveedor GeoAmbiental en QGIS Processing
│   └── algorithms/
│       ├── multi_distance_buffer.py    # Buffer múltiple por lista de distancias
│       └── chirps_annual_precipitation.py # Precipitación anual CHIRPS (5566 m)
├── utils/
│   ├── aoi_builder.py                  # Construcción de AOI (capa poligonal o recuadro canvas)
│   ├── dependencies.py                 # Verificación centralizada de librerías
│   ├── gee_init.py                     # Inicialización segura de GEE en segundo plano
│   ├── gee_raster_export.py            # Descarga local / grilla / nube de rasters GEE
│   └── qt_compat.py                    # Capa de compatibilidad PyQt5 / PyQt6
├── i18n/                               # Plantillas Qt Linguist (.ts) y guía de compilación (.qm)
├── icons/                              # Íconos vectoriales SVG
├── assets/                             # Logotipo corporativo
├── scripts/
│   └── build_zip.py                    # Generador del paquete ZIP limpio para plugins.qgis.org
└── tests/                              # Pruebas estáticas y unitarias PyQGIS
```

---

## Instalación en QGIS

1. **Desde paquete ZIP** (generado con `python scripts/build_zip.py` en `dist/GeoAmbiental-0.4.0.zip`):
   En QGIS ir a *Complementos → Administrar e instalar complementos → Instalar desde ZIP*.
2. **Instalación manual / desarrollo**:
   Copiar o enlazar la carpeta `GeoAmbiental` en el directorio de plugins de tu perfil:
   - **Windows**: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\GeoAmbiental` (o `QGIS4` en QGIS 4.x).
   - **Linux**: `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/GeoAmbiental`.
   - **macOS**: `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/GeoAmbiental`.

---

## Pruebas automatizadas

```powershell
# Validación estática (metadatos, licencia, contratos Processing, compatibilidad Qt5/Qt6)
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" tests\test_static.py

# Pruebas unitarias PyQGIS
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" tests\test_multi_distance_buffer.py
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" tests\test_gee_tools.py
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" tests\test_chirps_precipitation.py
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" tests\test_accounts_and_tiling.py
```

---

## Contacto y soporte

- **Correo**: nino@geomatica.pe
- **Teléfono / WhatsApp**: +51 995664488
- **Repositorio**: https://github.com/ninogeminipro-bot/GisAmbiental
- **Reportar incidencias**: https://github.com/ninogeminipro-bot/GisAmbiental/issues
