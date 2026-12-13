import io
from pathlib import Path

import docx
import pytest

from app.lectura_cv import ErrorLecturaCV, extraer_texto

DATOS = Path(__file__).resolve().parent / "datos"
TEXTO = ("Camila Rojas. Técnica en Enfermería con 3 años de experiencia en Clínica X. "
         "Atención de pacientes, toma de muestras y registro clínico. Curso de ventilación mecánica. "
         "Trabajo en equipo con médicos y enfermeras en turnos rotativos de 12 horas.")


def _pdf_con_texto(texto: str | None) -> bytes:
    """PDF mínimo de una página escrito a mano. Sin texto si texto es None."""
    contenido = (f"BT /F1 10 Tf 40 750 Td ({texto}) Tj ET" if texto else "").encode("latin-1")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(contenido)).encode() + b" >>\nstream\n" + contenido + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    salida, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objetos, 1):
        offsets.append(len(salida))
        salida += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    salida += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    salida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return salida


def _docx(parrafos: list[str]) -> bytes:
    d = docx.Document()
    for p in parrafos:
        d.add_paragraph(p)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def test_lee_docx():
    contenido = _docx(["Camila Rojas", TEXTO, "Habilidades: atención de pacientes"])
    (DATOS / "cv_prueba.docx").write_bytes(contenido)  # lo usa la verificación de la página
    texto = extraer_texto("cv.docx", contenido)
    assert "Camila Rojas" in texto and "toma de muestras" in texto and "atención de pacientes" in texto


def test_lee_pdf_con_texto():
    texto = extraer_texto("CV.PDF", _pdf_con_texto(TEXTO.replace("é", "e").replace("á", "a").replace("ó", "o")))
    assert "Tecnica en Enferm" in texto and "toma de muestras" in texto


def test_pdf_escaneado_pide_pegar_texto():
    with pytest.raises(ErrorLecturaCV, match="escaneada"):
        extraer_texto("cv.pdf", _pdf_con_texto(None))


def test_archivo_muy_grande():
    with pytest.raises(ErrorLecturaCV, match="2 MB"):
        extraer_texto("cv.pdf", b"x" * (2 * 1024 * 1024 + 1))


def test_formato_no_soportado():
    with pytest.raises(ErrorLecturaCV, match="PDF o un Word"):
        extraer_texto("cv.png", b"\x89PNG")


def test_archivo_corrupto_da_error_claro():
    with pytest.raises(ErrorLecturaCV):
        extraer_texto("cv.pdf", b"esto no es un pdf")
