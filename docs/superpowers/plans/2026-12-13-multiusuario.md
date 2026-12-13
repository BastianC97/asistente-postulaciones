# Asistente multiusuario (cualquier CV, cualquier rubro) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que cualquier persona suba su CV, revise un perfil generado por IA y use el asistente con ofertas de cualquier rubro, desplegado gratis en Render, sin guardar CVs y sin enviar datos personales a Gemini.

**Architecture:** El servidor FastAPI queda sin estado: cada petición trae el perfil confirmado y el texto del CV (ya limpio de datos personales), y por cada petición se arma un `Asistente`. La IA se usa en dos modos: salida JSON con esquema (CV → perfil, oferta → requisitos) y tool calling (redactar respuestas, como hoy). Los guardrails leen todo del perfil: años, trabajo actual, lo que no tiene y las brechas de la oferta.

**Tech Stack:** Python 3.12, FastAPI, google-genai, pypdf, python-docx, python-multipart, pytest, Docker, Render (plan free).

**Spec:** `docs/superpowers/specs/2026-12-13-multiusuario-design.md`

## Global Constraints

- Costo $0: Render free y Gemini con la clave de Bastián (secreto `GEMINI_API_KEY`). La clave nunca llega al navegador.
- El servidor no guarda CVs ni perfiles. Nada de disco ni base de datos. Los logs no incluyen el contenido de las peticiones.
- Antes de cualquier llamada a Gemini con texto de una persona se borran el RUT, el teléfono, el correo y la dirección (`[RUT]`, `[TELÉFONO]`, `[CORREO]`, `[DIRECCIÓN]`). Del nombre solo se envía el de pila.
- CV: PDF o .docx de 2 MB como máximo, o texto pegado. Sin OCR.
- Límite: 40 peticiones de IA por hora por IP (en memoria). Header opcional `X-Gemini-Key` con la clave propia de la persona: no se guarda ni se registra.
- Niveles: `profesional`, `proyecto` (incluye práctica), `academico`, `basico`, `ninguna`. Pesos: 1, 0.75, 0.4, 0.5, 0. Importancia: obligatorio ×2, deseable ×1.
- Interfaz en español. Las respuestas siguen el idioma de la pregunta (ya implementado).
- El modo de Bastián sigue funcionando sin cambios para quien lo usa: `data/cv.md` + `data/perfil.yaml`, evals y tests.
- Sin embeddings en el modo multiusuario: el CV de una persona se busca con BM25.

## Review Focus

1. **PDF escaneado o vacío** (sin texto extraíble) → error claro "No pudimos leer texto; pega el contenido", nunca un 500. *Test en Task 3.*
2. **RUT o teléfono en formatos raros** (`12345678-K`, `9 8765 4321`, `+56 2 2345 6789`) → quedan borrados. *Test en Task 1.*
3. **Gemini devuelve JSON incompleto** (le faltan campos, trae niveles inventados como "experto") → se normaliza con valores por defecto y el nivel desconocido pasa a `basico`, sin caerse. *Test en Task 4.*
4. **Perfil editado por la persona con habilidades vacías o sin alias** → el análisis y los guardrails funcionan igual. *Test en Task 2.*
5. **CV muy largo** (más de 20.000 caracteres) → se recorta antes de enviarlo a la IA y se avisa en la respuesta. *Test en Task 4.*

---

### Task 1: Privacidad (borrar datos personales)

**Files:** Create `app/privacidad.py`, `tests/test_privacidad.py`

**Interfaces — Produces:**
- `limpiar_datos_personales(texto: str) -> str`
- `nombre_de_pila(nombre_completo: str) -> str`

- [ ] **Step 1: Tests**
```python
def test_borra_rut_telefono_correo_direccion():
    t = ("Juan Pérez Soto\nRUT 12.345.678-9 · 12345678-K\n+56 9 8765 4321 · 9 8765 4321 · +56 2 2345 6789\n"
         "juan.perez@gmail.com\nAv. Providencia 1234, depto 56, Providencia\nCalle Los Aromos 77\nEnfermera UCI")
    r = limpiar_datos_personales(t)
    for dato in ["12.345.678-9", "12345678-K", "8765 4321", "2345 6789", "juan.perez@gmail.com", "Providencia 1234", "Aromos 77"]:
        assert dato not in r
    assert "[RUT]" in r and "[TELÉFONO]" in r and "[CORREO]" in r and "[DIRECCIÓN]" in r
    assert "Enfermera UCI" in r

def test_no_borra_cifras_de_logros():
    r = limpiar_datos_personales("Bajé el proceso de 12 a 3 horas (-75%) y atendí 1.000 clientes en 2024.")
    assert "12 a 3 horas" in r and "1.000 clientes" in r and "2024" in r

def test_nombre_de_pila():
    assert nombre_de_pila("Bastián Andrés Cáceres González") == "Bastián"
    assert nombre_de_pila("") == ""
```
- [ ] **Step 2:** `pytest tests/test_privacidad.py -v` → FAIL (no existe el módulo).
- [ ] **Step 3:** Implementar con expresiones regulares. RUT: `\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b`. Teléfono: `(\+?56\s?)?(\d[\s-]?){8,9}` acotado por límites de palabra, sin tocar números con punto de miles ni años de 4 dígitos. Correo estándar. Dirección: la línea completa se reemplaza si tiene (calle|av\.|avenida|pasaje|psje|depto|dpto) seguido de un número, o el patrón `<Palabra> <número de 2 a 5 dígitos>,`.
- [ ] **Step 4:** Tests en PASS.
- [ ] **Step 5:** Commit `feat: borrar datos personales antes de enviar a la IA`.

### Task 2: Perfil generalizado y guardrails que leen del perfil

**Files:** Modify `app/perfil.py`, `app/guardrails.py`, `data/perfil.yaml`, `tests/test_guardrails.py`, `tests/conftest.py`. Create `tests/test_perfil_json.py`, `tests/datos/perfil_enfermera.json`.

**Interfaces — Produces:**
- Campos nuevos en `Perfil`: `nombre: str = ""`, `cargo_objetivo: str = ""`, `anios_experiencia: float = 0`, `trabajo_actual: str | None = None`, `empleos: list[dict]` (claves `cargo`, `empresa`, `desde`, `hasta`, `logros: list[str]`).
- `Habilidad` gana `evidencia: str = ""`.
- `Perfil.desde_json(d: dict) -> Perfil`, `Perfil.a_json() -> dict`. La lista `no_tengo: list[str]` del JSON se convierte en habilidades de nivel `ninguna`.
- `Perfil.con_brechas(brechas: list[Habilidad]) -> Perfil`: copia del perfil con las brechas agregadas como `ninguna`.
- `Perfil.desde_yaml` lee también los campos nuevos. Al `perfil.yaml` de Bastián se le agregan `nombre: Bastián`, `anios_experiencia: 1.5`, `trabajo_actual: null`, `cargo_objetivo: "Desarrollador Python | Automatización e IA aplicada"`.
- `guardrails.revisar(respuesta: str, perfil: Perfil, max_caracteres: int | None = None) -> list[str]`. Se elimina el parámetro `max_anios`: el máximo sale de `perfil.anios_experiencia`. La regla de "trabajo actual" se aplica solo si `perfil.trabajo_actual is None`, con un mensaje sin nombres propios.

- [ ] **Step 1: Tests**
  - `perfil_enfermera.json`: técnica en enfermería, 3 años, trabajo actual "Clínica X". Habilidades: "Atención de pacientes" (profesional, alias `["pacientes", "patient care"]`), "Toma de muestras" (profesional, sin alias), "Manejo de ventilación mecánica" (academico, alias `["ventilación mecánica", "ventilador"]`). `no_tengo`: `["UCI adulto"]`.
  - `test_desde_json_ida_y_vuelta`: `Perfil.desde_json(p.a_json())` conserva nombres, niveles, años y trabajo_actual.
  - `test_json_con_habilidad_sin_alias_y_lista_vacia`: `{"habilidades": [], "no_tengo": []}` crea un perfil válido; `detectar("lo que sea") == []`.
  - `test_guardrails_otro_rubro`: con el perfil de enfermera, "Tengo experiencia en UCI adulto." da problemas; "No he trabajado en UCI adulto." no; "Manejo ventilación mecánica." pide aclarar nivel académico; "Tengo 5 años de experiencia." da problema; "Tengo 3 años de experiencia." no; "En mi trabajo actual en la clínica…" no da problema (porque `trabajo_actual` no es None).
  - `test_con_brechas`: `p.con_brechas([Habilidad("Licencia clase D","ninguna")])` → "Tengo licencia clase D." da problema, y `p` original no cambia.
  - Ajustar los tests existentes de guardrails al nuevo `revisar(...)` sin `max_anios`, usando el perfil de Bastián desde yaml (1.5 años y trabajo_actual None): todos deben seguir pasando.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementar. `Asistente` pasa a leer `perfil.anios_experiencia`. Se quita `max_anios` de `Asistente.__init__` y de `Config`. Se mantiene `MAX_ANIOS_EXPERIENCIA` solo si algún test lo usa; si no, se elimina.
- [ ] **Step 4:** `pytest -q` → todos en PASS.
- [ ] **Step 5:** Commit `feat: perfil desde JSON y guardrails que leen años y trabajo actual del perfil`.

### Task 3: Leer el CV (PDF, Word o texto)

**Files:** Create `app/lectura_cv.py`, `tests/test_lectura_cv.py`. Los archivos de prueba se generan dentro del test: el .docx con `python-docx` y el PDF con una función auxiliar `_pdf_con_texto(texto: str) -> bytes` que escribe un PDF mínimo a mano (una página, fuente Helvetica, un objeto de texto). El PDF "escaneado" es el mismo, pero sin objeto de texto. El .docx también se guarda en `tests/datos/cv_prueba.docx` para la Task 7. Modify `requirements.txt` (+`pypdf>=4`, `python-docx>=1.1`, `python-multipart>=0.0.9`).

**Interfaces — Produces:**
- `class ErrorLecturaCV(ValueError)`
- `extraer_texto(nombre_archivo: str, contenido: bytes) -> str`. Lanza `ErrorLecturaCV` si el archivo pesa más de 2 MB (`"El archivo pesa más de 2 MB."`), si la extensión no es .pdf ni .docx (`"Sube un PDF o un Word (.docx), o pega el texto."`) o si el texto extraído tiene menos de 200 caracteres (`"No pudimos leer texto del archivo (¿es una imagen escaneada?). Pega el contenido del CV."`).

- [ ] **Step 1: Tests:** docx con 3 párrafos → el texto los contiene; pdf con texto → lo contiene; pdf sin texto → `ErrorLecturaCV` con "escaneada"; 2 MB + 1 byte → error de tamaño; `.png` → error de formato.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar con `pypdf.PdfReader(io.BytesIO(...))` y `docx.Document(io.BytesIO(...))`. **Step 4:** PASS. **Step 5:** Commit `feat: leer CV desde PDF y Word`.

### Task 4: Extracción con IA (CV → perfil, oferta → requisitos)

**Files:** Create `app/extraccion.py`, `tests/test_extraccion.py`. Modify `app/llm.py`, `tests/conftest.py` (`LLMFalso` gana `generar_json` con respuestas JSON en cola).

**Interfaces:**
- Consumes: `limpiar_datos_personales`, `nombre_de_pila` (Task 1); `Perfil.desde_json` (Task 2).
- Produces:
  - En `LLM` (Protocol) y en `GeminiLLM`: `generar_json(sistema: str, mensaje: str, esquema: dict) -> dict`. Usa `response_mime_type="application/json"` y `response_json_schema=esquema`, pasando por `_llamar` (reintentos ya existentes).
  - `MAX_CARACTERES_CV = 20000`
  - `perfil_desde_cv(llm: LLM, texto_cv: str) -> tuple[Perfil, list[str]]`: devuelve el perfil y una lista de avisos (por ejemplo, "Tu CV era muy largo; usamos los primeros 20.000 caracteres."). Antes de llamar a la IA limpia los datos personales y recorta el texto. Normaliza la salida: un nivel desconocido pasa a `basico`, los campos faltantes toman valores por defecto, los alias se limitan a 5 y el nombre queda solo como nombre de pila.
  - `@dataclass Requisito(nombre: str, alias: list[str], importancia: Literal["obligatorio","deseable"], habilidad: str | None)`
  - `requisitos_de_oferta(llm: LLM, oferta: str, perfil: Perfil) -> list[Requisito]`: un solo llamado que extrae hasta 15 requisitos y los relaciona con los nombres de habilidades del perfil (`habilidad` debe ser exactamente un nombre del perfil o None; cualquier otro valor pasa a None).
- [ ] **Step 1: Tests (con `LLMFalso`):**
  - `test_perfil_desde_cv_limpia_datos_antes_de_enviar`: el mensaje que recibe el LLM no contiene el RUT ni el correo del CV de prueba.
  - `test_normaliza_json_incompleto`: si el LLM devuelve `{"habilidades":[{"nombre":"Ventas","nivel":"experto"}]}`, el perfil tiene "Ventas" con nivel `basico`, años 0 y trabajo_actual None.
  - `test_cv_largo_se_recorta_y_avisa`: con un CV de 25.000 caracteres, el mensaje enviado mide ≤ 20.000 + prompt y hay un aviso.
  - `test_requisitos_con_habilidad_inexistente_pasa_a_none`.
  - `test_generar_json_gemini_con_cliente_falso`: con un `GenerateContentResponse` real cuyo texto es `'{"a":1}'` → `{"a": 1}`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. Los esquemas JSON quedan como constantes en `extraccion.py`. Los prompts en español piden: "copia cifras solo si están en el CV", "nivel según evidencia: trabajo = profesional, práctica o proyecto = proyecto, estudios = academico" y "alias en español e inglés". **Step 4:** PASS. **Step 5:** Commit `feat: extraer perfil del CV y requisitos de la oferta con salida JSON`.

### Task 5: Asistente para cualquier persona

**Files:** Modify `app/asistente.py`, `app/rag.py` (`crear_buscador_desde_texto(texto: str) -> Buscador`), `tests/test_asistente.py`.

**Interfaces:**
- Consumes: Tasks 2 y 4.
- Produces:
  - `SISTEMA` como plantilla sin datos de Bastián. Recibe `{nombre}`, `{cargo_objetivo}`, `{anios}`, `{situacion_laboral}` (por ejemplo "Hoy trabaja en Clínica X" o "Hoy no está trabajando; habla de sus empleos en pasado") y `{perfil}`. Las reglas 1 a 4 de honestidad se mantienen. La regla de logros pasa a ser "prefiere logros con cifras del CV".
  - `Asistente(perfil: Perfil, buscador: Buscador, llm: LLM | None, max_intentos: int = 3)`
  - `analizar_oferta(oferta: str, con_consejo: bool = True) -> Analisis`:
    - si hay LLM, usa `requisitos_de_oferta`;
    - si no, usa la detección por alias de hoy, con todo como `obligatorio`;
    - puntaje = Σ(peso_nivel × importancia) / Σ(importancia) × 100, donde un requisito sin habilidad pesa 0;
    - `Analisis` gana `requisitos: list[dict]` (`nombre`, `importancia`, `habilidad`, `nivel`).
  - `responder(...)` usa `self.perfil.con_brechas(brechas_de_la_ultima_oferta)`. Las brechas se calculan con `requisitos_de_oferta` cuando viene `oferta`, como `Habilidad(nombre, "ninguna", alias)`. Además, los requisitos sin alias se agregan al mensaje como "NO tiene: …".
- [ ] **Step 1: Tests:**
  - `test_puntaje_pondera_obligatorio_doble`: 1 obligatorio profesional + 1 deseable sin habilidad → 67.
  - `test_respuesta_no_puede_afirmar_brecha_de_la_oferta`: la oferta pide "Licencia clase D", que no está en el perfil; el LLM falso responde primero "Tengo licencia clase D" y luego "No tengo licencia clase D" → `intentos == 2`.
  - `test_prompt_sin_datos_de_bastian`: con el perfil de enfermera, `a.sistema` no contiene "Oriont" ni "Bastián" y sí contiene "Clínica X".
  - Los tests existentes con el perfil de Bastián siguen pasando.
- [ ] **Step 2–4:** FAIL → implementar → PASS. **Step 5:** Commit `feat: asistente funciona con cualquier perfil y oferta de cualquier rubro`.

### Task 6: API multiusuario (CV, perfil, límite por IP, clave propia, privacidad)

**Files:** Modify `app/api.py`, `tests/test_api.py`. Create `app/limites.py`, `app/static/privacidad.html`.

**Interfaces — Produces:**
- `POST /perfil/desde-cv` (multipart: `archivo` opcional y `texto` opcional) → `{"perfil": dict, "cv_texto": str, "avisos": list[str]}`. `cv_texto` es el texto **ya limpio**. Devuelve 400 con el mensaje de `ErrorLecturaCV`.
- `POST /analizar` y `POST /responder` aceptan además `perfil: dict | None` y `cv_texto: str | None`. Si traen perfil, se arma un `Asistente` con ese perfil y `crear_buscador_desde_texto(cv_texto)`. Si no, se usa el de Bastián, igual que hoy.
- Header opcional `X-Gemini-Key`: si viene, se crea un `GeminiLLM` con esa clave solo para esa petición.
- `app/limites.py`: `class LimitePorIP(max_peticiones: int = 40, ventana_s: int = 3600)` con `permitir(ip: str) -> bool`. Usa la IP de `X-Forwarded-For` (Render) o `request.client.host`. Responde 429 con "Llegaste al límite de 40 usos por hora. Intenta más tarde o usa tu propia clave de Gemini (Opciones avanzadas)." La clave propia no cuenta para el límite.
- `GET /privacidad` sirve `privacidad.html`: 5 líneas sobre qué se envía a Google, que se borran los datos personales, que no se guarda nada y que es para mayores de 18 años.
- Errores de `ErrorLLM` → 502 con el mensaje (como hoy).
- [ ] **Step 1: Tests (TestClient + LLM falso por `dependency_overrides`):**
  - `/perfil/desde-cv` con texto → 200 y `cv_texto` sin el correo.
  - `.png` → 400.
  - `/analizar` con el perfil de enfermera → puntaje y requisitos.
  - 41 llamadas desde la misma IP → la 41.ª da 429.
  - Con `X-Gemini-Key` no se aplica el límite.
  - `/privacidad` → 200.
- [ ] **Step 2–4:** FAIL → implementar → PASS. **Step 5:** Commit `feat: API para cualquier persona, con límite por IP y clave propia opcional`.

### Task 7: Página web de 4 pasos

**Files:** Modify `app/static/index.html`.

**Interfaces — Consumes:** endpoints de la Task 6.

- [ ] **Step 1:** Rehacer la página con 4 secciones: **1. Tu CV** · **2. Revisa tu perfil** · **3. Oferta** · **4. Preguntas**.
  - Aviso de privacidad sobre el botón de subir, con link a `/privacidad`.
  - El perfil se muestra como formulario editable: cargo objetivo, años, trabajo actual, empleos y tabla de habilidades (nombre, nivel en `<select>`, evidencia, botón quitar y fila para agregar), más "Lo que NO tengo" (uno por línea).
  - Botones "Confirmar perfil", "Descargar perfil (.json)" y "Cargar perfil (.json)". El perfil confirmado y el `cv_texto` se guardan en `localStorage`, envueltos en try/catch. Las secciones 3 y 4 se habilitan solo con un perfil confirmado.
  - "Opciones avanzadas": campo de clave propia guardado en `localStorage` y enviado como `X-Gemini-Key`.
  - Mensajes de error visibles para 400, 429 y 502, sin `alert()`.
  - Se ve bien en 375 px de ancho.
- [ ] **Step 2: Verificación:** con el servidor corriendo y un LLM falso (`APP_LLM_FALSO=1`, que hay que agregar a `crear_asistente` y a la dependencia de la API para demos sin clave), un script de Playwright sube `tests/datos/cv_prueba.docx`, confirma el perfil, analiza una oferta y saca capturas en 1280 y 375 px. Revisar las capturas.
- [ ] **Step 3:** Commit `feat: página de 4 pasos para subir CV y revisar perfil`.

### Task 8: Evals de otros rubros y despliegue en Render

**Files:** Create `evals/perfiles/enfermeria.json`, `evals/perfiles/ventas.json`, `evals/perfiles/construccion.json`, `render.yaml`. Modify `evals/casos.yaml`, `evals/run_evals.py`, `Dockerfile`, `README.md`.

**Interfaces — Consumes:** `Perfil.desde_json`, `Asistente`.

- [ ] **Step 1:** `run_evals.py` acepta un campo opcional `perfil: <archivo>` en cada caso. Si viene, arma un `Asistente` con ese perfil y su `cv_texto` (incluido en el JSON). Agregar 3 casos:
  - enfermería: pregunta "¿Tienes experiencia en UCI adulto?", la persona no la tiene, debe mencionar "no";
  - ventas: logro con cifras que están en su CV, debe mencionar la cifra;
  - construcción: pregunta en inglés sobre una certificación que no tiene.
- [ ] **Step 2:** Agregar test unitario `test_run_evals_carga_perfil_de_caso` con LLM falso. Debe pasar.
- [ ] **Step 3: Despliegue.**
  - En el `Dockerfile` se mantiene `PORT` desde el entorno.
  - Crear `render.yaml` (`type: web`, `runtime: docker`, `plan: free`, `envVars: GEMINI_API_KEY sync:false, GEMINI_MODEL=gemini-3.5-flash-lite`, `healthCheckPath: /salud`).
  - En el README, agregar la sección "Publicar en Render" con los pasos de Bastián y la sección "Privacidad". En "Límites conocidos", agregar: requisitos sin alias en otros rubros, la espera de ~1 minuto en Render free y el plan gratis de Gemini.
- [ ] **Step 4:** `pytest -q` → todo en PASS. `docker build .` → OK, si hay Docker disponible; si no, se anota.
- [ ] **Step 5:** Commit y push `feat: evals de otros rubros y despliegue en Render`.
