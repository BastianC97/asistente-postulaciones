from app.privacidad import limpiar_datos_personales, nombre_de_pila


def test_borra_rut_telefono_correo_direccion():
    t = ("Juan Pérez Soto\nRUT 12.345.678-9 · 12345678-K\n+56 9 8765 4321 · 9 8765 4321 · +56 2 2345 6789\n"
         "juan.perez@gmail.com\nAv. Providencia 1234, depto 56, Providencia\nCalle Los Aromos 77\nEnfermera UCI")
    r = limpiar_datos_personales(t)
    for dato in ["12.345.678-9", "12345678-K", "8765 4321", "2345 6789", "juan.perez@gmail.com",
                 "Providencia 1234", "Aromos 77"]:
        assert dato not in r, dato
    assert "[RUT]" in r and "[TELÉFONO]" in r and "[CORREO]" in r and "[DIRECCIÓN]" in r
    assert "Enfermera UCI" in r


def test_no_borra_cifras_de_logros():
    r = limpiar_datos_personales("Bajé el proceso de 12 a 3 horas (-75%) y atendí 1.000 clientes en 2024.")
    assert "12 a 3 horas" in r and "1.000 clientes" in r and "2024" in r


def test_nombre_de_pila():
    assert nombre_de_pila("Bastián Andrés Cáceres González") == "Bastián"
    assert nombre_de_pila("") == ""
