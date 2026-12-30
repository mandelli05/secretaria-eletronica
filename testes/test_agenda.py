import sqlite3
import threading

import pytest

from secretaria.agenda import Agenda

from conftest import AGORA, EU, QUARTA

SEXTA, SABADO, DOMINGO = "2027-01-08", "2027-01-09", "2027-01-10"


def h(horas, minutos=0):
    return horas * 60 + minutos


def test_livres_respeitam_expediente_almoco_e_duracao(agenda):
    corte = agenda.livres(SEXTA, "corte", AGORA)
    assert corte[0] == h(9) and corte[-1] == h(18, 30)
    assert h(11, 30) in corte and h(12) not in corte and h(12, 30) not in corte and h(13) in corte
    completo = agenda.livres(SEXTA, "completo", AGORA)        # uma hora: não começa às 11:30 nem às 18:30
    assert h(11) in completo and h(11, 30) not in completo and completo[-1] == h(18)
    assert agenda.livres(SABADO, "corte", AGORA)[-1] == h(13, 30)
    assert agenda.livres(DOMINGO, "corte", AGORA) == []


def test_hoje_so_vale_com_meia_hora_de_antecedencia(agenda):
    assert agenda.livres(QUARTA, "corte", AGORA)[0] == h(10, 30)
    assert agenda.conferir(QUARTA, h(10), "corte", AGORA) == "passado"
    assert agenda.livres(QUARTA, "corte", (QUARTA, h(18, 45))) == []


@pytest.mark.parametrize("dia, inicio, servico, motivo", [
    ("2027-01-05", h(10), "corte", "passado"), ("2027-03-20", h(10), "corte", "longe"), (DOMINGO, h(10), "corte", "fechado"),
    (SEXTA, h(10, 15), "corte", "grade"), (SEXTA, h(8), "corte", "expediente"), (SEXTA, h(18, 30), "completo", "expediente"),
    (SEXTA, h(12), "corte", "pausa"), (SEXTA, h(11, 30), "completo", "pausa"), (SEXTA, h(10), "massagem", "servico"),
    (SABADO, h(16), "corte", "expediente")])
def test_a_agenda_recusa_com_motivo(agenda, dia, inicio, servico, motivo):
    assert agenda.conferir(dia, inicio, servico, AGORA) == motivo
    assert agenda.marcar(dia, inicio, servico, "Zé", EU, AGORA) == {"ok": False, "motivo": motivo}
    assert agenda.todos() == []


def test_dois_clientes_nao_cabem_no_mesmo_horario(agenda):
    assert agenda.marcar(SEXTA, h(14), "completo", "Ana", "+551", AGORA)["ok"]
    for inicio in (h(14), h(14, 30)):                          # corte e barba ocupa das duas às três
        assert agenda.marcar(SEXTA, inicio, "corte", "Beto", "+552", AGORA) == {"ok": False, "motivo": "ocupado"}
    assert agenda.marcar(SEXTA, h(13, 30), "completo", "Caio", "+553", AGORA)["motivo"] == "ocupado"
    assert agenda.marcar(SEXTA, h(15), "corte", "Beto", "+552", AGORA)["ok"]
    assert [x["nome"] for x in agenda.do_dia(SEXTA)] == ["Ana", "Beto"]


def test_vinte_ligacoes_ao_mesmo_tempo_so_uma_leva(agenda):
    resultados = []

    def tenta(i):
        resultados.append(agenda.marcar(SEXTA, h(15), "corte", f"Cliente {i}", f"+55{i}", AGORA)["ok"])

    fios = [threading.Thread(target=tenta, args=(i,)) for i in range(20)]
    [f.start() for f in fios]
    [f.join() for f in fios]
    assert resultados.count(True) == 1 and len(agenda.do_dia(SEXTA)) == 1


def test_o_proprio_banco_recusa_o_segundo_cliente(agenda):
    """Mesmo se alguém escrever direto na tabela, sem passar pelo código, a chave não deixa repetir a vaga."""
    assert agenda.marcar(SEXTA, h(15), "corte", "Ana", "+551", AGORA)["ok"]
    with pytest.raises(sqlite3.IntegrityError):
        agenda._db.execute("INSERT INTO vagas (dia, minuto, horario) VALUES (?, ?, 99)", (SEXTA, h(15)))


def test_remarcar_ou_muda_tudo_ou_nao_muda_nada(agenda):
    meu = agenda.marcar(SEXTA, h(15), "corte", "Ana", EU, AGORA)["horario"]
    agenda.marcar(SABADO, h(9), "corte", "Beto", "+552", AGORA)
    assert agenda.remarcar(meu["id"], EU, SABADO, h(9), AGORA) == {"ok": False, "motivo": "ocupado"}
    assert agenda.do_telefone(EU, AGORA)[0]["dia"] == SEXTA                     # continua onde estava
    assert agenda.conferir(SEXTA, h(15), "corte", AGORA) == "ocupado"
    feito = agenda.remarcar(meu["id"], EU, SABADO, h(10), AGORA)
    assert feito["ok"] and feito["horario"]["dia"] == SABADO and feito["antes"]["dia"] == SEXTA
    assert agenda.conferir(SEXTA, h(15), "corte", AGORA) is None                # a vaga antiga voltou
    assert agenda.remarcar(meu["id"], EU, SABADO, h(10, 30), AGORA)["ok"]       # meia hora depois, por cima dele mesmo


def test_so_o_dono_do_telefone_mexe_no_horario(agenda):
    meu = agenda.marcar(SEXTA, h(15), "corte", "Ana", EU, AGORA)["horario"]
    assert agenda.cancelar(meu["id"], "+5511888887777") == {"ok": False, "motivo": "nao_achei"}
    assert agenda.remarcar(meu["id"], "+5511888887777", SABADO, h(9), AGORA)["motivo"] == "nao_achei"
    assert agenda.do_telefone("", AGORA) == [] and agenda.nome_do_telefone("") is None
    assert agenda.cancelar(meu["id"], EU)["ok"] and agenda.todos() == []
    assert agenda.conferir(SEXTA, h(15), "corte", AGORA) is None


def test_do_telefone_so_traz_o_que_ainda_vai_acontecer(agenda):
    agenda.marcar(QUARTA, h(11), "corte", "Ana", EU, AGORA)
    agenda.marcar(SEXTA, h(15), "barba", "Ana", EU, AGORA)
    assert [x["dia"] for x in agenda.do_telefone(EU, AGORA)] == [QUARTA, SEXTA]
    assert [x["dia"] for x in agenda.do_telefone(EU, (QUARTA, h(12)))] == [SEXTA]
    assert agenda.nome_do_telefone(EU) == "Ana"


def test_proximo_dia_com_vaga_pula_dia_cheio_e_dia_fechado(agenda):
    for inicio in agenda.livres(SABADO, "corte", AGORA):
        agenda.marcar(SABADO, inicio, "corte", "Lotado", "+550", AGORA)
    assert agenda.livres(SABADO, "corte", AGORA) == []
    assert agenda.proximo_dia_com_vaga(SEXTA, "corte", AGORA) == "2027-01-12"   # sábado cheio, domingo e segunda fechados


def test_a_agenda_fica_no_arquivo(negocio, tmp_path):
    caminho = str(tmp_path / "agenda.db")
    Agenda(negocio, caminho).marcar(SEXTA, h(15), "corte", "Ana", EU, AGORA)
    de_novo = Agenda(negocio, caminho)
    assert de_novo.do_dia(SEXTA)[0]["nome"] == "Ana"
    assert de_novo.marcar(SEXTA, h(15), "corte", "Beto", "+552", AGORA)["motivo"] == "ocupado"


def test_feriado_de_data_fixa_nao_abre(negocio, agenda):
    assert agenda.feriado("2027-01-01") and agenda.aberto("2027-01-01") is None          # uma sexta-feira
    assert agenda.conferir_dia("2027-01-01", ("2026-12-30", 600)) == "fechado"
    assert agenda.marcar("2027-01-01", 600, "corte", "Ana", "+551", ("2026-12-30", 600)) == {"ok": False, "motivo": "fechado"}
    assert not agenda.feriado("2027-01-08") and agenda.aberto("2027-01-08") == (540, 1140)
