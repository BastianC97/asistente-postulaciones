import json
from pathlib import Path

from app.guardrails import revisar
from app.perfil import Habilidad, Perfil

DATOS = Path(__file__).resolve().parent / "datos"


def enfermera() -> Perfil:
    return Perfil.desde_json(json.loads((DATOS / "perfil_enfermera.json").read_text(encoding="utf-8")))


def test_desde_json_ida_y_vuelta():
    p = enfermera()
    q = Perfil.desde_json(p.a_json())
    assert [(h.nombre, h.nivel) for h in q.habilidades] == [(h.nombre, h.nivel) for h in p.habilidades]
    assert q.anios_experiencia == 3 and q.trabajo_actual == "Clínica X" and q.nombre == "Camila"
    assert q.empleos[0]["empresa"] == "Clínica X"
    assert "UCI adulto" in q.a_json()["no_tengo"]


def test_json_con_habilidad_sin_alias_y_lista_vacia():
    p = Perfil.desde_json({"habilidades": [], "no_tengo": []})
    assert p.detectar("lo que sea") == []
    assert p.anios_experiencia == 0 and p.trabajo_actual is None
    assert revisar("Tengo experiencia en ventas.", p) == []


def test_guardrails_otro_rubro():
    p = enfermera()
    assert revisar("Tengo experiencia en UCI adulto.", p)
    assert revisar("No he trabajado en UCI adulto.", p) == []
    assert revisar("Manejo ventilación mecánica.", p)
    assert revisar("Tengo 5 años de experiencia.", p)
    assert revisar("Tengo 3 años de experiencia.", p) == []
    assert revisar("En mi trabajo actual en la clínica atiendo pacientes.", p) == []


def test_con_brechas_no_modifica_el_original():
    p = enfermera()
    q = p.con_brechas([Habilidad("Licencia clase D", "ninguna")])
    assert revisar("Tengo licencia clase D.", q)
    assert revisar("Tengo licencia clase D.", p) == []
