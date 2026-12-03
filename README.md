# GeoAmbiental (Plugin QGIS)

Plugin de QGIS orientado al **monitoreo ambiental y forestal**, implementado con **QGIS Processing** (PyQGIS) y preparación para **Google Earth Engine (GEE)**, compatible con **QGIS 3.28+ (Qt5)** y **QGIS 4.x (Qt6)**.

## Herramientas disponibles

### 1. Buffer múltiple (lista de distancias)
ID en Processing: `geoambiental:multidistancebuffer`

Genera múltiples zonas de amortiguamiento / influencia a partir de una lista personalizada de distancias (ejemplo: `15, 25, 30, 40, 50`) con interfaz y comportamiento equivalentes a la herramienta nativa **Buffer** de QGIS:

- **Capa de entrada**: puntos, líneas o polígonos (con soporte nativo para *"Solo objetos seleccionados"*).
- **Lista de distancias**: valores positivos separados por coma o punto y coma (ej. `15, 25, 30, 40, 50`).
- **Unidades de distancia**: Unidades de la capa, Metros, Kilómetros, Pies o Millas.
- **Tipo de resultado**: *Anillos concéntricos (sin traslape)* o *Buffers acumulados (completos)*.
- **Parámetros geométricos nativos**: Segmentos, Estilo de terminación, Estilo de unión y Límite de inglete.
- **Disolver resultado** y **Mantener resultados disjuntos separados (avanzado)**.

### 2. Instalar dependencias GEE
Acceso desde *Complementos → GeoAmbiental → Instalar dependencias GEE* o la barra de herramientas **GeoAmbiental**:

- Verifica las librerías definidas en `requirements.txt` y `utils/dependencies.py` (`earthengine-api`, `geopandas`, `shapely`, `pandas`, `numpy`, `matplotlib`, `openpyxl`, `requests`, `rasterio`).
- Si faltan paquetes, abre una consola de instalación integrada (`QProcess`) usando el Python de QGIS / `OSGeo4W.bat` sin bloquear la interfaz.

### 3. Autenticación GEE
Acceso desde *Complementos → GeoAmbiental → Autenticación GEE* o la barra de herramientas **GeoAmbiental**:

- Muestra el estado actual de conexión con Google Earth Engine.
- Permite guardar el correo Gmail y el **ID del proyecto de Google Cloud (GEE)** en `QgsSettings` (`geoambiental/gee_project`, `geoambiental/gee_email`).
- Ejecuta `ee.Authenticate()` + `ee.Initialize(project=...)` en segundo plano (`QgsTask`) sin congelar QGIS, y provee `utils.gee_init.ensure_gee_initialized()` para las futuras herramientas basadas en GEE.

### 4. Precipitación anual acumulada (CHIRPS)
ID en Processing: `geoambiental:chirpsannualprecipitation`

Calcula y exporta la precipitación acumulada anual (mm) desde `ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")` (banda `precipitation`):

- **Área de estudio**: capa vectorial poligonal o recuadro dibujado en el canvas de QGIS.
- **Año de análisis (texto)**: rango soportado `1981 - 2026` (ejemplo: `2025`).
- **Resolución espacial fija**: `5566 m` en descarga local GeoTIFF, Google Drive o Google Cloud Storage (GCS).
- **Simbología automática**: rampa de color YlGnBu (`#ffffcc` → `#253494`) al cargar el raster en QGIS.

### 5. Gestor de cuentas GEE (`ee_accounts.py` y `ui/gee_accounts_widget.py`)
Acceso desde *Complementos → GeoAmbiental → Gestor de cuentas GEE*:

- Añade cuentas mediante OAuth en navegador (`ee.Authenticate(auth_mode="localhost")`) haciendo respaldo y restauración del archivo global de credenciales del usuario para no sobrescribirlo.
- Almacena `refresh_token` cifrado en **`QgsAuthManager`** y solo metadatos (`alias`, `correo`, `proyecto`, `auth_config_id`, `fecha`) en JSON dentro del perfil de QGIS.
- Permite seleccionar cuenta activa (`QgsSettings`), editar proyecto Cloud, eliminar cuenta con confirmación y probar conexión (`ee.Number(1).getInfo()`) con reporte en `iface.messageBar()`.

### 6. Pedido masivo por teselas (`ee_tiling.py`, `ee_task_queue.py` y `ui/tiled_export_dialog.py`)
Acceso desde *Complementos → GeoAmbiental → Exportación Masiva (GEE) → Pedido masivo por teselas (GEE)*:

- Área de estudio desde capa vectorial en QGIS o límite nacional / departamentos del Perú usando el asset oficial `projects/gee-unas/assets/Departamento_Peru`.
- Colecciones **Sentinel-2 SR Harmonized** y **Landsat 8/9 C2 L2**, rango de fechas, umbral y máscara de nubes, reductor (mediana/promedio/mosaico), bandas e índices (`NDVI`, `NDWI`, `EVI`, `NBR`, `NDMI`), escala, CRS (`EPSG:32717/32718/32719/4326`) y destino (`Google Drive`, `GCS` o `Asset`).
- Vista previa de grilla temporal en QGIS + estimación de teselas, píxeles, tamaño y aviso de cuota.
- Cola escalonada en `QgsTask` con división equitativa automática de teselas entre todas las cuentas GEE guardadas (ej. 9 teselas entre 3 cuentas = 3 teselas por cuenta), límite de concurrencia por cuenta, reintentos, monitoreo en tabla (incluyendo cuenta asignada y EECU), persistencia JSON reanudable, reintento de fallidas y cancelación.

## Instalación en QGIS

Copia o crea un enlace simbólico de esta carpeta (`GeoAmbiental`) dentro de la carpeta de plugins de tu perfil de QGIS:

- **Windows**: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\GeoAmbiental` (o `QGIS4` para QGIS 4.x).

Luego reinicia QGIS, activa **GeoAmbiental** en *Complementos → Administrar e instalar complementos* y accede desde:
- El menú **Complementos → GeoAmbiental**
- La barra de herramientas **GeoAmbiental**
- La **Caja de herramientas de Procesos → GeoAmbiental → Análisis Espacial Ambiental**

## Pruebas automatizadas

```powershell
& "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" -m unittest discover -s tests -v
```

## Contacto y soporte

- **Correo**: nino@geomatica.pe
- **Teléfono / WhatsApp**: +51 995664488
- **Repositorio**: https://github.com/ninogeminipro-bot/GisAmbiental
