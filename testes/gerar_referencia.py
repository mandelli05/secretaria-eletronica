"""Grava testes/referencia.json: o que o Python responde. O teste em JavaScript tem que responder igual.

    python testes/gerar_referencia.py

O arquivo tem quatro partes: fichas do ouvido, frases da fala, ligações inteiras (com teclas, interrupções
e fichas de sabotador) e as respostas do ensaio do sim. As ligações vêm em grupos que dividem a mesma
agenda, como num dia de trabalho.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "provas"))

import caos  # noqa: E402
import sim  # noqa: E402
from secretaria import calendario as cal, fala  # noqa: E402
from secretaria.agenda import Agenda  # noqa: E402
from secretaria.atendente import Atendente  # noqa: E402
from secretaria.ouvido import Ficha, ouvir  # noqa: E402

HOJES = ["2027-01-06", "2026-12-29", "2027-01-31", "2027-02-27", "2028-02-28", "2027-06-30", "2027-11-27", "2027-12-31"]
PERGUNTAS = [None, "servico", "dia", "hora", "nome", "confirmar", "mudar", "mais"]
EXTRAS = ["Às 15h30, Sábado!", "dia 31", "29/02", "10/02/27", "primeiro de março", "dia primeiro", "3 de janeiro",
          "quarta", "segunda da semana que vem", "domingo da semana que vem", "daqui a duas semanas", "no fim de semana",
          "às sete da manhã", "meio dia e meia", "quinze horas", "à uma", "uma e meia da tarde", "às dez e quinze",
          "três, não, minto, quatro e meia", "às 2 ou às 3", "daqui a duas horas", "quero as duas coisas",
          "sexta depois das cinco e meia", "amanhã antes do meio-dia", "a partir das 4 da tarde", "eu acho que sim",
          "isso, não precisa mudar nada", "de jeito nenhum", "pode deixar pra depois", "deixa eu ver se está certo",
          "vou pensar e depois confirmo", "olha, eu queria saber uma coisa antes, isso aí está certo mesmo",
          "Marcelo", "João Pedro da Silva", "Oi, é a Dona Lúcia", "é pra mim mesmo", "no nome de Carlos Souza",
          "corte amanhã, me chamo Bia", "a barba não, só o corte", "é barba, não corte", "corte sem barba",
          "quero ir na barbearia", "falar com o barbeiro", "", "   ", "...", "🙂", "ÀS TRÊS DA TARDE", "sábados de manhã",
          "Jean-Luc", "D'Ávila", "às 25 horas", "dia 45", "13/13", "0h", "às 12 da noite", "1º de maio", "2ª feira"]


def enxuta(d: dict) -> dict:
    """Sem os campos vazios, para o arquivo não ficar enorme. O teste põe de volta."""
    return {k: v for k, v in d.items() if v is not None and v != [] and not (k in ("saudou", "junto", "duvida") and v is False)}


def ouvido(negocio: dict) -> list[dict]:
    rng = random.Random(11)
    casos: list[tuple[str, str, str | None]] = []
    ensaio = json.loads((RAIZ / "provas" / "ensaio.json").read_text("utf-8"))
    casos += [(x["fala"], ensaio["hoje"], x.get("esperando")) for x in ensaio["falas"]]
    do_sim = json.loads((RAIZ / "provas" / "sim_ensaio.json").read_text("utf-8"))
    casos += [(x["fala"], do_sim["hoje"], "confirmar") for x in do_sim["falas"]]
    falas = sorted(set(caos.TUDO + caos.LIXO + EXTRAS) - {"!", "!Então fica assim"} - {t for t in caos.TUDO if t.startswith("#")})
    casos += [(t, HOJES[0], p) for t in falas for p in PERGUNTAS]
    casos += [(t, h, None) for t in caos.DIAS + EXTRAS[:12] for h in HOJES[1:]]
    for _ in range(400):
        partes = [rng.choice(caos.ABERTURAS + caos.SERVICOS + [""]), rng.choice(caos.DIAS + [""]), rng.choice(caos.HORAS + [""]),
                  rng.choice(caos.NOMES + caos.SIM + caos.NAO + [""] * 4)]
        rng.shuffle(partes)
        casos.append((", ".join(p for p in partes if p and not p.startswith("#")), rng.choice(HOJES), rng.choice(PERGUNTAS)))
    return [enxuta({"fala": t, "hoje": h, "esperando": p, "ficha": enxuta(ouvir(t, h, negocio["servicos"], p).dados())})
            for t, h, p in casos]


def falas(negocio: dict) -> dict:
    hoje = HOJES[0]
    horas = list(range(0, 1440, 30)) + [615, 1005]
    rng = random.Random(12)
    listas = [sorted(rng.sample(range(8 * 60, 19 * 60, 30), rng.randint(1, 4))) for _ in range(60)]
    return {
        "numero": [[n, fem, fala.numero(n, fem)] for n in list(range(0, 130)) + [199, 200, 345, 999, 1000] for fem in (False, True)],
        "hora": [[m, fala.hora(m), fala.hora(m, False), fala.as_hora(m)] for m in horas],
        "das_as": [[a, b, fala.das_as(a, b)] for a, b in ((540, 1140), (480, 840), (720, 780), (780, 1080), (600, 720))],
        "lista": [[x, liga, fala.lista_de_horas(x, liga)] for x in listas for liga in (" e ", " ou ")],
        "dia": [[cal.somar(h, n), h, artigo, fala.dia(cal.somar(h, n), h, artigo)] for h in HOJES for n in range(0, 40, 3) for artigo in (False, True)],
        "preco": [[c, fala.preco(c)] for c in (100, 150, 3500, 3550, 4000, 4500, 7000, 12345, 99999)],
        "cumprimento": [[m, fala.cumprimento(m)] for m in (0, 299, 300, 719, 720, 1079, 1080, 1439)],
        "funcionamento": fala.funcionamento(negocio),
    }


def ligacoes(negocio: dict, grupos: int = 16, por_grupo: int = 10) -> list[dict]:
    rng = random.Random(13)
    saida = []
    for g in range(grupos):
        agenda = Agenda(negocio)
        sabotador = g % 2 == 1
        momentos = sorted((rng.randint(0, 6), rng.randrange(7 * 60, 20 * 60)) for _ in range(por_grupo))
        grupo = {"ligacoes": []}
        for dias, minuto in momentos:
            agora = (cal.somar("2027-01-05", dias), minuto)
            telefone = rng.choice(caos.TELEFONES)
            atendente = Atendente(negocio, agenda, telefone)
            ligacao = {"agora": list(agora), "telefone": telefone, "abertura": atendente.abrir(agora).falas, "passos": []}
            for _ in range(rng.randint(1, 12)):
                texto = rng.choice(caos.A_PROPOSITO.get(atendente.esperando, caos.TUDO) if rng.random() < 0.65 else caos.TUDO)
                if texto.startswith("!"):
                    atendente.interrompeu(texto[1:])
                    ligacao["passos"].append({"interrompeu": texto[1:]})
                    continue
                if texto.startswith("#"):
                    passo = {"tecla": texto[1:]}
                    r = atendente.tecla(texto[1:], agora)
                else:
                    ficha = ouvir(texto, agora[0], negocio["servicos"], atendente.esperando)
                    if sabotador and not ficha.entendeu:
                        ficha = caos.ficha_sorteada(rng, agora[0])
                        passo = {"ficha": enxuta(ficha.dados()), "de_modelo": True}
                        r = atendente.receber(ficha, agora, de_modelo=True)
                    else:
                        passo = {"fala": texto}
                        r = atendente.receber(ficha, agora)
                passo["resposta"] = {"falas": r.falas, "eventos": r.eventos, "fim": r.fim}
                passo["estado"] = enxuta(atendente.estado())
                ligacao["passos"].append(passo)
                if r.fim:
                    break
            grupo["ligacoes"].append(ligacao)
        grupo["depois"] = agenda.todos()
        saida.append(grupo)
    return saida


def sins(negocio: dict) -> list[dict]:
    """O ensaio e a prova do sim, fala por fala: o que ela respondeu e se a agenda mudou."""
    saida = []
    for arquivo in ("sim_ensaio.json", "sim_prova.json"):
        prova = json.loads((RAIZ / "provas" / arquivo).read_text("utf-8"))
        for item in prova["falas"]:
            atendente, agenda, agora = sim.na_pergunta(negocio, prova["hoje"], item["cena"])
            r = atendente.receber(ouvir(item["fala"], prova["hoje"], negocio["servicos"], atendente.esperando), agora)
            saida.append({"cena": item["cena"], "fala": item["fala"], "falas": r.falas, "eventos": r.eventos, "depois": agenda.todos()})
    return saida


def fio(grupos: list[dict]) -> dict:
    """As mensagens que o servidor manda e que o telefone de mentira manda, para a página mostrar as mesmas."""
    from secretaria.atendente import Resposta
    from secretaria.linha import quadros
    from secretaria.telefone import TelefoneDeMentira

    respostas = [p["resposta"] for g in grupos[:4] for l in g["ligacoes"] for p in l["passos"] if "resposta" in p]
    mandados: list[str] = []
    telefone = TelefoneDeMentira(mandados.append, lambda: json.dumps({"type": "end", "handoffData": json.dumps({"motivo": "tchau"})}),
                                 de="+5527999990001", para="+552730000000", ligacao="CA0001")
    telefone.ligar()
    telefone.falar("quero marcar um corte")
    telefone.tecla("1")
    telefone.interromper("Então fica assim", 900)
    return {"quadros": [[{"falas": r["falas"], "fim": r["fim"]}, quadros(Resposta(r["falas"], [], r["fim"]))] for r in respostas],
            "fim": {"type": "end", "handoffData": json.dumps({"motivo": "tchau"})},
            "telefone": [json.loads(x) for x in mandados]}


def gerar() -> dict:
    negocio = json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))
    grupos = ligacoes(negocio)
    return {"ouvido": ouvido(negocio), "fala": falas(negocio), "ligacoes": grupos, "sim": sins(negocio), "fio": fio(grupos)}


def em_texto(r: dict) -> str:
    return json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    r = gerar()
    (RAIZ / "testes" / "referencia.json").write_text(em_texto(r), "utf-8")
    passos = sum(len(l["passos"]) for g in r["ligacoes"] for l in g["ligacoes"])
    gravou = sum(len(p.get("resposta", {}).get("eventos", [])) for g in r["ligacoes"] for l in g["ligacoes"] for p in l["passos"])
    print(len(r["ouvido"]), "fichas,", sum(len(v) for v in r["fala"].values() if isinstance(v, list)), "frases,",
          sum(len(g["ligacoes"]) for g in r["ligacoes"]), "ligações,", passos, "passos,", gravou, "gravações")
