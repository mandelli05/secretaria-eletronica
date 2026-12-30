import pytest

from secretaria import fala

HOJE = "2027-01-06"


@pytest.mark.parametrize("n, texto", [(0, "zero"), (1, "um"), (15, "quinze"), (21, "vinte e um"), (30, "trinta"),
                                      (45, "quarenta e cinco"), (100, "cem"), (120, "cento e vinte"),
                                      (999, "novecentos e noventa e nove")])
def test_numero_por_extenso(n, texto):
    assert fala.numero(n) == texto


@pytest.mark.parametrize("minutos, texto", [
    (9 * 60, "nove da manhã"), (9 * 60 + 30, "nove e meia da manhã"), (12 * 60, "meio-dia"),
    (12 * 60 + 30, "meio-dia e meia"), (13 * 60, "uma da tarde"), (14 * 60, "duas da tarde"),
    (15 * 60 + 30, "três e meia da tarde"), (18 * 60 + 30, "seis e meia da tarde"), (19 * 60, "sete da noite")])
def test_hora_do_jeito_que_se_fala(minutos, texto):
    assert fala.hora(minutos) == texto


def test_a_crase_e_o_artigo_da_hora():
    assert fala.as_hora(13 * 60) == "à uma da tarde"
    assert fala.as_hora(12 * 60) == "ao meio-dia"
    assert fala.as_hora(15 * 60) == "às três da tarde"
    assert fala.das_as(9 * 60, 19 * 60) == "das nove da manhã às sete da noite"


def test_lista_de_horas_diz_a_parte_do_dia_uma_vez_so():
    assert fala.lista_de_horas([540, 780, 1110]) == "às nove da manhã, à uma e às seis e meia da tarde"
    assert fala.lista_de_horas([840, 870, 900]) == "às duas, às duas e meia e às três da tarde"
    assert fala.lista_de_horas([870, 930], " ou ") == "às duas e meia ou às três e meia da tarde"
    assert fala.lista_de_horas([690, 780], " ou ") == "às onze e meia da manhã ou à uma da tarde"
    assert fala.lista_de_horas([480, 720, 810]) == "às oito da manhã, ao meio-dia e à uma e meia da tarde"


def test_dia_falado():
    assert fala.dia(HOJE, HOJE) == "hoje"
    assert fala.dia("2027-01-07", HOJE) == "amanhã"
    assert fala.dia("2027-01-08", HOJE) == "sexta-feira, dia oito"
    assert fala.dia("2027-01-09", HOJE, True) == "no sábado, dia nove"
    assert fala.dia("2027-01-12", HOJE, True) == "na terça-feira, dia doze"
    assert fala.dia("2027-02-01", HOJE) == "segunda-feira, dia primeiro de fevereiro"


def test_preco_e_cumprimento():
    assert fala.preco(4500) == "quarenta e cinco reais"
    assert fala.preco(3550) == "trinta e cinco reais e cinquenta centavos"
    assert fala.preco(100) == "um real"
    assert [fala.cumprimento(m) for m in (8 * 60, 13 * 60, 19 * 60, 30)] == ["bom dia", "boa tarde", "boa noite", "boa noite"]


def test_funcionamento_sai_do_cadastro(negocio):
    assert fala.funcionamento(negocio) == ("O Nilo atende de terça a sexta, das nove da manhã às sete da noite, "
                                           "e sábado, das oito da manhã às duas da tarde. Domingo e segunda não abre. "
                                           "Em feriado nacional também não.")
    negocio["funcionamento"]["seg"] = ["09:00", "19:00"]
    assert fala.funcionamento(negocio).startswith("O Nilo atende de segunda a sexta,")
    assert fala.funcionamento(negocio).endswith("Domingo não abre. Em feriado nacional também não.")
    negocio["feriados"] = []
    assert fala.funcionamento(negocio).endswith("Domingo não abre.")
