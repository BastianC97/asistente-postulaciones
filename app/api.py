"""API web con FastAPI. Documentación automática en /docs."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .asistente import Asistente, crear_asistente
from .llm import ErrorLLM

app = FastAPI(
    title="Asistente de postulaciones",
    description="Analiza ofertas contra mi CV y redacta respuestas honestas con Gemini (tool calling + RAG).",
    version="0.1.0",
)


@lru_cache
def obtener_asistente() -> Asistente:
    return crear_asistente()


class PedidoAnalisis(BaseModel):
    oferta: str = Field(min_length=20, description="Texto completo de la oferta")


class PedidoRespuesta(BaseModel):
    pregunta: str = Field(min_length=5)
    oferta: str = ""
    max_caracteres: int = Field(500, ge=100, le=3000)
    idioma: str = Field("auto", pattern="^(auto|es|en)$", description="auto = el idioma de la pregunta")


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/salud")
def salud(a: Asistente = Depends(obtener_asistente)):
    return {"ok": True, "llm": a.llm is not None, "buscador": type(a.buscador).__name__}


@app.post("/analizar")
def analizar(p: PedidoAnalisis, a: Asistente = Depends(obtener_asistente)):
    try:
        return a.analizar_oferta(p.oferta).como_dict()
    except ErrorLLM as e:
        raise HTTPException(502, str(e))


@app.post("/responder")
def responder(p: PedidoRespuesta, a: Asistente = Depends(obtener_asistente)):
    if a.llm is None:
        raise HTTPException(503, "Falta configurar GEMINI_API_KEY en el archivo .env")
    try:
        return a.responder(p.pregunta, p.oferta, p.max_caracteres, p.idioma).como_dict()
    except ErrorLLM as e:
        raise HTTPException(502, str(e))
