"""Os comandos: servir, ligar e agenda.

    python -m secretaria ligar                 # liga pelo terminal; você escreve o que a pessoa falaria
    python -m secretaria servir --porta 8000   # sobe o servidor que a Twilio chama
    python -m secretaria agenda                # mostra o que está marcado
"""
from __future__ import annotations

import argparse
import sys

from . import fala
from .agenda import Agenda
from .linha import carregar_negocio, criar_app, relogio_de
from .telefone import em_processo, pela_rede


def _ligar(args) -> None:
    import logging

    logging.getLogger("secretaria").setLevel(logging.ERROR)     # pelo terminal não tem Twilio para conferir assinatura
    negocio = carregar_negocio()
    if args.url:
        contexto = pela_rede(args.url, de=args.de)
    else:
        app = criar_app(negocio, Agenda(negocio, args.banco), segredo="", espera_final=lambda texto: 5.0)
        contexto = em_processo(app, de=args.de)
    print("Escreva o que a pessoa falaria. #1 aperta a tecla 1. Linha vazia desliga.\n")
    with contexto as telefone:
        falas = telefone.ligar()
        while True:
            print("Secretária:", " ".join(falas))
            if telefone.acabou is not None:
                print("\n(a secretária encerrou a ligação: " + str(telefone.acabou.get("motivo")) + ")")
                return
            try:
                dito = input("Você: ").strip()
            except EOFError:
                dito = ""
            if not dito:
                print("\n(você desligou)")
                return
            falas = telefone.tecla(dito[1:]) if dito.startswith("#") else telefone.falar(dito)


def _servir(args) -> None:
    import logging

    import uvicorn

    from .claude import interprete_do_ambiente

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    negocio = carregar_negocio()
    interprete = interprete_do_ambiente()
    print("caminho lento:", "Claude" if interprete else "desligado (sem ANTHROPIC_API_KEY)")
    app = criar_app(negocio, Agenda(negocio, args.banco), interprete=interprete, diario=args.diario)
    uvicorn.run(app, host=args.host, port=args.porta, log_level="info")


def _agenda(args) -> None:
    negocio = carregar_negocio()
    agenda = Agenda(negocio, args.banco)
    hoje, minuto = relogio_de(negocio.get("fuso", "America/Sao_Paulo"))()
    servicos = {s["id"]: s["nome"] for s in negocio["servicos"]}
    proximos = [x for x in agenda.todos() if (x["dia"], x["fim"]) >= (hoje, minuto)]
    if not proximos:
        print("Nada marcado daqui para a frente.")
    for x in proximos:
        print(f"{x['dia']}  {x['inicio'] // 60:02d}:{x['inicio'] % 60:02d}  {servicos.get(x['servico'], x['servico']):<15} "
              f"{x['nome']}  ({fala.dia(x['dia'], hoje)})")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="secretaria", description="Secretária eletrônica: atende o telefone e marca horário.")
    comandos = p.add_subparsers(dest="comando", required=True)
    ligar = comandos.add_parser("ligar", help="liga pelo terminal, sem telefone e sem conta em lugar nenhum")
    ligar.add_argument("--url", help="WebSocket de um servidor que já está rodando, como ws://localhost:8000/linha")
    ligar.add_argument("--de", default="+5527999990001", help="o número de quem liga")
    ligar.add_argument("--banco", default=":memory:", help="arquivo da agenda (padrão: só na memória)")
    ligar.set_defaults(roda=_ligar)
    servir = comandos.add_parser("servir", help="sobe o servidor que a Twilio chama")
    servir.add_argument("--host", default="127.0.0.1")
    servir.add_argument("--porta", type=int, default=8000)
    servir.add_argument("--banco", default="agenda.db", help="arquivo da agenda")
    servir.add_argument("--diario", help="arquivo onde cada ligação vira uma linha, sem o número inteiro de quem ligou")
    servir.set_defaults(roda=_servir)
    agenda = comandos.add_parser("agenda", help="mostra os horários marcados")
    agenda.add_argument("--banco", default="agenda.db")
    agenda.set_defaults(roda=_agenda)
    args = p.parse_args(argv)
    args.roda(args)


if __name__ == "__main__":
    main(sys.argv[1:])
