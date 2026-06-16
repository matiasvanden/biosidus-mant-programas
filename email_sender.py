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
