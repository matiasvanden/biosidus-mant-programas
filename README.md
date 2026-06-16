# Sistema de Mantenimiento - BIOSIDUS ARGENTINA S.A.U.

Aplicación web interna para la gestión de mantenimiento preventivo de equipos del área de Mantenimiento y Calibraciones.

## Funcionalidades

- Dashboard con equipos por vencer y vencidos
- Gestión de equipos y plan de mantenimiento
- Emisión y cierre de Órdenes de Trabajo (OT)
- Generación de PDFs por OT
- Envío de alertas por email
- Importación de plan desde Excel
- Historial de mantenimientos

## Tecnologías

- Python 3 + Flask
- SQLite
- ReportLab (PDFs)
- OpenPyXL / Pandas (Excel)

## Configuración

Copiá `config.example.py` como `config.py` y completá los datos locales (rutas, credenciales de email, etc.). Este archivo **no se versiona** por seguridad.

## Uso

```bash
pip install -r requirements.txt
python app.py
```

Abrí el navegador en `http://localhost:5000`.
