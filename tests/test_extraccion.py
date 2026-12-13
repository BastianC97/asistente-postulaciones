from google.genai import types

from app.extraccion import MAX_CARACTERES_CV, perfil_desde_cv, requisitos_de_oferta
from app.llm import GeminiLLM
from app.perfil import Habilidad, Perfil
from tests.conftest import LLMFalso

CV = ("Camila Andrea Rojas Soto\nRUT 15.432.876-K · +56 9 8765 4321 · camila.rojas@gmail.com\n"
      "Técnica en Enfermería, Clínica X (2023 - actual). Atención de 20 pacientes por turno.")

PERFIL_IA = {
    "nombre": "Camila Andrea Rojas Soto", "cargo_objetivo": "Técnica en Enfermería",
    "anios_experiencia": 3, "trabajo_actual": "Clínica X",
    "empleos": [{"cargo": "TENS", "empresa": "Clínica X", "desde": "2023", "hasta": "actual", "logros": ["20 pacientes por turno"]}],
    "habilidades": [{"nombre": "Atención de pacientes", "nivel": "profesional", "alias": ["pacientes"], "evidencia": "Clínica X"}],
}


def test_perfil_desde_cv_limpia_datos_antes_de_enviar():
    llm = LLMFalso([], [PERFIL_IA])
    perfil, avisos = perfil_desde_cv(llm, CV)
    enviado = llm.mensajes[0]
    assert "15.432.876-K" not in enviado and "camila.rojas@gmail.com" not in enviado and "8765 4321" not in enviado
    assert perfil.nombre == "Camila"  # solo nombre de pila
    assert perfil.trabajo_actual == "Clínica X" and perfil.anios_experiencia == 3
    assert avisos == []


def test_normaliza_json_incompleto():
    llm = LLMFalso([], [{"habilidades": [{"nombre": "Ventas", "nivel": "experto", "alias": ["a", "b", "c", "d", "e", "f", "g"]}, {"nivel": "profesional"}]}])
    perfil, _ = perfil_desde_cv(llm, CV)
    assert [(h.nombre, h.nivel) for h in perfil.habilidades] == [("Ventas", "basico")]
    assert len(perfil.habilidades[0].alias) == 5
    assert perfil.anios_experiencia == 0 and perfil.trabajo_actual is None and perfil.empleos == []


def test_cv_largo_se_recorta_y_avisa():
    llm = LLMFalso([], [PERFIL_IA])
    _, avisos = perfil_desde_cv(llm, "x " * 15000)
    assert len(llm.mensajes[0]) <= MAX_CARACTERES_CV + 1000
    assert avisos and "20.000" in avisos[0]


def test_requisitos_con_habilidad_inexistente_pasa_a_none():
    perfil = Perfil([Habilidad("Atención de pacientes", "profesional")])
    llm = LLMFalso([], [{"requisitos": [
        {"nombre": "Atención de pacientes", "alias": ["pacientes"], "importancia": "obligatorio", "habilidad": "Atención de pacientes"},
        {"nombre": "Licencia clase D", "alias": [], "importancia": "deseable", "habilidad": "Manejo de camiones"},
        {"nombre": "Turnos", "alias": [], "importancia": "rarísimo", "habilidad": None},
    ]}])
    reqs = requisitos_de_oferta(llm, "Oferta TENS", perfil)
    assert reqs[0].habilidad == "Atención de pacientes"
    assert reqs[1].habilidad is None
    assert reqs[2].importancia == "deseable"


def test_generar_json_gemini_con_cliente_falso():
    class Cliente:
        def __init__(self):
            self.models = self
            self.config = None

        def generate_content(self, model, contents, config):
            self.config = config
            return types.GenerateContentResponse(candidates=[types.Candidate(
                content=types.Content(role="model", parts=[types.Part.from_text(text='{"a": 1}')]))])

    cliente = Cliente()
    llm = GeminiLLM("x", "m", "e", cliente=cliente)
    assert llm.generar_json("s", "hola", {"type": "object"}) == {"a": 1}
    assert cliente.config.response_mime_type == "application/json"


def test_esquemas_sin_tipos_compuestos():
    # Gemini acepta un subconjunto de JSON Schema: evitamos "type": [..] (uniones)
    import json
    from app.extraccion import ESQUEMA_PERFIL, ESQUEMA_REQUISITOS
    for esquema in (ESQUEMA_PERFIL, ESQUEMA_REQUISITOS):
        assert '"type": [' not in json.dumps(esquema)


def test_habilidad_vacia_en_requisitos_es_none():
    perfil = Perfil([Habilidad("Ventas", "profesional")])
    llm = LLMFalso([], [{"requisitos": [{"nombre": "SAP", "alias": [], "importancia": "obligatorio", "habilidad": ""}]}])
    assert requisitos_de_oferta(llm, "Oferta", perfil)[0].habilidad is None
