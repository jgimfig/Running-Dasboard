"""Prueba de humo: la app arranca con una actividad sintética, responde y acepta una subida.

Se ejecuta dentro de la imagen:
  docker run --rm -v "$PWD/tests:/tests:ro" --entrypoint python running-dashboard /tests/smoke.py
"""

import base64
import os
import struct
import sys
import tempfile
from pathlib import Path

UINT8, UINT16, UINT32 = (0x02, "B"), (0x84, "H"), (0x86, "I")


def _crc(data: bytes) -> int:
    table = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
             0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    crc = 0
    for byte in data:
        for nibble in (byte & 0xF, byte >> 4):
            crc = (crc >> 4) & 0x0FFF ^ table[crc & 0xF] ^ table[nibble]
    return crc


def _message(number: int, fields: list, rows: list) -> bytes:
    out = struct.pack("<BBBHB", 0x40, 0, 0, number, len(fields))
    for field, (base, fmt) in fields:
        out += struct.pack("<BBB", field, struct.calcsize(fmt), base)
    for row in rows:
        out += b"\x00" + struct.pack("<" + "".join(fmt for _, (_, fmt) in fields), *row)
    return out


def fake_fit(start: int) -> bytes:
    """A 10 minute, 2 km run. `start` is in FIT time (seconds since 1989-12-31)."""
    records = [(start + t, int(t * 333), 3333, 140, (100 + 500) * 5, 85) for t in range(601)]
    body = _message(20, [(253, UINT32), (5, UINT32), (6, UINT16), (3, UINT8), (2, UINT16), (4, UINT8)], records)
    body += _message(19, [(253, UINT32), (2, UINT32), (8, UINT32), (9, UINT32), (13, UINT16), (15, UINT8), (16, UINT8)],
                     [(start + 600, start, 600_000, 200_000, 3333, 140, 150)])
    body += _message(18, [(253, UINT32), (2, UINT32), (8, UINT32), (9, UINT32), (14, UINT16), (16, UINT8), (17, UINT8)],
                     [(start + 600, start, 600_000, 200_000, 3333, 140, 150)])
    header = struct.pack("<BBHI4sH", 14, 0x10, 2000, len(body), b".FIT", 0)
    return header + body + struct.pack("<H", _crc(header + body))


def main() -> None:
    data_dir = Path(tempfile.mkdtemp())
    os.environ["DATA_DIR"] = str(data_dir)
    os.environ["CACHE_DIR"] = tempfile.mkdtemp()
    (data_dir / "primera.fit").write_bytes(fake_fit(1_150_000_000))
    sys.path.insert(0, os.environ.get("APP_DIR", "/app"))

    import app
    from uploads import save_upload

    assert len(app.sessions_df) == 1, "no se ha leído la actividad de prueba"
    client = app.server.test_client()
    for url in ("/", "/_dash-layout", "/_dash-dependencies"):
        assert client.get(url).status_code == 200, f"{url} no responde"

    content = "data:;base64," + base64.b64encode(fake_fit(1_150_100_000)).decode()
    changed, message = save_upload("segunda.fit", content)
    assert changed, message
    app.reload_data()
    assert len(app.sessions_df) == 2, "la actividad subida no aparece"
    print("OK")


if __name__ == "__main__":
    main()
