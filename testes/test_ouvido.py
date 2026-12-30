import json
from pathlib import Path

import pytest

import corrigir
from secretaria.ouvido import limpar, ouvir

from conftest import QUARTA, RAIZ


def ficha(negocio, texto, esperando=None, hoje=QUARTA):
    return ouvir(texto, hoje, negocio["servicos"], esperando)


def test_o_ensaio_inteiro_continua_certo(negocio):
    """As 80 falas do ensaio serviram para ajustar as regras. Se uma quebrar, alguma regra andou para trás."""
    r = corrigir.corrigir("ensaio.json", negocio["servicos"])
    assert r["erros"] == [] and r["falas"] == 80


def test_limpar():
    assert limpar("Às 15h30, Sábado!") == "as 15:30 sabado"
    assert limpar("dia 15/01 às 9h") == "dia 15/01 as 9:00"
    assert limpar("É barba, não corte.", True) == "e barba , nao corte ,"


@pytest.mark.parametrize("texto, dia", [
    ("hoje", "2027-01-06"), ("amanhã", "2027-01-07"), ("depois de amanhã", "2027-01-08"),
    ("quarta", "2027-01-13"),                       # dito numa quarta, é a da outra semana
    ("quinta", "2027-01-07"), ("domingo", "2027-01-10"),
    ("segunda da semana que vem", "2027-01-11"), ("domingo da semana que vem", "2027-01-17"),
    ("dia 6", "2027-01-06"), ("dia 5", "2027-02-05"), ("dia 31", "2027-01-31"),
    ("dia primeiro", "2027-02-01"), ("primeiro de março", "2027-03-01"),
    ("vinte e cinco de janeiro", "2027-01-25"), ("3 de janeiro", "2028-01-03"), ("29/02", "2028-02-29"),
    ("10/02/27", "2027-02-10"), ("daqui a duas semanas", "2027-01-20"), ("no fim de semana", "2027-01-09")])
def test_datas(negocio, texto, dia):
    assert ficha(negocio, texto).dia == dia


def test_dia_31_pula_o_mes_que_nao_tem(negocio):
    assert ficha(negocio, "dia 31", hoje="2027-02-10").dia == "2027-03-31"
    assert ficha(negocio, "dia 30", hoje="2027-02-10").dia == "2027-03-30"


@pytest.mark.parametrize("texto, hora", [
    ("às três", "15:00"), ("às 3 da tarde", "15:00"), ("às nove", "09:00"), ("às oito da manhã", "08:00"),
    ("às sete", "19:00"), ("às sete da manhã", "07:00"), ("meio-dia", "12:00"), ("meio dia e meia", "12:30"),
    ("15h", "15:00"), ("15h30", "15:30"), ("15:30", "15:30"), ("quinze horas", "15:00"), ("à uma", "13:00"),
    ("uma e meia da tarde", "13:30"), ("às dez e quinze", "10:15"), ("lá pelas quatro", "16:00"),
    ("três, não, minto, quatro e meia", "16:30"), ("às 2 ou às 3", "15:00")])
def test_horas(negocio, texto, hora):
    assert corrigir.em_texto(ficha(negocio, texto).hora) == hora


def test_numero_solto_so_e_hora_quando_a_pergunta_era_a_hora(negocio):
    assert ficha(negocio, "três").hora is None
    assert ficha(negocio, "três", "hora").hora == 15 * 60
    assert ficha(negocio, "dia 15", "hora").hora is None            # o 15 já é do dia
    assert ficha(negocio, "daqui a duas horas", "hora").hora is None


def test_as_duas_e_hora_ou_servico_conforme_a_pergunta(negocio):
    assert ficha(negocio, "as duas", "servico").servico == "completo"
    assert ficha(negocio, "as duas", "servico").hora is None
    assert ficha(negocio, "às duas", "hora").hora == 14 * 60
    assert ficha(negocio, "quero as duas coisas").servico == "completo"


def test_limites(negocio):
    f = ficha(negocio, "sexta depois das cinco e meia")
    assert (f.dia, f.desde, f.hora) == ("2027-01-08", 17 * 60 + 30, None)
    f = ficha(negocio, "amanhã antes do meio-dia")
    assert (f.ate, f.hora) == (12 * 60, None)
    f = ficha(negocio, "a partir das 4 da tarde")
    assert (f.desde, f.hora) == (16 * 60, None)


@pytest.mark.parametrize("texto, sim", [
    ("sim", True), ("pode sim", True), ("isso mesmo", True), ("tá ótimo", True), ("não tem problema", True),
    ("isso, não precisa mudar nada", True), ("eu acho que sim", True),
    ("não", False), ("não, minto, quatro", False), ("nenhum desses", False), ("de jeito nenhum", False),
    ("quero pensar melhor", None), ("pode deixar pra depois", None), ("deixa eu ver se está certo", None),
    ("vou pensar e depois confirmo", None), ("espera um pouco", None), ("talvez", None),
    ("olha, eu queria saber uma coisa antes, isso aí está certo mesmo", None)])
def test_na_duvida_nao_e_sim(negocio, texto, sim):
    assert ficha(negocio, texto, "confirmar").sim is sim


@pytest.mark.parametrize("texto, nome", [
    ("Marcos", "Marcos"), ("Marcelo", "Marcelo"), ("é o Carlos", "Carlos"), ("pode colocar Maria Clara", "Maria Clara"),
    ("João Pedro da Silva", "João Pedro da Silva"), ("meu nome é Sérgio", "Sérgio"), ("Oi, é a Dona Lúcia", "Lúcia"),
    ("sim", None), ("depois das cinco", None), ("é pra mim mesmo", None), ("quero marcar", None)])
def test_nome_quando_a_pergunta_era_o_nome(negocio, texto, nome):
    assert ficha(negocio, texto, "nome").nome == nome


def test_nome_fora_de_hora_so_com_marca(negocio):
    assert ficha(negocio, "Carlos").nome is None
    assert ficha(negocio, "no nome de Carlos Souza").nome == "Carlos Souza"
    assert ficha(negocio, "corte amanhã, me chamo Bia").nome == "Bia"


@pytest.mark.parametrize("texto, servico", [
    ("cortar o cabelo", "corte"), ("fazer a barba", "barba"), ("cabelo e barba", "completo"), ("os dois", "completo"),
    ("corte pro meu filho", "infantil"), ("corte infantil", "infantil"), ("só a barba", "barba"),
    ("a barba não, só o corte", "corte"), ("é barba, não corte", "barba"), ("corte sem barba", "corte"),
    ("quero ir na barbearia", None), ("falar com o barbeiro", None)])
def test_servico(negocio, texto, servico):
    assert ficha(negocio, texto).servico == servico


def test_fala_vazia_ou_sem_sentido_nao_vira_nada(negocio):
    for texto in ("", "   ", "...", "blá blá blá", "asdf qwer", "🙂"):
        f = ficha(negocio, texto)
        assert not f.entendeu and not f.tem_dado


@pytest.mark.parametrize("texto, sim, sobra", [
    ("sim, por favor", True, []), ("pode confirmar, moça", True, []), ("isso, sexta às quatro da tarde", True, []),
    ("pode marcar sim", True, []), ("tá ótimo esse horário", True, []), ("sim, no nome de Carlos", True, []),
    ("sim, mas só se for com o Nilo", True, ["mas", "so", "se", "for", "com", "nilo"]),
    ("ok google, que horas são", True, ["google", "que", "horas", "sao"]),
    ("pode ser no nome da minha esposa?", True, ["nome", "minha", "esposa"]),
    ("sim, vocês têm estacionamento?", True, ["voces", "tem", "estacionamento"]),
    ("pode não", False, []), ("claro que não", False, []), ("tá bom não", False, []), ("sim, quer dizer, não", False, []),
    ("serve não, muito tarde", None, []), ("sim, mas não sei", None, [])])
def test_o_que_sobra_junto_do_sim(negocio, texto, sim, sobra):
    """O ouvido diz sim e avisa o que veio junto e ele não entendeu. Quem decide se confirma é o atendente."""
    f = ficha(negocio, texto, "confirmar")
    assert (f.sim, f.sobra) == (sim, sobra)


@pytest.mark.parametrize("texto, relativo", [
    ("tem mais tarde?", "tarde"), ("pode ser um pouco mais cedo?", "cedo"), ("mais tarde", "tarde"), ("bem mais cedo", "cedo"),
    ("o mais cedo possível", None), ("o mais tarde que der", None), ("mais tarde eu ligo", None), ("eu confirmo mais tarde", None),
    ("à tarde", None)])
def test_mais_cedo_e_mais_tarde(negocio, texto, relativo):
    assert ficha(negocio, texto, "hora").relativo == relativo


def test_quem_pede_tempo_nao_marca_dia(negocio):
    f = ficha(negocio, "combinado, eu confirmo amanhã", "confirmar")
    assert (f.sim, f.dia, f.duvida) == (None, None, True)
    assert ficha(negocio, "pode ser amanhã", "dia").dia == "2027-01-07"


def test_em_vez_de_tira_o_dia_que_sai(negocio):
    assert ficha(negocio, "pode ser na quinta em vez de sexta?", "confirmar").dia == "2027-01-07"
    assert ficha(negocio, "sábado no lugar da sexta", "dia").dia == "2027-01-09"


def test_numero_com_coisa_depois_nao_e_hora(negocio):
    assert ficha(negocio, "pode marcar dois horários?", "confirmar").hora is None
    assert ficha(negocio, "às duas", "confirmar").hora == 14 * 60
    f = ficha(negocio, "os dois", "confirmar")
    assert (f.servico, f.hora) == ("completo", None)


def test_falar_com_so_chama_pessoa_se_for_gente_da_barbearia(negocio):
    assert ficha(negocio, "quero falar com o Nilo").intencao == "pessoa"
    assert ficha(negocio, "Eu queria falar direto com o Nilo").intencao == "pessoa"
    assert ficha(negocio, "tem alguém aí que possa me atender?").intencao == "pessoa"
    assert ficha(negocio, "vou falar com meu marido e retorno", "confirmar").intencao is None


def test_falou_so_e_tchau_quando_e_tchau(negocio):
    assert ficha(negocio, "falou, valeu").intencao == "despedida"
    assert ficha(negocio, "certo, que dia você falou?", "confirmar").intencao is None


def test_fechado_respondendo_a_confirmacao_e_sim(negocio):
    assert ficha(negocio, "fechado", "confirmar").intencao is None
    assert ficha(negocio, "fechado, se meu carro ficar pronto", "confirmar").intencao is None
    assert ficha(negocio, "vocês estão fechados hoje? tá fechado?").intencao == "funcionamento"
