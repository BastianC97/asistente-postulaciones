"""API web con FastAPI. Documentación automática en /docs."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .asistente import Asistente, crear_asistente
from .config import Config
from .extraccion import perfil_desde_cv, preparar_cv
from .lectura_cv import ErrorLecturaCV, extraer_texto
from .limites import LimitePorIP
from .llm import LLM, ErrorLLM, GeminiLLM
from .perfil import Perfil
from .rag import crear_buscador_desde_texto

ESTATICOS = Path(__file__).parent / "static"
limite = LimitePorIP(max_peticiones=40, ventana_s=3600)
MENSAJE_LIMITE = ("Llegaste al límite de 40 usos por hora. Intenta más tarde o usa tu propia clave de Gemini "
                  "(Opciones avanzadas).")

app = FastAPI(
    title="Asistente de postulaciones",
    description="Analiza ofertas de cualquier rubro contra tu CV y redacta respuestas honestas con Gemini (tool calling + RAG).",
    version="0.2.0",
)


@lru_cache
def obtener_asistente() -> Asistente:
    """Asistente con el perfil de Bastián (modo original)."""
    return crear_asistente()


@lru_cache
def obtener_llm_base() -> LLM | None:
    """LLM con la clave del servidor (variable secreta GEMINI_API_KEY). Nunca llega al navegador."""
    import os
    if os.getenv("APP_LLM_FALSO") == "1":  # demo y pruebas de la página, sin gastar cuota
        from .demo import LLMDemo
        return LLMDemo()
    c = Config.cargar()
    return GeminiLLM(c.api_key, c.modelo, c.modelo_embeddings) if c.api_key else None


def _llm_con_clave(clave: str) -> LLM:
    c = Config.cargar()
    return GeminiLLM(clave, c.modelo, c.modelo_embeddings)


def _ip(request: Request) -> str:
    # La última IP la agrega el proxy de Render; las anteriores las puede inventar el cliente.
    reenviadas = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
    return reenviadas[-1] if reenviadas else (request.client.host if request.client else "desconocida")


def obtener_llm(request: Request, x_gemini_key: str | None = Header(default=None),
                base: LLM | None = Depends(obtener_llm_base)) -> LLM:
    """La clave propia de la persona (si la envía) se usa solo en esta petición y no cuenta para el límite."""
    if x_gemini_key and x_gemini_key.strip():
        return _llm_con_clave(x_gemini_key.strip())
    if base is None:
        raise HTTPException(503, "El servidor no tiene configurada la clave de Gemini.")
    if not limite.permitir(_ip(request)):
        raise HTTPException(429, MENSAJE_LIMITE)
    return base


def _asistente(perfil: dict | None, cv_texto: str | None, llm: LLM, por_defecto: Asistente) -> Asistente:
    if perfil is None:
        return por_defecto
    try:
        return Asistente(Perfil.desde_json(perfil), crear_buscador_desde_texto(preparar_cv(cv_texto or "")[0]), llm)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(400, f"El perfil no es válido: {e}")


class PedidoAnalisis(BaseModel):
    oferta: str = Field(min_length=20, max_length=30000, description="Texto completo de la oferta")
    perfil: dict | None = Field(None, description="Perfil confirmado. Sin perfil se usa el de Bastián.")
    cv_texto: str | None = Field(None, max_length=40000)


class PedidoRespuesta(BaseModel):
    pregunta: str = Field(min_length=5)
    oferta: str = ""
    max_caracteres: int = Field(500, ge=100, le=3000)
    idioma: str = Field("auto", pattern="^(auto|es|en)$", description="auto = el idioma de la pregunta")
    perfil: dict | None = None
    cv_texto: str | None = Field(None, max_length=40000)


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(ESTATICOS / "index.html")


@app.get("/privacidad", include_in_schema=False)
def privacidad():
    return FileResponse(ESTATICOS / "privacidad.html")


@app.post("/perfil/desde-cv")
async def perfil_desde_archivo(archivo: UploadFile | None = File(None), texto: str | None = Form(None),
                               llm: LLM = Depends(obtener_llm)):
    """CV (PDF, Word o texto) -> perfil propuesto por la IA, que la persona revisa antes de usar."""
    try:
        if archivo is not None and archivo.filename:
            contenido = await archivo.read(2 * 1024 * 1024 + 1)
            texto_cv = extraer_texto(archivo.filename, contenido)
        elif texto and len(texto.strip()) >= 200:
            texto_cv = texto
        else:
            raise ErrorLecturaCV("Sube tu CV o pega su texto completo (mínimo 200 caracteres).")
        perfil, avisos = perfil_desde_cv(llm, texto_cv)
    except ErrorLecturaCV as e:
        raise HTTPException(400, str(e))
    except ErrorLLM as e:
        raise HTTPException(502, str(e))
    return {"perfil": perfil.a_json(), "cv_texto": preparar_cv(texto_cv)[0], "avisos": avisos}


@app.get("/salud")
def salud(a: Asistente = Depends(obtener_asistente)):
    return {"ok": True, "llm": a.llm is not None, "buscador": type(a.buscador).__name__}


@app.post("/analizar")
def analizar(p: PedidoAnalisis, llm: LLM = Depends(obtener_llm), por_defecto: Asistente = Depends(obtener_asistente)):
    a = _asistente(p.perfil, p.cv_texto, llm, por_defecto)
    try:
        return a.analizar_oferta(p.oferta).como_dict()
    except ErrorLLM as e:
        raise HTTPException(502, str(e))


@app.post("/responder")
def responder(p: PedidoRespuesta, llm: LLM = Depends(obtener_llm),
              por_defecto: Asistente = Depends(obtener_asistente)):
    a = _asistente(p.perfil, p.cv_texto, llm, por_defecto)
    if a.llm is None:
        raise HTTPException(503, "Falta configurar GEMINI_API_KEY en el archivo .env")
    try:
        return a.responder(p.pregunta, p.oferta, p.max_caracteres, p.idioma).como_dict()
    except ErrorLLM as e:
        raise HTTPException(502, str(e))
