"""O servidor falando o protocolo da operadora: o telefone de mentira manda o que a Twilio mandaria."""
import json
import threading
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from secretaria import assinatura
from secretaria.linha import criar_app, esconder, quadros, tempo_de_fala
from secretaria.atendente import Resposta
from secretaria.telefone import em_processo, pela_rede

from conftest import AGORA, EU

SEGREDO = "segredo-de-teste"
SITE = "https://secretaria.exemplo.com.br"


@pytest.fixture
def app(negocio, agenda):
    return criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", espera_final=lambda texto: 3.0)


def test_uma_ligacao_inteira_pelo_websocket(app, agenda):
    with em_processo(app) as telefone:
        assert telefone.ligar() == ["Barbearia do Nilo, bom dia.",
                                    "Aqui é a secretária eletrônica. Eu marco, remarco e cancelo horário.",
                                    "O que você precisa?"]
        assert telefone.falar("quero marcar um corte sexta às três da tarde") == ["Em nome de quem?"]
        assert telefone.falar("Carlos")[-1] == "Posso confirmar?"
        assert telefone.falar("sim")[0].startswith("Marcado!")
        assert telefone.acabou is None
        assert telefone.falar("não, obrigado") == ["A Barbearia do Nilo agradece a ligação. Até sexta-feira!"]
        assert telefone.acabou == {"motivo": "tchau"}
    [marcado] = agenda.todos()
    assert (marcado["dia"], marcado["inicio"], marcado["telefone"]) == ("2027-01-08", 15 * 60, EU)


def test_tudo_o_que_o_servidor_manda_cabe_no_protocolo(app):
    """Só `text` e `end`, só com os campos que a documentação do ConversationRelay aceita."""
    with em_processo(app) as telefone:
        telefone.ligar()
        for fala in ("blá", "corte amanhã às 10", "Ana", "não", "a hora", "o primeiro", "sim", "quanto custa?", "tchau"):
            telefone.falar(fala)
        mandados = [q for quem, q in telefone.quadros if quem == "secretaria"]
    assert mandados[-1]["type"] == "end"
    for q in mandados:
        if q["type"] == "text":
            assert set(q) <= {"type", "token", "last", "interruptible"}
            assert isinstance(q["token"], str) and q["token"] and isinstance(q["last"], bool)
        else:
            assert set(q) == {"type", "handoffData"} and isinstance(json.loads(q["handoffData"]), dict)
    textos = [q for q in mandados if q["type"] == "text"]
    assert all(q["token"].endswith(" ") != q["last"] for q in textos)      # frases do meio levam espaço; a última fecha


def test_a_despedida_nao_pode_ser_cortada_e_o_resto_pode():
    assert quadros(Resposta(["Uma.", "Duas."])) == [{"type": "text", "token": "Uma. ", "last": False},
                                                   {"type": "text", "token": "Duas.", "last": True}]
    assert quadros(Resposta(["Tchau."], fim="tchau")) == [{"type": "text", "token": "Tchau.", "last": True, "interruptible": False}]


def test_so_desliga_depois_que_a_voz_termina(negocio, agenda):
    """Sem o aviso de que a voz parou, o servidor espera o tempo da frase antes de mandar o `end`."""
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", espera_final=lambda texto: 0.4)
    with TestClient(app) as cliente, cliente.websocket_connect("/linha") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA1", "from": EU}))
        while not json.loads(ws.receive_text())["last"]:
            pass
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "tchau", "last": True}))
        assert json.loads(ws.receive_text())["interruptible"] is False
        inicio = time.monotonic()
        assert json.loads(ws.receive_text())["type"] == "end"                # a operadora não avisou nada
        assert time.monotonic() - inicio >= 0.35
    assert 1.0 < tempo_de_fala("Até logo!") < tempo_de_fala("x" * 100) <= 15.0 == tempo_de_fala("x" * 1000)


def test_pedir_uma_pessoa_devolve_a_ligacao_com_o_motivo(app):
    with em_processo(app) as telefone:
        telefone.ligar()
        assert telefone.falar("quero falar com um atendente") == ["Vou passar para o Nilo. Um instante."]
        assert telefone.acabou == {"motivo": "pessoa"}


def test_tecla_e_interrupcao_chegam_no_atendente(app, agenda):
    with em_processo(app) as telefone:
        telefone.ligar()
        telefone.falar("corte e barba sexta às 5")
        leitura = telefone.falar("Pedro")
        assert leitura[-1] == "Posso confirmar?"
        telefone.interromper("Então fica assim: corte e barba, sexta-feira")     # cortou antes da hora
        assert telefone.tecla("1")[0].startswith("Só para garantir:")
        assert agenda.todos() == []
        telefone.interromper("Posso con")                                         # ouviu a leitura; cortou só a pergunta
        assert telefone.tecla("1")[0].startswith("Marcado!")
        assert telefone.tecla("0") == ["Vou passar para o Nilo. Um instante."]
    assert len(agenda.todos()) == 1


def test_ignora_fala_pela_metade_mensagem_estranha_e_o_que_vem_antes_do_setup(app, agenda):
    with TestClient(app) as cliente, cliente.websocket_connect("/linha") as ws:
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "corte amanhã às 10", "last": True}))   # antes do setup
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA1", "from": EU}))
        assert json.loads(ws.receive_text())["token"].startswith("Barbearia do Nilo")
        while not json.loads(ws.receive_text())["last"]:
            pass
        for estranha in ({"type": "prompt", "voicePrompt": "quero mar", "last": False}, {"type": "prompt", "voicePrompt": "  ", "last": True},
                         {"type": "info", "name": "agentSpeaking", "value": "on"}, {"type": "error", "description": "x"},
                         {"type": "novidade"}, {"type": "setup", "callSid": "CA2", "from": "+550"}):
            ws.send_text(json.dumps(estranha))
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "onde fica?", "last": True}))
        assert "Rua das Tesouras" in json.loads(ws.receive_text())["token"]     # a primeira resposta é a desta pergunta


def test_o_que_a_twilio_recebe_quando_o_telefone_toca(negocio, agenda):
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", endereco=SITE)
    resposta = TestClient(app).post("/voz", data={"CallSid": "CA1", "From": EU})
    assert resposta.status_code == 200 and resposta.headers["content-type"].startswith("text/xml")
    raiz = ET.fromstring(resposta.text)
    conecta = raiz.find("Connect")
    rele = conecta.find("ConversationRelay")
    assert raiz.tag == "Response" and conecta.get("action") == SITE + "/fim"
    assert rele.get("url") == "wss://secretaria.exemplo.com.br/linha" and rele.get("language") == "pt-BR"
    assert rele.get("dtmfDetection") == "true" and rele.get("events") == "speaker-events" and "corte e barba" in rele.get("hints")
    assert (rele.get("interruptible"), rele.get("reportInputDuringAgentSpeech")) == ("any", "any")


def test_fim_da_conversa_passa_para_a_pessoa_ou_desliga(negocio, agenda):
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", telefone_humano="+5527300000000")
    cliente = TestClient(app)
    passa = cliente.post("/fim", data={"HandoffData": json.dumps({"motivo": "pessoa"}), "SessionStatus": "ended"})
    assert ET.fromstring(passa.text).find("Dial").text == "+5527300000000"
    for dados in ({"HandoffData": json.dumps({"motivo": "tchau"})}, {"HandoffData": "isso não é json"}, {}):
        assert ET.fromstring(cliente.post("/fim", data=dados).text).find("Hangup") is not None
    sem_numero = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="")
    desliga = TestClient(sem_numero).post("/fim", data={"HandoffData": json.dumps({"motivo": "pessoa"})})
    assert ET.fromstring(desliga.text).find("Hangup") is not None


# ------------------------------------------------------------------ a assinatura da Twilio

def test_assinatura_bate_com_o_exemplo_da_documentacao_da_twilio():
    campos = {"CallSid": "CA1234567890ABCDE", "Caller": "+12349013030", "Digits": "1234", "From": "+12349013030", "To": "+18005551212"}
    assert assinatura.assinar("12345", "https://mycompany.com/myapp.php?foo=1&bar=2", campos) == "0/KCTR6DLpKmkAf8muzZqo1nDgQ="


def test_assinatura_igual_a_da_biblioteca_oficial():
    twilio = pytest.importorskip("twilio.request_validator")
    oficial = twilio.RequestValidator(SEGREDO)
    casos = [(SITE + "/voz", {"CallSid": "CA1", "From": "+5527999990001", "To": "+552730000000", "CallStatus": "ringing"}),
             (SITE + ":443/fim?x=1&y=á", {"HandoffData": '{"motivo": "pessoa"}', "SessionStatus": "ended", "Vazio": ""}),
             ("wss://secretaria.exemplo.com.br/linha", {})]
    for endereco, campos in casos:
        for como in ("HMAC_SHA1", "HMAC_SHA256"):
            minha = assinatura.assinar(SEGREDO, endereco, campos, como)
            assert minha == oficial.compute_signature(endereco, campos, como)
            config = "key=webhooks_sharedkey_x,algorithm=" + como if como == "HMAC_SHA256" else None
            assert oficial.validate(endereco, campos, minha, como) and assinatura.confere(SEGREDO, endereco, campos, minha, config)
            assert not assinatura.confere(SEGREDO, endereco, {**campos, "From": "+550"}, minha, config)
            assert not assinatura.confere("outro segredo", endereco, campos, minha, config)


def test_com_segredo_o_servidor_so_atende_a_twilio(negocio, agenda):
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo=SEGREDO, endereco=SITE)
    cliente = TestClient(app)
    campos = {"CallSid": "CA1", "From": EU}
    cabecalho = {"X-Twilio-Signature": assinatura.assinar(SEGREDO, SITE + "/voz", campos),
                 "Content-Type": "application/x-www-form-urlencoded"}
    assert cliente.post("/voz", content=urlencode(campos), headers=cabecalho).status_code == 200
    assert cliente.post("/voz", data=campos).status_code == 403                                   # sem assinatura
    assert cliente.post("/voz", content=urlencode({**campos, "From": "+550"}), headers=cabecalho).status_code == 403   # campo trocado
    assert cliente.post("/fim", data={"HandoffData": "{}"}).status_code == 403
    with pytest.raises(WebSocketDisconnect) as recusa:
        with cliente.websocket_connect("/linha"):
            pass
    assert recusa.value.code == 1008
    for endereco in ("wss://secretaria.exemplo.com.br/linha", SITE + "/linha"):                     # a Twilio pode assinar de um jeito ou do outro
        assinada = {"X-Twilio-Signature": assinatura.assinar(SEGREDO, endereco)}
        with cliente.websocket_connect("/linha", headers=assinada) as ws:
            ws.send_text(json.dumps({"type": "setup", "callSid": "CA1", "from": EU}))
            assert json.loads(ws.receive_text())["type"] == "text"


# ------------------------------------------------------------------ diário e rede de verdade

def test_o_diario_guarda_a_ligacao_sem_o_numero_inteiro(negocio, agenda, tmp_path):
    caminho = tmp_path / "diario.jsonl"
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", diario=str(caminho), espera_final=lambda t: 3.0)
    with em_processo(app) as telefone:
        telefone.ligar()
        for fala in ("corte sexta às 3 da tarde", "Carlos", "sim", "tchau"):
            telefone.falar(fala)
    [linha] = caminho.read_text("utf-8").splitlines()
    ligacao = json.loads(linha)
    assert ligacao["de"] == "***0001" and EU not in linha and esconder("12") == "***"
    assert ligacao["fim"] == "tchau" and ligacao["eventos"] == [{"tipo": "marcou", "dia": "2027-01-08", "inicio": 900, "servico": "corte"}]
    assert ligacao["turnos"][1]["ficha"] == {"servico": "corte", "dia": "2027-01-08", "hora": 900, "periodo": "tarde"}


def test_pela_rede_com_um_websocket_de_verdade(negocio, agenda):
    uvicorn = pytest.importorskip("uvicorn")
    pytest.importorskip("websockets")
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", espera_final=lambda t: 3.0)
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="error"))
    fio = threading.Thread(target=servidor.run, daemon=True)
    fio.start()
    try:
        for _ in range(100):
            if servidor.started:
                break
            time.sleep(0.05)
        with pela_rede(f"ws://127.0.0.1:{porta}/linha", de="+5527988880002") as telefone:
            assert telefone.ligar()[0] == "Barbearia do Nilo, bom dia."
            telefone.falar("barba amanhã às nove")
            telefone.falar("Joana")
            assert telefone.falar("sim")[0] == "Marcado! Barba amanhã, às nove da manhã."
            telefone.falar("só isso, tchau")
            assert telefone.acabou == {"motivo": "tchau"}
    finally:
        servidor.should_exit = True
        fio.join(timeout=5)
    assert [x["nome"] for x in agenda.todos()] == ["Joana"]
