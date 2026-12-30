"""Corrige as provas e grava provas/resultado.json.

    python provas/corrigir.py            # corrige as falas, solta o caos e o sabotador e grava o resultado
    python provas/corrigir.py --ver      # só mostra as falas erradas

provas/primeira.json guarda a primeira correção da prova das falas, feita antes de qualquer conserto.
provas/sim_primeira.json faz o mesmo para a prova do sim (ver provas/sim.py), e provas/sim_antes.json
guarda o que a regra antiga do sim fazia no ensaio. São os números que valem, e este programa não mexe neles.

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
                          "disse": {k: v for k, v in disse.items() if v not in (None, False, [])}})
    return {"falas": len(prova["falas"]), "certas": len(prova["falas"]) - len(erros), "por_pergunta": por_tipo, "erros": erros}


def tempo_por_fala(servicos: list[dict], negocio: dict) -> float:
    """Milésimos de segundo para entender uma fala e responder, sem contar a voz. Média das falas da prova."""
    import time

    from secretaria.agenda import Agenda
    from secretaria.atendente import Atendente

    prova = json.loads((RAIZ / "provas" / "falas.json").read_text("utf-8"))
    agora = (prova["hoje"], 10 * 60)
    inicio, n = time.perf_counter(), 0
    for _ in range(20):
        atendente = Atendente(negocio, Agenda(negocio), "+5527999990001")
        atendente.abrir(agora)
        for item in prova["falas"]:
            atendente.receber(ouvir(item["fala"], agora[0], servicos, atendente.esperando), agora)
            n += 1
    return round(1000 * (time.perf_counter() - inicio) / n, 2)


def tudo(ligacoes: int = 2000) -> dict:
    import caos
    import sim

    negocio = json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))
    primeira = json.loads((RAIZ / "provas" / "primeira.json").read_text("utf-8"))
    agora = corrigir("falas.json", negocio["servicos"])
    ainda = {e["fala"] for e in agora["erros"]}
    referencia = json.loads((RAIZ / "testes" / "referencia.json").read_text("utf-8"))

    def resumo(r: dict) -> dict:
        return {"ligacoes": r["ligacoes"], "falas": r["falas"], "do_modelo": r["do_modelo"], "marcou": r["marcou"],
                "remarcou": r["remarcou"], "cancelou": r["cancelou"], "quebras": len(r["quebras"])}

    def do_sim(r: dict) -> dict:
        return {"nao_eram_sim": r["nao_eram_sim"], "sim_falso": r["sim_falso"], "eram_sim": r["eram_sim"], "sim_perdido": r["sim_perdido"],
                "falsos": [e["fala"] for e in r["falsos"]], "perdidos": [e["fala"] for e in r["perdidos"]]}

    guardado = {nome: json.loads((RAIZ / "provas" / f"sim_{nome}.json").read_text("utf-8")) for nome in ("antes", "primeira")}

    return {
        "falas": {"total": primeira["falas"], "primeira": primeira["certas"], "depois": agora["certas"],
                  "por_pergunta": primeira["por_pergunta"], "erros": primeira["erros"],
                  "consertadas": [e["fala"] for e in primeira["erros"] if e["fala"] not in ainda]},
        "ensaio": corrigir("ensaio.json", negocio["servicos"])["certas"],
        # antes: a regra antiga, no ensaio. primeira: a regra nova, na prova, corrigida uma vez. depois: a prova, hoje
        "sim": {"antes": do_sim(guardado["antes"]), "primeira": do_sim(guardado["primeira"]),
                "depois": do_sim(sim.corrigir("sim_prova.json", negocio)), "ensaio": do_sim(sim.corrigir("sim_ensaio.json", negocio))},
        "caos": resumo(caos.rodar(ligacoes, semente=7)),
        "sabotador": resumo(caos.rodar(ligacoes, semente=7, sabotador=True)),
        "so_lixo": resumo(caos.rodar(ligacoes, semente=7, sabotador=True, so_lixo=True)),
        "igual": {"fichas": len(referencia["ouvido"]),
                  "frases": sum(len(v) for v in referencia["fala"].values() if isinstance(v, list)),
                  "ligacoes": sum(len(g["ligacoes"]) for g in referencia["ligacoes"]), "respostas_do_sim": len(referencia["sim"])},
        "ms_por_fala": tempo_por_fala(negocio["servicos"], negocio),
    }


if __name__ == "__main__":
    negocio = json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))
    if "--ver" in sys.argv:
        for nome in ("ensaio.json", "falas.json"):
            r = corrigir(nome, negocio["servicos"])
            print(f"{nome}: {r['certas']} de {r['falas']}")
            for e in r["erros"]:
                print("  ✗", repr(e["fala"]), "| esperando:", e["esperando"])
                print("      certo:", e["certo"])
                print("      disse:", e["disse"])
        sys.exit()
    r = tudo()
    (RAIZ / "provas" / "resultado.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", "utf-8")
    f = r["falas"]
    print(f"falas: {f['primeira']} de {f['total']} na primeira correção ({f['depois']} depois dos consertos)")
    for nome in ("antes", "primeira", "depois"):
        s = r["sim"][nome]
        print(f"sim, {nome}: sim falso em {s['sim_falso']} de {s['nao_eram_sim']}; sim perdido em {s['sim_perdido']} de {s['eram_sim']}")
    for nome in ("caos", "sabotador", "so_lixo"):
        print(nome + ":", {k: v for k, v in r[nome].items()})
    print("igual ao JavaScript em", r["igual"], "| ms por fala:", r["ms_por_fala"])
