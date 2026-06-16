# =============================================================
# importer.py - Importación de datos desde Excel
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

import openpyxl
import pandas as pd
from datetime import datetime, timedelta
from database import get_conn
from config import EXCEL_PATH, FRECUENCIAS

# ─── Importar Plan de Mantenimiento Preventivo (Excel original) ───────────────

HEADER_ROW    = 7
DATA_ROW_START = 8
COL_SECTOR    = 1
COL_UBICACION = 2
COL_AREA      = 3
COL_ID        = 4
COL_OPS_START = 5
COL_OPS_END   = 11
COL_SERIE     = 11
COL_NOMBRE    = 12
COL_MODELO    = 13
COL_FRECUENCIA = 17
COL_ULTIMO_MANT = 18


def normalizar_frecuencia(valor):
    if not valor:
        return "ANUAL"
    v = str(valor).strip().upper()
    for clave in ["ANUAL", "SEMESTRAL", "TRIMESTRAL", "CUATRIMESTRAL", "BIMESTRAL", "MENSUAL"]:
        if clave in v:
            return clave
    return "ANUAL"


def parsear_fecha(valor):
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d")
    for fmt in ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y"]:
        try:
            return datetime.strptime(str(valor).strip(), fmt).strftime("%Y-%m-%d")
        except:
            pass
    return None


def importar_excel():
    print(f"[IMPORT] Leyendo: {EXCEL_PATH}")
    try:
        wb = openpyxl.load_workbook(EXCEL_PATH, data_only=True)
    except FileNotFoundError:
        print(f"[ERROR] No se encontró: {EXCEL_PATH}")
        return False

    ws_plan = wb["PLAN DE MANT."]
    conn = get_conn()
    equipos_ok = 0

    operaciones_globales = {}
    try:
        ws_ops = wb["OPERACIONES"]
        for row in ws_ops.iter_rows(min_row=2, values_only=True):
            nro, desc = row[0], row[1]
            if nro and desc:
                operaciones_globales[str(nro).strip()] = str(desc).strip()
    except:
        print("[WARN] No se pudo leer la hoja OPERACIONES")

    for row in ws_plan.iter_rows(min_row=DATA_ROW_START, values_only=True):
        codigo    = row[COL_ID]
        nombre    = row[COL_NOMBRE]
        ubicacion = row[COL_UBICACION]
        area      = row[COL_AREA]
        serie     = row[COL_SERIE]
        modelo    = row[COL_MODELO]
        frec_raw  = row[COL_FRECUENCIA]
        ult_mant  = row[COL_ULTIMO_MANT]

        if not codigo or not nombre:
            continue
        if str(codigo).strip() in ("", "None", "ID"):
            continue

        codigo    = str(codigo).strip()
        nombre    = str(nombre).strip()
        ubicacion_completa = f"{area or ''} - {ubicacion or ''}".strip(" -")
        frecuencia = normalizar_frecuencia(frec_raw)
        fecha_ultimo = parsear_fecha(ult_mant)

        fecha_proximo = None
        if fecha_ultimo:
            dias = FRECUENCIAS.get(frecuencia, 365)
            fecha_proximo = (
                datetime.strptime(fecha_ultimo, "%Y-%m-%d") + timedelta(days=dias)
            ).strftime("%Y-%m-%d")

        try:
            conn.execute("""
                INSERT INTO equipos (codigo, nombre, ubicacion, nro_serie, modelo, frecuencia)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(codigo) DO UPDATE SET
                    nombre=excluded.nombre, ubicacion=excluded.ubicacion,
                    nro_serie=excluded.nro_serie, modelo=excluded.modelo,
                    frecuencia=excluded.frecuencia
            """, (codigo, nombre, ubicacion_completa, serie, modelo, frecuencia))

            equipo_id = conn.execute(
                "SELECT id FROM equipos WHERE codigo = ?", (codigo,)
            ).fetchone()["id"]

            existe = conn.execute(
                "SELECT id FROM plan_mantenimiento WHERE equipo_id = ?", (equipo_id,)
            ).fetchone()

            if existe:
                if fecha_ultimo:
                    conn.execute("""
                        UPDATE plan_mantenimiento
                        SET fecha_ultimo_mant=?, fecha_proximo_mant=?, frecuencia=?
                        WHERE equipo_id=?
                    """, (fecha_ultimo, fecha_proximo, frecuencia, equipo_id))
                else:
                    conn.execute(
                        "UPDATE plan_mantenimiento SET frecuencia=? WHERE equipo_id=?",
                        (frecuencia, equipo_id)
                    )
            else:
                conn.execute("""
                    INSERT INTO plan_mantenimiento (equipo_id, fecha_ultimo_mant, fecha_proximo_mant, frecuencia)
                    VALUES (?, ?, ?, ?)
                """, (equipo_id, fecha_ultimo, fecha_proximo, frecuencia))

            conn.execute("DELETE FROM operaciones WHERE equipo_id = ?", (equipo_id,))
            for i in range(COL_OPS_START, COL_OPS_END):
                nro_op = row[i]
                if nro_op and str(nro_op).strip() in operaciones_globales:
                    desc = operaciones_globales[str(nro_op).strip()]
                    conn.execute("""
                        INSERT INTO operaciones (equipo_id, descripcion, orden)
                        VALUES (?, ?, ?)
                    """, (equipo_id, desc, int(str(nro_op).strip())))

            equipos_ok += 1
        except Exception as e:
            print(f"[WARN] Error en equipo {codigo}: {e}")

    conn.commit()
    conn.close()
    print(f"[IMPORT] {equipos_ok} equipos importados/actualizados.")
    return True


# ─── Importar Inventario General de Equipos ───────────────────────────────────

FRECUENCIAS_MAP = {
    "anual": "ANUAL", "semestral": "SEMESTRAL", "trimestral": "TRIMESTRAL",
    "cuatrimestral": "CUATRIMESTRAL", "bimestral": "BIMESTRAL", "mensual": "MENSUAL",
}


def _norm_frec(valor):
    if pd.isna(valor) or str(valor).strip() == "":
        return None
    return FRECUENCIAS_MAP.get(str(valor).strip().lower(), str(valor).strip().upper())


def _tiene_plan(valor):
    return str(valor).strip() in ("✓", "✔", "SI", "Si", "si", "S", "1", "True")


def _safe_str(valor):
    if pd.isna(valor) if not isinstance(valor, str) else False:
        return ""
    return str(valor).strip()


def importar_inventario(ruta_excel):
    """Importa el inventario general desde LISTADO DE EQUIPOS BIOARG.xlsx"""
    try:
        df = pd.read_excel(ruta_excel, sheet_name="Inventario Equipos", skiprows=3)
        df = df.dropna(subset=["ID Equipo"])

        conn = get_conn()
        importados = 0
        actualizados = 0

        for _, row in df.iterrows():
            codigo = _safe_str(row.get("ID Equipo", ""))
            nombre = _safe_str(row.get("Nombre del Equipo", ""))
            if not codigo or not nombre:
                continue

            marca       = _safe_str(row.get("Marca", ""))
            modelo      = _safe_str(row.get("Modelo", ""))
            nro_serie   = _safe_str(row.get("Número de Serie", ""))
            ubicacion   = _safe_str(row.get("Ubicación Técnica", ""))
            area        = _safe_str(row.get("Área", ""))
            sector      = _safe_str(row.get("SECTOR", ""))
            criticidad  = _safe_str(row.get("Criticidad", ""))
            obs         = _safe_str(row.get("Observaciones", ""))

            tiene_cal   = _tiene_plan(row.get("Plan Calibración", ""))
            frec_cal    = _norm_frec(row.get("Frecuencia Calibración", ""))
            tiene_mant  = _tiene_plan(row.get("Plan Mtto. Preventivo", ""))
            frec_mant   = _norm_frec(row.get("Frecuencia Mtto.", ""))

            fecha_ult = row.get("Último Mtto. Preventivo", None)
            try:
                if pd.isna(fecha_ult):
                    fecha_ult = None
                elif hasattr(fecha_ult, 'strftime'):
                    fecha_ult = fecha_ult.strftime("%Y-%m-%d")
                else:
                    fecha_ult = str(fecha_ult).strip() or None
            except Exception:
                fecha_ult = None

            existing = conn.execute(
                "SELECT id FROM equipos WHERE codigo = ?", (codigo,)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE equipos SET
                        nombre=?, marca=?, modelo=?, nro_serie=?, ubicacion=?,
                        area=?, sector=?, criticidad=?, tiene_calibracion=?,
                        frecuencia_calibracion=?, observaciones=?, activo=1,
                        frecuencia=COALESCE(NULLIF(?, ''), frecuencia)
                    WHERE codigo=?
                """, (nombre, marca, modelo, nro_serie, ubicacion,
                      area, sector, criticidad, 1 if tiene_cal else 0,
                      frec_cal, obs, frec_mant or "", codigo))
                equipo_id = existing["id"]
                actualizados += 1
            else:
                conn.execute("""
                    INSERT INTO equipos (
                        codigo, nombre, marca, modelo, nro_serie, ubicacion,
                        area, sector, criticidad, tiene_calibracion,
                        frecuencia_calibracion, observaciones, frecuencia, activo
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """, (codigo, nombre, marca, modelo, nro_serie, ubicacion,
                      area, sector, criticidad, 1 if tiene_cal else 0,
                      frec_cal, obs, frec_mant or "ANUAL"))
                equipo_id = conn.execute(
                    "SELECT id FROM equipos WHERE codigo = ?", (codigo,)
                ).fetchone()["id"]
                importados += 1

            if tiene_mant and frec_mant:
                plan = conn.execute(
                    "SELECT id FROM plan_mantenimiento WHERE equipo_id = ?", (equipo_id,)
                ).fetchone()
                if plan:
                    conn.execute("""
                        UPDATE plan_mantenimiento
                        SET frecuencia=?, fecha_ultimo_mant=COALESCE(fecha_ultimo_mant, ?)
                        WHERE equipo_id=?
                    """, (frec_mant, fecha_ult, equipo_id))
                else:
                    conn.execute("""
                        INSERT INTO plan_mantenimiento (equipo_id, frecuencia, fecha_ultimo_mant)
                        VALUES (?, ?, ?)
                    """, (equipo_id, frec_mant, fecha_ult))

        conn.commit()
        conn.close()
        print(f"[IMPORTER] Inventario: {importados} nuevos, {actualizados} actualizados.")
        return importados, actualizados

    except Exception as e:
        import traceback
        print(f"[IMPORTER] Error: {e}")
        traceback.print_exc()
        return None, None


if __name__ == "__main__":
    from database import init_db
    init_db()
    importar_excel()
