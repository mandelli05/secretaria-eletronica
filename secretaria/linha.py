"""A linha: o servidor que a operadora chama quando o telefone toca.

Fala o protocolo do ConversationRelay, da Twilio. A operadora atende a ligação, transcreve a voz de
quem ligou e manda o texto por um WebSocket. A secretária responde texto, e a operadora lê em voz alta.

    Twilio  ->  setup, prompt, dtmf, interrupt, info, error
    daqui   ->  text, end
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Awaitable, Callable
from urllib.parse import parse_qs
from xml.sax.saxutils import escape, quoteattr

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import assinatura
from .agenda import Agenda, Agora
from .atendente import Atendente, Resposta
from .ouvido import Ficha, achar_dados, ouvir

registro = logging.getLogger("secretaria")
Interprete = Callable[[str, Agora, "str | None", dict], Awaitable["Ficha | None"]]


def carregar_negocio() -> dict:
    return json.loads((achar_dados() / "barbearia.json").read_text("utf-8"))


def relogio_de(fuso: str = "America/Sao_Paulo") -> Callable[[], Agora]:
    try:
        from zoneinfo import ZoneInfo
        zona = ZoneInfo(fuso)
    except Exception:                          # sem a base de fusos: Brasília não tem horário de verão
        zona = timezone(timedelta(hours=-3))

    def agora() -> Agora:
        a = datetime.now(zona)
        return a.date().isoformat(), a.hour * 60 + a.minute
    return agora


def esconder(telefone: str) -> str:
    """No diário fica só o final do número."""
    return "***" + telefone[-4:] if len(telefone) >= 4 else "***"


def tempo_de_fala(texto: str) -> float:
    """Quanto a voz leva, mais ou menos, para ler um texto. Serve de limite para esperar antes de desligar."""
    return min(15.0, 1.0 + 0.075 * len(texto))


class Chamada:
    """Uma ligação: o atendente dela, o que foi dito e o que foi gravado."""

    def __init__(self, negocio: dict, agenda: Agenda, relogio: Callable[[], Agora], setup: dict,
                 interprete: Interprete | None = None):
        self.negocio, self.relogio, self.interprete = negocio, relogio, interprete
        self.telefone = str(setup.get("from") or "")
        self.atendente = Atendente(negocio, agenda, self.telefone)
        self.id = str(setup.get("callSid") or setup.get("sessionId") or "")
        self.turnos: list[dict] = []
        self.eventos: list[dict] = []
        self.ultimas: list[str] = []
        self.fim: str | None = None

    def abrir(self) -> Resposta:
        return self._anotar(self.atendente.abrir(self.relogio()))

    async def ouvir(self, texto: str) -> Resposta:
        agora = self.relogio()
        ficha = ouvir(texto, agora[0], self.negocio["servicos"], self.atendente.esperando)
        por = "regras"
        if not ficha.entendeu and self.interprete:
            try:
                outra = await self.interprete(texto, agora, self.atendente.esperando, self.negocio)
            except Exception:                  # o caminho lento nunca derruba a ligação
                registro.exception("o intérprete falhou")
                outra = None
            if outra is not None and outra.entendeu:
                ficha, por = outra, "modelo"
        self.turnos.append({"quem": "cliente", "texto": texto, "ficha": _enxuta(ficha), "por": por})
        return self._anotar(self.atendente.receber(ficha, agora, de_modelo=por == "modelo"))

    def tecla(self, digito: str) -> Resposta:
        self.turnos.append({"quem": "cliente", "tecla": digito})
        return self._anotar(self.atendente.tecla(digito, self.relogio()))

    def interrompeu(self, ouvido: str) -> None:
        """A operadora diz até onde a voz chegou. O que veio antes na mesma resposta também foi ouvido."""
        tudo = " ".join(self.ultimas)
        i = tudo.find(ouvido.strip()) if ouvido.strip() else -1
        ate = tudo[:i + len(ouvido.strip())] if i >= 0 else ouvido
        self.turnos.append({"quem": "cliente", "interrompeu_em": ate})
        self.atendente.interrompeu(ate)

    def resumo(self) -> dict:
        return {"ligacao": self.id, "de": esconder(self.telefone), "fim": self.fim or "caiu",
                "turnos": self.turnos, "eventos": self.eventos}

    def _anotar(self, r: Resposta) -> Resposta:
        self.ultimas = list(r.falas)
        self.turnos.append({"quem": "secretaria", "texto": " ".join(r.falas)})
        self.eventos.extend({"tipo": e["tipo"], "dia": e["horario"]["dia"], "inicio": e["horario"]["inicio"],
                             "servico": e["horario"]["servico"]} for e in r.eventos)
        self.fim = r.fim or self.fim
        return r


def _enxuta(ficha: Ficha) -> dict:
    return {k: v for k, v in ficha.dados().items() if v not in (None, False, [])}


def quadros(r: Resposta) -> list[dict]:
    """As falas viram mensagens `text`, uma por frase, para a voz começar na primeira. A despedida não pode ser cortada."""
    return [{"type": "text", "token": frase + ("" if i + 1 == len(r.falas) else " "), "last": i + 1 == len(r.falas),
             **({"interruptible": False} if r.fim else {})} for i, frase in enumerate(r.falas)]


def criar_app(negocio: dict | None = None, agenda: Agenda | None = None, relogio: Callable[[], Agora] | None = None,
              segredo: str | None = None, endereco: str | None = None, interprete: Interprete | None = None,
              diario: str | None = None, espera_final: Callable[[str], float] = tempo_de_fala,
              telefone_humano: str | None = None) -> FastAPI:
    """Monta o servidor. Sem `segredo` ele não confere a assinatura da Twilio: só para testar na própria máquina."""
    negocio = negocio or carregar_negocio()
    agenda = agenda or Agenda(negocio, os.environ.get("SECRETARIA_BANCO", "agenda.db"))
    relogio = relogio or relogio_de(negocio.get("fuso", "America/Sao_Paulo"))
    segredo = segredo if segredo is not None else os.environ.get("TWILIO_AUTH_TOKEN")
    endereco = (endereco or os.environ.get("SECRETARIA_URL") or "").rstrip("/")
    telefone_humano = telefone_humano or os.environ.get("SECRETARIA_TELEFONE_HUMANO")
    if not segredo:
        registro.warning("sem TWILIO_AUTH_TOKEN: o servidor aceita chamada de qualquer um")

    app = FastAPI(title="Secretária eletrônica", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.agenda, app.state.negocio = agenda, negocio

    def base(pedido) -> str:
        if endereco:
            return endereco
        protocolo = pedido.headers.get("x-forwarded-proto") or pedido.url.scheme
        protocolo = {"ws": "http", "wss": "https"}.get(protocolo, protocolo)
        return protocolo + "://" + (pedido.headers.get("x-forwarded-host") or pedido.headers.get("host") or "localhost")

    async def formulario(pedido: Request) -> dict[str, list[str]] | None:
        """Os campos do formulário, já com a assinatura conferida. None se a chamada não é da Twilio."""
        corpo = (await pedido.body()).decode("utf-8")
        campos = parse_qs(corpo, keep_blank_values=True)
        if segredo and not assinatura.confere(segredo, base(pedido) + pedido.url.path, campos,
                                               pedido.headers.get("x-twilio-signature", ""),
                                               pedido.headers.get("x-twilio-webhooks-signature-settings")):
            return None
        return campos

    def xml(corpo: str) -> Response:
        return Response('<?xml version="1.0" encoding="UTF-8"?><Response>' + corpo + "</Response>", media_type="text/xml")

    @app.post("/voz")
    async def voz(pedido: Request):
        """A Twilio pergunta o que fazer com a ligação. A resposta manda ligar a chamada no WebSocket."""
        if await formulario(pedido) is None:
            return Response("assinatura inválida", status_code=403)
        http = base(pedido)
        # interruptible: a fala de quem ligou corta a voz. reportInputDuringAgentSpeech: e chega aqui mesmo assim
        # (o padrão da Twilio é não mandar o que foi dito por cima da voz, e a tecla 1 apertada no meio da pergunta sumiria)
        atributos = {"url": http.replace("http", "ws", 1) + "/linha", "language": "pt-BR", "interruptible": "any",
                     "reportInputDuringAgentSpeech": "any", "dtmfDetection": "true", "events": "speaker-events",
                     "hints": ",".join([s["nome"] for s in negocio["servicos"]] + [negocio["quem"], "remarcar", "desmarcar"])}
        for nome, variavel in (("ttsProvider", "SECRETARIA_TTS"), ("voice", "SECRETARIA_VOZ"),
                               ("transcriptionProvider", "SECRETARIA_STT")):
            if os.environ.get(variavel):
                atributos[nome] = os.environ[variavel]
        return xml("<Connect action=" + quoteattr(http + "/fim") + "><ConversationRelay "
                   + " ".join(n + "=" + quoteattr(v) for n, v in atributos.items()) + "/></Connect>")

    @app.post("/fim")
    async def fim(pedido: Request):
        """A conversa acabou. Se a secretária pediu uma pessoa, a ligação segue para o telefone dela."""
        campos = await formulario(pedido)
        if campos is None:
            return Response("assinatura inválida", status_code=403)
        try:
            motivo = json.loads((campos.get("HandoffData") or ["{}"])[0]).get("motivo")
        except (ValueError, AttributeError):
            motivo = None
        if motivo == "pessoa" and telefone_humano:
            return xml("<Dial>" + escape(telefone_humano) + "</Dial>")
        return xml("<Hangup/>")

    @app.get("/saude")
    async def saude():
        return JSONResponse({"ok": True})

    @app.websocket("/linha")
    async def linha(ws: WebSocket):
        if segredo and not assinatura.confere_ws(segredo, base(ws).replace("http", "ws", 1) + ws.url.path,
                                                 ws.headers.get("x-twilio-signature", ""),
                                                 ws.headers.get("x-twilio-webhooks-signature-settings")):
            await ws.close(code=1008)
            return
        await ws.accept()
        chamada: Chamada | None = None

        async def responder(r: Resposta) -> bool:
            """Manda as falas. Se a ligação acabou, espera a voz terminar e devolve a chamada para a Twilio."""
            for quadro in quadros(r):
                await ws.send_text(json.dumps(quadro, ensure_ascii=False))
            if not r.fim:
                return False
            await _esperar_a_voz(ws, espera_final(" ".join(r.falas)))
            await ws.send_text(json.dumps({"type": "end", "handoffData": json.dumps({"motivo": r.fim})}))
            return True

        try:
            while True:
                m = json.loads(await ws.receive_text())
                tipo = m.get("type")
                if tipo == "setup" and chamada is None:
                    chamada = Chamada(negocio, agenda, relogio, m, interprete)
                    await responder(chamada.abrir())
                elif chamada is None:
                    continue
                elif tipo == "prompt":
                    if m.get("last", True) and str(m.get("voicePrompt") or "").strip():
                        if await responder(await chamada.ouvir(str(m["voicePrompt"]))):
                            break
                elif tipo == "dtmf":
                    if await responder(chamada.tecla(str(m.get("digit") or ""))):
                        break
                elif tipo == "interrupt":
                    chamada.interrompeu(str(m.get("utteranceUntilInterrupt") or ""))
                elif tipo == "error":
                    registro.warning("a operadora avisou de um erro: %s", m.get("description"))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            if chamada and diario:
                with open(diario, "a", encoding="utf-8") as arquivo:
                    arquivo.write(json.dumps(chamada.resumo(), ensure_ascii=False) + "\n")

    raiz = Path(__file__).resolve().parent.parent
    if (raiz / "index.html").exists():          # rodando da pasta do projeto, serve também a página
        for pasta in ("js", "dados", "fontes", "img", "provas"):
            if (raiz / pasta).is_dir():
                app.mount("/" + pasta, StaticFiles(directory=raiz / pasta), name=pasta)

        @app.get("/")
        async def pagina():
            return FileResponse(raiz / "index.html")

        @app.get("/estilo.css")
        async def estilo():
            return FileResponse(raiz / "estilo.css")

    return app


async def _esperar_a_voz(ws: WebSocket, limite: float) -> None:
    """Espera a operadora avisar que a voz parou (agentSpeaking off), ou o tempo que a frase leva para ser lida."""
    if limite <= 0:
        return

    async def ate_calar() -> None:
        while True:
            m = json.loads(await ws.receive_text())
            if m.get("type") == "info" and m.get("name") == "agentSpeaking" and str(m.get("value")).lower() in ("off", "false"):
                return
    try:
        await asyncio.wait_for(ate_calar(), limite)
    except (asyncio.TimeoutError, WebSocketDisconnect, RuntimeError, ValueError):
        pass
