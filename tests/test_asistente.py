def test_puntaje_y_brechas_sin_ia(perfil, buscador):
    # Sin LLM se usa la detección por alias: todo cuenta como obligatorio.
    from app.asistente import Asistente
    a = Asistente(perfil, buscador, None)
    r = a.analizar_oferta("Requisitos: Python, SQL Server, APIs REST y Angular.", con_consejo=False)
    assert r.brechas == ["Angular"]
    assert 0 < r.puntaje < 100
    assert all(c.evidencia for c in r.coincidencias)


def test_reintenta_si_el_borrador_miente(asistente_con):
    a = asistente_con([
        "Tengo experiencia con React en producción.",           # 1er intento: miente
        "No he trabajado con React, pero sí con JavaScript.",    # 2do intento: corregido
    ])
    r = a.responder("¿Tienes experiencia con React?")
    assert r.aprobada and r.intentos == 2
    assert "React" in a.llm.mensajes[1]  # le pasamos el error al modelo


def test_si_nunca_corrige_lo_marca(asistente_con):
    a = asistente_con(["Uso AWS a diario."] * 3)
    r = a.responder("¿Usas AWS?")
    assert not r.aprobada and r.problemas


# ---------- Multiusuario (Task 5) ----------
import json
from pathlib import Path

from app.asistente import Asistente
from app.perfil import Habilidad, Perfil
from app.rag import crear_buscador_desde_texto
from tests.conftest import LLMFalso

DATOS = Path(__file__).resolve().parent / "datos"
CV_ENFERMERA = "Técnica en Enfermería en Clínica X desde 2023. Atención de 20 pacientes por turno. Toma de muestras."


def _enfermera():
    return Perfil.desde_json(json.loads((DATOS / "perfil_enfermera.json").read_text(encoding="utf-8")))


def _req(nombre, importancia, habilidad=None, alias=None):
    return {"nombre": nombre, "alias": alias or [], "importancia": importancia, "habilidad": habilidad}


def test_puntaje_pondera_obligatorio_doble():
    llm = LLMFalso(["Consejo."], [{"requisitos": [
        _req("Atención de pacientes", "obligatorio", "Atención de pacientes"),
        _req("Curso IAAS", "deseable")]}])
    a = Asistente(_enfermera(), crear_buscador_desde_texto(CV_ENFERMERA), llm)
    r = a.analizar_oferta("Se busca TENS con atención de pacientes. Deseable curso IAAS.")
    assert r.puntaje == 67
    assert r.brechas == ["Curso IAAS"]
    assert r.requisitos[0]["nivel"] == "profesional" and r.requisitos[1]["nivel"] is None
    assert r.consejo == "Consejo."


def test_respuesta_no_puede_afirmar_brecha_de_la_oferta():
    llm = LLMFalso(["Tengo licencia clase D.", "No tengo licencia clase D, pero sí licencia clase B."],
                   [{"requisitos": [_req("Licencia clase D", "obligatorio")]}])
    a = Asistente(_enfermera(), crear_buscador_desde_texto(CV_ENFERMERA), llm)
    r = a.responder("¿Tienes licencia clase D?", oferta="Conductor de ambulancia con licencia clase D.")
    assert r.aprobada and r.intentos == 2


def test_requisito_sin_alias_va_al_mensaje_como_no_tiene():
    llm = LLMFalso(["Respuesta."], [{"requisitos": [_req("Experiencia en pabellón quirúrgico", "obligatorio")]}])
    a = Asistente(_enfermera(), crear_buscador_desde_texto(CV_ENFERMERA), llm)
    a.responder("Cuéntanos tu experiencia", oferta="TENS para pabellón quirúrgico.")
    assert "NO tiene: Experiencia en pabellón quirúrgico" in llm.mensajes[-1]


def test_alias_de_brecha_no_bloquea_habilidad_que_si_tiene(perfil, buscador):
    llm = LLMFalso(["Uso SQL Server con procedimientos almacenados."],
                   [{"requisitos": [_req("SQL avanzado", "obligatorio", None, ["sql", "advanced sql"])]}])
    a = Asistente(perfil, buscador, llm)
    r = a.responder("¿Qué experiencia tienes con bases de datos?", oferta="Buscamos SQL avanzado.")
    assert r.aprobada and r.intentos == 1


def test_prompt_sin_datos_de_bastian():
    a = Asistente(_enfermera(), crear_buscador_desde_texto(CV_ENFERMERA), None)
    assert "Oriont" not in a.sistema and "Bastián" not in a.sistema
    assert "Clínica X" in a.sistema and "Camila" in a.sistema


def test_prompt_de_bastian_habla_de_oriont_en_pasado(perfil, buscador):
    a = Asistente(perfil, buscador, None)
    assert "no está trabajando" in a.sistema and "12 a 3 horas" in a.sistema
