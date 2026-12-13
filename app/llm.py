"""Conexión con el LLM (Gemini) y el ciclo de tool calling."""
from __future__ import annotations

import re
import time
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


def _segundos_de_espera(texto: str, por_defecto: int = 30) -> int:
    """Lee el 'retryDelay': '55s' que manda Google en el error 429."""
    m = re.search(r"retryDelay'?\"?:\s*'?\"?(\d+(?:\.\d+)?)s", texto)
    return int(float(m.group(1))) + 2 if m else por_defecto


class ErrorLLM(RuntimeError):
    """Error del LLM con un mensaje pensado para el usuario."""


class LLM(Protocol):
    def generar(self, sistema: str, mensaje: str, herramientas: list[Herramienta]) -> Resultado: ...

    def generar_json(self, sistema: str, mensaje: str, esquema: dict) -> dict: ...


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

    # Esperas para cuando Gemini está saturado (503) o falla de su lado (500).
    ESPERAS_SERVIDOR = (5, 15, 30, 60)

    def _llamar(self, funcion, reintentos: int = 4):
        """Llama a la API y reintenta los errores pasajeros:
        - 429: límite por minuto -> espera lo que pide Google.
        - 500/503: servidor saturado -> espera cada vez más (5, 15, 30, 60 s).
        Los demás errores se convierten en mensajes claros."""
        for intento in range(reintentos + 1):
            try:
                return funcion()
            except Exception as e:
                texto = str(e)
                if intento < reintentos:
                    if "429" in texto or "RESOURCE_EXHAUSTED" in texto:
                        espera = _segundos_de_espera(texto)
                        print(f"[gemini] Límite por minuto alcanzado; espero {espera} s y reintento...")
                        self._dormir(espera)
                        continue
                    if any(x in texto for x in ("503", "UNAVAILABLE", "500 INTERNAL", "overloaded")):
                        espera = self.ESPERAS_SERVIDOR[min(intento, len(self.ESPERAS_SERVIDOR) - 1)]
                        print(f"[gemini] Servidor saturado; espero {espera} s y reintento ({intento + 1}/{reintentos})...")
                        self._dormir(espera)
                        continue
                self._traducir_error(e)

    _dormir = staticmethod(time.sleep)

    @staticmethod
    def _traducir_error(e: Exception):
        nombre, texto = type(e).__name__, str(e)
        if "Connect" in nombre or "getaddrinfo" in texto or "Timeout" in nombre:
            raise ErrorLLM(f"No hay conexión con Gemini ({texto}). Revisa tu internet, VPN o antivirus.") from e
        if "API key" in texto or "401" in texto or "403" in texto or "PERMISSION" in texto:
            raise ErrorLLM(f"Gemini rechazó la API key ({texto}). Revisa GEMINI_API_KEY en .env.") from e
        if "429" in texto or "RESOURCE_EXHAUSTED" in texto:
            raise ErrorLLM("Se agotó la cuota gratis de Gemini (límite por minuto o diario). Espera y reintenta.") from e
        if "503" in texto or "UNAVAILABLE" in texto:
            raise ErrorLLM("Gemini está saturado en este momento (error 503). Reintenta en unos minutos "
                           "o cambia GEMINI_MODEL en .env por otro modelo.") from e
        if "404" in texto and "model" in texto.lower():
            raise ErrorLLM(f"El modelo configurado no está disponible ({texto}). Cambia GEMINI_MODEL en .env.") from e
        raise ErrorLLM(f"Error de Gemini: {nombre}: {texto}") from e

    def generar_json(self, sistema: str, mensaje: str, esquema: dict) -> dict:
        """Respuesta estructurada: el modelo devuelve JSON que cumple el esquema."""
        import json

        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=sistema, temperature=0.2,
            response_mime_type="application/json", response_json_schema=esquema,
        )
        resp = self._llamar(lambda: self.cliente.models.generate_content(
            model=self.modelo, contents=mensaje, config=config))
        try:
            return json.loads(resp.text or "{}")
        except json.JSONDecodeError as e:
            raise ErrorLLM("La IA devolvió una respuesta que no se pudo leer. Intenta de nuevo.") from e

    def embeddings(self, textos: list[str]) -> list[list[float]]:
        resp = self._llamar(lambda: self.cliente.models.embed_content(model=self.modelo_embeddings, contents=textos))
        return [e.values for e in resp.embeddings]
