"""Corrige as provas e grava provas/resultado.json.

    python provas/corrigir.py            # corrige tudo
    python provas/corrigir.py --ver      # mostra as falas erradas

Uma fala só conta como certa se os cinco campos principais (intenção, serviço, dia, hora e nome)
saírem iguais ao gabarito, inclusive os vazios. Sim e não, período, limites e ordem são conferidos
nas falas em que o gabarito traz esses campos.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from secretaria.ouvido import ouvir  # noqa: E402

PRINCIPAIS = ("intencao", "servico", "dia", "hora", "nome")
EXTRAS = ("sim", "periodo", "desde", "ate", "ordinal", "campo")


def em_texto(minutos):
    return None if minutos is None else f"{minutos // 60:02d}:{minutos % 60:02d}"


def resposta(ficha) -> dict:
    d = ficha.dados()
    for campo in ("hora", "desde", "ate"):
        d[campo] = em_texto(d[campo])
    return d


def intencao(d: dict):
    """Quem diz 'corte amanhã às dez' quer marcar, mesmo sem dizer 'marcar'."""
    if d.get("intencao"):
        return d["intencao"]
    return "marcar" if any(d.get(c) is not None for c in ("servico", "dia", "hora", "periodo", "desde", "ate")) else None


def confere(certo: dict, disse: dict) -> bool:
    for campo in PRINCIPAIS:
        a = intencao(certo) if campo == "intencao" else certo.get(campo)
        b = intencao(disse) if campo == "intencao" else disse.get(campo)
        if a != b:
            return False
    return all(certo[campo] == disse.get(campo) for campo in EXTRAS if campo in certo)


def corrigir(arquivo: str, servicos: list[dict]) -> dict:
    prova = json.loads((RAIZ / "provas" / arquivo).read_text("utf-8"))
    erros = []
    por_tipo: dict[str, list[int]] = {}
    for item in prova["falas"]:
        disse = resposta(ouvir(item["fala"], prova["hoje"], servicos, item.get("esperando")))
        ok = confere(item["certo"], disse)
        tipo = item.get("esperando") or "abertura"
        por_tipo.setdefault(tipo, [0, 0])
        por_tipo[tipo][0] += ok
        por_tipo[tipo][1] += 1
        if not ok:
            erros.append({"fala": item["fala"], "esperando": item.get("esperando"), "certo": item["certo"],
                          "disse": {k: v for k, v in disse.items() if v not in (None, False)}})
    return {"falas": len(prova["falas"]), "certas": len(prova["falas"]) - len(erros), "por_pergunta": por_tipo, "erros": erros}


if __name__ == "__main__":
    negocio = json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))
    for nome in ("ensaio.json", "falas.json"):
        if not (RAIZ / "provas" / nome).exists():
            continue
        r = corrigir(nome, negocio["servicos"])
        print(f"{nome}: {r['certas']} de {r['falas']}")
        if "--ver" in sys.argv:
            for e in r["erros"]:
                print("  ✗", repr(e["fala"]), "| esperando:", e["esperando"])
                print("      certo:", e["certo"])
                print("      disse:", e["disse"])
