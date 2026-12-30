"""O caminho lento, contra uma API de mentira que responde no formato da API de mensagens da Anthropic.

Estes testes não gastam chave nem saem da máquina. Eles conferem o que o programa manda e o que ele
faz com cada tipo de resposta; não provam que o modelo de verdade entende as falas.
"""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from secretaria import claude
from secretaria.linha import criar_app
from secretaria.telefone import em_processo

from conftest import AGORA


class ApiDeMentira:
    def __init__(self):
        self.pedidos, self.respostas = [], []
        dono = self

        class Atende(BaseHTTPRequestHandler):
            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
                dono.pedidos.append({"caminho": self.path, "cabecalhos": {k.lower(): v for k, v in self.headers.items()}, "corpo": corpo})
                codigo, texto = dono.respostas.pop(0) if dono.respostas else (500, "{}")
                dados = texto.encode("utf-8")
                self.send_response(codigo)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def log_message(self, *_):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Atende)
        self.endereco = f"http://127.0.0.1:{self.servidor.server_address[1]}/v1/messages"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def responde(self, *blocos, codigo=200):
        self.respostas.append((codigo, json.dumps({
            "id": "msg_01", "type": "message", "role": "assistant", "model": claude.MODELO, "content": list(blocos),
            "stop_reason": "tool_use", "usage": {"input_tokens": 900, "output_tokens": 40}})))

    def fecha(self):
        self.servidor.shutdown()


def chamada(campos):
    return {"type": "tool_use", "id": "toolu_01", "name": "preencher_ficha", "input": campos}


@pytest.fixture
def api():
    a = ApiDeMentira()
    yield a
    a.fecha()


def pergunta(api, negocio, texto="é que eu tô precisando dar um jeito na juba", esperando=None, limite=5.0):
    return claude.perguntar(texto, AGORA, esperando, negocio, "chave-de-teste", endereco=api.endereco, limite=limite)


def test_o_pedido_sai_no_formato_da_api(api, negocio):
    api.responde(chamada({"intencao": "marcar", "servico": "corte"}))
    ficha = pergunta(api, negocio, esperando="servico")
    assert (ficha.intencao, ficha.servico, ficha.dia, ficha.hora) == ("marcar", "corte", None, None)
    [pedido] = api.pedidos
    assert pedido["caminho"] == "/v1/messages"
    assert pedido["cabecalhos"]["x-api-key"] == "chave-de-teste" and pedido["cabecalhos"]["anthropic-version"] == "2023-06-01"
    corpo = pedido["corpo"]
    assert corpo["model"] == "claude-haiku-5-5" and corpo["max_tokens"] == 300 and corpo["tool_choice"] == {"type": "auto"}
    assert corpo["messages"] == [{"role": "user", "content": "é que eu tô precisando dar um jeito na juba"}]
    [ferramenta] = corpo["tools"]
    assert ferramenta["name"] == "preencher_ficha" and ferramenta["input_schema"]["additionalProperties"] is False
    assert ferramenta["input_schema"]["properties"]["servico"]["enum"] == ["corte", "barba", "completo", "infantil"]
    assert "2027-01-08 é sexta-feira" in corpo["system"] and "Agora são 10:00 de 2027-01-06" in corpo["system"]
    assert "tinha acabado de perguntar qual serviço a pessoa quer" in corpo["system"]
    assert "+55" not in json.dumps(corpo)                       # o telefone de quem ligou não sai daqui


def test_a_hora_vira_minutos_e_o_que_vem_torto_fica_de_fora(api, negocio):
    api.responde({"type": "text", "text": "Vou preencher."}, chamada({"dia": "2027-01-08", "hora": "15:30", "sim": True, "nome": "Lia"}))
    ficha = pergunta(api, negocio)
    assert (ficha.dia, ficha.hora, ficha.sim, ficha.nome) == ("2027-01-08", 15 * 60 + 30, True, "Lia")
    for hora in ("3 da tarde", "15h", 15, None, "25:99x"):
        api.responde(chamada({"hora": hora}))
        assert pergunta(api, negocio).hora is None


@pytest.mark.parametrize("resposta", [
    lambda api: api.responde({"type": "text", "text": "A pessoa quer cortar o cabelo."}),      # respondeu texto, sem ferramenta
    lambda api: api.responde(chamada({}), codigo=529),                                          # API sobrecarregada
    lambda api: api.respostas.append((200, "isso não é json")),
    lambda api: api.respostas.append((200, json.dumps({"content": "torto"}))),
    lambda api: api.respostas.append((401, json.dumps({"type": "error", "error": {"type": "authentication_error"}}))),
    lambda api: api.responde({"type": "tool_use", "id": "x", "name": "outra_ferramenta", "input": {"servico": "corte"}})])
def test_quando_a_api_falha_a_ligacao_segue_sem_ela(api, negocio, resposta):
    resposta(api)
    assert pergunta(api, negocio) is None


def test_sem_rede_devolve_none(negocio):
    assert claude.perguntar("oi", AGORA, None, negocio, "x", endereco="http://127.0.0.1:9/v1/messages", limite=1.0) is None


def test_sem_chave_nao_existe_caminho_lento(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert claude.interprete_do_ambiente() is None


def test_na_linha_o_modelo_so_entra_quando_as_regras_nao_entendem(api, negocio, agenda, monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-de-teste")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", api.endereco.removesuffix("/v1/messages"))
    diario = tmp_path / "diario.jsonl"
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", interprete=claude.interprete_do_ambiente(),
                    diario=str(diario), espera_final=lambda t: 3.0)
    api.responde(chamada({"intencao": "marcar", "servico": "corte"}))
    with em_processo(app) as telefone:
        telefone.ligar()
        assert telefone.falar("é que eu tô precisando dar um jeito na juba") == ["Para que dia?"]     # o modelo entendeu "corte"
        assert telefone.falar("sexta às três da tarde") == ["Em nome de quem?"]                        # as regras entenderam: API quieta
        assert telefone.falar("Carlos")[-1] == "Posso confirmar?"
        assert telefone.falar("sim")[0].startswith("Marcado!")
        telefone.falar("tchau")
    assert len(api.pedidos) == 1
    turnos = json.loads(diario.read_text("utf-8"))["turnos"]
    assert [t["por"] for t in turnos if t["quem"] == "cliente"] == ["modelo", "regras", "regras", "regras", "regras"]


def test_o_modelo_nao_consegue_marcar_sozinho(api, negocio, agenda):
    """Mesmo que o modelo devolva tudo preenchido e um sim, a secretária lê de volta e espera o sim de quem ligou."""
    async def modelo_apressado(texto, agora, esperando, negocio):
        return claude.ficha_da_resposta({"content": [chamada({"intencao": "marcar", "servico": "corte", "dia": "2027-01-08",
                                                              "hora": "15:00", "nome": "Fulano", "sim": True})]})
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", interprete=modelo_apressado, espera_final=lambda t: 3.0)
    with em_processo(app) as telefone:
        telefone.ligar()
        assert telefone.falar("zzz xpto")[-1] == "Posso confirmar?"
        assert agenda.todos() == []
        assert telefone.falar("zzz xpto")[-1] == "Posso confirmar?"          # o modelo insiste com o mesmo sim
        telefone.falar("não")
    assert agenda.todos() == []


def test_se_o_interprete_quebra_a_ligacao_continua(negocio, agenda):
    async def quebrado(*_):
        raise RuntimeError("caiu")
    app = criar_app(negocio, agenda, relogio=lambda: AGORA, segredo="", interprete=quebrado, espera_final=lambda t: 3.0)
    with em_processo(app) as telefone:
        telefone.ligar()
        assert telefone.falar("blá blá") == ["Não entendi. Você quer marcar, remarcar ou cancelar um horário?"]
