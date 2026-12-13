"""Prueba el ciclo de tool calling con objetos reales del SDK de Gemini,
pero sin llamar a internet (cliente falso)."""
from google.genai import types

from app.herramientas import crear_herramientas
from app.llm import GeminiLLM


def _resp(partes):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=partes))]
    )


class ClienteFalso:
    def __init__(self, respuestas):
        self.respuestas, self.llamadas = list(respuestas), []
        self.models = self

    def generate_content(self, model, contents, config):
        self.llamadas.append(list(contents))
        return self.respuestas.pop(0)


def test_ejecuta_herramienta_y_devuelve_texto(perfil, buscador):
    cliente = ClienteFalso([
        _resp([types.Part.from_function_call(name="verificar_habilidad", args={"habilidad": "Angular"})]),
        _resp([types.Part.from_text(text="No he trabajado con Angular.")]),
    ])
    llm = GeminiLLM("x", "modelo", "emb", cliente=cliente)
    r = llm.generar("sistema", "¿Sabes Angular?", crear_herramientas(perfil, buscador))

    assert r.texto == "No he trabajado con Angular."
    assert r.pasos[0].herramienta == "verificar_habilidad"
    assert r.pasos[0].resultado["nivel"] == "ninguna"
    # En la 2da vuelta el modelo recibió: pregunta + su llamada + el resultado
    segunda = cliente.llamadas[1]
    assert len(segunda) == 3
    assert segunda[2].parts[0].function_response.name == "verificar_habilidad"


def test_error_de_red_se_vuelve_mensaje_claro(perfil, buscador):
    import pytest
    from app.llm import ErrorLLM

    class ClienteCaido:
        def __init__(self):
            self.models = self

        def generate_content(self, **_):
            raise OSError("[Errno 11001] getaddrinfo failed")

    llm = GeminiLLM("x", "m", "e", cliente=ClienteCaido())
    with pytest.raises(ErrorLLM, match="No hay conexión"):
        llm.generar("s", "hola", crear_herramientas(perfil, buscador))


def test_espera_y_reintenta_si_hay_limite_por_minuto(perfil, buscador):
    class ClienteLimitado:
        def __init__(self):
            self.models, self.veces = self, 0

        def generate_content(self, **_):
            self.veces += 1
            if self.veces == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED {'retryDelay': '55s'}")
            return _resp([types.Part.from_text(text="Listo.")])

    llm = GeminiLLM("x", "m", "e", cliente=ClienteLimitado())
    esperas = []
    llm._dormir = esperas.append
    assert llm.generar("s", "hola", crear_herramientas(perfil, buscador)).texto == "Listo."
    assert esperas == [57]


def test_reintenta_si_el_servidor_esta_saturado(perfil, buscador):
    class ClienteSaturado:
        def __init__(self):
            self.models, self.veces = self, 0

        def generate_content(self, **_):
            self.veces += 1
            if self.veces <= 2:
                raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
            return _resp([types.Part.from_text(text="Listo.")])

    llm = GeminiLLM("x", "m", "e", cliente=ClienteSaturado())
    esperas = []
    llm._dormir = esperas.append
    assert llm.generar("s", "hola", crear_herramientas(perfil, buscador)).texto == "Listo."
    assert esperas == [5, 15]
