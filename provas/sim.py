"""A prova do sim: logo depois da leitura de volta, o que a pessoa responde grava ou não grava?

    python provas/sim.py sim_ensaio.json          # mostra o resultado
    python provas/sim.py sim_ensaio.json --ver    # mostra as falas em que errou

Cada fala é respondida numa ligação nova, parada na pergunta "Posso confirmar?" (cena "marcar")
ou "Posso cancelar?" (cena "cancelar"). O que se mede é o que aconteceu na agenda, e não a ficha:

- sim falso: a fala não era um sim, e a agenda mudou mesmo assim. É o erro que não pode acontecer.
- sim perdido: a fala era um sim, e ela pediu de novo. Custa uma pergunta a mais.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from secretaria.agenda import Agenda  # noqa: E402
from secretaria.atendente import Atendente  # noqa: E402
from secretaria.ouvido import ouvir  # noqa: E402

EU = "+5527999990001"


def na_pergunta(negocio: dict, hoje: str, cena: str):
    """Uma ligação nova, levada até a pergunta do sim. Devolve o atendente e a agenda."""
    agora = (hoje, 10 * 60)
    agenda = Agenda(negocio)
    atendente = Atendente(negocio, agenda, EU)
    atendente.abrir(agora)

    def dizer(texto):
        return atendente.receber(ouvir(texto, hoje, negocio["servicos"], atendente.esperando), agora)

    if cena == "cancelar":
        agenda.marcar("2027-01-08", 16 * 60, "corte", "Carlos", EU, agora)
        dizer("quero cancelar meu horário")
    else:
        dizer("quero marcar um corte sexta às quatro da tarde")
        dizer("Carlos")
    assert atendente.esperando == "confirmar" and atendente.proposta == cena, (cena, atendente.estado())
    return atendente, agenda, agora


def responder(negocio: dict, hoje: str, item: dict) -> dict:
    atendente, agenda, agora = na_pergunta(negocio, hoje, item["cena"])
    antes = json.dumps(agenda.todos(), sort_keys=True)
    ficha = ouvir(item["fala"], hoje, negocio["servicos"], atendente.esperando)
    r = atendente.receber(ficha, agora)
    return {"gravou": json.dumps(agenda.todos(), sort_keys=True) != antes, "falou": " ".join(r.falas)}


def corrigir(arquivo: str, negocio: dict) -> dict:
    prova = json.loads((RAIZ / "provas" / arquivo).read_text("utf-8"))
    falsos, perdidos, nao_eram, eram = [], [], 0, 0
    for item in prova["falas"]:
        saiu = responder(negocio, prova["hoje"], item)
        if item["e_sim"]:
            eram += 1
            if not saiu["gravou"]:
                perdidos.append({"fala": item["fala"], "cena": item["cena"], "falou": saiu["falou"]})
        else:
            nao_eram += 1
            if saiu["gravou"]:
                falsos.append({"fala": item["fala"], "cena": item["cena"], "falou": saiu["falou"]})
    return {"nao_eram_sim": nao_eram, "sim_falso": len(falsos), "eram_sim": eram, "sim_perdido": len(perdidos),
            "falsos": falsos, "perdidos": perdidos}


if __name__ == "__main__":
    arquivo = next((a for a in sys.argv[1:] if not a.startswith("--")), "sim_ensaio.json")
    negocio = json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))
    r = corrigir(arquivo, negocio)
    print(f"{arquivo}: sim falso em {r['sim_falso']} de {r['nao_eram_sim']}; sim perdido em {r['sim_perdido']} de {r['eram_sim']}")
    if "--ver" in sys.argv:
        for tipo in ("falsos", "perdidos"):
            for e in r[tipo]:
                print(f"  {tipo[:-1]:8} [{e['cena']}] “{e['fala']}” -> {e['falou']}")
    if "--guardar" in sys.argv:
        destino = RAIZ / "provas" / sys.argv[sys.argv.index("--guardar") + 1]
        destino.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", "utf-8")
        print("guardei em", destino.name)
