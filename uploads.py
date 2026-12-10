"""Guarda en DATA_DIR los ficheros subidos desde el navegador (botón «Subir ficheros»).

Admite actividades .fit, GPX de altitud y training_plan.json. Cada fichero se valida antes de
escribirlo y una actividad existente nunca se sobrescribe.
"""

import base64
import hashlib
import io
import os
import unicodedata

import fitparse

from data_loader import ELEVATION_GPX_DIR, FIT_DIR, _read_gpx_elevation
from plan import PLAN_FILE, parse_plan

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _safe_name(filename: str) -> str:
    """Bare file name: no folders, no control characters, no hidden files."""
    name = unicodedata.normalize("NFC", filename or "").replace("\\", "/").split("/")[-1]
    name = "".join(c for c in name if c.isprintable()).strip()
    if not name or name.startswith("."):
        raise ValueError("nombre de fichero no válido")
    if len(name.encode("utf-8")) > 200:
        raise ValueError("nombre de fichero demasiado largo")
    return name


def _write(path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / ".upload.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _save_activity(name: str, data: bytes) -> str:
    sessions = list(fitparse.FitFile(io.BytesIO(data)).get_messages("session"))
    if not any(s.get_value("start_time") for s in sessions):
        raise ValueError("no contiene ninguna actividad")
    digest = hashlib.sha256(data).digest()
    for other in FIT_DIR.glob("*.fit"):
        if other.stat().st_size == len(data) and hashlib.sha256(other.read_bytes()).digest() == digest:
            return f"ya estaba (como «{other.stem}»)"
    stem = name[:-len(".fit")]
    path, n = FIT_DIR / f"{stem}.fit", 2
    while path.exists():  # same name, different activity: keep both
        path, n = FIT_DIR / f"{stem} ({n}).fit", n + 1
    _write(path, data)
    return f"guardada como «{path.stem}»"


def save_upload(filename: str, contents: str) -> tuple[bool, str]:
    """Validate and store one dcc.Upload item. Returns (data changed, message for the user)."""
    try:
        name = _safe_name(filename)
        data = base64.b64decode(contents.split(",", 1)[1])
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("supera los 20 MB")
        lower = name.lower()
        if lower.endswith(".fit"):
            msg = _save_activity(name, data)
            return msg.startswith("guardada"), f"{name}: {msg}"
        if lower.endswith(".gpx"):
            if len(_read_gpx_elevation(io.BytesIO(data))[0]) < 2:
                raise ValueError("no tiene puntos con hora y altitud")
            _write(ELEVATION_GPX_DIR / (name[:-len(".gpx")] + ".gpx"), data)
            return True, f"{name}: altitud guardada"
        if lower == PLAN_FILE.name.lower():
            parse_plan(data.decode("utf-8"))
            if PLAN_FILE.exists():  # keep the previous plan, just in case
                _write(PLAN_FILE.with_suffix(".json.bak"), PLAN_FILE.read_bytes())
            _write(PLAN_FILE, data)
            return True, f"{name}: plan actualizado"
        raise ValueError(f"solo se admiten .fit, .gpx y {PLAN_FILE.name}")
    except Exception as e:  # report per file, never break the whole upload
        return False, f"{filename}: no se ha subido ({e})"
