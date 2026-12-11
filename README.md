# Running Dashboard

Dashboard interactivo para analizar entrenamientos de running a partir de ficheros `.fit` (Garmin / WorkOutDoors).

## Estructura del proyecto

```
Running/
├── fit_raw/          ← Ficheros .fit de Garmin (42 actividades)
├── assets/
│   └── custom.css   ← Estilos personalizados del dashboard
├── app.py            ← Aplicación Dash (servidor web)
├── data_loader.py    ← Parser de ficheros .fit → DataFrames
├── requirements.txt  ← Dependencias Python
├── start.sh          ← Script de arranque (crea venv + lanza)
└── .venv/            ← Entorno virtual (se crea automáticamente)
```

## Requisitos

- **Python 3.9+** (recomendado 3.11+)
- **macOS / Linux / Windows** con terminal

## Instalación y ejecución

### Opción A — Script automático (recomendado)

```bash
cd /ruta/al/directorio/Running
chmod +x start.sh
./start.sh
```

El script:
1. Crea el entorno virtual `.venv` si no existe
2. Instala / actualiza todas las dependencias
3. Lanza el servidor en `http://localhost:8050`

### Opción B — Manual

```bash
cd /ruta/al/directorio/Running

# Crear entorno virtual
python3 -m venv .venv

# Activar entorno
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\activate           # Windows

# Instalar dependencias
pip install -r requirements.txt

# Lanzar la aplicación
python app.py
```

Abre el navegador en **http://localhost:8050**

### Opción C — Docker

```bash
cd /ruta/al/directorio/Running
docker compose up -d --build
```

Abre **http://localhost:8050**. Comandos útiles:

```bash
docker compose logs -f        # ver logs
docker compose restart        # reiniciar (para recargar actividades basta el botón «🔄 Recargar entrenamientos»)
docker compose down           # parar
```

- La imagen **solo contiene el código**. La carpeta `fit_raw/` (FIT + `apple_health_export/`) se monta en
  `/data`, así que los datos personales nunca quedan dentro de la imagen. Está montada con permiso de escritura
  porque ahí se guardan las etiquetas (`activity_tags.json`).
- El primer arranque tarda ~35 s porque parsea el XML de Apple Health; el resultado se guarda en el volumen
  `health-cache` y los siguientes arranques tardan ~10 s.
- Se sirve con `gunicorn` (1 worker, 4 threads). Variables de entorno: `DATA_DIR` (por defecto `/data`)
  y `CACHE_DIR` (por defecto `/cache`).
- Para llevarlo a otra máquina: copia `app.py`, `data_loader.py`, `plan.py`, `uploads.py`, `assets/`, `requirements.txt`,
  `Dockerfile`, `docker-compose.yml`, `.dockerignore` y tu carpeta `fit_raw/`, y ejecuta el mismo comando.

## Dependencias

Versiones fijadas en `requirements.txt` (probadas con Python 3.13):

| Paquete | Versión | Para qué se usa |
|---------|---------|-----------------|
| `fitparse` | 1.2.0 | Leer ficheros `.fit` de Garmin |
| `pandas` | 3.0.6 | Manipulación de datos |
| `numpy` | 2.5.4 | Cálculos numéricos |
| `dash` | 4.4.1 | Servidor web del dashboard |
| `plotly` | 7.1.0 | Gráficas interactivas |
| `dash-bootstrap-components` | 2.0.4 | Tema oscuro y componentes UI |
| `gunicorn` | 23.0.0 | Servidor WSGI en Docker |

## Funcionalidades del dashboard

### Filtros (barra superior)
- **Fecha**: por defecto selecciona el **mes anterior y el actual**. Arrastra los manejadores para cambiar el
  período; todos los tabs se actualizan al soltar.
- **Distancia**: rango en km.
- **Etiquetas**: selección múltiple (incluye «Sin etiqueta»); muestra las sesiones que tienen todas ellas a la vez. Vacío = todas.

### Móvil

En pantallas estrechas las pestañas se cambian por un desplegable, los indicadores van de dos en dos, la tabla de
etiquetas pasa a fichas y las gráficas se adaptan (`assets/mobile.css` y `assets/mobile.js`).

### Tabs

| Tab | Contenido |
|-----|-----------|
| **Resumen** | KPIs totales, volumen semanal, km acumulados, ritmo por actividad |
| **Progresión** | Tendencias de ritmo, FC, cadencia y eficiencia aeróbica a lo largo del tiempo |
| **Frecuencia Cardíaca** | Distribución por zonas Z1-Z5, FC por actividad, deriva de FC entre laps |
| **Dinámica de Carrera** | Cadencia, oscilación vertical, tiempo de apoyo, potencia |
| **Detalle Actividad** | Selecciona una sesión: tabla de laps, FC/ritmo por distancia, altimetría, potencia |
| **Botón «🔄 Recargar entrenamientos»** (cabecera) | Vuelve a leer los `.fit` de `fit_raw/` (y los GPX de altitud) sin reiniciar la app y recarga la página; tarda ~45 s y muestra cuántas actividades se han añadido. No recarga Apple Health ni el plan (este último ya se relee solo) |
| **Botón «⬆️ Subir ficheros»** (cabecera) | Sube desde el dispositivo actividades `.fit`, GPX de altitud o `training_plan.json` (máx. 20 MB por fichero), recarga los datos y la página. Nunca sobrescribe una actividad: si el nombre ya existe añade «(2)», y si es el mismo fichero lo ignora. El plan anterior se guarda como `training_plan.json.bak`. El XML de Apple Health no se puede subir así |
| **Plan de Entrenamiento** | Plan de entrenamiento (de `fit_raw/training_plan.json`): semana a semana y calendario mensual comparados con lo realmente corrido, bloques hasta la temporada, plan de carrera y referencias. El fichero se relee en cada consulta |
| **Etiquetas** | Asigna una o varias etiquetas a cada sesión (Entreno, Series, Carrera, Trail, Tirada larga, Recuperación) y crea etiquetas propias |

### Etiquetas
Cada sesión puede tener **varias** etiquetas (p. ej. «Trail» + «Tirada larga»). El filtro muestra las sesiones que tengan
**todas** las etiquetas elegidas. Se guardan en `fit_raw/activity_tags.json` (variable `TAGS_FILE` para cambiar la ruta), así que sobreviven a
reinicios y reconstrucciones de la imagen y **viajan con la carpeta `fit_raw/`** al copiarla a otro equipo. No se sube a git.
La tabla de edición ignora el filtro de etiquetas para que las filas no desaparezcan mientras editas.

### Series (detección de repeticiones)
Las sesiones con la etiqueta **Series** se analizan para separar los tramos de trabajo del descanso:
se suaviza la velocidad (7 s), se calcula por sesión el umbral que mejor separa «lento» y «rápido» (método Otsu,
solo con muestras en movimiento; parado cuenta siempre como descanso) y los tramos rápidos son las repeticiones.
Se descartan ráfagas muy cortas (< 15 s o < 40 % de la repetición típica) y un calentamiento/enfriamiento largo a
ritmo constante en el primer/último tramo. Si no hay al menos 2 repeticiones (ritmo uniforme) no se parte la sesión.

- **Resumen / Progresión / Dinámica:** esas sesiones muestran el **ritmo y la FC de los tramos de trabajo**
  (marcadas con «(series)» en el hover) en lugar de la media de toda la sesión.
- **Detalle Actividad:** KPIs de series (ritmo, FC, nº de repeticiones, duración media, descanso medio), tabla por
  repetición y las repeticiones sombreadas en la gráfica de FC/ritmo.
- Los parámetros están al principio de la sección «Interval detection» de `data_loader.py`.

## Añadir nuevas actividades

Desde la web: botón **«⬆️ Subir ficheros»** de la cabecera. A mano:

1. Exporta el fichero `.fit` desde Garmin Connect o WorkOutDoors
2. Cópialo en la carpeta `fit_raw/`
3. Reinicia el servidor (`./start.sh`)

## Notas técnicas

- Las zonas de FC usan el método Karvonen con valores **fijos** (no cambian al filtrar): FC máxima = la mayor de todas
  las sesiones y FC en reposo = mediana de los últimos 90 días de Apple Health. Puedes fijarlas con las variables
  `HR_MAX` y `HR_REST` (p. ej. `HR_MAX=190 HR_REST=48 docker compose up -d`, o `HR_MAX=190 python app.py`)
- **Limpieza de outliers** al cargar: la FC fuera de 30–230 bpm (p. ej. 0 = sensor sin señal) se descarta y los
  ritmos más lentos de 12 min/km (paradas/caminata) se ignoran, de modo que no afectan a medias, gráficas ni zonas
  (`PACE_MAX_MIN_KM` y `HR_VALID_RANGE` en `data_loader.py`)
- Todas las gráficas muestran la fecha de la sesión al pasar el ratón
- La cadencia se multiplica por 2 (Garmin registra pasos por pierna, no totales)
- El slider de fecha solo dispara el recálculo al **soltar** el manejador (`updatemode="mouseup"`)
- Los datos se cargan en memoria al arrancar (~120K registros GPS para 42 actividades)

## Despliegue en producción

`main` es lo que está en producción; al servidor no se le copian ficheros sueltos.

1. Trabaja en una rama y pruébala en local.
2. Abre un pull request, espera a que pase la comprobación de GitHub (`.github/workflows/ci.yml`) y fusiónalo en `main`.
3. Despliega desde el Mac: `./deploy/deploy.sh`

`deploy.sh` guarda una copia de etiquetas y plan en el servidor (`~/backups`), actualiza el código, construye
la imagen y comprueba que responde; si no, vuelve a la imagen anterior.

**Configuración:** copia `deploy/env.example` como `deploy/.env` y pon tu servidor.

**Copias de seguridad:** los datos subidos y las etiquetas viven en el servidor. `./deploy/install-backup.sh`
programa en macOS una copia semanal en `~/Backups/running-vps` (actividades, GPX, Apple Health, etiquetas,
plan y configuración); `./deploy/backup.sh --force` la hace al momento. Se conservan las 8 últimas.
Para restaurar, copia de vuelta con `rsync` la carpeta que quieras a `~/apps/` en el servidor.

**Prueba de humo:**

```bash
docker build -t running-dashboard . && docker run --rm -v "$PWD/tests:/tests:ro" --entrypoint python running-dashboard /tests/smoke.py
```
