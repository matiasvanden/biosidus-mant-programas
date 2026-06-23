# =============================================================
# run_daily.py - Script para Windows Task Scheduler
# BIOSIDUS ARGENTINA S.A.U. - Sistema de Mantenimiento
# Ejecutar diariamente con: python run_daily.py
# =============================================================

import sys
import os

# Asegurar que el directorio del proyecto esté en el path
sys.path.insert(0, r"D:\biosidus-mant-programas")
os.chdir(r"D:\biosidus-mant-programas")

from database import init_db
from scheduler import run_daily_check
from calibraciones import run_calibracion_check

if __name__ == "__main__":
    init_db()
    run_daily_check()
    run_calibracion_check()
