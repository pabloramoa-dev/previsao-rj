from scripts.build_caption import finalizar_legenda

def _snap(today, tomorrow):
    return {"forecast": {"today": {"date": today}, "tomorrow": {"date": tomorrow}}}

def test_legenda_datas_distintas_e_mesma_edicao_estavel():
    texto = "Chuva de 10 mm. #Previsao"
    primeiro = _snap("2026-12-17", "2026-12-18")
    segundo = _snap("2026-12-18", "2026-12-19")
    a = finalizar_legenda(texto, primeiro, None)
    assert a == finalizar_legenda(texto, primeiro, None)
    assert a != finalizar_legenda(texto, segundo, None)
    assert "#" not in a

def test_legenda_amanha_sem_inventar_data():
    import pytest
    assert "18/12/2026" in finalizar_legenda("Chuva", _snap("2026-12-17", "2026-12-18"), {"format": "amanha_no_estado"})
    with pytest.raises(ValueError):
        finalizar_legenda("Chuva", {}, {"format": "amanha_no_estado"})


def test_reel_das_18h_do_rio_traz_a_data_de_amanha():
    snap = _snap("2026-12-26", "2026-12-27")
    noite = finalizar_legenda("Calor", snap, {"format": "amanha_no_rio"})
    assert noite.startswith("Previsão para amanhã: 27/12/2026.")
    manha = finalizar_legenda("Calor", snap, {"format": "chove_onde"})
    assert manha.startswith("Previsão para hoje: 26/12/2026.")
