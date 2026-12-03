def test_java_no_confunde_con_javascript(perfil):
    nombres = [h.nombre for h in perfil.detectar("Buscamos experiencia en JavaScript y Node.js")]
    assert "JavaScript" in nombres and "Java" not in nombres


def test_detecta_terminos_con_simbolos(perfil):
    nombres = [h.nombre for h in perfil.detectar("Stack: C#, .NET 8, SQL Server y Angular")]
    assert {"C#", ".NET", "SQL Server", "Angular"} <= set(nombres)


def test_buscar_por_alias(perfil):
    assert perfil.buscar("k8s").nombre == "Kubernetes"
    assert perfil.buscar("Regresion").nivel == "profesional"
    assert perfil.buscar("Cobol") is None


def test_rag_encuentra_el_bot_de_bci(buscador):
    resultados = buscador.buscar("automatización de descargas con Python")
    assert any("BCI" in f.texto for f in resultados)
