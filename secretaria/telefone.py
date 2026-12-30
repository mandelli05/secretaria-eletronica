"""O telefone de mentira: faz o papel da Twilio para testar a linha sem gastar ligação.

Ele abre o WebSocket e manda as mesmas mensagens que o ConversationRelay manda (setup, prompt, dtmf,
interrupt, info) e junta as mensagens `text` até a que vem com `last`. Do lado do servidor não muda nada:
é o mesmo endereço que a Twilio chamaria.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Callable, Iterator


class TelefoneDeMentira:
    def __init__(self, enviar: Callable[[str], None], receber: Callable[[], str],
                 de: str = "+5527999990001", para: str = "+552730000000", ligacao: str = "CA0001"):
        self._enviar, self._receber = enviar, receber
        self.de, self.para, self.ligacao = de, para, ligacao
        self.acabou: dict | None = None        # None com a ligação de pé; depois, o que veio no handoffData
        self.quadros: list[tuple[str, dict]] = []

    def ligar(self) -> list[str]:
        return self._manda({"type": "setup", "sessionId": "VX" + self.ligacao[2:], "accountSid": "AC0001",
                            "callSid": self.ligacao, "from": self.de, "to": self.para, "direction": "inbound",
                            "callStatus": "RINGING", "customParameters": {}})

    def falar(self, texto: str) -> list[str]:
        return self._manda({"type": "prompt", "voicePrompt": texto, "lang": "pt-BR", "last": True})

    def tecla(self, digito: str) -> list[str]:
        return self._manda({"type": "dtmf", "digit": digito})

    def interromper(self, ouvido: str, milissegundos: int = 900) -> None:
        """A pessoa falou por cima da voz. A operadora avisa até onde a voz tinha chegado."""
        self._so_manda({"type": "interrupt", "utteranceUntilInterrupt": ouvido, "durationUntilInterruptMs": milissegundos})

    def _so_manda(self, quadro: dict) -> None:
        self.quadros.append(("twilio", quadro))
        self._enviar(json.dumps(quadro, ensure_ascii=False))

    def _manda(self, quadro: dict) -> list[str]:
        self._so_manda(quadro)
        falas: list[str] = []
        while True:
            q = json.loads(self._receber())
            self.quadros.append(("secretaria", q))
            if q.get("type") == "end":
                self.acabou = json.loads(q.get("handoffData") or "{}")
                return falas
            if q.get("type") != "text":
                continue
            falas.append(q["token"].strip())
            if q.get("last"):
                if q.get("interruptible") is not False:
                    return falas
                # fala que não pode ser cortada é a despedida: a operadora avisa que a voz parou e vem o `end`
                self._so_manda({"type": "info", "name": "agentSpeaking", "value": "off"})


@contextmanager
def em_processo(app, **telefone) -> Iterator[TelefoneDeMentira]:
    """Liga para o servidor sem sair do programa, pelo cliente de teste do Starlette."""
    from starlette.testclient import TestClient

    with TestClient(app) as cliente, cliente.websocket_connect("/linha") as ws:
        yield TelefoneDeMentira(ws.send_text, ws.receive_text, **telefone)


@contextmanager
def pela_rede(endereco: str, **telefone) -> Iterator[TelefoneDeMentira]:
    """Liga para um servidor que está rodando, por um WebSocket de verdade."""
    from websockets.sync.client import connect

    with connect(endereco) as ws:
        yield TelefoneDeMentira(ws.send, ws.recv, **telefone)
