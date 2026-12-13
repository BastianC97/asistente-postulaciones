"""Lee el texto de un CV en PDF o Word (.docx). Sin OCR."""
from __future__ import annotations

import io
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
MIN_CARACTERES = 200


class ErrorLecturaCV(ValueError):
    """Error con un mensaje pensado para mostrarle a la persona."""


def extraer_texto(nombre_archivo: str, contenido: bytes) -> str:
    if len(contenido) > MAX_BYTES:
        raise ErrorLecturaCV("El archivo pesa más de 2 MB.")
    extension = Path(nombre_archivo or "").suffix.lower()
    try:
        if extension == ".pdf":
            from pypdf import PdfReader
            lector = PdfReader(io.BytesIO(contenido))
            texto = "\n".join((pagina.extract_text() or "") for pagina in lector.pages)
        elif extension == ".docx":
            import docx
            documento = docx.Document(io.BytesIO(contenido))
            texto = "\n".join(p.text for p in documento.paragraphs)
            for tabla in documento.tables:  # muchos CV ponen datos en tablas
                for fila in tabla.rows:
                    texto += "\n" + " | ".join(c.text for c in fila.cells)
        else:
            raise ErrorLecturaCV("Sube un PDF o un Word (.docx), o pega el texto.")
    except ErrorLecturaCV:
        raise
    except Exception as e:  # archivo dañado o con un formato raro
        raise ErrorLecturaCV("No pudimos abrir el archivo. Prueba con otro formato o pega el texto.") from e

    texto = texto.strip()
    if len(texto) < MIN_CARACTERES:
        raise ErrorLecturaCV("No pudimos leer texto del archivo (¿es una imagen escaneada?). "
                             "Pega el contenido del CV.")
    return texto
