# =============================================================
# pdf_generator.py - Generación de PDFs de Órdenes de Trabajo
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# =============================================================

import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                 Paragraph, Spacer, HRFlowable)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from database import get_conn, get_operaciones_equipo
from config import PDF_DIR, EMPRESA_NOMBRE, EMPRESA_AREA


def generar_pdf_ot(ot_id: int) -> str | None:
    """Genera el PDF de una OT y retorna la ruta del archivo."""
    conn = get_conn()
    ot = conn.execute("""
        SELECT o.*, e.codigo, e.nombre, e.ubicacion, e.marca, e.modelo, e.nro_serie, e.frecuencia
        FROM ordenes_trabajo o
        JOIN equipos e ON e.id = o.equipo_id
        WHERE o.id = ?
    """, (ot_id,)).fetchone()
    conn.close()

    if not ot:
        return None

    ot = dict(ot)
    operaciones = get_operaciones_equipo(ot["equipo_id"])

    nombre_pdf = f"{ot['nro_ot'].replace('-','_')}.pdf"
    pdf_path = os.path.join(PDF_DIR, nombre_pdf)

    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        rightMargin=1.5*cm,
        leftMargin=1.5*cm,
        topMargin=1.5*cm,
        bottomMargin=1.5*cm
    )

    styles = getSampleStyleSheet()
    story = []

    # Colores corporativos BIOSIDUS
    AZUL = colors.HexColor("#003366")
    AZUL_CLARO = colors.HexColor("#D6E4F0")
    GRIS = colors.HexColor("#F5F5F5")
    NEGRO = colors.black

    # --- ENCABEZADO ---
    encabezado_data = [
        [
            Paragraph(f"<b>{EMPRESA_NOMBRE}</b><br/><font size=9>{EMPRESA_AREA}</font>",
                      ParagraphStyle("enc", fontSize=12, textColor=colors.white, alignment=TA_LEFT)),
            Paragraph(f"<b>ORDEN DE TRABAJO</b><br/><font size=14>{ot['nro_ot']}</font>",
                      ParagraphStyle("ot", fontSize=11, textColor=colors.white, alignment=TA_RIGHT))
        ]
    ]
    t_enc = Table(encabezado_data, colWidths=[12*cm, 6*cm])
    t_enc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), AZUL),
        ("PADDING", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(t_enc)
    story.append(Spacer(1, 0.4*cm))

    # --- DATOS DEL EQUIPO ---
    def fila(label, valor):
        return [
            Paragraph(f"<b>{label}</b>", ParagraphStyle("lbl", fontSize=9, textColor=AZUL)),
            Paragraph(str(valor or ""), ParagraphStyle("val", fontSize=9))
        ]

    datos_equipo = [
        [Paragraph("<b>DATOS DEL EQUIPO</b>",
                   ParagraphStyle("sec", fontSize=10, textColor=colors.white)), ""],
        fila("Código:", ot["codigo"]),
        fila("Equipo:", ot["nombre"]),
        fila("Ubicación:", ot.get("ubicacion", "")),
        fila("Marca / Modelo:", f"{ot.get('marca','') or ''} / {ot.get('modelo','') or ''}"),
        fila("N° Serie:", ot.get("nro_serie", "")),
        fila("Frecuencia:", ot.get("frecuencia", "")),
    ]

    t_equipo = Table(datos_equipo, colWidths=[4*cm, 14*cm])
    t_equipo.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("SPAN", (0, 0), (-1, 0)),
        ("BACKGROUND", (0, 1), (-1, -1), GRIS),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(t_equipo)
    story.append(Spacer(1, 0.4*cm))

    # --- DATOS DE LA OT ---
    datos_ot = [
        [Paragraph("<b>DATOS DE LA ORDEN</b>",
                   ParagraphStyle("sec2", fontSize=10, textColor=colors.white)), ""],
        fila("Fecha de emisión:", ot["fecha_emision"]),
        fila("Fecha límite:", ot.get("fecha_limite", "")),
        fila("Estado:", ot.get("estado", "EMITIDA")),
        fila("Observaciones:", ot.get("observaciones", "")),
    ]

    t_ot = Table(datos_ot, colWidths=[4*cm, 14*cm])
    t_ot.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("SPAN", (0, 0), (-1, 0)),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(t_ot)
    story.append(Spacer(1, 0.4*cm))

    # --- OPERACIONES ---
    ops_header = [
        Paragraph("<b>OPERACIONES A REALIZAR</b>",
                  ParagraphStyle("sec3", fontSize=10, textColor=colors.white)),
        Paragraph("<b>TIPO</b>", ParagraphStyle("th", fontSize=9, textColor=colors.white, alignment=TA_CENTER)),
        Paragraph("<b>REALIZADO</b>", ParagraphStyle("th", fontSize=9, textColor=colors.white, alignment=TA_CENTER)),
        Paragraph("<b>OBSERVACIONES</b>", ParagraphStyle("th", fontSize=9, textColor=colors.white, alignment=TA_CENTER)),
    ]

    ops_data = [ops_header]
    for i, op in enumerate(operaciones):
        ops_data.append([
            Paragraph(f"{i+1}. {op['descripcion']}",
                      ParagraphStyle("op", fontSize=8)),
            Paragraph(str(op.get("tipo") or ""), ParagraphStyle("opt", fontSize=8, alignment=TA_CENTER)),
            "",  # checkbox realizado
            "",  # observaciones
        ])

    if not operaciones:
        ops_data.append([
            Paragraph("Sin operaciones registradas.", ParagraphStyle("noop", fontSize=8, textColor=colors.grey)),
            "", "", ""
        ])

    t_ops = Table(ops_data, colWidths=[9*cm, 2.5*cm, 2.5*cm, 4*cm])
    t_ops.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("SPAN", (0, 0), (0, 0)),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("MINROWHEIGHT", (0, 1), (-1, -1), 0.7*cm),
    ]))
    story.append(t_ops)
    story.append(Spacer(1, 0.6*cm))

    # --- FIRMAS ---
    firmas_data = [[
        Paragraph("Técnico responsable:\n\n\n_______________________\nFirma / Aclaración",
                  ParagraphStyle("firma", fontSize=9, alignment=TA_CENTER)),
        Paragraph("Supervisor:\n\n\n_______________________\nFirma / Aclaración",
                  ParagraphStyle("firma2", fontSize=9, alignment=TA_CENTER)),
        Paragraph(f"Fecha de realización:\n\n\n___  /___  /______",
                  ParagraphStyle("fecha", fontSize=9, alignment=TA_CENTER)),
    ]]
    t_firmas = Table(firmas_data, colWidths=[6*cm, 6*cm, 6*cm])
    t_firmas.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("PADDING", (0, 0), (-1, -1), 10),
        ("BACKGROUND", (0, 0), (-1, -1), GRIS),
    ]))
    story.append(t_firmas)

    # --- PIE DE PÁGINA ---
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=AZUL))
    story.append(Paragraph(
        f"<font size=7 color='grey'>Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')} | {EMPRESA_NOMBRE} | Documento interno - No reproducir sin autorización</font>",
        ParagraphStyle("pie", fontSize=7, textColor=colors.grey, alignment=TA_CENTER)
    ))

    doc.build(story)
    print(f"[PDF] ✓ Generado: {pdf_path}")
    return pdf_path


if __name__ == "__main__":
    # Test: generar PDF de la primera OT existente
    conn = get_conn()
    ot = conn.execute("SELECT id FROM ordenes_trabajo LIMIT 1").fetchone()
    conn.close()
    if ot:
        generar_pdf_ot(ot["id"])
    else:
        print("[PDF] No hay OTs en la base de datos aún.")
