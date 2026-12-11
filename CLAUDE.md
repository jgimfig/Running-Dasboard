# CLAUDE.md — Running Dashboard

Guía técnica de la app. Uso y funcionalidades: `README.md`.

## Qué es

Dashboard web (Dash 4 + Plotly + dash-bootstrap-components, tema oscuro) que parsea los `.fit` de
`fit_raw/` y los muestra en pestañas: Resumen, Progresión, Frecuencia Cardíaca, Dinámica de Carrera,
Forma física (Apple Health), Plan, Detalle Actividad y Etiquetas. Todo se carga **en memoria al arrancar**.

## Estructura

| Archivo | Contenido |
|---------|-----------|
| `data_loader.py` | Parser (`fitparse`) → DataFrames; zonas Karvonen; etiquetas (JSON); detección de series (Otsu); lector de Apple Health con caché pickle |
| `app.py` (~2.000 líneas) | Constantes y tema, filtros (`filter_sessions`/`filter_all`), builders `build_overview/progression/hr/dynamics/fitness/tags_table`, `TAB_LABELS`, layout, callbacks, `server = app.server` para gunicorn |
| `assets/custom.css`, `date_transform.js`, `detail_cursor.js` | Estilos y JS auxiliar (Dash los sirve automáticamente) |
| `plan.py` | Pestaña **Plan**: lee `fit_raw/training_plan.json` (`PLAN_FILE` para cambiar la ruta; se relee en cada callback, sin reiniciar), construye semana/mes/bloques/carrera/referencia y cruza el plan con las sesiones reales. Callbacks `update_plan_*` / `show_plan_day` en `app.py` (ids `plan-*`; días del calendario = pattern-matching `{"type":"plan-day"}`). El JSON se edita fuera de la app y se sube con el botón; formato mínimo en `parse_plan` (`weeks[]` con `start` y 7 `days`). |
| `uploads.py` | Botón «⬆️ Subir ficheros»: valida y guarda `.fit`, GPX y `training_plan.json` (callback `upload_files` en `app.py`) |
| `assets/mobile.css`, `mobile.js` | Vista estrecha (ver «Móvil») |
| `deploy/` | `deploy.sh`, `backup.sh`, `install-backup.sh`; `deploy/.env` (gitignored) tiene el servidor |
| `tests/smoke.py`, `.github/workflows/ci.yml` | Prueba de humo, también en cada PR |
| `fit_raw/` | Datos (gitignored): `.fit`, `activity_tags.json`, `apple_health_export/` |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | Despliegue; la imagen solo lleva código, `fit_raw` se monta en `/data` |
| `start.sh` | Crea `.venv`, instala dependencias y lanza `python app.py` |

## Ejecutar

```bash
./start.sh                         # macOS/Linux/Git Bash → http://localhost:8050
docker compose up -d --build       # Docker (gunicorn, 1 worker, 4 threads)
HR_MAX=184 HR_REST=50 python app.py   # fijar zonas de FC
```

- Python 3.13 y versiones fijadas en `requirements.txt` (fitparse 1.2.0, pandas 3.0.6, numpy 2.5.4,
  dash 4.4.1, plotly 7.1.0, dbc 2.0.4, gunicorn 23).
- Prueba de humo (no hay más tests ni linter):
  `docker build -t running-dashboard . && docker run --rm -v "$PWD/tests:/tests:ro" --entrypoint python running-dashboard /tests/smoke.py`.
  Además, arranca la app y mira la pestaña afectada, también a ancho de móvil.
- `docker compose up` publica el 8050 en toda la red local y la app no tiene login: párala al terminar.
- Nuevas actividades: botón **«⬆️ Subir ficheros»**, o copiar el `.fit` en `fit_raw/` y pulsar **«🔄 Recargar entrenamientos»** (cabecera). `reload_data()` en `app.py` relee los `.fit`, reasigna las globales (`sessions_df`, `laps_df`, `records_df`), recalcula zonas/rangos (`_derive_hr_zones`, `_derive_ranges`), vacía la caché de `series_info` y la página se recarga porque `app.layout = serve_layout` (función) se reconstruye en cada carga. Apple Health no se recarga (requiere reiniciar). Las globales que dependan de los datos deben recalcularse en `reload_data()`.
- Variables de entorno: `DATA_DIR` (datos), `CACHE_DIR` (caché Apple Health), `TAGS_FILE`
  (etiquetas), `HR_MAX`, `HR_REST`.

## Usar los datos desde un script (sin abrir la web)

Instala dependencias en un venv **fuera del proyecto** y ejecuta con `PYTHONIOENCODING=utf-8`
(en Windows los nombres de archivo tienen tildes/mojibake).

```python
import sys; sys.path.insert(0, r"<ruta>/Running-Dasboard")
import data_loader as dl
sessions, laps, records = dl.load_all_data()      # ~2 min la primera vez, ~120K registros
tags    = dl.load_tag_state()["assignments"]      # {nombre_actividad: [etiquetas]}
weekly  = dl.weekly_summary(sessions)
reps, summary = dl.detect_intervals(records[records.activity == "<nombre>"])
hrv, rhr, vo2 = dl.load_apple_health_data()
```

- `sessions`: una fila por `.fit` (`name` = nombre del fichero sin extensión, clave para unir con
  laps/records/etiquetas). `laps`: por km (`activity`, `lap_num`). `records`: ~1 Hz (`activity`).
- Utilidades: `format_pace`, `format_duration`, `karvonen_boundaries(max, rest)`, `hr_zone`,
  `compute_hr_zone_distribution`.

## Convenciones y trampas del código

- **Limpieza al cargar**: FC fuera de 30–230 → `None`; ritmo >12 min/km o velocidad <0,3 m/s → `NaN`
  (`PACE_MAX_MIN_KM`, `HR_VALID_RANGE`). Cadencia ×2 (Garmin da pasos por pierna).
  Consecuencia: en cuestas/series de trail el ritmo medio sale sesgado.
- **Desnivel** se calcula desde la altitud (media móvil de 10 muestras), no del mensaje de sesión
  (WorkOutDoors no lo incluye). El altímetro del reloj a veces arranca con una altitud desfasada
  (p. ej. 274 m en Madrid a 661 m reales → +380 m de D+ falsos en el primer km).
- **Corrección de altitud con GPX**: los `.gpx` de `fit_raw/elevation_gpx/` (p. ej. exportados de
  Strava) sustituyen la altitud de la actividad que cubren por solape de tiempo (≥80 % de los
  registros; `_apply_gpx_elevation` en `data_loader.py`, `ELEVATION_GPX_DIR` para cambiar la carpeta).
  Los `.fit` no se tocan. Esto corrige a la vez el D+/D− de la sesión y el de cada lap. Corregidos
  hasta ahora: `Tapering Madrid Retiro` (17-nov, de 432 a 58 m D+).
- **Zonas**: `HR_MAX` = máxima de todas las sesiones salvo override; `HR_REST` = mediana de 90 días
  de Apple Health, o `REST_HR=50` si no hay datos. Son fijas (no cambian con los filtros).
- **Series**: solo sesiones con etiqueta `Series` (`SERIES_TAG`). Parámetros en la sección
  «Interval detection» de `data_loader.py`. En series, Resumen/Progresión/Dinámica usan ritmo/FC de
  los tramos de trabajo (ver `series_info` en `app.py`).
- **Etiquetas**: JSON atómico en `fit_raw/activity_tags.json` (lock con `threading.Lock`). Formato
  `{"custom": [...], "assignments": {nombre: [tags]}}`; el formato antiguo (un string) se lee como lista.
- **Callbacks** dependen de `slider`, rango de distancia, filtro de etiquetas y contadores de versión
  (`_tags_version`, `_options_version`) para refrescar tras editar etiquetas. El slider de fecha solo
  dispara al soltar (`updatemode="mouseup"`).
- Los datos viven en variables globales del módulo; con gunicorn se usa `--preload` y 1 worker para
  tener una sola copia en memoria.
- Hay una sola sesión por `.fit`; si una salida está partida en varios ficheros (calentamiento,
  series, vuelta) la app los trata como sesiones distintas, y hay duplicados (13-ago "Thursday Night
  Run"/"…Run 1").

## Móvil

- Por debajo de 992 px las pestañas se sustituyen por el desplegable `tab-select`; sus opciones salen de
  `TAB_LABELS`, así que una pestaña nueva se añade ahí y en `dbc.Tabs`.
- Por debajo de 768 px: `mobile.css` pone las tarjetas `kpi-card` de dos en dos, convierte `tags-table` en
  fichas (depende del orden de sus columnas) y oculta marcas y cajas de los sliders; `mobile.js` adapta las
  figuras Plotly (leyenda arriba, sin barras de color, arrastrar no hace zoom).
- Tablas anchas nuevas: `dbc.Table(..., responsive=True)`.

## Apple Health: localización del XML

El fichero se llama `exportacio╠ün.xml` (nombre con la tilde corrupta por macOS/OneDrive), así que no
se busca por nombre exacto: `_find_health_xml()` en `data_loader.py` toma el `.xml` más grande de
`fit_raw/apple_health_export/` ignorando `export_cda.xml`. El XML pesa ~1,8 GB: primer parseo ~35 s;
después se usa `.health_cache.pkl` (válida mientras el XML conserve el mismo `mtime`; en Docker vive
en el volumen `health-cache`).

## Reglas al modificar

- Respeta la estructura (Dash + Plotly, `app.py` / `data_loader.py` / `plan.py` / `uploads.py` / `assets/`) y el tema oscuro
  (`CARD_BG`, `PAGE_BG`, `ACCENT`…). Textos de la UI en español.
- No toques ni borres `fit_raw/`. No commitees datos personales (`.gitignore` ya los excluye).
- Si cambias dependencias o archivos de código, actualiza `requirements.txt`, el `Dockerfile`
  (copia solo `app.py`, `data_loader.py`, `plan.py`, `uploads.py`, `assets/`) y el `README.md`.

## Producción

La app corre en un VPS, detrás de un proxy Caddy con usuario y contraseña. `main` = producción:

1. Rama → pull request → comprobación de GitHub en verde → fusionar.
2. `./deploy/deploy.sh` (copia etiquetas y plan, construye, y si la app no responde vuelve a la imagen anterior).

- No copies ficheros sueltos al servidor.
- Los datos de producción (etiquetas, subidas) están en el servidor, no en el `fit_raw/` local. Copia de
  seguridad semanal en el Mac: `deploy/backup.sh` (ver README).
- El repositorio es público: ni IP, ni dominio, ni credenciales.
