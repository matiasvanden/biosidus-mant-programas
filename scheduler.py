# =============================================================
# scheduler.py - Cálculo de vencimientos y emisión de OTs
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

from datetime import datetime, timedelta, date
from database import get_conn
from config import FRECUENCIAS, DIAS_ALERTA


def calcular_proximo(fecha_ultimo: str, frecuencia: str) -> str:
    """Calcula la próxima fecha de mantenimiento."""
    dias = FRECUENCIAS.get(frecuencia.upper(), 365)
    base = datetime.strptime(fecha_ultimo, "%Y-%m-%d")
    return (base + timedelta(days=dias)).strftime("%Y-%m-%d")


def actualizar_plan():
    """Recalcula fechas próximas para todos los equipos activos."""
    conn = get_conn()
    planes = conn.execute("""
        SELECT p.id, p.equipo_id, p.fecha_ultimo_mant, p.frecuencia
        FROM plan_mantenimiento p
        JOIN equipos e ON e.id = p.equipo_id
        WHERE e.activo = 1
    """).fetchall()

    for p in planes:
        if p["fecha_ultimo_mant"]:
            proximo = calcular_proximo(p["fecha_ultimo_mant"], p["frecuencia"])
            conn.execute(
                "UPDATE plan_mantenimiento SET fecha_proximo_mant = ? WHERE id = ?",
                (proximo, p["id"])
            )

    conn.commit()
    conn.close()
    print("[SCHEDULER] Plan actualizado.")


def get_equipos_por_vencer(dias=None):
    """
    Retorna equipos cuyo próximo mantenimiento vence en los próximos `dias` días.
    Por defecto usa DIAS_ALERTA del config.
    """
    if dias is None:
        dias = DIAS_ALERTA

    hoy = date.today()
    limite = hoy + timedelta(days=dias)

    conn = get_conn()
    rows = conn.execute("""
        SELECT p.*, e.codigo, e.nombre, e.ubicacion, e.marca, e.modelo
        FROM plan_mantenimiento p
        JOIN equipos e ON e.id = p.equipo_id
        WHERE e.activo = 1
          AND p.fecha_proximo_mant IS NOT NULL
          AND p.fecha_proximo_mant <= ?
          AND p.estado != 'CERRADA'
        ORDER BY p.fecha_proximo_mant
    """, (limite.strftime("%Y-%m-%d"),)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_equipos_vencidos():
    """Retorna equipos con mantenimiento vencido."""
    hoy = date.today().strftime("%Y-%m-%d")
    conn = get_conn()
    rows = conn.execute("""
        SELECT p.*, e.codigo, e.nombre, e.ubicacion
        FROM plan_mantenimiento p
        JOIN equipos e ON e.id = p.equipo_id
        WHERE e.activo = 1
          AND p.fecha_proximo_mant < ?
          AND p.estado != 'CERRADA'
        ORDER BY p.fecha_proximo_mant
    """, (hoy,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def generar_nro_ot():
    """Genera número de OT correlativo: OT-2026-001"""
    anio = datetime.now().year
    conn = get_conn()
    ultimo = conn.execute("""
        SELECT nro_ot FROM ordenes_trabajo
        WHERE nro_ot LIKE ?
        ORDER BY id DESC LIMIT 1
    """, (f"OT-{anio}-%",)).fetchone()
    conn.close()

    if ultimo:
        nro = int(ultimo["nro_ot"].split("-")[-1]) + 1
    else:
        nro = 1
    return f"OT-{anio}-{nro:03d}"


def emitir_ot(equipo_id, observaciones=""):
    """Crea una nueva orden de trabajo para un equipo."""
    from pdf_generator import generar_pdf_ot

    nro_ot = generar_nro_ot()
    hoy = datetime.now().strftime("%Y-%m-%d")

    conn = get_conn()

    # Obtener frecuencia del equipo para calcular fecha límite
    equipo = conn.execute(
        "SELECT * FROM equipos WHERE id = ?", (equipo_id,)
    ).fetchone()

    if not equipo:
        conn.close()
        return None

    # Fecha límite = último día del mes en que vence el mantenimiento
    import calendar
    plan = conn.execute(
        "SELECT fecha_proximo_mant FROM plan_mantenimiento WHERE equipo_id = ?", (equipo_id,)
    ).fetchone()

    if plan and plan["fecha_proximo_mant"]:
        fecha_venc = datetime.strptime(plan["fecha_proximo_mant"], "%Y-%m-%d")
        ultimo_dia = calendar.monthrange(fecha_venc.year, fecha_venc.month)[1]
        fecha_limite = fecha_venc.replace(day=ultimo_dia).strftime("%Y-%m-%d")
    else:
        # Si no tiene fecha próxima, usar último día del mes actual
        import calendar as cal
        hoy_dt = datetime.now()
        ultimo_dia = cal.monthrange(hoy_dt.year, hoy_dt.month)[1]
        fecha_limite = hoy_dt.replace(day=ultimo_dia).strftime("%Y-%m-%d")

    conn.execute("""
        INSERT INTO ordenes_trabajo (nro_ot, equipo_id, fecha_emision, fecha_limite, observaciones)
        VALUES (?, ?, ?, ?, ?)
    """, (nro_ot, equipo_id, hoy, fecha_limite, observaciones))

    ot_id = conn.execute(
        "SELECT id FROM ordenes_trabajo WHERE nro_ot = ?", (nro_ot,)
    ).fetchone()["id"]

    conn.commit()
    conn.close()

    # Generar PDF
    pdf_path = generar_pdf_ot(ot_id)
    if pdf_path:
        conn = get_conn()
        conn.execute(
            "UPDATE ordenes_trabajo SET pdf_path = ? WHERE id = ?",
            (pdf_path, ot_id)
        )
        conn.commit()
        conn.close()

    print(f"[SCHEDULER] OT emitida: {nro_ot}")
    return {"id": ot_id, "nro_ot": nro_ot, "pdf_path": pdf_path}


def run_daily_check():
    """
    Tarea diaria: detecta vencimientos próximos, emite OTs y envía alertas.
    Se llama desde run_daily.py via Task Scheduler.
    """
    from email_sender import enviar_alerta_ot
    import logging, os
    from config import LOG_DIR

    log_file = os.path.join(LOG_DIR, f"mant_{datetime.now().strftime('%Y%m%d')}.log")
    logging.basicConfig(filename=log_file, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    logging.info("=== Inicio verificación diaria ===")
    actualizar_plan()

    por_vencer = get_equipos_por_vencer()
    logging.info(f"Equipos por vencer en {DIAS_ALERTA} días: {len(por_vencer)}")

    for equipo in por_vencer:
        # Verificar si ya tiene OT emitida para este ciclo
        conn = get_conn()
        ot_existente = conn.execute("""
            SELECT id FROM ordenes_trabajo
            WHERE equipo_id = ? AND estado IN ('EMITIDA', 'EN PROCESO')
              AND fecha_emision >= date('now', '-7 days')
        """, (equipo["equipo_id"],)).fetchone()
        conn.close()

        if not ot_existente:
            resultado = emitir_ot(equipo["equipo_id"])
            if resultado:
                enviado = enviar_alerta_ot(resultado["id"])
                logging.info(f"OT {resultado['nro_ot']} emitida. Email: {'OK' if enviado else 'FALLO'}")
        else:
            logging.info(f"Equipo {equipo['codigo']} ya tiene OT activa.")

    logging.info("=== Verificación completada ===")
    print(f"[SCHEDULER] Verificación diaria completada. Ver log: {log_file}")


if __name__ == "__main__":
    run_daily_check()
