# =============================================================
# email_sender.py - Envío de alertas por Gmail SMTP
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from database import get_conn
from config import (EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENTS,
                    SMTP_SERVER, SMTP_PORT, EMPRESA_NOMBRE)


def enviar_alerta_ot(ot_id: int) -> bool:
    """Envía email de alerta con PDF adjunto para una OT."""
    conn = get_conn()
    ot = conn.execute("""
        SELECT o.*, e.codigo, e.nombre, e.ubicacion, e.marca, e.modelo
        FROM ordenes_trabajo o
        JOIN equipos e ON e.id = o.equipo_id
        WHERE o.id = ?
    """, (ot_id,)).fetchone()
    conn.close()

    if not ot:
        print(f"[EMAIL] OT {ot_id} no encontrada.")
        return False

    ot = dict(ot)

    asunto = f"[MANT] {ot['nro_ot']} - {ot['nombre']} - Vence: {ot['fecha_limite']}"

    cuerpo = f"""
    <html><body style="font-family: Arial, sans-serif;">
    <h2 style="color: #003366;">{EMPRESA_NOMBRE}</h2>
    <h3>Alerta de Mantenimiento Preventivo</h3>
    <hr>
    <table style="border-collapse: collapse; width: 100%;">
        <tr><td style="padding:6px; font-weight:bold;">N° OT:</td><td style="padding:6px;">{ot['nro_ot']}</td></tr>
        <tr style="background:#f5f5f5;"><td style="padding:6px; font-weight:bold;">Equipo:</td><td style="padding:6px;">{ot['nombre']}</td></tr>
        <tr><td style="padding:6px; font-weight:bold;">Código:</td><td style="padding:6px;">{ot['codigo']}</td></tr>
        <tr style="background:#f5f5f5;"><td style="padding:6px; font-weight:bold;">Ubicación:</td><td style="padding:6px;">{ot.get('ubicacion','')}</td></tr>
        <tr><td style="padding:6px; font-weight:bold;">Fecha emisión:</td><td style="padding:6px;">{ot['fecha_emision']}</td></tr>
        <tr style="background:#f5f5f5;"><td style="padding:6px; font-weight:bold; color:red;">Fecha límite:</td><td style="padding:6px; color:red; font-weight:bold;">{ot['fecha_limite']}</td></tr>
    </table>
    <br>
    <p>Se adjunta la Orden de Trabajo en formato PDF.</p>
    <p style="color:#666; font-size:12px;">Este mensaje fue generado automáticamente por el Sistema de Mantenimiento de {EMPRESA_NOMBRE}.</p>
    </body></html>
    """

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = EMAIL_SENDER
        msg["To"] = ", ".join(EMAIL_RECIPIENTS)
        msg["Subject"] = asunto
        msg.attach(MIMEText(cuerpo, "html"))

        # Adjuntar PDF si existe
        pdf_path = ot.get("pdf_path")
        if pdf_path and os.path.exists(pdf_path):
            with open(pdf_path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            nombre_pdf = os.path.basename(pdf_path)
            part.add_header("Content-Disposition", f"attachment; filename={nombre_pdf}")
            msg.attach(part)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            # Quitar espacios de la contraseña de aplicación
            password = EMAIL_PASSWORD.replace(" ", "")
            server.login(EMAIL_SENDER, password)
            server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENTS, msg.as_string())

        # Marcar email como enviado
        conn = get_conn()
        conn.execute(
            "UPDATE ordenes_trabajo SET email_enviado = 1 WHERE id = ?", (ot_id,)
        )
        conn.commit()
        conn.close()

        print(f"[EMAIL] ✓ Alerta enviada para OT {ot['nro_ot']}")
        return True

    except Exception as e:
        print(f"[EMAIL] ✗ Error al enviar: {e}")
        return False


def enviar_alerta_calibracion(oc_id: int) -> bool:
    """Envía email de alerta con PDF adjunto para una Orden de Calibración."""
    conn = get_conn()
    oc = conn.execute("SELECT * FROM ordenes_calibracion WHERE id = ?", (oc_id,)).fetchone()
    instrumentos = conn.execute("""
        SELECT i.* FROM instrumentos i
        JOIN oc_instrumentos oi ON oi.instrumento_id = i.id
        WHERE oi.oc_id = ?
        ORDER BY i.codigo_interno
    """, (oc_id,)).fetchall()
    conn.close()

    if not oc:
        print(f"[EMAIL] OC {oc_id} no encontrada.")
        return False

    oc = dict(oc)
    instrumentos = [dict(i) for i in instrumentos]

    asunto = f"[CALIB] {oc['nro_oc']} - {oc['equipo_texto']} - Vence: {oc['fecha_limite']}"

    filas_inst = ""
    for inst in instrumentos:
        filas_inst += f"""
        <tr>
            <td style="padding:5px; border:1px solid #ddd;">{inst['codigo_interno']}</td>
            <td style="padding:5px; border:1px solid #ddd;">{inst.get('descripcion','')}</td>
            <td style="padding:5px; border:1px solid #ddd;">{inst.get('ubicacion_tecnica','') or ''}</td>
            <td style="padding:5px; border:1px solid #ddd;">{inst.get('fecha_proxima_calibracion','') or ''}</td>
        </tr>"""

    cuerpo = f"""
    <html><body style="font-family: Arial, sans-serif;">
    <h2 style="color: #003366;">{EMPRESA_NOMBRE}</h2>
    <h3>Alerta de Calibración</h3>
    <hr>
    <p><b>N° OC:</b> {oc['nro_oc']}</p>
    <p><b>Equipo / Área:</b> {oc['equipo_texto']}</p>
    <p><b>Fecha límite:</b> <span style="color:red; font-weight:bold;">{oc['fecha_limite']}</span></p>
    <h4>Instrumentos a calibrar:</h4>
    <table style="border-collapse: collapse; width: 100%;">
        <tr style="background:#003366; color:white;">
            <th style="padding:6px; border:1px solid #ddd;">N° Interno</th>
            <th style="padding:6px; border:1px solid #ddd;">Instrumento</th>
            <th style="padding:6px; border:1px solid #ddd;">Ubicación Técnica</th>
            <th style="padding:6px; border:1px solid #ddd;">Vencimiento</th>
        </tr>
        {filas_inst}
    </table>
    <br>
    <p>Se adjunta la Orden de Calibración en formato PDF.</p>
    <p style="color:#666; font-size:12px;">Mensaje generado automáticamente por el Sistema de Mantenimiento de {EMPRESA_NOMBRE}.</p>
    </body></html>
    """

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = EMAIL_SENDER
        msg["To"] = ", ".join(EMAIL_RECIPIENTS)
        msg["Subject"] = asunto
        msg.attach(MIMEText(cuerpo, "html"))

        pdf_path = oc.get("pdf_path")
        if pdf_path and os.path.exists(pdf_path):
            with open(pdf_path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename={os.path.basename(pdf_path)}")
            msg.attach(part)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD.replace(" ", ""))
            server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENTS, msg.as_string())

        conn = get_conn()
        conn.execute("UPDATE ordenes_calibracion SET email_enviado = 1 WHERE id = ?", (oc_id,))
        conn.commit()
        conn.close()

        print(f"[EMAIL] Alerta de calibración enviada para OC {oc['nro_oc']}")
        return True
    except Exception as e:
        print(f"[EMAIL] Error al enviar calibración: {e}")
        return False


def test_email():
    """Envía un email de prueba para verificar la configuración."""
    try:
        msg = MIMEText("Email de prueba del Sistema de Mantenimiento de BIOSIDUS. Configuración OK.")
        msg["From"] = EMAIL_SENDER
        msg["To"] = EMAIL_SENDER
        msg["Subject"] = "[MANT] Email de prueba - Sistema OK"

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            password = EMAIL_PASSWORD.replace(" ", "")
            server.login(EMAIL_SENDER, password)
            server.sendmail(EMAIL_SENDER, [EMAIL_SENDER], msg.as_string())

        print("[EMAIL] ✓ Email de prueba enviado correctamente.")
        return True
    except Exception as e:
        print(f"[EMAIL] ✗ Error: {e}")
        return False


if __name__ == "__main__":
    test_email()
