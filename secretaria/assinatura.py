"""A assinatura da Twilio: confere se quem está chamando o servidor é mesmo a operadora.

A Twilio assina cada chamada com o segredo da conta e manda no cabeçalho X-Twilio-Signature:
HMAC do endereço completo seguido de cada campo do formulário (nome e valor, em ordem alfabética),
em base64. Com chave compartilhada, o algoritmo vem em X-Twilio-Webhooks-Signature-Settings.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
from urllib.parse import urlsplit, urlunsplit

_FUNCOES = {"HMAC_SHA1": hashlib.sha1, "HMAC_SHA256": hashlib.sha256}


def algoritmo(configuracao: str | None) -> str:
    """Lê 'key=...,algorithm=HMAC_SHA256'. Sem cabeçalho, é o HMAC_SHA1 de sempre."""
    for parte in (configuracao or "").split(","):
        nome, igual, valor = parte.partition("=")
        if igual and nome.strip() == "algorithm" and valor.strip():
            return valor.strip().upper()
    return "HMAC_SHA1"


def assinar(segredo: str, endereco: str, campos: dict | None = None, como: str = "HMAC_SHA1") -> str:
    """`campos` é nome -> valor, ou nome -> lista de valores quando o campo se repete."""
    texto = endereco
    for nome in sorted(campos or {}):
        valores = campos[nome] if isinstance(campos[nome], (list, tuple)) else [campos[nome]]
        texto += "".join(nome + valor for valor in sorted(set(valores)))
    return base64.b64encode(hmac.new(segredo.encode("utf-8"), texto.encode("utf-8"), _FUNCOES[como]).digest()).decode()


def _com_e_sem_porta(endereco: str) -> list[str]:
    """A Twilio às vezes assina com a porta no endereço e às vezes sem. Vale qualquer uma das duas."""
    p = urlsplit(endereco)
    host = p.hostname or ""
    porta = p.port or (443 if p.scheme in ("https", "wss") else 80)
    return [urlunsplit(p._replace(netloc=host)), urlunsplit(p._replace(netloc=host + ":" + str(porta)))]


def confere(segredo: str, endereco: str, campos: dict[str, str] | None, recebida: str, configuracao: str | None = None) -> bool:
    como = algoritmo(configuracao)
    if como not in _FUNCOES or not recebida:
        return False
    return any(hmac.compare_digest(assinar(segredo, e, campos, como), recebida) for e in _com_e_sem_porta(endereco))


def confere_ws(segredo: str, endereco: str, recebida: str, configuracao: str | None = None) -> bool:
    """No WebSocket não há formulário: a assinatura é só do endereço, que pode ter sido assinado como wss ou https."""
    p = urlsplit(endereco)
    outros = {"wss": "https", "https": "wss", "ws": "http", "http": "ws"}
    enderecos = [endereco] + ([urlunsplit(p._replace(scheme=outros[p.scheme]))] if p.scheme in outros else [])
    return any(confere(segredo, e, None, recebida, configuracao) for e in enderecos)
