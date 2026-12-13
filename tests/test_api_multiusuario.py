import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api
from tests.conftest import LLMFalso

DATOS = Path(__file__).resolve().parent / "datos"
PERFIL = json.loads((DATOS / "perfil_enfermera.json").read_text(encoding="utf-8"))
CV = ("Camila Rojas Soto · camila.rojas@gmail.com · RUT 15.432.876-K\n"
      "Técnica en Enfermería en Clínica X desde 2023. Atención de 20 pacientes por turno, toma de muestras, "
      "registro clínico y apoyo en procedimientos. Curso de ventilación mecánica. Turnos rotativos de 12 horas. "
      "Manejo de fichas electrónicas y coordinación con el equipo médico.")


@pytest.fixture
def cliente():
    falso = LLMFalso(["Consejo."] * 60, [
        {"nombre": "Camila Rojas Soto", "anios_experiencia": 3, "trabajo_actual": "Clínica X",
         "habilidades": [{"nombre": "Atención de pacientes", "nivel": "profesional", "alias": ["pacientes"]}]},
        {"requisitos": [{"nombre": "Atención de pacientes", "alias": [], "importancia": "obligatorio",
                         "habilidad": "Atención de pacientes"}]},
    ] + [{"requisitos": []}] * 60)
    api.app.dependency_overrides[api.obtener_llm_base] = lambda: falso
    api.limite.reiniciar()
    yield TestClient(api.app), falso
    api.app.dependency_overrides.clear()


def test_perfil_desde_texto_devuelve_cv_limpio(cliente):
    c, falso = cliente
    r = c.post("/perfil/desde-cv", data={"texto": CV})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["perfil"]["nombre"] == "Camila" and d["perfil"]["trabajo_actual"] == "Clínica X"
    assert "camila.rojas@gmail.com" not in d["cv_texto"] and "15.432.876-K" not in d["cv_texto"]
    assert "camila.rojas@gmail.com" not in falso.mensajes[0]


def test_perfil_desde_archivo_no_soportado(cliente):
    c, _ = cliente
    r = c.post("/perfil/desde-cv", files={"archivo": ("cv.png", b"\x89PNG", "image/png")})
    assert r.status_code == 400 and "PDF o un Word" in r.json()["detail"]


def test_perfil_sin_archivo_ni_texto(cliente):
    c, _ = cliente
    assert c.post("/perfil/desde-cv", data={"texto": "hola"}).status_code == 400


def test_analizar_con_perfil_de_otro_rubro(cliente):
    c, falso = cliente
    falso.json_respuestas.pop(0)  # saltamos el perfil
    r = c.post("/analizar", json={"oferta": "Se busca TENS con atención de pacientes en clínica.",
                                  "perfil": PERFIL, "cv_texto": CV})
    assert r.status_code == 200, r.text
    assert r.json()["puntaje"] == 100 and r.json()["requisitos"][0]["habilidad"] == "Atención de pacientes"


def test_perfil_invalido_da_400(cliente):
    c, _ = cliente
    malo = dict(PERFIL, habilidades=[{"nombre": "X", "nivel": "experto"}])
    r = c.post("/analizar", json={"oferta": "Oferta cualquiera de trabajo en clínica", "perfil": malo})
    assert r.status_code == 400


def test_limite_por_ip(cliente):
    c, _ = cliente
    ok = [c.post("/analizar", json={"oferta": "Oferta de prueba número " + str(i) + " para TENS",
                                     "perfil": PERFIL}).status_code for i in range(41)]
    assert ok[:40] == [200] * 40 and ok[40] == 429


def test_clave_propia_no_cuenta_para_el_limite(cliente, monkeypatch):
    c, falso = cliente
    monkeypatch.setattr(api, "_llm_con_clave", lambda clave: falso)
    api.limite.max_peticiones = 1
    for _ in range(3):
        r = c.post("/analizar", headers={"X-Gemini-Key": "AIza-propia"},
                   json={"oferta": "Oferta de prueba para TENS en clínica", "perfil": PERFIL})
        assert r.status_code == 200
    api.limite.max_peticiones = 40


def test_privacidad(cliente):
    c, _ = cliente
    r = c.get("/privacidad")
    assert r.status_code == 200 and "18" in r.text and "Google" in r.text


def test_perfil_malformado_da_400_y_no_500(cliente):
    c, _ = cliente
    for malo in (dict(PERFIL, empleos=["texto suelto"]), dict(PERFIL, habilidades=["solo texto"])):
        r = c.post("/analizar", json={"oferta": "Oferta cualquiera de trabajo en clínica", "perfil": malo})
        assert r.status_code == 400, r.text


def test_limite_usa_la_ip_que_agrega_el_proxy(cliente):
    c, _ = cliente
    api.limite.max_peticiones = 2
    codigos = [c.post("/analizar", headers={"X-Forwarded-For": f"9.9.9.{i}, 5.5.5.5"},
                      json={"oferta": "Oferta de prueba para TENS en clínica", "perfil": PERFIL}).status_code
               for i in range(3)]
    api.limite.max_peticiones = 40
    assert codigos == [200, 200, 429]
