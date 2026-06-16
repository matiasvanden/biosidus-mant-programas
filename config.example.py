# =============================================================
# config.example.py - Plantilla de configuración
# Copiá este archivo como config.py y completá tus datos locales
# NUNCA subas config.py al repositorio
# =============================================================

import os

# --- Rutas base ---
BASE_DIR = r"C:\ruta\al\proyecto"
DB_PATH = os.path.join(BASE_DIR, "biosidus_mant.db")
EXCEL_PATH = os.path.join(BASE_DIR, "PLAN PREVENTIVOS EQUIPOS BIOARG .xlsx")
PDF_DIR = os.path.join(BASE_DIR, "pdfs_ot")
LOG_DIR = os.path.join(BASE_DIR, "logs")

# --- Configuración de Email Gmail ---
EMAIL_SENDER = "tu_email@gmail.com"
EMAIL_PASSWORD = "xxxx xxxx xxxx xxxx"  # Contraseña de aplicación de Google
EMAIL_RECIPIENTS = [
    "destinatario@empresa.com",
]
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

# --- Días de anticipación para alertas ---
DIAS_ALERTA = 30

# --- Frecuencias de mantenimiento (en días) ---
FRECUENCIAS = {
    "MENSUAL": 30,
    "BIMESTRAL": 60,
    "TRIMESTRAL": 90,
    "CUATRIMESTRAL": 120,
    "SEMESTRAL": 180,
    "ANUAL": 365,
}

# --- Flask ---
FLASK_HOST = "0.0.0.0"
FLASK_PORT = 5000
FLASK_DEBUG = False
SECRET_KEY = "cambia-esta-clave-por-una-segura"

# --- Empresa ---
EMPRESA_NOMBRE = "BIOSIDUS ARGENTINA S.A.U."
EMPRESA_AREA = "Mantenimiento y Calibraciones"
