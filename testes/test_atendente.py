"""A conversa inteira, sem servidor: o que a secretária diz e, principalmente, o que ela grava."""
from secretaria.atendente import Atendente
from secretaria.ouvido import Ficha

from conftest import AGORA, EU, QUARTA

SEXTA, SABADO = "2027-01-08", "2027-01-09"


def h(horas, minutos=0):
    return horas * 60 + minutos


def test_marca_de_uma_vez_so(conversa, agenda):
    c = conversa()
    assert c.ultima.startswith("Barbearia do Nilo, bom dia.")
    assert c.diz("Boa tarde, queria marcar um corte pra sexta às três da tarde") == "Em nome de quem?"
    assert c.diz("Carlos") == ("Então fica assim: corte, sexta-feira, dia oito, às três da tarde, no nome de Carlos. "
                               "Posso confirmar?")
    assert agenda.todos() == []                                  # leu de volta, mas ainda não gravou
    assert c.diz("sim").startswith("Marcado! Corte na sexta-feira, dia oito, às três da tarde.")
    assert c.diz("não, obrigado") == "A Barbearia do Nilo agradece a ligação. Até sexta-feira!"
    assert c.fim == "tchau" and c.eventos == ["marcou"]
    [marcado] = agenda.todos()
    assert (marcado["dia"], marcado["inicio"], marcado["servico"], marcado["nome"], marcado["telefone"]) == \
        (SEXTA, h(15), "corte", "Carlos", EU)


def test_pergunta_uma_coisa_de_cada_vez(conversa, agenda):
    c = conversa()
    assert c.diz("quero marcar um horário") == "Qual serviço: corte, barba, corte e barba ou corte infantil?"
    assert c.diz("barba") == "Para que dia?"
    assert c.diz("amanhã") == "Amanhã, tenho às nove da manhã, à uma e às seis e meia da tarde. Qual fica melhor?"
    assert c.diz("o primeiro") == "Em nome de quem?"
    assert c.diz("É o Marcos").startswith("Então fica assim: barba, amanhã, às nove da manhã, no nome de Marcos.")
    c.diz("isso")
    assert agenda.todos()[0]["inicio"] == h(9)


def test_sem_sim_nao_grava(conversa, agenda):
    for resposta in ("não", "deixa eu pensar", "vou ver com a minha esposa", "tchau", "talvez", "blá blá"):
        c = conversa()
        c.diz("corte sexta às 10")
        assert c.diz("Ivo").endswith("Posso confirmar?")
        c.diz(resposta)
        assert agenda.todos() == [], resposta


def test_sim_que_corta_a_leitura_nao_vale(conversa, agenda):
    c = conversa()
    c.diz("corte e barba sexta às 5")
    assert c.diz("Pedro").endswith("Posso confirmar?")
    c.atendente.interrompeu("Então fica assim: corte e barba, sexta")     # a pessoa falou antes de ouvir a hora
    assert c.diz("sim") == "Só para garantir: corte e barba, sexta-feira, dia oito, às cinco da tarde. Posso confirmar?"
    assert agenda.todos() == []
    c.diz("sim")
    assert len(agenda.todos()) == 1


def test_sim_depois_da_leitura_inteira_vale_mesmo_interrompendo_a_pergunta(conversa, agenda):
    c = conversa()
    c.diz("corte sexta às 5")
    c.diz("Pedro")
    c.atendente.interrompeu("Então fica assim: corte, sexta-feira, dia oito, às cinco da tarde, no nome de Pedro. Posso con")
    c.diz("sim")
    assert len(agenda.todos()) == 1


def test_horario_ocupado_oferece_os_vizinhos(conversa, agenda):
    agenda.marcar("2027-01-07", h(10), "corte", "Zé", "+550", AGORA)
    c = conversa()
    assert c.diz("corte amanhã às 10") == ("Às dez da manhã não tenho vaga. Tenho às nove e meia ou às dez e meia da manhã. "
                                           "Serve algum?")
    c.diz("pode ser dez e meia")
    c.diz("Ana Paula")
    c.diz("pode confirmar")
    assert [x["inicio"] for x in agenda.do_dia("2027-01-07")] == [h(10), h(10, 30)]


def test_alguem_pega_o_horario_entre_a_leitura_e_o_sim(conversa, agenda):
    c = conversa()
    c.diz("corte sexta às 3 da tarde")
    assert c.diz("Rui").endswith("Posso confirmar?")
    agenda.marcar(SEXTA, h(15), "corte", "Outro", "+550", AGORA)          # outra ligação fechou primeiro
    dito = c.diz("sim")
    assert dito.startswith("Esse horário acabou de ser ocupado.") and "Qual fica melhor?" in dito
    assert [x["nome"] for x in agenda.todos()] == ["Outro"]


def test_dia_fechado_dia_longe_e_hora_fora_do_expediente(conversa):
    c = conversa()
    assert c.diz("quero cortar o cabelo domingo") == "No domingo, dia dez, a barbearia não abre. Que outro dia fica bom?"
    assert c.diz("dia 20 de março") == "Eu só marco até trinta dias para a frente. Que outro dia fica bom?"
    assert c.diz("sábado às 4 da tarde") == ("Nesse horário a barbearia está fechada. No sábado, dia nove, o Nilo atende "
                                              "das oito da manhã às duas da tarde. Que horas fica bom?")
    assert c.diz("às 10 e 15") == "Eu marco de meia em meia hora. Tenho às dez ou às dez e meia da manhã. Serve algum?"


def test_hoje_sem_vaga_oferece_o_proximo_dia(conversa):
    c = conversa(agora=(QUARTA, h(18, 45)))
    assert c.diz("quero um corte hoje") == ("Hoje não tem mais vaga para corte. Amanhã, tenho às nove da manhã, "
                                            "à uma e às seis e meia da tarde. Qual fica melhor?")


def test_quem_ja_ligou_nao_precisa_dizer_o_nome(conversa, agenda):
    agenda.marcar("2027-01-07", h(10), "corte", "Carlos", EU, AGORA)
    c = conversa()
    assert c.diz("corte sábado às 9").startswith("Então fica assim: corte, sábado, dia nove, às nove da manhã, no nome de Carlos.")


def test_cancelar(conversa, agenda):
    agenda.marcar(SEXTA, h(15), "corte", "Carlos", EU, AGORA)
    c = conversa()
    assert c.diz("quero desmarcar meu horário") == "Achei o seu horário: corte, sexta-feira, dia oito, às três da tarde. Posso cancelar?"
    assert len(agenda.todos()) == 1
    assert c.diz("sim") == "Cancelado. Posso ajudar em mais alguma coisa?"
    assert agenda.todos() == [] and c.eventos == ["cancelou"]


def test_cancelar_e_desistir_de_cancelar(conversa, agenda):
    agenda.marcar(SEXTA, h(15), "corte", "Carlos", EU, AGORA)
    c = conversa()
    c.diz("cancela meu horário")
    assert c.diz("não, deixa") == "Tudo bem, continua marcado. Posso ajudar em mais alguma coisa?"
    assert len(agenda.todos()) == 1


def test_remarcar(conversa, agenda):
    agenda.marcar(SEXTA, h(15), "corte", "Carlos", EU, AGORA)
    c = conversa()
    assert c.diz("preciso remarcar meu corte") == ("Achei o seu horário: corte, sexta-feira, dia oito, às três da tarde. "
                                                   "Para que dia você quer passar?")
    c.diz("sábado")
    assert c.diz("às dez") == ("Então eu passo o seu corte de sexta-feira, dia oito, às três da tarde, "
                               "para sábado, dia nove, às dez da manhã. Posso confirmar?")
    assert agenda.todos()[0]["dia"] == SEXTA
    assert c.diz("sim").startswith("Remarcado! Ficou para sábado, dia nove, às dez da manhã.")
    [um] = agenda.todos()
    assert (um["dia"], um["inicio"], um["nome"]) == (SABADO, h(10), "Carlos")
    assert c.diz("obrigado") == "A Barbearia do Nilo agradece a ligação. Até sábado!"


def test_remarcar_falando_do_horario_antigo_nao_confunde(conversa, agenda):
    agenda.marcar(SEXTA, h(15), "corte", "Carlos", EU, AGORA)
    c = conversa()
    assert c.diz("quero mudar meu horário de sexta").endswith("Para que dia você quer passar?")


def test_ninguem_mexe_no_horario_de_outro_telefone(conversa, agenda):
    agenda.marcar(SEXTA, h(15), "corte", "Carlos", EU, AGORA)
    for telefone in ("+5511988887777", ""):
        c = conversa(telefone=telefone)
        assert c.diz("quero cancelar meu horário").startswith("Não achei horário marcado neste número.")
        assert c.diz("que horas eu marquei?").startswith("Não achei horário marcado neste número.")
        assert c.diz("quero remarcar").startswith("Não achei horário marcado neste número.")
    assert len(agenda.todos()) == 1


def test_informacoes_e_volta_para_o_que_estava_fazendo(conversa):
    c = conversa()
    assert c.diz("quanto custa o corte?") == "O corte custa quarenta e cinco reais. Quer marcar um horário?"
    assert c.diz("onde fica?").startswith("A Barbearia do Nilo fica na Rua das Palmeiras, cento e vinte, no Centro de Vitória.")
    assert c.diz("vocês abrem sábado?").startswith("No sábado, dia nove, o Nilo atende das oito da manhã às duas da tarde.")
    assert c.diz("e domingo?") != ""
    c.diz("corte sexta")
    dito = c.diz("quanto custa?")                                 # no meio do fluxo, fala do serviço escolhido
    assert dito.startswith("O corte custa quarenta e cinco reais. Sexta-feira, dia oito, tenho")
    c.diz("três da tarde")
    assert c.diz("Beto").endswith("Posso confirmar?")
    assert c.diz("que horas vocês fecham?").endswith("Posso confirmar?")   # responde e lê de novo


def test_meu_horario(conversa, agenda):
    agenda.marcar(SEXTA, h(15), "barba", "Carlos", EU, AGORA)
    c = conversa()
    assert c.diz("que horas eu marquei mesmo?") == ("Você tem barba marcada para sexta-feira, dia oito, às três da tarde. "
                                                    "Posso ajudar em mais alguma coisa?")


def test_correcao_na_hora_de_confirmar(conversa, agenda):
    c = conversa()
    c.diz("corte e barba sexta às 10")
    c.diz("Ivo")
    assert c.diz("na verdade só a barba").startswith("Então fica assim: barba, sexta-feira, dia oito, às dez da manhã")
    assert c.diz("não, cinco da tarde").startswith("Então fica assim: barba, sexta-feira, dia oito, às cinco da tarde")
    assert c.diz("não") == "Tudo bem, não marquei. Quer mudar o dia, a hora ou o serviço?"
    assert c.diz("o dia") == "Para que dia?"
    c.diz("sábado")
    c.diz("o último")
    c.diz("sim")
    [um] = agenda.todos()
    assert (um["dia"], um["inicio"], um["servico"]) == (SABADO, h(13, 30), "barba")


def test_desistir_no_meio(conversa, agenda):
    c = conversa()
    c.diz("corte sexta às 10")
    c.diz("Ivo")
    c.diz("não")
    assert c.diz("não quero mais") == "Tudo bem, não mexi em nada. Posso ajudar em mais alguma coisa?"
    c = conversa()
    c.diz("corte sexta")
    assert c.diz("deixa, depois eu ligo, tchau") == "Tudo bem, não marquei nada. A Barbearia do Nilo agradece a ligação. Até logo!"
    assert agenda.todos() == []


def test_tres_tropecos_e_passa_para_uma_pessoa(conversa):
    c = conversa()
    assert c.diz("blá blá") == "Não entendi. Você quer marcar, remarcar ou cancelar um horário?"
    assert c.diz("xpto").endswith("Se preferir falar com o Nilo, aperte zero.")
    assert c.diz("asdf") == "Vou passar para o Nilo, que ele resolve. Um instante."
    assert c.fim == "pessoa"


def test_um_acerto_zera_os_tropecos(conversa):
    c = conversa()
    c.diz("blá blá")
    c.diz("xpto")
    c.diz("quero marcar")
    c.diz("blá")
    assert c.fim is None


def test_teclas(conversa, agenda):
    c = conversa()
    c.diz("quero marcar corte hoje às 5 da tarde")
    c.diz("Luiz")
    assert c.tecla("1").startswith("Marcado!")
    assert c.tecla("2").endswith("Até mais tarde!")
    c = conversa()
    assert c.tecla("0") == "Vou passar para o Nilo. Um instante." and c.fim == "pessoa"
    c = conversa()
    assert c.tecla("7").startswith("Não entendi.")


def test_pede_pessoa_a_qualquer_momento(conversa):
    c = conversa()
    c.diz("corte sexta")
    assert c.diz("quero falar com o Nilo") == "Vou passar para o Nilo. Um instante."


def test_repetir_nao_muda_nada(conversa):
    c = conversa()
    oferta = c.diz("corte sexta")
    assert c.diz("pode repetir?") == oferta
    assert c.diz("três da tarde") == "Em nome de quem?"


def test_periodo_e_limite_filtram_a_oferta(conversa):
    c = conversa()
    assert c.diz("corte sexta de manhã") == "Sexta-feira, dia oito, tenho às nove, às dez e meia e às onze e meia da manhã. Qual fica melhor?"
    assert c.diz("à tarde, depois das cinco") == "Sexta-feira, dia oito, tenho às cinco, às seis e às seis e meia da tarde. Qual fica melhor?"
    c = conversa()
    assert c.diz("barba amanhã à noite") == "Amanhã, tenho às seis e às seis e meia da tarde. Qual fica melhor?"
    assert c.diz("sim") == "Qual deles: às seis ou às seis e meia da tarde?"


def test_o_atendente_aguenta_qualquer_ficha(negocio, agenda):
    """Fichas absurdas, como as que um modelo ruim poderia mandar, não derrubam nem gravam nada."""
    a = Atendente(negocio, agenda, EU)
    a.abrir(AGORA)
    for f in (Ficha(servico="corte", dia="1999-01-01", hora=h(10), sim=True, nome="X"),
              Ficha(servico="corte", dia=SEXTA, hora=9999, sim=True),
              Ficha(servico="corte", dia=SEXTA, hora=h(3), sim=True),
              Ficha(intencao="cancelar", sim=True), Ficha(sim=True), Ficha(sim=True), Ficha(ordinal=7),
              Ficha(intencao="remarcar", dia="2027-01-10", hora=h(10), sim=True)):
        a.receber(f, AGORA)
    assert agenda.todos() == []
