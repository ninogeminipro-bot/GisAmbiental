<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1">
<context>
    <name>AnnualCHIRPSPrecipitationAlgorithm</name>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="125"/>
        <source>Precipitación anual acumulada (CHIRPS)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="129"/>
        <source>Clima y Precipitación (GEE)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="146"/>
        <source>Calcula y exporta la precipitación acumulada anual (en milímetros) para un año específico dentro del rango 1981 - 2026, a una resolución espacial de 5566 m, a partir de un polígono vectorial o un recuadro dibujado en el canvas.

PARÁMETROS DE ENTRADA:
• Opción 1 (Capa vectorial de polígono): recorta la precipitación según la geometría del polígono.
• Opción 2 (Recuadro en el canvas): define el área de estudio mediante una extensión rectangular.
• Año de análisis (texto): escriba el año entero entre 1981 y 2026 (ejemplo: 2025).
• Resolución espacial de exportación: fija en 5566 m (resolución nominal de CHIRPS).

FUENTE OFICIAL Y DESCRIPCIÓN DE RESUMEN:
• Variable GEE: ee.ImageCollection(&quot;UCSB-CHG/CHIRPS/DAILY&quot;) — banda &quot;precipitation&quot; (mm/día).
• Conjunto de datos: CHIRPS Daily: Climate Hazards Group InfraRed Precipitation with Station Data (Version 2.0 Final).
• Proveedor: UCSB / CHG (Climate Hazards Center, University of California, Santa Barbara).
• Resumen: CHIRPS es un registro cuasi-global de precipitación (50°S–50°N) con más de 30 años de datos continuos desde 1981. Combina imágenes satelitales infrarrojas de resolución espacial de 0.05° (~5566 m) con observaciones de estaciones meteorológicas in-situ para generar series temporales reticuladas orientadas al monitoreo climático, hidrológico, ambiental, forestal y de sequías.
• Cita oficial: Funk, C., Peterson, P., Landsfeld, M., Pedreros, D., Verdin, J., Shukla, S., Husak, G., Rowland, J., Harrison, L., Hoell, A., &amp; Michaelsen, J. (2015). &quot;The climate hazards infrared precipitation with stations—a new environmental record for monitoring extremes&quot;. Scientific Data, 2, 150066. DOI: 10.1038/sdata.2015.66.
• Catálogo oficial GEE: https://developers.google.com/earth-engine/datasets/catalog/UCSB-CHG_CHIRPS_DAILY</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="172"/>
        <source>Opción 1: Capa vectorial de polígono (área de estudio)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="181"/>
        <source>Opción 2: Recuadro en el canvas (extensión)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="189"/>
        <source>Año de análisis (rango 1981 - 2026)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="197"/>
        <source>Sistema de referencia de coordenadas (CRS) de salida</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="205"/>
        <source>Método de exportación</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="214"/>
        <source>Carpeta en Google Drive (solo si exporta a Drive)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="225"/>
        <source>Nombre del Bucket GCS (solo si exporta a GCS)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/chirps_annual_precipitation.py" line="235"/>
        <source>Precipitación acumulada anual (GeoTIFF 5566 m)</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>GEEAccountsWidget</name>
    <message>
        <location filename="../ui/gee_accounts_widget.py" line="158"/>
        <source>Cuenta GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/gee_accounts_widget.py" line="162"/>
        <source>Cuenta GEE:</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/gee_accounts_widget.py" line="170"/>
        <source>Añadir cuenta</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/gee_accounts_widget.py" line="171"/>
        <source>Editar proyecto</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/gee_accounts_widget.py" line="172"/>
        <source>Eliminar cuenta</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/gee_accounts_widget.py" line="173"/>
        <source>Probar conexión</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>GEEAuthDialog</name>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="93"/>
        <source>GeoAmbiental — Autenticación GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="117"/>
        <source>Configuración de Cuenta</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="125"/>
        <source>Correo GMAIL:</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="130"/>
        <source>Ej: usuario@gmail.com</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="136"/>
        <source>ID del proyecto GEE:</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="141"/>
        <source>Ej: mi-proyecto-12345</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="240"/>
        <source>Autenticar con Google y verificar conexión</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="159"/>
        <source>Guardar configuración</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="160"/>
        <source>Cerrar</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="226"/>
        <source>Re-autenticar con otra cuenta de Google</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="263"/>
        <source>Guardado</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="263"/>
        <source>Configuración guardada exitosamente.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="286"/>
        <source>Dependencia faltante</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="286"/>
        <source>No se encontró el módulo 'earthengine-api'. Ejecuta primero 'Instalar dependencias GEE' en el menú de GeoAmbiental.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="298"/>
        <source>Atención</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="298"/>
        <source>Debes ingresar un ID de Proyecto GEE (Google Cloud Project) válido para continuar. Si no tienes uno, créalo en Google Cloud Console.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="308"/>
        <source>Autenticando Google Earth Engine</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="322"/>
        <source>Éxito</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="322"/>
        <source>Autenticación con Google Earth Engine completada correctamente.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="337"/>
        <source>Fallo en Autenticación</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/gee_auth_dialog.py" line="337"/>
        <source>La autenticación falló:

{msg}</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>GeoAmbientalPlugin</name>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="78"/>
        <source>GeoAmbiental</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="82"/>
        <source>Análisis Espacial Ambiental</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="85"/>
        <source>Clima y Precipitación (GEE)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="88"/>
        <source>Exportación Masiva (GEE)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="96"/>
        <source>Buffer múltiple (lista de distancias)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="101"/>
        <source>Genera buffers múltiples a partir de una lista de distancias (ej. 15, 25, 30, 40, 50)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="111"/>
        <source>Precipitación anual acumulada (CHIRPS)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="116"/>
        <source>Calcula y exporta la precipitación acumulada anual (1981 - 2026) a 5566 m desde CHIRPS Daily (GEE)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="126"/>
        <source>Pedido masivo por teselas (GEE)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="131"/>
        <source>Genera grilla de teselas, estima consumo y exporta mosaicos Sentinel-2 / Landsat por lotes en GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="144"/>
        <source>Gestor de cuentas GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="149"/>
        <source>Administrar múltiples cuentas GEE con tokens cifrados en QgsAuthManager</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="156"/>
        <source>Autenticación GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="161"/>
        <source>Configurar proyecto de Google Cloud y autenticar con Google Earth Engine</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="168"/>
        <source>Instalar dependencias GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="173"/>
        <source>Verificar e instalar librerías requeridas para Google Earth Engine</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="235"/>
        <source>GeoAmbiental — Dependencias GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../geo_ambiental_plugin.py" line="235"/>
        <source>✅ &lt;b&gt;Todas las dependencias están instaladas y listas.&lt;/b&gt;&lt;br&gt;&lt;br&gt;Librerías verificadas:&lt;br&gt;{installed_html}&lt;br&gt;No es necesario instalar paquetes adicionales.</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>GeoAmbientalProvider</name>
    <message>
        <location filename="../processing/provider.py" line="34"/>
        <source>GeoAmbiental</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/provider.py" line="38"/>
        <source>GeoAmbiental - Monitoreo Ambiental y Forestal</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>InstallDepsDialog</name>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="55"/>
        <source>GeoAmbiental — Instalar Dependencias GEE</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="63"/>
        <source>Ya instalados:</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="68"/>
        <source>Instalando paquetes faltantes:</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="69"/>
        <source>Por favor espera, no cierres esta ventana. El proceso puede tardar unos minutos dependiendo de tu conexión a internet.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="89"/>
        <source>Cerrar (Instalación en progreso...)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="154"/>
        <source>Cerrar</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="158"/>
        <source>&lt;b&gt;¡Instalación completada con éxito!&lt;/b&gt; Por favor, &lt;b&gt;REINICIA QGIS&lt;/b&gt; para aplicar los cambios.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../gui/install_deps_dialog.py" line="167"/>
        <source>&lt;b&gt;La instalación terminó con errores.&lt;/b&gt; Revisa la consola para más detalles.</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>MultiDistanceBufferAlgorithm</name>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="101"/>
        <source>Buffer múltiple (lista de distancias)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="105"/>
        <source>Análisis Espacial Ambiental</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="122"/>
        <source>Genera múltiples polígonos de área de influencia (buffers) alrededor de los objetos de entrada usando una lista personalizada de distancias.

Diseñado para monitoreo ambiental y forestal (fajas marginales, zonas de amortiguamiento, áreas de influencia en parcelas, concesiones o puntos de muestreo).

• Lista de distancias: ingrese valores positivos separados por coma o punto y coma (ejemplo: 15, 25, 30, 40, 50).
• Tipo de anillo:
  - Anillos concéntricos (sin traslape): cada anillo representa únicamente la franja entre la distancia anterior y la actual.
  - Buffers acumulados: cada buffer cubre desde el objeto de origen hasta la distancia indicada.
• Disolver resultado: fusiona los buffers de todos los objetos por cada distancia.
• Mantener resultados disjuntos separados (avanzado): divide los polígonos multiparte en partes individuales.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="139"/>
        <source>Capa de entrada</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="147"/>
        <source>Lista de distancias (separadas por coma)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="155"/>
        <source>Unidades de distancia</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="164"/>
        <source>Tipo de resultado</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="173"/>
        <source>Segmentos</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="184"/>
        <source>Estilo de terminación</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="193"/>
        <source>Estilo de unión</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="202"/>
        <source>Límite de inglete</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="213"/>
        <source>Disolver resultado</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="221"/>
        <source>Mantener resultados disjuntos separados</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="231"/>
        <source>Buffer múltiple</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="371"/>
        <source>La capa de entrada está en coordenadas geográficas (grados). Para análisis ambientales y forestales precisos se recomienda reproyectar a un SRC proyectado (ej. UTM en metros).</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="380"/>
        <source>La capa de entrada está en coordenadas geográficas (grados). La conversión desde unidades lineales a grados es aproximada; se recomienda reproyectar la capa a un SRC proyectado (ej. UTM).</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="401"/>
        <source>El SRC de la capa tiene unidades desconocidas; se usarán las distancias directamente sin conversión.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="427"/>
        <source>Se detectaron distancias duplicadas en la lista; se procesarán únicamente valores únicos ordenados: {', '.join(self._format_distance(d) for d in distances)}.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="473"/>
        <source>La capa de entrada no contiene objetos.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="501"/>
        <source>No se encontraron geometrías válidas en la capa de entrada.</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../processing/algorithms/multi_distance_buffer.py" line="595"/>
        <source>Se omitieron {skipped_empty} objetos sin geometría válida.</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>TiledBatchExportDialog</name>
    <message>
        <location filename="../ui/tiled_export_dialog.py" line="103"/>
        <source>GeoAmbiental — Pedido masivo por teselas (GEE)</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/tiled_export_dialog.py" line="123"/>
        <source>1. Configuración y grilla</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/tiled_export_dialog.py" line="124"/>
        <source>2. Cola de tareas y monitoreo</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../ui/tiled_export_dialog.py" line="131"/>
        <source>Cerrar</source>
        <translation type="unfinished"></translation>
    </message>
</context>
</TS>
