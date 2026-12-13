# Diseño: asistente de postulaciones para cualquier persona y cualquier rubro

Fecha: 2026-12-13 · Estado: propuesto, pendiente de aprobación de Bastián (revisado por el autor como si fuera quien lo construye)

## 1. Intención

Hoy el asistente funciona solo con el CV y el perfil de Bastián, que están escritos a mano. Además, el puntaje solo entiende tecnologías de informática. Bastián quiere que **amigos y conocidos** (no más de 100 personas) puedan:

1. subir su propio CV;
2. pegar una oferta de **cualquier rubro**, como enfermería, ventas, construcción o administración;
3. recibir un análisis de calce y respuestas para los formularios que **no inventen experiencia**.

Todo esto **sin pagar nada**.

Lo que distingue al proyecto, y hay que mantener, es la honestidad. El modelo no puede afirmar lo que la persona no tiene, y eso lo garantizan reglas escritas en código (guardrails), no solo las instrucciones que se le dan al modelo.

## 2. Metas, no-metas y anti-metas

**Metas**
- Subir el CV en PDF o Word (.docx), o pegarlo como texto.
- Que la IA arme un **perfil** a partir del CV y que la persona lo **revise y corrija** antes de usarlo.
- Analizar ofertas de cualquier rubro: requisitos detectados, puntaje, lo que tiene, lo que le falta y un consejo.
- Redactar respuestas para formularios en español o inglés, revisadas por los guardrails.
- Publicarlo en una URL pública gratis (Render).
- Que el modo actual de Bastián (su perfil, las evals y los tests) siga funcionando.

**No-metas** (no se hacen en esta versión)
- Cuentas, contraseñas o base de datos.
- Leer ofertas desde un link: la oferta se pega como texto.
- Una app móvil (la página sí debe verse bien en el celular), pagos o estadísticas de uso.

**Anti-metas** (si pasa algo de esto, el proyecto falla aunque funcione)
- Que una respuesta afirme experiencia que el perfil revisado no respalda.
- Guardar CVs o perfiles en el servidor.
- Enviar a Gemini el RUT, el teléfono, el correo o la dirección de la persona.
- Exponer la clave de Gemini de Bastián en el navegador.
- Generar cualquier costo.

## 3. Restricciones

- **Render, plan gratis:**
  - El servicio se apaga tras 15 minutos sin visitas y tarda alrededor de un minuto en volver a encenderse.
  - El disco es temporal, así que no se puede guardar nada en él.
  - Tiene poca memoria (512 MB), por lo que conviene evitar librerías pesadas.
- **Gemini, plan gratis:**
  - Hay límites por minuto y por día compartidos por todos los usuarios de la clave.
  - Google puede usar el contenido enviado para mejorar sus productos, y personas pueden revisarlo. Por eso se borran los datos personales antes de enviar nada (sección 6).
  - Requiere usuarios mayores de 18 años.
- Usuarios no técnicos: no se les puede pedir que configuren nada para usar la página.
- La interfaz es en español. Las respuestas pueden ser en español o inglés (ya implementado).

## 4. Enfoques considerados

| Enfoque | Ventajas | Desventajas | Decisión |
|---|---|---|---|
| **A. Render + FastAPI actual + clave de Gemini de Bastián** (opcional: la persona pega su propia clave) | Cero configuración para los amigos. Reutiliza el código y el stack en Python que sirve para el portafolio. | Espera de ~1 minuto si el servicio estaba apagado. Límites de Gemini compartidos. | **Elegido por Bastián** |
| B. Página estática en GitHub Pages; cada persona usa su propia clave desde el navegador | Nunca se apaga y no comparte límites. El CV no pasa por ningún servidor. | Cada amigo tiene que crear una clave. Habría que reescribir todo en JavaScript y se pierde el valor del proyecto en Python. | Descartado |
| C. Hugging Face Spaces (Docker) | Hardware gratis generoso. | Los Spaces con Docker ahora requieren un plan pagado. | Descartado |

## 5. Cómo funciona (experiencia de uso)

```
[1. Tu CV]  →  [2. Revisa tu perfil]  →  [3. Oferta]  →  [4. Preguntas]
```

1. **Tu CV.** La persona sube un PDF o .docx de hasta 2 MB, o pega el texto. Antes del botón aparece este aviso:
   > "Antes de enviarlo a la IA borramos tu RUT, teléfono, correo y dirección. No guardamos tu CV: tu perfil queda solo en este navegador."
2. **Revisa tu perfil.** La IA devuelve un perfil, que se muestra como formulario editable:
   - **Rubro / cargo** al que apunta.
   - **Años de experiencia laboral**: el número que la IA calculó a partir de las fechas, editable.
   - **Trabajo actual**: sí o no. Si es sí, indica cuál.
   - **Empleos**: cargo, empresa, fechas y 1 a 3 logros con las cifras tal como aparecen en el CV.
   - **Habilidades**: cada una con su nivel (*profesional*, *proyecto/práctica*, *académico*, *básico*) y una evidencia corta copiada del CV.
   - **"Lo que NO tengo"**: una lista libre, que empieza vacía.

   La persona corrige, borra o agrega, y presiona **"Confirmar perfil"**. Desde ese momento, el perfil confirmado es la fuente de verdad. Se guarda en el navegador (`localStorage`) y se puede descargar o volver a cargar como archivo `.json`.
3. **Oferta.** La persona pega el texto de la oferta.
   - La IA extrae los requisitos, cada uno marcado como **obligatorio** o **deseable**.
   - La IA relaciona cada requisito con una habilidad del perfil, o con ninguna.
   - El **puntaje lo calcula el código**, no la IA: peso del nivel × importancia (obligatorio 2, deseable 1).
   - Se muestran el puntaje, lo que tiene, las brechas y un consejo en español.
4. **Preguntas.** Igual que hoy, con selector de idioma y límite de caracteres. Las brechas de la oferta se suman a "lo que NO tengo" solo para esa conversación, así que los guardrails tampoco dejan afirmarlas.

## 6. Privacidad y datos personales

- **Borrado antes de enviar a Gemini** (`app/privacidad.py`). Con expresiones regulares se reemplazan por `[RUT]`, `[TELÉFONO]`, `[CORREO]` y `[DIRECCIÓN]`:
  - el RUT chileno (formatos `12.345.678-9` y `12345678-9`);
  - teléfonos (+56 y números de 8 a 9 dígitos);
  - correos;
  - líneas que parecen dirección: contienen "calle", "av.", "avenida", "pasaje", "depto" o una comuna seguida de un número.

  Del nombre se envía solo el **nombre de pila**, para que el modelo no use el nombre completo.
- **El servidor no guarda nada.** Cada petición trae el perfil y el texto del CV ya limpio, y se procesa en memoria. Los logs no deben incluir el contenido de las peticiones.
- **Una página "Privacidad"** de 5 líneas explica qué se envía a Google y por qué, y que el servicio es para mayores de 18 años.

## 7. Límites de uso y costo cero

- La clave de Bastián vive como variable secreta en Render (`GEMINI_API_KEY`) y nunca llega al navegador.
- **Límite por IP** en memoria: por ejemplo, 40 peticiones de IA por hora. Al reiniciarse el servicio el contador se borra, y eso es aceptable a esta escala.
- **Clave propia (opcional).** En "Opciones avanzadas", la persona puede pegar su propia clave de Gemini.
  - Se guarda solo en su navegador y viaja en un header en cada petición.
  - El servidor la usa para esa petición y no la registra en ningún lado.
  - Si la clave de Bastián recibe un error 429 diario, la página sugiere esta opción.
- **Sin embeddings en el modo multiusuario.** La búsqueda dentro del CV usa BM25 (búsqueda por palabras, ya implementada), para no gastar cuota.

## 8. Cambios en el código (lo que ya se decidió)

- **Perfil generalizado.** El `Perfil` actual se mantiene. Se agregan campos (`años_experiencia`, `trabajo_actual`, `empleos`, `no_tengo`) y un constructor `Perfil.desde_json()`. El `perfil.yaml` de Bastián se sigue leyendo como hoy.
- **Extracción con salida estructurada.** El CV → perfil y la oferta → requisitos usan el modo JSON de Gemini con un esquema, sin tool calling. El tool calling queda para redactar respuestas, igual que hoy.
- **Prompt sin datos de Bastián.** Su nombre, Oriont y los 1,5 años de experiencia salen del perfil recibido. Las reglas de honestidad del prompt se mantienen.
- **Guardrails parametrizados por perfil:**
  - las habilidades en `no_tengo` más las brechas de la oferta se tratan como nivel `ninguna`;
  - el máximo de años viene del perfil;
  - la regla de "trabajo actual" solo se activa si `trabajo_actual` es falso.

  La detección de habilidades en una frase usa los nombres y alias del perfil confirmado.
- **Nuevos endpoints:**
  - `POST /perfil/desde-cv`: archivo o texto → perfil propuesto.
  - `POST /analizar` y `POST /responder`: reciben el perfil confirmado en el cuerpo.
  - `GET /privacidad`.

  Los endpoints actuales siguen funcionando con el perfil de Bastián cuando no se envía uno.
- **Lectura de archivos:** `pypdf` para PDF y `python-docx` para .docx. No se hace OCR: si el PDF es una imagen escaneada, se le pide a la persona pegar el texto.
- **Despliegue:** se usa el `Dockerfile` existente, con el puerto tomado de la variable `PORT`, más un `render.yaml` (plan free) y una sección en el README con los pasos.
- **Tests y evals:**
  - tests de privacidad: el RUT, el teléfono, el correo y la dirección no deben aparecer en el texto que va a la IA;
  - tests de guardrails con un perfil que no es de informática (por ejemplo, una técnica en enfermería);
  - tests de los endpoints nuevos usando el LLM falso;
  - 3 evals nuevas con perfiles y ofertas de otros rubros (enfermería, ventas, construcción).

## 9. Decisiones mías (Bastián puede cambiarlas)

- Límite de 40 peticiones de IA por hora por IP, y CV de máximo 2 MB.
- Niveles para otros rubros: *profesional*, *proyecto/práctica* (incluye prácticas profesionales), *académico* y *básico*.
- Pesos del puntaje: profesional 1, proyecto 0,75, básico 0,5, académico 0,4; obligatorio ×2, deseable ×1.
- El perfil vive solo en el navegador, con opción de descargarlo o cargarlo como `.json`.
- Del nombre solo se envía el de pila.
- La URL será la que asigne Render, del tipo `asistente-postulaciones.onrender.com`.
- **Alias por habilidad y por requisito:** al extraer el perfil y los requisitos, la IA entrega para cada uno un nombre corto y de 2 a 5 alias o sinónimos, en español y en inglés (por ejemplo, "Atención de pacientes críticos" → "UCI", "cuidados intensivos", "ICU", "critical care"). Los guardrails detectan con esos alias, porque en otros rubros los requisitos son frases largas que no se pueden buscar tal cual.
- **Respaldo cuando una brecha no se puede detectar con palabras clave:** si un requisito no tiene alias detectables, se agrega al prompt como "NO tiene: …", y las evals de otros rubros miden si el modelo lo respeta. Es una limitación conocida y queda documentada en el README.

## 10. Lo que queda a criterio de quien construya

- El diseño visual exacto del formulario de perfil, que debe verse bien en el celular.
- Las expresiones regulares exactas de privacidad, siempre que pasen los tests.
- La redacción de los prompts de extracción.
- Cómo mostrar la espera mientras Render enciende el servicio. La página de carga la pone Render; no hace falta nada propio.

## 11. Pasos que debe hacer Bastián (no se pueden automatizar)

1. Crear una cuenta gratis en Render y conectarla con su GitHub.
2. Crear el servicio desde el repositorio y pegar su `GEMINI_API_KEY` como variable secreta.
3. Probar el link y compartirlo con sus amigos.
