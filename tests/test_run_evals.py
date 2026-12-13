from evals.run_evals import asistente_para_caso
from tests.conftest import LLMFalso


def test_run_evals_carga_perfil_de_caso(asistente_con):
    base = asistente_con([])
    a = asistente_para_caso({"id": "x", "perfil": "enfermeria.json"}, base)
    assert a is not base and a.perfil.trabajo_actual and "Oriont" not in a.sistema
    assert a.llm is base.llm
    assert asistente_para_caso({"id": "y"}, base) is base
