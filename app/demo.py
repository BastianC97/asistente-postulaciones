"""LLM de demostración (APP_LLM_FALSO=1): respuestas fijas para probar la página sin gastar cuota."""
from __future__ import annotations

from .llm import Resultado


class LLMDemo:
    def generar(self, sistema, mensaje, herramientas) -> Resultado:
        if "dile a la persona" in mensaje:
            return Resultado("Destaca tu experiencia atendiendo pacientes en Clínica X y di con honestidad "
                             "que no has trabajado en UCI.")
        return Resultado("He atendido pacientes por turno en Clínica X. No he trabajado en UCI adulto, "
                         "pero tengo curso de ventilación mecánica.")

    def generar_json(self, sistema, mensaje, esquema) -> dict:
        if "requisitos" in esquema.get("properties", {}):
            return {"requisitos": [
                {"nombre": "Atención de pacientes", "alias": ["pacientes"], "importancia": "obligatorio",
                 "habilidad": "Atención de pacientes"},
                {"nombre": "Experiencia en UCI adulto", "alias": ["UCI"], "importancia": "obligatorio", "habilidad": None},
                {"nombre": "Curso IAAS", "alias": ["IAAS"], "importancia": "deseable", "habilidad": None},
            ]}
        return {
            "nombre": "Camila Rojas", "cargo_objetivo": "Técnica en Enfermería", "anios_experiencia": 3,
            "trabajo_actual": "Clínica X",
            "empleos": [{"cargo": "Técnica en Enfermería", "empresa": "Clínica X", "desde": "2023", "hasta": "actual",
                         "logros": ["Atención de 20 pacientes por turno"]}],
            "habilidades": [
                {"nombre": "Atención de pacientes", "nivel": "profesional", "alias": ["pacientes", "patient care"],
                 "evidencia": "Clínica X, 3 años"},
                {"nombre": "Toma de muestras", "nivel": "profesional", "alias": ["muestras"], "evidencia": "Clínica X"},
                {"nombre": "Ventilación mecánica", "nivel": "academico", "alias": ["ventilador"], "evidencia": "Curso"},
            ],
        }
