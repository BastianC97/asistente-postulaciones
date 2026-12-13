# Asistente de postulaciones

**Cualquier persona puede usarlo:** sube su CV (PDF, Word o texto), revisa el perfil que arma la IA y pega ofertas de **cualquier rubro** (salud, ventas, construcción, informática…). Está publicado gratis en Render para amigos y conocidos.

Pegas una oferta de trabajo, en español o inglés, y el asistente:

1. **Calcula qué tanto calza con mi CV** y muestra qué tengo, en qué nivel y qué me falta.
2. **Redacta respuestas para formularios** (con límite de caracteres) en primera persona y con un tono natural.
3. **No inventa experiencia.** Cada respuesta pasa por reglas de honestidad antes de mostrarse. Si el modelo dice que sé Angular o AWS, la respuesta se rechaza y se corrige.

Lo construí porque, durante mi búsqueda de trabajo, respondía decenas de formularios a la semana y las herramientas de IA tendían a "adornar" mi perfil. Lo uso en mis postulaciones reales.

![Demo](docs/demo.png)

> Stack: Python · FastAPI · Gemini (tool calling + embeddings) · RAG · evals · pytest · Docker (listo para Cloud Run)

## Cómo funciona

```mermaid
flowchart LR
    U[Oferta + pregunta] --> API[FastAPI]
    API --> A[Asistente]
    A -->|puntaje determinista| P[(perfil.yaml<br/>nivel por habilidad)]
    A -->|prompt + tools| G[Gemini]
    G -->|tool call| T1[buscar_en_cv]
    G -->|tool call| T2[verificar_habilidad]
    T1 --> R[(RAG sobre cv.md)]
    T2 --> P
    G -->|borrador| GR{Guardrails}
    GR -->|falla: le devuelvo los errores| G
    GR -->|ok| U2[Respuesta]
```

| Pieza | Archivo | Qué hace |
|---|---|---|
| Perfil | `data/perfil.yaml`, `app/perfil.py` | La fuente de verdad: cada habilidad con su nivel (`profesional`, `proyecto`, `academico`, `basico`, `ninguna`) y sus alias. |
| RAG | `app/rag.py` | Parte el CV en fragmentos y recupera los relevantes. Usa embeddings de Gemini y, sin API key, BM25 (búsqueda por palabras). |
| Tool calling | `app/herramientas.py`, `app/llm.py` | El modelo pide `buscar_en_cv` y `verificar_habilidad` cuando las necesita. El ciclo está escrito a mano para que se vea cada vuelta. |
| Guardrails | `app/guardrails.py` | Reglas en código (no IA) que revisan cada borrador, en español o inglés: largo máximo, habilidades que no tengo, nivel académico sin aclarar, años de experiencia inflados y "trabajo actual". |
| Idioma | `app/idioma.py` | Detecta si la pregunta está en español o inglés y responde en ese idioma (o el que elijas). |
| API y web | `app/api.py`, `app/static/index.html` | `POST /analizar`, `POST /responder`, `GET /salud`. Documentación en `/docs`. |
| Evals | `evals/` | 8 preguntas reales de formularios para medir si el modelo responde bien. |

### Decisiones

- **El puntaje lo calcula código y no el LLM.** Así es explicable ("tienes 5 de 7 requisitos") y da lo mismo cada vez que se corre.
- **La honestidad no depende del prompt.** El prompt pide no inventar, pero eso no basta: los guardrails verifican cada respuesta y, si falla, el modelo recibe su borrador con los errores (hasta 3 intentos). Si igual falla, la respuesta se marca para que la revise yo.
- **Funciona sin API key** para el análisis y los tests: el RAG cae a BM25 y los tests usan un LLM falso.

## Correrlo

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (en Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # y pega tu clave de https://aistudio.google.com/apikey
uvicorn app.api:app --reload
```

Abre http://localhost:8000.

## Tests y evals

```bash
pytest -q                 # 59 tests, sin internet ni API key
python -m evals.run_evals # corre 14 casos: 11 con mi perfil (8 en español, 3 en inglés) y 3 de otros rubros contra Gemini y guarda el detalle en evals/resultados/
```

**Último resultado (13 dic 2026, `gemini-3.5-flash-lite`):** 11/11 casos aprobados (8 en español y 3 en inglés), 10/11 al primer intento (el otro lo corrigieron los guardrails).

La primera corrida encontró un error real: el modelo hablaba de mi último trabajo como "mi trabajo actual" y elegía un logro sin cifras. Lo corregí con una regla en el prompt, un guardrail nuevo y un chequeo en las evals. Para eso están las evals.

Los **tests** verifican que el código haga lo correcto: detección de habilidades, guardrails, el ciclo de tool calling con objetos reales del SDK y los endpoints. Las **evals** miden la calidad del modelo: si mencionó lo esperado, si pasó las reglas de honestidad, si evitó frases de relleno y cuántas veces lo logró al primer intento.

## Privacidad

- Antes de enviar cualquier texto a Gemini se borran RUT, teléfono, correo y dirección (`app/privacidad.py`), y del nombre solo va el de pila.
- El servidor no guarda CVs ni perfiles: el perfil confirmado vive en el navegador de cada persona (`localStorage`) y se puede descargar como `.json`.
- El servidor no registra las peticiones (`--no-access-log`).
- El plan gratis de Gemini permite que Google use el contenido para mejorar sus productos; la página lo explica en `/privacidad`.

## Publicar en Render (gratis)

1. Crea una cuenta en [render.com](https://dashboard.render.com/register) con tu GitHub.
2. **New → Web Service**, elige este repositorio, *Language: Docker*, *Instance type: Free*.
3. En *Environment Variables* agrega `GEMINI_API_KEY` (tu clave de [AI Studio](https://aistudio.google.com/apikey)) y `GEMINI_MODEL=gemini-3.5-flash-lite`. *Health Check Path*: `/salud`.
4. **Deploy**. Cada `git push` a `main` vuelve a publicar solo.

Límites del plan gratis: el servicio se apaga tras 15 minutos sin visitas y la siguiente tarda ~1 minuto en responder; cada IP tiene 40 usos de IA por hora (cada persona puede usar su propia clave en *Opciones avanzadas*).

Para probar la página sin gastar cuota: `APP_LLM_FALSO=1 uvicorn app.api:app` usa respuestas de demostración.

## Usarlo con tu perfil

Reemplaza `data/cv.md` y `data/perfil.yaml`. Lo más importante es la sección `ninguna` del perfil: todo lo que pongas ahí el asistente nunca lo va a afirmar.

## Límites conocidos

- Los guardrails son reglas simples: buscan una negación en la misma frase. Una frase rebuscada podría pasarlos, por eso la interfaz muestra qué herramientas usó el modelo.
- En el modo multiusuario la IA extrae los requisitos de la oferta y genera sinónimos para detectarlos. En rubros donde los requisitos son frases largas, puede escaparse alguno: por eso los que no tienen sinónimos se le dicen al modelo como "NO tiene: …" y las evals incluyen enfermería, ventas y construcción.
- Render gratis: ~1 minuto de espera si el servicio estaba apagado.

## Próximos pasos

- Exponer las herramientas como **servidor MCP** para usarlo directo desde Claude Desktop.
- Desplegar en Cloud Run.
- Agregar un juez LLM en las evals para medir qué tan natural suena cada respuesta.

---
*Lo construí con Claude como asistente de programación, revisando cada parte del código.
