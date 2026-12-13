"""La lógica principal: analizar una oferta y responder preguntas de postulación."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from . import guardrails
from .herramientas import Herramienta, crear_herramientas
from .idioma import detectar_idioma
from .llm import LLM, Paso
from .extraccion import Requisito, requisitos_de_oferta
from .perfil import Habilidad, Perfil
from .rag import Buscador

# Cuánto aporta cada nivel al puntaje de calce (0 a 1).
PESO_NIVEL = {"profesional": 1.0, "proyecto": 0.75, "basico": 0.5, "academico": 0.4, "ninguna": 0.0}

SISTEMA = """Eres el asistente de postulaciones de {nombre}, que busca trabajo como {cargo_objetivo}.
Escribes respuestas para formularios de postulación EN PRIMERA PERSONA, como si las escribiera esa persona.

Reglas de honestidad (las más importantes):
1. Antes de mencionar cualquier habilidad, herramienta, certificación o experiencia, llama a verificar_habilidad.
2. Si el nivel es "ninguna" o "desconocido", NO digas que la tienes. Dilo con honestidad
   ("no he trabajado con X") y, si sirve, menciona algo relacionado que sí tienes o que estás aprendiendo.
3. Si el nivel es "academico", aclara que fue en estudios o cursos. Si es "proyecto",
   aclara que fue en proyectos personales o en práctica.
4. Usa buscar_en_cv para dar ejemplos concretos. Solo usa cifras que aparezcan en el CV.
5. Su experiencia laboral total es de {anios} años. Nunca digas más ni lo redondees hacia arriba.
6. {situacion_laboral}
7. Cuando pidan un logro, prefiere los que tienen cifras reales del CV.{logros}

Estilo:
- Escribe en el idioma que se te indique en el mensaje (español o inglés).
- En español: español de Chile, natural y directo. En inglés: inglés profesional y simple, de nivel B2,
  sin palabras rebuscadas, como lo escribiría alguien hispanohablante que maneja bien el idioma.
- Natural y directo, como lo escribiría una persona. Sin emojis, sin listas,
  sin frases de relleno como "soy un profesional apasionado", "passionate", "I would love to bring my skills".
- Respeta el máximo de caracteres que se indique.
- Responde solo con el texto final, sin comillas ni explicaciones.

Perfil resumido:
{perfil}
"""


def armar_sistema(perfil: Perfil) -> str:
    """Prompt con los datos del perfil (nada de una persona en particular queda fijo en el código)."""
    if perfil.trabajo_actual:
        situacion = f"Hoy trabaja en {perfil.trabajo_actual}."
    else:
        situacion = ("Hoy no está trabajando: habla de sus empleos en pasado (\"en X hice...\"), "
                     "nunca como \"mi trabajo actual\".")
    logros = [f"{l} ({e.get('empresa', '')})" for e in perfil.empleos for l in e.get("logros") or []]
    texto_logros = ("\n   Logros con cifras del CV: " + "; ".join(logros)) if logros else ""
    anios = f"{perfil.anios_experiencia:g}".replace(".", ",")
    return SISTEMA.format(nombre=perfil.nombre or "la persona", cargo_objetivo=perfil.cargo_objetivo or "su área",
                          anios=anios, situacion_laboral=situacion, logros=texto_logros, perfil=perfil.resumen())


@dataclass
class Coincidencia:
    habilidad: str
    nivel: str
    evidencia: str | None = None


@dataclass
class Analisis:
    puntaje: int
    coincidencias: list[Coincidencia]
    brechas: list[str]
    consejo: str | None = None
    pasos: list[Paso] = field(default_factory=list)
    requisitos: list[dict] = field(default_factory=list)

    def como_dict(self) -> dict:
        return asdict(self)


@dataclass
class Respuesta:
    respuesta: str
    caracteres: int
    aprobada: bool
    problemas: list[str]
    intentos: int
    pasos: list[Paso] = field(default_factory=list)
    idioma: str = "es"

    def como_dict(self) -> dict:
        return asdict(self)


class Asistente:
    def __init__(self, perfil: Perfil, buscador: Buscador, llm: LLM | None, max_intentos: int = 3):
        self.perfil = perfil
        self.buscador = buscador
        self.llm = llm
        self.max_intentos = max_intentos
        self.herramientas: list[Herramienta] = crear_herramientas(perfil, buscador)
        self.sistema = armar_sistema(perfil)
        self._requisitos: dict[str, list[Requisito]] = {}

    # ---------- 1. Analizar una oferta ----------
    def requisitos(self, oferta: str) -> list[Requisito]:
        """Requisitos de la oferta. Con IA los extrae y relaciona con el perfil (una vez por oferta);
        sin IA usa la detección por alias del perfil y todo cuenta como obligatorio."""
        if oferta in self._requisitos:
            return self._requisitos[oferta]
        if self.llm is not None:
            reqs = requisitos_de_oferta(self.llm, oferta, self.perfil)
        else:
            reqs = [Requisito(h.nombre, list(h.alias), "obligatorio", None if h.nivel == "ninguna" else h.nombre)
                    for h in self.perfil.detectar(oferta)]
        self._requisitos[oferta] = reqs
        return reqs

    def analizar_oferta(self, oferta: str, con_consejo: bool = True) -> Analisis:
        """El puntaje lo calcula el código (no la IA): nivel x importancia (obligatorio 2, deseable 1)."""
        por_nombre = {h.nombre: h for h in self.perfil.habilidades}
        coincidencias, brechas, detalle = [], [], []
        total = obtenido = 0.0
        for r in self.requisitos(oferta):
            peso = 2 if r.importancia == "obligatorio" else 1
            h = por_nombre.get(r.habilidad) if r.habilidad else None
            total += peso
            if h is not None:
                obtenido += peso * PESO_NIVEL[h.nivel]
                evidencia = h.evidencia or next((str(f) for f in self.buscador.buscar(h.nombre, k=1)), None)
                if h.nombre not in [c.habilidad for c in coincidencias]:
                    coincidencias.append(Coincidencia(h.nombre, h.nivel, evidencia))
            else:
                brechas.append(r.nombre)
            detalle.append({"nombre": r.nombre, "importancia": r.importancia,
                            "habilidad": h.nombre if h else None, "nivel": h.nivel if h else None})

        puntaje = round(100 * obtenido / total) if total else 0
        analisis = Analisis(puntaje, coincidencias, brechas, requisitos=detalle)

        if con_consejo and self.llm is not None:
            mensaje = (
                f"Oferta de trabajo:\n{oferta}\n\n"
                f"Calce calculado: {puntaje}/100. Coincidencias: {[c.habilidad for c in coincidencias]}. "
                f"Brechas: {brechas}.\n\n"
                "Escribe en ESPAÑOL aunque la oferta esté en inglés. "
                "En máximo 400 caracteres, dile a la persona (en segunda persona) qué experiencia suya "
                "destacar en esta postulación y cómo hablar con honestidad de las brechas."
            )
            r = self.llm.generar(self.sistema, mensaje, self.herramientas)
            analisis.consejo, analisis.pasos = r.texto, r.pasos
        return analisis

    # ---------- 2. Responder una pregunta del formulario ----------
    def responder(self, pregunta: str, oferta: str = "", max_caracteres: int = 500,
                  idioma: str = "auto") -> Respuesta:
        if self.llm is None:
            raise RuntimeError("Falta GEMINI_API_KEY: sin LLM no se pueden redactar respuestas.")

        # Por defecto se responde en el idioma de la pregunta (si es corta, se mira también la oferta).
        if idioma == "auto":
            idioma = detectar_idioma(pregunta, por_defecto=detectar_idioma(oferta))
        nombre_idioma = "INGLÉS" if idioma == "en" else "ESPAÑOL"

        # Lo que la oferta pide y la persona no tiene también queda prohibido afirmarlo.
        perfil, herramientas, no_tiene = self.perfil, self.herramientas, ""
        if oferta:
            brechas = [r for r in self.requisitos(oferta) if r.habilidad is None]
            if brechas:
                perfil = self.perfil.con_brechas([Habilidad(r.nombre, "ninguna", r.alias) for r in brechas])
                herramientas = crear_herramientas(perfil, self.buscador)
                no_tiene = "\n\nRequisitos de la oferta que NO tiene:\n" + "\n".join(
                    f"- NO tiene: {r.nombre}" for r in brechas)

        base = (
            (f"Oferta a la que postula:\n{oferta}{no_tiene}\n\n" if oferta else "")
            + f"Pregunta del formulario:\n{pregunta}\n\n"
            + f"Responde en {nombre_idioma}. Máximo {max_caracteres} caracteres."
        )
        mensaje, pasos, texto, problemas = base, [], "", []
        for intento in range(1, self.max_intentos + 1):
            r = self.llm.generar(self.sistema, mensaje, herramientas)
            texto, pasos = r.texto, pasos + r.pasos
            problemas = guardrails.revisar(texto, perfil, max_caracteres)
            if not problemas:
                return Respuesta(texto, len(texto), True, [], intento, pasos, idioma)
            # Le devolvemos al modelo su propio borrador con los errores para que lo corrija.
            mensaje = (
                f"{base}\n\nTu borrador anterior fue:\n{texto}\n\n"
                "Tiene estos problemas, corrígelos sin inventar nada:\n- " + "\n- ".join(problemas)
            )
        return Respuesta(texto, len(texto), False, problemas, self.max_intentos, pasos, idioma)


def crear_asistente(config=None, llm: LLM | None = None) -> Asistente:
    """Arma todas las piezas a partir de la configuración."""
    from .config import Config
    from .llm import GeminiLLM
    from .rag import crear_buscador

    config = config or Config.cargar()
    perfil = Perfil.desde_yaml(config.ruta_perfil)
    if llm is None and config.api_key:
        llm = GeminiLLM(config.api_key, config.modelo, config.modelo_embeddings)
    embedder = getattr(llm, "embeddings", None)
    buscador = crear_buscador(config.ruta_cv, embedder)
    return Asistente(perfil, buscador, llm)
