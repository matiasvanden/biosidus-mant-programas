# =============================================================
# app.py - Interfaz web Flask
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

from flask import Flask, render_template, redirect, url_for, request, send_file, flash
import os
from datetime import date, timedelta
from config import FLASK_HOST, FLASK_PORT, FLASK_DEBUG, SECRET_KEY
from database import (init_db, get_equipos, get_equipo, get_plan,
                       get_ordenes, cerrar_ot, get_conn)
from scheduler import get_equipos_por_vencer, get_equipos_vencidos, emitir_ot, actualizar_plan
from importer import importar_excel

app = Flask(__name__)
app.secret_key = SECRET_KEY


# ─── DASHBOARD ───────────────────────────────────────────────

@app.route("/")
def index():
    actualizar_plan()
    por_vencer = get_equipos_por_vencer()
    vencidos = get_equipos_vencidos()
    total_equipos = len(get_equipos())
    ordenes_activas = get_ordenes(estado="EMITIDA")

    # Separar por vencer: este mes y próximo mes
    hoy = date.today()
    fin_mes_actual = date(hoy.year, hoy.month, 1) + timedelta(days=32)
    fin_mes_actual = fin_mes_actual.replace(day=1) - timedelta(days=1)

    este_mes = [e for e in por_vencer if e["fecha_proximo_mant"] <= fin_mes_actual.strftime("%Y-%m-%d")]
    proximo_mes = [e for e in por_vencer if e["fecha_proximo_mant"] > fin_mes_actual.strftime("%Y-%m-%d")]

    # Calibraciones (solo resumen para el dashboard, el detalle vive en /calibraciones/plan)
    from calibraciones import get_instrumentos_para_alerta, get_instrumentos_vencidos
    from database import get_instrumentos
    calib_por_vencer = get_instrumentos_para_alerta()
    calib_vencidas = get_instrumentos_vencidos()
    total_instrumentos = len(get_instrumentos())

    return render_template("index.html",
                           por_vencer=por_vencer,
                           este_mes=este_mes,
                           proximo_mes=proximo_mes,
                           vencidos=vencidos,
                           total_equipos=total_equipos,
                           ordenes_activas=len(ordenes_activas),
                           calib_por_vencer=calib_por_vencer,
                           calib_vencidas=calib_vencidas,
                           total_instrumentos=total_instrumentos)


# ─── EQUIPOS ─────────────────────────────────────────────────

@app.route("/equipos")
def equipos():
    lista = get_equipos(solo_activos=False)
    return render_template("equipos.html", equipos=lista)


@app.route("/equipos/<int:eid>")
def detalle_equipo(eid):
    equipo = get_equipo(eid)
    if not equipo:
        flash("Equipo no encontrado.", "danger")
        return redirect(url_for("equipos"))
    from database import get_operaciones_equipo
    operaciones = get_operaciones_equipo(eid)
    conn = get_conn()
    ots = conn.execute("""
        SELECT * FROM ordenes_trabajo WHERE equipo_id = ? ORDER BY fecha_emision DESC
    """, (eid,)).fetchall()
    instrumentos = conn.execute("""
        SELECT * FROM instrumentos WHERE equipo_id = ? ORDER BY codigo_interno
    """, (eid,)).fetchall()
    ocs = conn.execute("""
        SELECT * FROM ordenes_calibracion WHERE equipo_id = ? ORDER BY fecha_emision DESC
    """, (eid,)).fetchall()
    conn.close()
    return render_template("detalle_equipo.html",
                           equipo=equipo,
                           operaciones=operaciones,
                           ots=[dict(o) for o in ots],
                           instrumentos=[dict(i) for i in instrumentos],
                           ocs=[dict(o) for o in ocs])


# ─── PLAN DE MANTENIMIENTO ────────────────────────────────────

@app.route("/plan")
def plan():
    actualizar_plan()
    registros = get_plan()
    hoy = date.today().strftime("%Y-%m-%d")
    limite = (date.today() + timedelta(days=60)).strftime("%Y-%m-%d")
    return render_template("plan.html", registros=registros, hoy=hoy, limite=limite)


# ─── ÓRDENES DE TRABAJO ───────────────────────────────────────

@app.route("/ordenes")
def ordenes():
    estado = request.args.get("estado", None)
    lista = get_ordenes(estado=estado)
    return render_template("ordenes.html", ordenes=lista, estado_filtro=estado)


@app.route("/ordenes/nueva", methods=["GET", "POST"])
def nueva_ot_manual():
    """Crear una OT manual por imprevisto."""
    if request.method == "POST":
        equipo_id = request.form.get("equipo_id")
        obs = request.form.get("observaciones", "")
        if not equipo_id:
            flash("Seleccioná un equipo.", "danger")
            return redirect(url_for("nueva_ot_manual"))

        from email_sender import enviar_alerta_ot
        resultado = emitir_ot(int(equipo_id), obs, manual=True)
        if resultado:
            enviar_alerta_ot(resultado["id"])
            flash(f"OT {resultado['nro_ot']} creada por imprevisto.", "success")
        else:
            flash("Error al crear la OT.", "danger")
        return redirect(url_for("ordenes"))

    equipos_lista = get_equipos()
    return render_template("nueva_ot.html", equipos=equipos_lista)


@app.route("/ordenes/emitir/<int:equipo_id>", methods=["POST"])
def emitir(equipo_id):
    from email_sender import enviar_alerta_ot
    obs = request.form.get("observaciones", "")
    resultado = emitir_ot(equipo_id, obs)
    if resultado:
        enviado = enviar_alerta_ot(resultado["id"])
        msg = f"OT {resultado['nro_ot']} emitida correctamente."
        if enviado:
            msg += " Email enviado."
        else:
            msg += " (Email no pudo enviarse, verificá la configuración.)"
        flash(msg, "success")
    else:
        flash("Error al emitir la OT.", "danger")
    return redirect(url_for("ordenes"))


@app.route("/ordenes/cerrar/<int:ot_id>", methods=["POST"])
def cerrar(ot_id):
    tecnico = request.form.get("tecnico", "")
    obs = request.form.get("observaciones", "")
    cerrar_ot(ot_id, tecnico, obs)

    conn = get_conn()
    ot = conn.execute("SELECT * FROM ordenes_trabajo WHERE id = ?", (ot_id,)).fetchone()
    if ot:
        conn.execute("""
            UPDATE plan_mantenimiento
            SET fecha_ultimo_mant = date('now','localtime'), estado = 'CERRADA'
            WHERE equipo_id = ?
        """, (ot["equipo_id"],))
        conn.commit()
    conn.close()
    actualizar_plan()

    flash("OT cerrada y plan actualizado.", "success")
    return redirect(url_for("ordenes"))


@app.route("/ordenes/eliminar/<int:ot_id>", methods=["POST"])
def eliminar_ot(ot_id):
    conn = get_conn()
    ot = conn.execute("SELECT pdf_path FROM ordenes_trabajo WHERE id = ?", (ot_id,)).fetchone()
    if ot and ot["pdf_path"] and os.path.exists(ot["pdf_path"]):
        try:
            os.remove(ot["pdf_path"])
        except OSError:
            pass
    conn.execute("DELETE FROM historial_ot WHERE ot_id = ?", (ot_id,))
    conn.execute("DELETE FROM ordenes_trabajo WHERE id = ?", (ot_id,))
    conn.commit()
    conn.close()
    flash("Orden de trabajo eliminada.", "success")
    return redirect(url_for("ordenes"))


@app.route("/ordenes/pdf/<int:ot_id>")
def ver_pdf(ot_id):
    conn = get_conn()
    ot = conn.execute("SELECT pdf_path FROM ordenes_trabajo WHERE id = ?", (ot_id,)).fetchone()
    conn.close()
    if ot and ot["pdf_path"] and os.path.exists(ot["pdf_path"]):
        return send_file(ot["pdf_path"], as_attachment=False)
    flash("PDF no encontrado.", "warning")
    return redirect(url_for("ordenes"))


# ─── HISTORIAL ────────────────────────────────────────────────

@app.route("/historial")
def historial():
    conn = get_conn()
    rows = conn.execute("""
        SELECT h.*, o.nro_ot, e.codigo, e.nombre
        FROM historial_ot h
        JOIN ordenes_trabajo o ON o.id = h.ot_id
        JOIN equipos e ON e.id = o.equipo_id
        ORDER BY h.cerrado_en DESC
    """).fetchall()
    conn.close()
    return render_template("historial.html", historial=[dict(r) for r in rows])


# ─── EDITAR FECHA ÚLTIMO MANTENIMIENTO ───────────────────────

@app.route("/equipos/<int:eid>/editar-fecha", methods=["POST"])
def editar_fecha(eid):
    from datetime import datetime, timedelta
    from config import FRECUENCIAS
    fecha_str = request.form.get("fecha_ultimo_mant", "").strip()
    try:
        datetime.strptime(fecha_str, "%Y-%m-%d")
    except ValueError:
        flash("Fecha inválida. Usá el formato AAAA-MM-DD.", "danger")
        return redirect(url_for("detalle_equipo", eid=eid))

    equipo = get_equipo(eid)
    if not equipo:
        flash("Equipo no encontrado.", "danger")
        return redirect(url_for("equipos"))

    dias = FRECUENCIAS.get(equipo["frecuencia"], 365)
    fecha_proximo = (
        datetime.strptime(fecha_str, "%Y-%m-%d") + timedelta(days=dias)
    ).strftime("%Y-%m-%d")

    conn = get_conn()
    conn.execute("""
        UPDATE plan_mantenimiento
        SET fecha_ultimo_mant = ?, fecha_proximo_mant = ?, estado = 'PENDIENTE'
        WHERE equipo_id = ?
    """, (fecha_str, fecha_proximo, eid))
    conn.commit()
    conn.close()

    flash(f"Fecha actualizada. Próximo mantenimiento: {fecha_proximo}", "success")
    return redirect(url_for("detalle_equipo", eid=eid))


# ─── CALIBRACIONES ────────────────────────────────────────────

@app.route("/calibraciones")
def calibraciones():
    from database import get_ordenes_calibracion
    estado = request.args.get("estado", None)
    lista = get_ordenes_calibracion(estado=estado)
    return render_template("calibraciones.html", ordenes=lista, estado_filtro=estado)


@app.route("/calibraciones/instrumentos")
def instrumentos():
    from database import get_instrumentos
    lista = get_instrumentos(solo_activos=False)
    hoy = date.today().strftime("%Y-%m-%d")
    limite = (date.today() + timedelta(days=30)).strftime("%Y-%m-%d")
    return render_template("instrumentos.html", instrumentos=lista, hoy=hoy, limite=limite)


@app.route("/calibraciones/instrumentos/<int:iid>")
def detalle_instrumento(iid):
    from database import get_instrumento
    inst = get_instrumento(iid)
    if not inst:
        flash("Instrumento no encontrado.", "danger")
        return redirect(url_for("instrumentos"))
    return render_template("detalle_instrumento.html", inst=inst)


@app.route("/calibraciones/oc/<int:oc_id>")
def detalle_oc(oc_id):
    from database import get_instrumentos_de_oc, get_conn
    conn = get_conn()
    oc = conn.execute("SELECT * FROM ordenes_calibracion WHERE id = ?", (oc_id,)).fetchone()
    conn.close()
    if not oc:
        flash("Orden de calibración no encontrada.", "danger")
        return redirect(url_for("calibraciones"))
    instrumentos_oc = get_instrumentos_de_oc(oc_id)
    return render_template("detalle_oc.html", oc=dict(oc), instrumentos=instrumentos_oc)


@app.route("/calibraciones/nueva", methods=["GET", "POST"])
def nueva_oc_manual():
    from database import get_instrumentos
    if request.method == "POST":
        from calibraciones import emitir_oc_manual
        ids = request.form.getlist("instrumento_ids")
        obs = request.form.get("observaciones", "")
        if not ids:
            flash("Seleccioná al menos un instrumento.", "danger")
            return redirect(url_for("nueva_oc_manual"))
        resultados = emitir_oc_manual([int(i) for i in ids], obs)
        flash(f"{len(resultados)} orden(es) de calibración creada(s).", "success")
        return redirect(url_for("calibraciones"))

    lista = get_instrumentos()
    return render_template("nueva_oc.html", instrumentos=lista)


@app.route("/calibraciones/cerrar/<int:oc_id>", methods=["POST"])
def cerrar_calibracion(oc_id):
    from database import cerrar_oc
    tecnico = request.form.get("tecnico", "")
    proveedor = request.form.get("proveedor", "")
    obs = request.form.get("observaciones", "")
    cerrar_oc(oc_id, tecnico, proveedor, obs)
    flash("Orden de calibración cerrada. Fechas de instrumentos actualizadas.", "success")
    return redirect(url_for("calibraciones"))


@app.route("/calibraciones/eliminar/<int:oc_id>", methods=["POST"])
def eliminar_oc(oc_id):
    conn = get_conn()
    oc = conn.execute("SELECT pdf_path FROM ordenes_calibracion WHERE id = ?", (oc_id,)).fetchone()
    if oc and oc["pdf_path"] and os.path.exists(oc["pdf_path"]):
        try:
            os.remove(oc["pdf_path"])
        except OSError:
            pass
    conn.execute("DELETE FROM oc_instrumentos WHERE oc_id = ?", (oc_id,))
    conn.execute("DELETE FROM historial_calibracion WHERE oc_id = ?", (oc_id,))
    conn.execute("DELETE FROM ordenes_calibracion WHERE id = ?", (oc_id,))
    conn.commit()
    conn.close()
    flash("Orden de calibración eliminada.", "success")
    return redirect(url_for("calibraciones"))


@app.route("/calibraciones/pdf/<int:oc_id>")
def ver_pdf_calibracion(oc_id):
    conn = get_conn()
    oc = conn.execute("SELECT pdf_path FROM ordenes_calibracion WHERE id = ?", (oc_id,)).fetchone()
    conn.close()
    if oc and oc["pdf_path"] and os.path.exists(oc["pdf_path"]):
        return send_file(oc["pdf_path"], as_attachment=False)
    flash("PDF no encontrado.", "warning")
    return redirect(url_for("calibraciones"))


# ─── IMPORTAR EXCEL ───────────────────────────────────────────

@app.route("/importar", methods=["POST"])
def importar():
    from importer import importar_inventario
    from calibraciones import importar_calibraciones
    from config import EXCEL_INVENTARIO_PATH, EXCEL_CALIBRACIONES_PATH
    import os

    mensajes = []
    errores = []

    # 1. Importar plan de mantenimiento preventivo
    ok = importar_excel()
    if ok:
        mensajes.append("Plan de mantenimiento actualizado.")
    else:
        errores.append("No se pudo leer el Excel de mantenimiento preventivo.")

    # 2. Importar inventario general si el archivo existe
    if os.path.exists(EXCEL_INVENTARIO_PATH):
        importados, actualizados = importar_inventario(EXCEL_INVENTARIO_PATH)
        if importados is not None:
            mensajes.append(f"Inventario: {importados} nuevos, {actualizados} actualizados.")
        else:
            errores.append("No se pudo leer el Excel de inventario de equipos.")
    else:
        errores.append(f"No se encontró el inventario en: {EXCEL_INVENTARIO_PATH}")

    # 3. Importar plan de calibraciones si el archivo existe
    if os.path.exists(EXCEL_CALIBRACIONES_PATH):
        r = importar_calibraciones(EXCEL_CALIBRACIONES_PATH)
        if r is not None:
            msg = f"Calibraciones: {r['nuevos']} nuevos, {r['actualizados']} actualizados."
            if r["sin_vinculo"]:
                msg += f" ({len(r['sin_vinculo'])} instrumentos sin equipo vinculado)"
            mensajes.append(msg)
        else:
            errores.append("No se pudo leer el Excel de calibraciones.")
    else:
        errores.append(f"No se encontró el plan de calibraciones en: {EXCEL_CALIBRACIONES_PATH}")

    actualizar_plan()

    if mensajes:
        flash(" | ".join(mensajes), "success")
    if errores:
        flash(" | ".join(errores), "warning")

    return redirect(url_for("index"))


# ─── INICIO ───────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    print(f"\n{'='*50}")
    print(f"  {' Sistema de Mantenimiento ':^48}")
    print(f"  {'BIOSIDUS ARGENTINA S.A.U.':^48}")
    print(f"{'='*50}")
    print(f"  Abrí el navegador en: http://localhost:{FLASK_PORT}")
    print(f"{'='*50}\n")
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
