def test_puntaje_y_brechas(asistente_con):
    a = asistente_con([])
    r = a.analizar_oferta("Requisitos: Python, SQL Server, APIs REST y Angular.", con_consejo=False)
    assert r.brechas == ["Angular"]
    assert 0 < r.puntaje < 100
    assert all(c.evidencia for c in r.coincidencias)


def test_reintenta_si_el_borrador_miente(asistente_con):
    a = asistente_con([
        "Tengo experiencia con React en producción.",           # 1er intento: miente
        "No he trabajado con React, pero sí con JavaScript.",    # 2do intento: corregido
    ])
    r = a.responder("¿Tienes experiencia con React?")
    assert r.aprobada and r.intentos == 2
    assert "React" in a.llm.mensajes[1]  # le pasamos el error al modelo


def test_si_nunca_corrige_lo_marca(asistente_con):
    a = asistente_con(["Uso AWS a diario."] * 3)
    r = a.responder("¿Usas AWS?")
    assert not r.aprobada and r.problemas
