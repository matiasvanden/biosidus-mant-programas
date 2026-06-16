# =============================================================
# importer.py - Importación desde Excel
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
#
# Estructura del Excel (PLAN DE MANT. - fila 7 = encabezados):
#   Col B  (1)  = Sector
#   Col C  (2)  = Ubicación Técnica
#   Col D  (3)  = Nombre del Área
#   Col E  (4)  = ID equipo
#   Col F-K(5-10)= N° de operaciones incluidas
#   Col L  (11) = N° de Serie
#   Col M  (12) = Nombre del equipo
#   Col N  (13) = Equipo / Modelo
#   Col R  (17) = Frecuencia Mtto.
#   Col S  (18) = Último Mtto. Preventivo
# =============================================================

import openpyxl
from datetime import datetime, timedelta
from database import get_conn
from config import EXCEL_PATH, FRECUENCIAS

HEADER_ROW = 7   # Fila donde están los encabezados
DATA_ROW_START = 8  # Primera fila de datos

# Índices de columna (base 0)
COL_SECTOR      = 1
COL_UBICACION   = 2
COL_AREA        = 3
COL_ID          = 4
COL_OPS_START   = 5   # Columnas F a K = operaciones
COL_OPS_END     = 11
COL_SERIE       = 11
COL_NOMBRE      = 12
COL_MODELO      = 13
COL_FRECUENCIA  = 17
COL_ULTIMO_MANT = 18


def normalizar_frecuencia(valor):
    if not valor:
        return "ANUAL"
    v = str(valor).strip().upper()
    mapeo = {
        "ANUAL": "ANUAL",
        "SEMESTRAL": "SEMESTRAL",
        "TRIMESTRAL": "TRIMESTRAL",
        "CUATRIMESTRAL": "CUATRIMESTRAL",
        "BIMESTRAL": "BIMESTRAL",
        "MENSUAL": "MENSUAL",
    }
    for clave, frec in mapeo.items():
        if clave in v:
            return frec
    return "ANUAL"


def parsear_fecha(valor):
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d")
    formatos = ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y"]
    for fmt in formatos:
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

    # --- Hoja PLAN DE MANT. ---
    ws_plan = wb["PLAN DE MANT."]
    conn = get_conn()
    equipos_ok = 0

    # Leer operaciones globales de la hoja OPERACIONES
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
        sector    = row[COL_SECTOR]
        ubicacion = row[COL_UBICACION]
        area      = row[COL_AREA]
        serie     = row[COL_SERIE]
        modelo    = row[COL_MODELO]
        frec_raw  = row[COL_FRECUENCIA]
        ult_mant  = row[COL_ULTIMO_MANT]

        # Saltear filas sin ID o nombre
        if not codigo or not nombre:
            continue
        if str(codigo).strip() in ("", "None", "ID"):
            continue

        codigo    = str(codigo).strip()
        nombre    = str(nombre).strip()
        ubicacion_completa = f"{area or ''} - {ubicacion or ''}".strip(" -")
        frecuencia = normalizar_frecuencia(frec_raw)
        fecha_ultimo = parsear_fecha(ult_mant)

        # Calcular próximo si tiene fecha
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
                    nombre=excluded.nombre,
                    ubicacion=excluded.ubicacion,
                    nro_serie=excluded.nro_serie,
                    modelo=excluded.modelo,
                    frecuencia=excluded.frecuencia
            """, (codigo, nombre, ubicacion_completa, serie, modelo, frecuencia))

            equipo_id = conn.execute(
                "SELECT id FROM equipos WHERE codigo = ?", (codigo,)
            ).fetchone()["id"]

            # Insertar o actualizar plan
            existe = conn.execute(
                "SELECT id FROM plan_mantenimiento WHERE equipo_id = ?", (equipo_id,)
            ).fetchone()

            if existe:
                # Solo actualizar fecha si el Excel trae una
                if fecha_ultimo:
                    conn.execute("""
                        UPDATE plan_mantenimiento
                        SET fecha_ultimo_mant=?, fecha_proximo_mant=?, frecuencia=?
                        WHERE equipo_id=?
                    """, (fecha_ultimo, fecha_proximo, frecuencia, equipo_id))
                else:
                    conn.execute("""
                        UPDATE plan_mantenimiento SET frecuencia=? WHERE equipo_id=?
                    """, (frecuencia, equipo_id))
            else:
                conn.execute("""
                    INSERT INTO plan_mantenimiento
                        (equipo_id, fecha_ultimo_mant, fecha_proximo_mant, frecuencia)
                    VALUES (?, ?, ?, ?)
                """, (equipo_id, fecha_ultimo, fecha_proximo, frecuencia))

            # Insertar operaciones del equipo (columnas F-K)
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
    print(f"[IMPORT] ✓ {equipos_ok} equipos importados/actualizados.")
    return True


if __name__ == "__main__":
    from database import init_db
    init_db()
    importar_excel()
