"""O caminho lento: quando as regras não entendem a fala, o Claude preenche a mesma ficha.

Ele não conversa com quem ligou e não marca nada. Recebe uma fala e devolve campos; o atendente
confere cada campo e segue com as mesmas travas de sempre. Sem ANTHROPIC_API_KEY, nada disso roda.

A fala que as regras não entenderam sai do servidor e vai para a API da Anthropic. O telefone
de quem ligou e a agenda não vão.
"""
from __future__ import annotations

import asyncio
import json
import os
import urllib.request

from . import calendario as cal
from .agenda import Agora
from .ouvido import Ficha

ENDERECO = "https://api.anthropic.com/v1/messages"
MODELO = "claude-haiku-5-5"
SEMANA = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"]
PERGUNTAS = {"servico": "qual serviço a pessoa quer", "dia": "para que dia", "hora": "a que horas", "nome": "em nome de quem",
             "confirmar": "se pode confirmar o que foi lido", "mudar": "o que a pessoa quer mudar",
             "mais": "se precisa de mais alguma coisa", "quer_marcar": "se quer marcar um horário"}


def ferramenta(negocio: dict) -> dict:
    return {
        "name": "preencher_ficha",
        "description": "Registra o que a pessoa disse ao telefone. Preencha só o que ela disse. O que ela não disse fica de fora.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "intencao": {"type": "string", "description": "O que a pessoa quer fazer.",
                             "enum": ["marcar", "remarcar", "cancelar", "meu_horario", "preco", "funcionamento", "endereco",
                                      "pessoa", "despedida", "repetir"]},
                "sim": {"type": "boolean", "description": "true se ela concordou ou confirmou, false se negou. Na dúvida, não preencha."},
                "servico": {"type": "string", "enum": [s["id"] for s in negocio["servicos"]]},
                "dia": {"type": "string", "description": "O dia que ela disse, como AAAA-MM-DD."},
                "hora": {"type": "string", "description": "A hora que ela disse, como HH:MM, no relógio de 24 horas."},
                "periodo": {"type": "string", "enum": ["manha", "tarde", "noite"]},
                "nome": {"type": "string", "description": "O nome para o horário, só se ela disse um nome."},
            },
        },
    }


def instrucoes(negocio: dict, agora: Agora, esperando: str | None) -> str:
    hoje = agora[0]
    dias = "\n".join(f"{cal.somar(hoje, i)} é {SEMANA[cal.semana(cal.somar(hoje, i))]}" for i in range(15))
    servicos = "\n".join(f"- {s['id']}: {s['nome']}" for s in negocio["servicos"])
    return (
        f"Você ouve uma ligação para a {negocio['nome']} e preenche a ficha do que a pessoa disse. "
        "Você não fala com ela e não marca nada: outro programa cuida da conversa e da agenda.\n\n"
        "Chame a ferramenta preencher_ficha uma vez, e só. Não escreva texto. Não invente dado que a pessoa não disse. "
        "Se a fala não tem a ver com horário, preço, endereço ou funcionamento, chame a ferramenta sem campo nenhum.\n\n"
        f"Agora são {agora[1] // 60:02d}:{agora[1] % 60:02d} de {hoje}. Os próximos dias:\n{dias}\n\n"
        f"Serviços:\n{servicos}\n\n"
        + (f"A secretária tinha acabado de perguntar {PERGUNTAS[esperando]}." if esperando in PERGUNTAS
           else "A secretária tinha perguntado o que a pessoa precisa.")
    )


def ficha_da_resposta(resposta: dict) -> Ficha | None:
    """Tira a ficha da resposta da API. Sem a chamada da ferramenta, não há ficha."""
    for bloco in resposta.get("content") or []:
        if isinstance(bloco, dict) and bloco.get("type") == "tool_use" and bloco.get("name") == "preencher_ficha":
            campos = bloco.get("input") if isinstance(bloco.get("input"), dict) else {}
            hora = campos.get("hora")
            if isinstance(hora, str) and len(hora) == 5 and hora[2] == ":" and hora[:2].isdigit() and hora[3:].isdigit():
                hora = int(hora[:2]) * 60 + int(hora[3:])
            else:
                hora = None
            return Ficha(intencao=campos.get("intencao"), sim=campos.get("sim"), servico=campos.get("servico"),
                         dia=campos.get("dia"), hora=hora, periodo=campos.get("periodo"), nome=campos.get("nome"))
    return None


def perguntar(texto: str, agora: Agora, esperando: str | None, negocio: dict, chave: str,
              modelo: str = MODELO, endereco: str = ENDERECO, limite: float = 5.0) -> Ficha | None:
    corpo = {"model": modelo, "max_tokens": 300, "system": instrucoes(negocio, agora, esperando),
             "tools": [ferramenta(negocio)], "tool_choice": {"type": "auto"},
             "messages": [{"role": "user", "content": texto}]}
    pedido = urllib.request.Request(endereco, data=json.dumps(corpo).encode("utf-8"), method="POST", headers={
        "x-api-key": chave, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=limite) as resposta:
            return ficha_da_resposta(json.loads(resposta.read().decode("utf-8")))
    except Exception:                          # sem rede, sem crédito, resposta torta: a ligação segue só com as regras
        return None


def interprete_do_ambiente():
    """O intérprete para a linha, se houver ANTHROPIC_API_KEY. Senão, None."""
    chave = os.environ.get("ANTHROPIC_API_KEY")
    if not chave:
        return None
    modelo = os.environ.get("SECRETARIA_MODELO", MODELO)
    endereco = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages"

    async def interprete(texto: str, agora: Agora, esperando: str | None, negocio: dict) -> Ficha | None:
        return await asyncio.to_thread(perguntar, texto, agora, esperando, negocio, chave, modelo, endereco)
    return interprete
