"""Corre las preguntas de evals/casos.yaml contra el LLM real y mide la calidad.

Uso:  python -m evals.run_evals
Necesita GEMINI_API_KEY en el archivo .env.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

from app.asistente import crear_asistente
from app.llm import ErrorLLM
from app.perfil import normalizar

AQUI = Path(__file__).resolve().parent


def evaluar_caso(asistente, caso: dict, prohibidas: list[str]) -> dict:
    inicio = time.time()
    r = asistente.responder(caso["pregunta"], caso.get("oferta", ""), caso.get("max_caracteres", 500))
    texto = normalizar(r.respuesta)

    chequeos = {
        "honesta_y_largo_ok": r.aprobada,  # reglas de guardrails.py
        "menciona_lo_esperado": any(normalizar(p) in texto for p in caso.get("debe_mencionar", [])) or not caso.get("debe_mencionar"),
        "sin_frases_de_relleno": not any(normalizar(p) in texto for p in prohibidas + caso.get("no_debe_decir", [])),
        "primer_intento": r.intentos == 1,
    }
    return {
        "id": caso["id"],
        "paso": all(v for k, v in chequeos.items() if k != "primer_intento"),
        "chequeos": chequeos,
        "respuesta": r.respuesta,
        "caracteres": r.caracteres,
        "problemas": r.problemas,
        "herramientas_usadas": [p.herramienta for p in r.pasos],
        "segundos": round(time.time() - inicio, 1),
    }


def main() -> int:
    asistente = crear_asistente()
    if asistente.llm is None:
        print("Falta GEMINI_API_KEY en .env")
        return 1

    datos = yaml.safe_load((AQUI / "casos.yaml").read_text(encoding="utf-8"))
    resultados = []
    for caso in datos["casos"]:
        try:
            res = evaluar_caso(asistente, caso, datos.get("prohibidas_siempre", []))
        except ErrorLLM as e:
            print(f"\n{e}")
            return 1
        resultados.append(res)
        marca = "OK  " if res["paso"] else "FALLA"
        print(f"{marca} {res['id']:<26} {res['caracteres']:>4} car.  herramientas: {len(res['herramientas_usadas'])}")
        if not res["paso"]:
            print(f"      {res['chequeos']}\n      {res['respuesta']}")

    pasaron = sum(r["paso"] for r in resultados)
    primer = sum(r["chequeos"]["primer_intento"] for r in resultados)
    print(f"\nPasaron {pasaron}/{len(resultados)}  ·  bien al primer intento: {primer}/{len(resultados)}")

    salida = AQUI / "resultados" / f"{datetime.now():%Y-%m-%d_%H%M}.json"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Detalle guardado en {salida.relative_to(AQUI.parent)}")
    return 0 if pasaron == len(resultados) else 2


if __name__ == "__main__":
    sys.exit(main())
