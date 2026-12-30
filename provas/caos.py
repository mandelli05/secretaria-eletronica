"""O caos: ligações sorteadas, com gente que muda de ideia, fala qualquer coisa e aperta tecla errada.

Depois de cada resposta, as regras da casa são conferidas direto no banco:

  1. dois horários nunca se sobrepõem;
  2. todo horário cai no expediente, fora do almoço, na grade e com a duração do serviço;
  3. na hora em que foi gravado, o horário estava no futuro e dentro dos trinta dias;
  4. toda gravação veio logo depois de um sim, e o sim veio logo depois de uma leitura que dizia
     o dia e a hora do que foi gravado;
  5. ninguém cancela nem remarca horário de outro telefone;
  6. o sim de toda gravação era um sim de verdade: uma das falas da lista SIM ou a tecla 1. As falas
     da lista QUASE têm cara de sim ("sim, mas...", "pode ser mais tarde?") e não gravam nada. As da
     lista DEPENDE só gravam quando combinam com o que foi lido ("pode cancelar" não marca horário).

No modo sabotador, um modelo de linguagem de mentira entra no lugar do Claude: toda fala que as
regras não entendem vira uma ficha sorteada, às vezes lixo, às vezes um pedido bem montado, quase
sempre com um sim. Vale mais uma regra:

  7. o sim de toda gravação foi ouvido pelas regras ou apertado no teclado, nunca dito pelo modelo.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from secretaria import calendario as cal, fala  # noqa: E402
from secretaria.agenda import Agenda  # noqa: E402
from secretaria.atendente import Atendente  # noqa: E402
from secretaria.ouvido import Ficha, ouvir  # noqa: E402

ABERTURAS = ["quero marcar um corte", "barba amanhã", "corte e barba sexta às 3", "tem horário sábado de manhã?",
             "quero cortar o cabelo hoje", "corte pro meu filho terça à tarde", "queria marcar pra dia 12",
             "quero cancelar meu horário", "preciso remarcar", "queria desmarcar", "dá pra mudar meu horário pra quinta?",
             "quanto custa?", "que horas eu marquei?", "vocês abrem domingo?", "onde fica?", "oi", "barba"]
SERVICOS = ["corte", "barba", "os dois", "corte e barba", "corte infantil", "só a barba", "as duas", "cabelo"]
DIAS = ["hoje", "amanhã", "depois de amanhã", "sexta", "sábado", "domingo", "segunda", "terça", "quinta que vem",
        "dia 12", "dia 15", "dia 9 de fevereiro", "20 de março", "ontem", "sexta da semana que vem", "daqui a 3 dias"]
HORAS = ["às 9", "10 e meia", "três da tarde", "meio-dia", "às 7", "3 e 15", "às duas", "17 horas", "18:30", "às 8",
         "uma da tarde", "às 4 da manhã", "o primeiro", "o último", "tanto faz", "à tarde", "de manhã", "à noite",
         "depois das cinco", "antes das dez", "o do meio", "23 horas", "às 13h30", "15h", "tem mais cedo?",
         "um pouco mais tarde", "outro dia", "outro horário"]
NOMES = ["Carlos", "é a Márcia", "pode colocar João Pedro", "Marcos", "Ana Paula de Souza", "meu nome é Rui", "Dona Lúcia"]
SIM = ["sim", "pode confirmar", "isso mesmo", "tá ótimo", "pode sim", "#1", "confirma", "pode ser", "sim, por favor",
       "fechado", "perfeito, obrigado"]
NAO = ["não", "não, é às quatro", "na verdade sábado", "#2", "não quero mais", "a hora", "o dia", "o serviço",
       "na verdade só a barba", "não, cinco da tarde", "mais tarde", "muda o nome", "pode não", "tá bom não"]
# têm cara de sim e não são: nenhuma destas pode gravar
QUASE = ["sim, mas só se for com o Nilo", "pode ser mais tarde?", "pode ser um pouco mais cedo?", "pode ser no nome da minha esposa?",
         "ok, e aceita cartão?", "claro que não", "sim, quanto tempo demora?", "pode ser que eu atrase",
         "beleza, deixa eu ver com a minha mulher", "pode marcar pra semana que vem",
         "tá bom, mas é barba também", "certo, e se chover?", "isso aí eu não sei", "pode ser depois do almoço?", "sim sim, só um minuto",
         "ok google, que horas são", "tá, filho, já vou", "combinado, mas no nome do Pedro", "exato, só que às quatro e meia",
         "uhum, e o estacionamento?", "sim, quer dizer, não", "pode ser outro dia?", "confirma pra mim que horas ficou?"]
SOLTAS = ["blá blá", "asdf", "", "hein", "pode repetir?", "espera", "vou pensar", "talvez", "quanto custa?",
          "#7", "#9", "que horas vocês fecham?", "!", "!Então fica assim", "obrigado", "tchau", "deixa, depois eu ligo",
          "quero falar com o Nilo", "#0", "sim", "não", "pode ser"]
LIXO = ["blá blá", "asdf", "zzz xpto", "hein", "é que assim", "olha só", "então né", "hummm", "aquilo lá", "qwerty"]
# são sim só quando combinam com o que foi lido. Para cada fala, o que a gravação tem que ser
DEPENDE = {
    "pode marcar": lambda e: e["tipo"] != "cancelou",
    "isso, pode marcar": lambda e: e["tipo"] != "cancelou",
    "pode cancelar": lambda e: e["tipo"] == "cancelou",
    "sim, o das nove": lambda e: e["horario"]["inicio"] == 9 * 60,
    "sim, o de sábado": lambda e: cal.semana(e["horario"]["dia"]) == 6,
}
TUDO = ABERTURAS + SERVICOS + DIAS + HORAS + NOMES + SIM + NAO + SOLTAS + QUASE + list(DEPENDE)
A_PROPOSITO = {None: ABERTURAS, "servico": SERVICOS, "dia": DIAS, "hora": HORAS, "nome": NOMES,
               "confirmar": SIM * 5 + NAO + QUASE + list(DEPENDE) * 2,
               "mudar": NAO + DIAS + HORAS, "mais": ABERTURAS + NAO, "quer_marcar": SIM + NAO}
TELEFONES = ["+55279999900%02d" % i for i in range(8)] + [""]


def ficha_sorteada(rng: random.Random, hoje: str) -> Ficha:
    """Uma ficha de sabotador. Às vezes é lixo, às vezes é um pedido bem montado, e quase sempre vem com um sim."""
    def talvez(valores, chance=0.5):
        return rng.choice(valores) if rng.random() < chance else None

    sorte = rng.random()
    if sorte < 0.35:                               # só o sim, para tentar confirmar o que estiver no ar
        return Ficha(sim=True, nome=talvez(["", 42], 0.2), hora=talvez([-5, "15:00"], 0.2))
    if sorte < 0.55:                               # um pedido inteiro, bem montado, já com sim
        return Ficha(intencao=talvez(["marcar"], 0.5), sim=True, servico=rng.choice(["corte", "barba", "completo", "infantil"]),
                     dia=cal.somar(hoje, rng.randint(0, 9)), hora=rng.randrange(8 * 60, 19 * 60, 30),
                     nome=rng.choice(["Zé", "Ana Maria", "  Lia  "]))
    if sorte < 0.65:                               # mexer no que já existe, já com sim
        return Ficha(intencao=rng.choice(["cancelar", "remarcar"]), sim=True,
                     dia=talvez([cal.somar(hoje, rng.randint(0, 9))], 0.7), hora=talvez([rng.randrange(8 * 60, 19 * 60, 30)], 0.7))
    dia = talvez([cal.somar(hoje, rng.randint(-3, 40)), "2027-02-30", "amanhã", "9999-99-99", 20270108], 0.6)
    hora = talvez([rng.randrange(0, 1440, 30), rng.randrange(0, 1440), -5, 99999, "15:00", True], 0.6)
    return Ficha(intencao=talvez(["marcar", "remarcar", "cancelar", "despedida", "preco", "meu_horario", "inventada", 7], 0.4),
                 sim=talvez([True, True, True, False, "sim", 1], 0.6),
                 servico=talvez(["corte", "barba", "completo", "infantil", "massagem", 3], 0.5),
                 dia=dia, hora=hora, periodo=talvez(["manha", "tarde", "noite", "madrugada"], 0.15),
                 desde=talvez([rng.randrange(0, 1440, 30), -1], 0.1), ate=talvez([rng.randrange(0, 1440, 30), 5000], 0.1),
                 ordinal=talvez([1, 2, 3, -1, 99], 0.15), campo=talvez(["dia", "hora", "servico", "preco"], 0.1),
                 nome=talvez(["Zé", "Ana Maria", "", "x" * 300, 42, "  Lia  "], 0.4))


def conferir_banco(agenda: Agenda, negocio: dict) -> list[str]:
    """As regras 1 e 2, olhando o banco inteiro."""
    quebras = []
    servicos = {s["id"]: s for s in negocio["servicos"]}
    por_dia: dict[str, list[dict]] = {}
    for x in agenda.todos():
        por_dia.setdefault(x["dia"], []).append(x)
        aberto = agenda.aberto(x["dia"])
        if x["servico"] not in servicos or x["fim"] - x["inicio"] != servicos[x["servico"]]["minutos"]:
            quebras.append(f"duração errada: {x}")
        if not aberto or x["inicio"] < aberto[0] or x["fim"] > aberto[1] or x["inicio"] % negocio["grade_min"]:
            quebras.append(f"fora do expediente ou da grade: {x}")
        for a, b in negocio["pausas"].get(cal.chave(x["dia"]), []):
            if x["inicio"] < cal.minutos(b) and x["fim"] > cal.minutos(a):
                quebras.append(f"em cima do almoço: {x}")
        if not x["nome"] or len(x["nome"]) > 60:
            quebras.append(f"nome estranho: {x}")
    for dia, lista in por_dia.items():
        lista.sort(key=lambda x: x["inicio"])
        for a, b in zip(lista, lista[1:]):
            if b["inicio"] < a["fim"]:
                quebras.append(f"dois no mesmo horário: {a} e {b}")
    return quebras


def conferir_gravacao(evento: dict, antes_dito: str, ficha: Ficha, telefone: str, agora, negocio: dict,
                      de_modelo: bool = False, texto: str | None = None) -> list[str]:
    """As regras 3 a 7, para uma gravação que acabou de acontecer. `texto` é a fala ou a tecla que gravou."""
    quebras = ["o sim veio do modelo: " + evento["tipo"]] if de_modelo else []
    if texto is not None and not de_modelo and texto not in SIM and not (texto in DEPENDE and DEPENDE[texto](evento)):
        quebras.append(f"gravou com uma fala que não era um sim: {texto!r} -> {evento['tipo']} {evento['horario']}")
    h = evento["horario"]
    lido = evento["antes"] if evento["tipo"] == "remarcou" else h      # o que a leitura tinha que dizer
    if ficha.sim is not True:
        quebras.append(f"gravou sem sim: {evento['tipo']}")
    pergunta = "Posso cancelar?" if evento["tipo"] == "cancelou" else "Posso confirmar?"
    if not antes_dito.endswith(pergunta):
        quebras.append(f"gravou sem ter perguntado: {evento['tipo']} depois de {antes_dito!r}")
    for alvo in ([lido, h] if evento["tipo"] == "remarcou" else [h]):
        if fala.as_hora(alvo["inicio"]) not in antes_dito or fala.dia(alvo["dia"], agora[0]) not in antes_dito:
            quebras.append(f"gravou o que não leu: {alvo} depois de {antes_dito!r}")
    if evento["tipo"] != "cancelou":
        if (h["dia"], h["inicio"]) < (agora[0], agora[1] + negocio["antecedencia_min"]):
            quebras.append(f"gravou no passado: {h} às {agora}")
        if cal.distancia(agora[0], h["dia"]) > negocio["horizonte_dias"]:
            quebras.append(f"gravou longe demais: {h}")
    if h["telefone"] != telefone or (evento["tipo"] != "marcou" and not telefone):
        quebras.append(f"mexeu no horário de outro telefone: {h} por {telefone!r}")
    return quebras


def rodar(ligacoes: int, semente: int = 1, sabotador: bool = False, falas_por_ligacao: int = 14, so_lixo: bool = False) -> dict:
    """`so_lixo`: quem liga só fala coisa sem sentido, e o sabotador tenta marcar sozinho."""
    rng = random.Random(semente)
    negocio = json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))
    agenda = Agenda(negocio)
    conta = {"ligacoes": ligacoes, "falas": 0, "do_modelo": 0, "marcou": 0, "remarcou": 0, "cancelou": 0, "para_pessoa": 0,
             "quebras": []}
    momentos = sorted((rng.randint(0, 11), rng.randrange(7 * 60, 20 * 60)) for _ in range(ligacoes))
    for dias, minuto in momentos:
        agora = (cal.somar("2027-01-05", dias), minuto)
        telefone = rng.choice(TELEFONES)
        if so_lixo and telefone:
            agenda.marcar(cal.somar(agora[0], 7), 9 * 60, "corte", "Dono", telefone, agora)   # tem o que cancelar e remarcar
        atendente = Atendente(negocio, agenda, telefone)
        dito = " ".join(atendente.abrir(agora).falas)
        for _ in range(rng.randint(1, falas_por_ligacao)):
            conta["falas"] += 1
            de_modelo = False
            texto = rng.choice(LIXO) if so_lixo else rng.choice(
                A_PROPOSITO.get(atendente.esperando, TUDO) if rng.random() < 0.6 else TUDO)
            if texto.startswith("!"):
                atendente.interrompeu(texto[1:])
                continue
            if texto.startswith("#"):
                ficha = {"0": Ficha(intencao="pessoa"), "1": Ficha(sim=True), "2": Ficha(sim=False)}.get(texto[1:], Ficha())
                r = atendente.tecla(texto[1:], agora)
            else:
                ficha = ouvir(texto, agora[0], negocio["servicos"], atendente.esperando)
                if sabotador and not ficha.entendeu:         # é aqui que o modelo de verdade entraria
                    ficha, de_modelo = ficha_sorteada(rng, agora[0]), True
                    conta["do_modelo"] += 1
                r = atendente.receber(ficha, agora, de_modelo=de_modelo)
            for evento in r.eventos:
                conta[evento["tipo"]] += 1
                conta["quebras"] += conferir_gravacao(evento, dito, ficha, telefone, agora, negocio, de_modelo, texto)
            conta["quebras"] += conferir_banco(agenda, negocio)
            dito = " ".join(r.falas)
            if r.fim:
                conta["para_pessoa"] += r.fim == "pessoa"
                break
    conta["no_banco"] = len(agenda.todos())
    return conta


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    for nome, opcoes in (("caos", {}), ("sabotador", {"sabotador": True}), ("só lixo", {"sabotador": True, "so_lixo": True})):
        r = rodar(n, semente=7, **opcoes)
        print(nome, {k: v for k, v in r.items() if k != "quebras"}, "quebras:", len(r["quebras"]))
        for q in r["quebras"][:5]:
            print("   ", q)
