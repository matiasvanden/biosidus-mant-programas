# =============================================================
# database.py - Gestión de base de datos SQLite
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

import sqlite3
import os
from config import DB_PATH, PDF_DIR, LOG_DIR


def init_dirs():
    """Crea las carpetas necesarias si no existen."""
    for d in [PDF_DIR, LOG_DIR]:
        os.makedirs(d, exist_ok=True)


def get_conn():
    """Retorna una conexión a la base de datos."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Crea todas las tablas si no existen."""
    init_dirs()
    conn = get_conn()
    c = conn.cursor()

    # --- Tabla equipos ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS equipos (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo          TEXT UNIQUE NOT NULL,
            nombre          TEXT NOT NULL,
            ubicacion       TEXT,
            marca           TEXT,
            modelo          TEXT,
            nro_serie       TEXT,
            frecuencia      TEXT NOT NULL,
            activo          INTEGER DEFAULT 1,
            observaciones   TEXT,
            creado_en       TEXT DEFAULT (datetime('now','localtime'))
        )
    """)

    # --- Tabla plan_mantenimiento ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS plan_mantenimiento (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            equipo_id           INTEGER NOT NULL,
            fecha_ultimo_mant   TEXT,
            fecha_proximo_mant  TEXT,
            frecuencia          TEXT NOT NULL,
            estado              TEXT DEFAULT 'PENDIENTE',
            FOREIGN KEY (equipo_id) REFERENCES equipos(id)
        )
    """)

    # --- Tabla ordenes_trabajo ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS ordenes_trabajo (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            nro_ot          TEXT UNIQUE NOT NULL,
            equipo_id       INTEGER NOT NULL,
            fecha_emision   TEXT NOT NULL,
            fecha_limite    TEXT,
            estado          TEXT DEFAULT 'EMITIDA',
            pdf_path        TEXT,
            email_enviado   INTEGER DEFAULT 0,
            observaciones   TEXT,
            FOREIGN KEY (equipo_id) REFERENCES equipos(id)
        )
    """)

    # --- Tabla operaciones (por equipo) ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS operaciones (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            equipo_id   INTEGER NOT NULL,
            descripcion TEXT NOT NULL,
            tipo        TEXT,
            orden       INTEGER DEFAULT 0,
            FOREIGN KEY (equipo_id) REFERENCES equipos(id)
        )
    """)

    # --- Tabla historial_ot ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS historial_ot (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ot_id           INTEGER NOT NULL,
            fecha_realizado TEXT,
            tecnico         TEXT,
            observaciones   TEXT,
            cerrado_en      TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (ot_id) REFERENCES ordenes_trabajo(id)
        )
    """)

    # Migraciones: agregar columnas si no existen
    migraciones = [
        "ALTER TABLE ordenes_trabajo ADD COLUMN tipo TEXT DEFAULT 'PREVENTIVO'",
        "ALTER TABLE equipos ADD COLUMN area TEXT",
        "ALTER TABLE equipos ADD COLUMN sector TEXT",
        "ALTER TABLE equipos ADD COLUMN criticidad TEXT",
        "ALTER TABLE equipos ADD COLUMN tiene_calibracion INTEGER DEFAULT 0",
        "ALTER TABLE equipos ADD COLUMN frecuencia_calibracion TEXT",
    ]
    for sql in migraciones:
        try:
            c.execute(sql)
        except sqlite3.OperationalError:
            pass  # Columna ya existe

    conn.commit()
    conn.close()
    print(f"[DB] Base de datos inicializada en: {DB_PATH}")


# --- Helpers ---

def get_equipos(solo_activos=True):
    conn = get_conn()
    filtro = "WHERE activo = 1" if solo_activos else ""
    rows = conn.execute(f"SELECT * FROM equipos {filtro} ORDER BY codigo").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_equipo(equipo_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM equipos WHERE id = ?", (equipo_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_plan():
    conn = get_conn()
    rows = conn.execute("""
        SELECT p.*, e.codigo, e.nombre, e.ubicacion
        FROM plan_mantenimiento p
        JOIN equipos e ON e.id = p.equipo_id
        ORDER BY p.fecha_proximo_mant
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_ordenes(estado=None):
    conn = get_conn()
    if estado:
        rows = conn.execute("""
            SELECT o.*, e.codigo, e.nombre
            FROM ordenes_trabajo o
            JOIN equipos e ON e.id = o.equipo_id
            WHERE o.estado = ?
            ORDER BY o.fecha_emision DESC
        """, (estado,)).fetchall()
    else:
        rows = conn.execute("""
            SELECT o.*, e.codigo, e.nombre
            FROM ordenes_trabajo o
            JOIN equipos e ON e.id = o.equipo_id
            ORDER BY o.fecha_emision DESC
        """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_operaciones_equipo(equipo_id):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM operaciones WHERE equipo_id = ? ORDER BY orden",
        (equipo_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def cerrar_ot(ot_id, tecnico, observaciones):
    conn = get_conn()
    conn.execute(
        "UPDATE ordenes_trabajo SET estado = 'CERRADA' WHERE id = ?", (ot_id,)
    )
    conn.execute("""
        INSERT INTO historial_ot (ot_id, fecha_realizado, tecnico, observaciones)
        VALUES (?, datetime('now','localtime'), ?, ?)
    """, (ot_id, tecnico, observaciones))
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
