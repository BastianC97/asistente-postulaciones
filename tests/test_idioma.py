from app.idioma import detectar_idioma


def test_detecta_ingles_y_espanol():
    assert detectar_idioma("Tell us about your experience with Python and REST APIs") == "en"
    assert detectar_idioma("Cuéntanos tu experiencia con Python y APIs REST") == "es"
    assert detectar_idioma("Python", por_defecto="en") == "en"


def test_detecta_habilidades_en_oferta_en_ingles(perfil):
    oferta = ("We are looking for a Junior AI Engineer with Python, REST APIs, test automation, "
              "web scraping, prompt engineering and agile methodologies. Nice to have: n8n, Power Automate.")
    nombres = {h.nombre for h in perfil.detectar(oferta)}
    assert {"Python", "APIs REST", "Automatización de procesos con Python", "Web scraping",
            "APIs de LLM (Gemini)", "Scrum"} <= nombres
    assert {"n8n / Make / Zapier", "Power Automate / Power Platform"} <= nombres


def test_responde_en_ingles_si_la_pregunta_esta_en_ingles(asistente_con):
    a = asistente_con(["I built Python bots that cut a process from 12 to 3 hours."])
    r = a.responder("Tell us about an achievement in your last job")
    assert r.idioma == "en"
    assert "Responde en INGLÉS" in a.llm.mensajes[0]
