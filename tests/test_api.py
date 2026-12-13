from fastapi.testclient import TestClient

from app import api
from app.asistente import Asistente


def test_endpoints(perfil, buscador):
    from tests.conftest import LLMFalso
    falso = Asistente(perfil, buscador, LLMFalso(["Consejo corto.", "Trabajé un año y medio con C# y .NET."], [{"requisitos": [
        {"nombre": "C#", "alias": [], "importancia": "obligatorio", "habilidad": "C#"},
        {"nombre": ".NET", "alias": [], "importancia": "obligatorio", "habilidad": ".NET"},
        {"nombre": "SQL Server", "alias": [], "importancia": "deseable", "habilidad": "SQL Server"}]}]))
    api.app.dependency_overrides[api.obtener_asistente] = lambda: falso
    api.app.dependency_overrides[api.obtener_llm_base] = lambda: falso.llm
    api.limite.reiniciar()
    c = TestClient(api.app)

    assert c.get("/").status_code == 200
    r = c.post("/analizar", json={"oferta": "Buscamos dev con C#, .NET y SQL Server para banca."}).json()
    assert r["puntaje"] == 100 and r["consejo"] == "Consejo corto."
    r = c.post("/responder", json={"pregunta": "¿Experiencia con .NET?"}).json()
    assert r["aprobada"] and r["caracteres"] <= 500
    api.app.dependency_overrides.clear()
