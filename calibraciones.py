# =============================================================
# calibraciones.py - Importación, alertas y OC de calibración
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

import re
import calendar
import openpyxl
from datetime import datetime, timedelta, date
from database import get_conn
from config import FRECUENCIAS

# Estructura del Excel de calibraciones (encabezados en fila 7, datos desde fila 9)
HEADER_ROW = 7
DATA_ROW_START = 9

COL = {
    "codigo_interno": 1,      # A
    "descripcion": 2,         # B
    "frecuencia": 3,          # C
    "marca": 4,               # D
    "modelo": 5,              # E
    "nro_serie": 6,           # F
    "resolucion": 7,          # G
    "rangos_instrumento": 8,  # H
    "rangos_uso": 9,          # I
    "puntos_control": 10,     # J
    "tolerancias": 11,        # K
    "sector": 12,             # L
    "ubicacion": 13,          # M
    "ubicacion_tecnica": 14,  # N
    "equipo_texto": 15,       # O
    "modelo_equipo": 16,      # P
    "nro_serie_equipo": 17,   # Q
    "fecha_calibracion": 19,  # S
    "vencimiento": 20,        # T
}


def _val(celda):
    if celda is None:
        return ""
    return str(celda).strip()


def _fecha(celda):
    if celda is None:
        return None
    if isinstance(celda, datetime):
        return celda.strftime("%Y-%m-%d")
    for fmt in ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"]:
        try:
            return datetime.strptime(str(celda).strip(), fmt).strftime("%Y-%m-%d")
        except Exception:
            pass
    return None


def _normalizar_frecuencia(valor):
    v = _val(valor).upper()
    for clave in ["ANUAL", "SEMESTRAL", "TRIMESTRAL", "CUATRIMESTRAL", "BIMESTRAL", "MENSUAL"]:
        if clave in v:
            return clave
    return "ANUAL"


def _buscar_equipo_id(conn, equipo_texto):
    """Busca el equipo en la tabla equipos por el código BA### dentro del texto de columna O."""
    m = re.search(r'(BA\d+)', equipo_texto, re.IGNORECASE)
    if not m:
        return None
    codigo = m.group(1).upper()
    row = conn.execute("SELECT id FROM equipos WHERE UPPER(codigo) = ?", (codigo,)).fetchone()
    return row["id"] if row else None


def importar_calibraciones(ruta_excel):
    """Importa los instrumentos del plan de calibraciones. Datos hasta la columna T."""
    try:
        wb = openpyxl.load_workbook(ruta_excel, data_only=True)
    except FileNotFoundError:
        print(f"[CALIB] No se encontró: {ruta_excel}")
        return None

    ws = wb["PLAN DE CALIBRACIONES"]
    conn = get_conn()
    nuevos = 0
    actualizados = 0
    sin_vinculo = []

    for r in range(DATA_ROW_START, ws.max_row + 1):
        codigo = _val(ws.cell(row=r, column=COL["codigo_interno"]).value)
        if not codigo:
            continue

        descripcion = _val(ws.cell(row=r, column=COL["descripcion"]).value)
        frecuencia  = _normalizar_frecuencia(ws.cell(row=r, column=COL["frecuencia"]).value)
        marca       = _val(ws.cell(row=r, column=COL["marca"]).value)
        modelo      = _val(ws.cell(row=r, column=COL["modelo"]).value)
        nro_serie   = _val(ws.cell(row=r, column=COL["nro_serie"]).value)
        resolucion  = _val(ws.cell(row=r, column=COL["resolucion"]).value)
        rangos_inst = _val(ws.cell(row=r, column=COL["rangos_instrumento"]).value)
        rangos_uso  = _val(ws.cell(row=r, column=COL["rangos_uso"]).value)
        puntos      = _val(ws.cell(row=r, column=COL["puntos_control"]).value)
        tolerancias = _val(ws.cell(row=r, column=COL["tolerancias"]).value)
        sector      = _val(ws.cell(row=r, column=COL["sector"]).value)
        ubicacion   = _val(ws.cell(row=r, column=COL["ubicacion"]).value)
        ubic_tec    = _val(ws.cell(row=r, column=COL["ubicacion_tecnica"]).value)
        equipo_txt  = _val(ws.cell(row=r, column=COL["equipo_texto"]).value)
        modelo_eq   = _val(ws.cell(row=r, column=COL["modelo_equipo"]).value)
        serie_eq    = _val(ws.cell(row=r, column=COL["nro_serie_equipo"]).value)
        fecha_cal   = _fecha(ws.cell(row=r, column=COL["fecha_calibracion"]).value)
        vencimiento = _fecha(ws.cell(row=r, column=COL["vencimiento"]).value)

        equipo_id = _buscar_equipo_id(conn, equipo_txt)
        if equipo_id is None:
            sin_vinculo.append(f"{codigo} → '{equipo_txt}'")

        existing = conn.execute(
            "SELECT id FROM instrumentos WHERE codigo_interno = ?", (codigo,)
        ).fetchone()

        campos = (descripcion, frecuencia, marca, modelo, nro_serie, resolucion,
                  rangos_inst, rangos_uso, puntos, tolerancias, sector, ubicacion,
                  ubic_tec, equipo_txt, equipo_id, modelo_eq, serie_eq,
                  fecha_cal, vencimiento)

        if existing:
            conn.execute("""
                UPDATE instrumentos SET
                    descripcion=?, frecuencia_calibracion=?, marca=?, modelo=?, nro_serie=?,
                    resolucion=?, rangos_instrumento=?, rangos_uso=?, puntos_control=?,
                    tolerancias=?, sector=?, ubicacion=?, ubicacion_tecnica=?, equipo_texto=?,
                    equipo_id=?, modelo_equipo=?, nro_serie_equipo=?,
                    fecha_ultima_calibracion=?, fecha_proxima_calibracion=?, activo=1
                WHERE codigo_interno=?
            """, campos + (codigo,))
            actualizados += 1
        else:
            conn.execute("""
                INSERT INTO instrumentos (
                    descripcion, frecuencia_calibracion, marca, modelo, nro_serie,
                    resolucion, rangos_instrumento, rangos_uso, puntos_control,
                    tolerancias, sector, ubicacion, ubicacion_tecnica, equipo_texto,
                    equipo_id, modelo_equipo, nro_serie_equipo,
                    fecha_ultima_calibracion, fecha_proxima_calibracion, codigo_interno, activo
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)
            """, campos + (codigo,))
            nuevos += 1

    conn.commit()
    conn.close()
    print(f"[CALIB] Instrumentos: {nuevos} nuevos, {actualizados} actualizados.")
    if sin_vinculo:
        print(f"[CALIB] Sin vínculo a equipo del listado ({len(sin_vinculo)}): {sin_vinculo}")
    return {"nuevos": nuevos, "actualizados": actualizados, "sin_vinculo": sin_vinculo}


# ─── Alertas y emisión de Órdenes de Calibración ──────────────────────────────

def _proximo_mes(hoy):
    if hoy.month == 12:
        return hoy.year + 1, 1
    return hoy.year, hoy.month + 1


def get_instrumentos_para_alerta():
    """Instrumentos cuya calibración vence el próximo mes calendario."""
    hoy = date.today()
    anio, mes = _proximo_mes(hoy)
    ultimo_dia = calendar.monthrange(anio, mes)[1]
    desde = f"{anio}-{mes:02d}-01"
    hasta = f"{anio}-{mes:02d}-{ultimo_dia:02d}"

    conn = get_conn()
    rows = conn.execute("""
        SELECT * FROM instrumentos
        WHERE activo = 1
          AND fecha_proxima_calibracion IS NOT NULL
          AND fecha_proxima_calibracion BETWEEN ? AND ?
        ORDER BY equipo_texto, codigo_interno
    """, (desde, hasta)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_instrumentos_vencidos():
    hoy = date.today().strftime("%Y-%m-%d")
    conn = get_conn()
    rows = conn.execute("""
        SELECT * FROM instrumentos
        WHERE activo = 1
          AND fecha_proxima_calibracion IS NOT NULL
          AND fecha_proxima_calibracion < ?
        ORDER BY fecha_proxima_calibracion
    """, (hoy,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def generar_nro_oc():
    anio = datetime.now().year
    conn = get_conn()
    ultimo = conn.execute("""
        SELECT nro_oc FROM ordenes_calibracion
        WHERE nro_oc LIKE ? ORDER BY id DESC LIMIT 1
    """, (f"OC-{anio}-%",)).fetchone()
    conn.close()
    if ultimo:
        nro = int(ultimo["nro_oc"].split("-")[-1]) + 1
    else:
        nro = 1
    return f"OC-{anio}-{nro:03d}"


def emitir_oc(instrumentos, observaciones=""):
    """
    Crea una Orden de Calibración para un grupo de instrumentos del mismo equipo.
    `instrumentos` es una lista de dicts (deben compartir el mismo equipo_texto).
    """
    from pdf_generator import generar_pdf_calibracion

    if not instrumentos:
        return None

    nro_oc = generar_nro_oc()
    hoy = datetime.now().strftime("%Y-%m-%d")
    equipo_texto = instrumentos[0]["equipo_texto"]
    equipo_id = instrumentos[0].get("equipo_id")

    # Fecha límite = último día del mes de vencimiento del instrumento más próximo
    fechas = [i["fecha_proxima_calibracion"] for i in instrumentos if i.get("fecha_proxima_calibracion")]
    if fechas:
        fmin = min(fechas)
        fdt = datetime.strptime(fmin, "%Y-%m-%d")
        ultimo_dia = calendar.monthrange(fdt.year, fdt.month)[1]
        fecha_limite = fdt.replace(day=ultimo_dia).strftime("%Y-%m-%d")
    else:
        fecha_limite = None

    conn = get_conn()
    conn.execute("""
        INSERT INTO ordenes_calibracion (nro_oc, equipo_texto, equipo_id, fecha_emision, fecha_limite, observaciones)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (nro_oc, equipo_texto, equipo_id, hoy, fecha_limite, observaciones))
    oc_id = conn.execute("SELECT id FROM ordenes_calibracion WHERE nro_oc = ?", (nro_oc,)).fetchone()["id"]

    for inst in instrumentos:
        conn.execute(
            "INSERT INTO oc_instrumentos (oc_id, instrumento_id) VALUES (?, ?)",
            (oc_id, inst["id"])
        )
    conn.commit()
    conn.close()

    pdf_path = generar_pdf_calibracion(oc_id)
    if pdf_path:
        conn = get_conn()
        conn.execute("UPDATE ordenes_calibracion SET pdf_path = ? WHERE id = ?", (pdf_path, oc_id))
        conn.commit()
        conn.close()

    print(f"[CALIB] OC emitida: {nro_oc} ({len(instrumentos)} instrumentos)")
    return {"id": oc_id, "nro_oc": nro_oc, "pdf_path": pdf_path}


def _agrupar_por_equipo(instrumentos):
    """Agrupa instrumentos por el texto del equipo (columna O)."""
    grupos = {}
    for inst in instrumentos:
        clave = (inst["equipo_texto"] or "").strip().upper()
        grupos.setdefault(clave, []).append(inst)
    return grupos


def emitir_oc_manual(instrumento_ids, observaciones=""):
    """Crea una OC manual con instrumentos elegidos. Los agrupa por equipo."""
    from email_sender import enviar_alerta_calibracion
    conn = get_conn()
    instrumentos = []
    for iid in instrumento_ids:
        row = conn.execute("SELECT * FROM instrumentos WHERE id = ?", (iid,)).fetchone()
        if row:
            instrumentos.append(dict(row))
    conn.close()

    resultados = []
    for _, grupo in _agrupar_por_equipo(instrumentos).items():
        res = emitir_oc(grupo, observaciones)
        if res:
            enviar_alerta_calibracion(res["id"])
            resultados.append(res)
    return resultados


def run_calibracion_check():
    """Verificación diaria de calibraciones: vencen el próximo mes → emite OC + email."""
    from email_sender import enviar_alerta_calibracion
    import logging, os
    from config import LOG_DIR

    log_file = os.path.join(LOG_DIR, f"calib_{datetime.now().strftime('%Y%m%d')}.log")
    logging.basicConfig(filename=log_file, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    logging.info("=== Inicio verificación calibraciones ===")

    por_vencer = get_instrumentos_para_alerta()
    grupos = _agrupar_por_equipo(por_vencer)
    logging.info(f"Equipos con calibraciones por vencer: {len(grupos)}")

    hoy = date.today()
    anio, mes = _proximo_mes(hoy)
    mes_ym = f"{anio}-{mes:02d}"

    for clave, grupo in grupos.items():
        equipo_texto = grupo[0]["equipo_texto"]
        # Evitar duplicados: ya hay una OC activa para este equipo y mes
        conn = get_conn()
        existente = conn.execute("""
            SELECT id FROM ordenes_calibracion
            WHERE UPPER(equipo_texto) = ? AND estado IN ('EMITIDA', 'EN PROCESO')
              AND strftime('%Y-%m', fecha_limite) = ?
        """, (clave, mes_ym)).fetchone()
        conn.close()

        if existente:
            logging.info(f"Equipo '{equipo_texto}' ya tiene OC para {mes_ym}.")
            continue

        res = emitir_oc(grupo)
        if res:
            enviado = enviar_alerta_calibracion(res["id"])
            logging.info(f"OC {res['nro_oc']} emitida ({len(grupo)} instrum.). Email: {'OK' if enviado else 'FALLO'}")

    logging.info("=== Verificación de calibraciones completada ===")
    print("[CALIB] Verificación de calibraciones completada.")


if __name__ == "__main__":
    run_calibracion_check()
