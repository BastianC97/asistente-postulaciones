"""Conexión con el LLM (Gemini) y el ciclo de tool calling."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .herramientas import Herramienta, ejecutar


@dataclass
class Paso:
    herramienta: str
    argumentos: dict
    resultado: Any


@dataclass
class Resultado:
    texto: str
    pasos: list[Paso] = field(default_factory=list)


class ErrorLLM(RuntimeError):
    """Error del LLM con un mensaje pensado para el usuario."""


class LLM(Protocol):
    def generar(self, sistema: str, mensaje: str, herramientas: list[Herramienta]) -> Resultado: ...


class GeminiLLM:
    """Ciclo de tool calling hecho a mano (sin la automatización del SDK),
    para que se vea exactamente qué pasa en cada vuelta."""

    def __init__(self, api_key: str, modelo: str, modelo_embeddings: str, cliente=None, max_pasos: int = 6):
        from google import genai

        self.cliente = cliente or genai.Client(api_key=api_key)
        self.modelo = modelo
        self.modelo_embeddings = modelo_embeddings
        self.max_pasos = max_pasos

    def generar(self, sistema: str, mensaje: str, herramientas: list[Herramienta]) -> Resultado:
        from google.genai import types

        declaraciones = [
            types.FunctionDeclaration(name=h.nombre, description=h.descripcion, parameters_json_schema=h.parametros)
            for h in herramientas
        ]
        config = types.GenerateContentConfig(
            system_instruction=sistema,
            temperature=0.4,
            tools=[types.Tool(function_declarations=declaraciones)] if declaraciones else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        historial = [types.Content(role="user", parts=[types.Part.from_text(text=mensaje)])]
        pasos: list[Paso] = []

        for _ in range(self.max_pasos):
            resp = self._llamar(lambda: self.cliente.models.generate_content(
                model=self.modelo, contents=historial, config=config))
            llamadas = resp.function_calls or []
            if not llamadas:
                return Resultado((resp.text or "").strip(), pasos)

            # 1) Guardamos lo que pidió el modelo  2) ejecutamos  3) le devolvemos los resultados
            historial.append(resp.candidates[0].content)
            respuestas = []
            for llamada in llamadas:
                args = dict(llamada.args or {})
                salida = ejecutar(herramientas, llamada.name, args)
                pasos.append(Paso(llamada.name, args, salida))
                respuestas.append(types.Part.from_function_response(name=llamada.name, response={"resultado": salida}))
            historial.append(types.Content(role="user", parts=respuestas))

        raise RuntimeError(f"El modelo no terminó después de {self.max_pasos} pasos.")

    @staticmethod
    def _llamar(funcion):
        """Convierte los errores de red o de la API en un mensaje entendible."""
        try:
            return funcion()
        except Exception as e:
            nombre = type(e).__name__
            if "Connect" in nombre or "getaddrinfo" in str(e) or "Timeout" in nombre:
                raise ErrorLLM(f"No hay conexión con Gemini ({e}). Revisa tu internet, VPN o antivirus.") from e
            if "API key" in str(e) or "401" in str(e) or "403" in str(e) or "PERMISSION" in str(e):
                raise ErrorLLM(f"Gemini rechazó la API key ({e}). Revisa GEMINI_API_KEY en .env.") from e
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                raise ErrorLLM("Se agotó la cuota gratis de Gemini por ahora. Espera un minuto y reintenta.") from e
            raise ErrorLLM(f"Error de Gemini: {nombre}: {e}") from e

    def embeddings(self, textos: list[str]) -> list[list[float]]:
        resp = self._llamar(lambda: self.cliente.models.embed_content(model=self.modelo_embeddings, contents=textos))
        return [e.values for e in resp.embeddings]
