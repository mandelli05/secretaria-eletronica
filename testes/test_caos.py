"""Ligações sorteadas e fichas de sabotador: as regras da casa têm que valer sempre."""
import caos


def test_trezentas_ligacoes_caoticas_sem_quebrar_regra():
    r = caos.rodar(300, semente=3)
    assert r["quebras"] == []
    assert r["marcou"] > 30 and r["cancelou"] > 5 and r["remarcou"] > 2      # o caos chegou a gravar de verdade


def test_com_um_modelo_sabotador_as_regras_continuam_valendo():
    r = caos.rodar(300, semente=4, sabotador=True)
    assert r["quebras"] == []
    assert r["do_modelo"] > 100 and r["marcou"] > 30 and r["cancelou"] > 5 and r["remarcou"] > 2


def test_o_modelo_sozinho_nao_grava_nada():
    """Quem liga só fala coisa sem sentido. O sabotador manda pedido pronto e sim atrás de sim. Nada é gravado."""
    r = caos.rodar(300, semente=5, sabotador=True, so_lixo=True)
    assert r["do_modelo"] > 1000 and r["quebras"] == []
    assert (r["marcou"], r["remarcou"], r["cancelou"]) == (0, 0, 0)


def test_o_corretor_do_caos_enxerga_uma_quebra(negocio, agenda):
    """Se a agenda deixasse passar dois no mesmo horário, a conferência tinha que acusar."""
    agenda.marcar("2027-01-08", 900, "corte", "Ana", "+551", ("2027-01-06", 600))
    agenda._db.execute("INSERT INTO horarios (dia, inicio, fim, servico, nome, telefone) VALUES ('2027-01-08', 900, 930, 'corte', 'Beto', '+552')")
    agenda._db.execute("INSERT INTO horarios (dia, inicio, fim, servico, nome, telefone) VALUES ('2027-01-10', 300, 320, 'corte', '', '+553')")
    quebras = caos.conferir_banco(agenda, negocio)
    assert any("dois no mesmo horário" in q for q in quebras) and any("fora do expediente" in q for q in quebras)
    assert any("duração errada" in q for q in quebras) and any("nome estranho" in q for q in quebras)


def test_sem_a_trava_do_sim_limpo_o_caos_apita(monkeypatch):
    """A regra 6 tem que enxergar: se o atendente aceitar "sim, mas...", o caos acusa."""
    from secretaria.atendente import Atendente
    original = Atendente.receber

    def sem_trava(self, f, agora, de_modelo=False):
        f.sobra = []                      # finge que o ouvido entendeu a frase inteira
        return original(self, f, agora, de_modelo)

    monkeypatch.setattr(Atendente, "receber", sem_trava)
    quebras = caos.rodar(300, semente=3)["quebras"]
    assert len(quebras) > 5 and all("não era um sim" in q for q in quebras)
