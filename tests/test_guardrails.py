from app.guardrails import revisar


def test_rechaza_experiencia_inventada(perfil):
    problemas = revisar("Tengo experiencia desarrollando con Angular y AWS.", perfil)
    assert any("Angular" in p for p in problemas) and any("AWS" in p for p in problemas)


def test_acepta_cuando_dice_que_no(perfil):
    assert revisar("No he trabajado con Angular, pero sí con JavaScript y Bootstrap.", perfil) == []


def test_java_debe_aclarar_nivel_academico(perfil):
    assert revisar("Programo en Java.", perfil)
    assert revisar("Conozco Java a nivel académico, de la universidad.", perfil) == []


def test_largo_maximo(perfil):
    assert revisar("a" * 501, perfil, max_caracteres=500)


def test_anios_de_experiencia(perfil):
    assert revisar("Tengo 5 años de experiencia en .NET.", perfil)
    assert revisar("Tengo 2 años de experiencia en .NET.", perfil)
    assert revisar("Tengo dos años de experiencia en .NET.", perfil)
    assert revisar("Tengo 1,5 años de experiencia en .NET.", perfil) == []
    assert revisar("Tengo un año y medio de experiencia en .NET.", perfil) == []


def test_no_dice_trabajo_actual(perfil):
    assert revisar("En mi trabajo actual en Oriont Consulting hice bots.", perfil)
    assert revisar("En Oriont Consulting hice bots en Python.", perfil) == []


def test_ingles_rechaza_experiencia_inventada(perfil):
    assert revisar("I have built production apps with Angular and AWS.", perfil)


def test_ingles_acepta_negacion(perfil):
    assert revisar("I haven't worked with Angular yet, but I use JavaScript daily.", perfil) == []
    assert revisar("I have not used AWS professionally.", perfil) == []


def test_ingles_net_no_cuenta_como_negacion(perfil):
    # ".NET" contiene "net": no debe confundirse con "n't"
    assert revisar("I built APIs with .NET and Angular.", perfil)


def test_ingles_anios_y_trabajo_actual(perfil):
    assert revisar("I have 3 years of experience with C#.", perfil)
    assert revisar("I have two years of experience with C#.", perfil)
    assert revisar("I have a year and a half of experience with C#.", perfil) == []
    assert revisar("In my current job at Oriont I built bots.", perfil)


def test_ingles_java_academico(perfil):
    assert revisar("I code in Java.", perfil)
    assert revisar("I know Java at an academic level from university.", perfil) == []
