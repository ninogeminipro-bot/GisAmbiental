# Traducciones (i18n) de GeoAmbiental

El plugin carga automáticamente archivos compilados `GeoAmbiental_<idioma>.qm` desde esta carpeta usando `QTranslator` al iniciar (`geo_ambiental_plugin.py`).

## Flujo de actualización y compilación

1. **Actualizar archivos `.ts` desde el código Python**:
   ```powershell
   & "C:\Program Files\QGIS 3.44.16\bin\python-qgis-ltr.bat" -m PyQt5.pylupdate_main -noobsolete ... -ts i18n\GeoAmbiental_es.ts i18n\GeoAmbiental_en.ts
   ```
2. **Traducir** `i18n/GeoAmbiental_en.ts` (u otros idiomas como `GeoAmbiental_pt.ts`) con **Qt Linguist** o editando las etiquetas `<translation>`.
3. **Compilar `.ts` a `.qm`** antes de empaquetar el plugin:
   ```powershell
   lrelease i18n\GeoAmbiental_es.ts -qm i18n\GeoAmbiental_es.qm
   lrelease i18n\GeoAmbiental_en.ts -qm i18n\GeoAmbiental_en.qm
   ```
