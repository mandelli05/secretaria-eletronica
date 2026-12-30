"""A fala: datas, horas e preços por extenso, do jeito que se diz ao telefone.

A voz do outro lado lê texto. "15:30" ela pode ler de qualquer jeito; "três e meia da tarde", não.
"""
from __future__ import annotations

from . import calendario as cal

_ATE_19 = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
           "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
_DEZENAS = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_CENTENAS = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
             "oitocentos", "novecentos"]
_SEMANA = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"]
_SEMANA_CURTA = {"dom": "domingo", "seg": "segunda", "ter": "terça", "qua": "quarta", "qui": "quinta",
                 "sex": "sexta", "sab": "sábado"}
_MESES = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]
_SUFIXO = {"manha": " da manhã", "meio": "", "tarde": " da tarde", "noite": " da noite"}


def numero(n: int, feminino: bool = False) -> str:
    if n < 20:
        if feminino and n in (1, 2):
            return "uma" if n == 1 else "duas"
        return _ATE_19[n]
    if n < 100:
        return _DEZENAS[n // 10] + (" e " + numero(n % 10, feminino) if n % 10 else "")
    if n == 100:
        return "cem"
    if n < 1000:
        return _CENTENAS[n // 100] + (" e " + numero(n % 100, feminino) if n % 100 else "")
    return str(n)


def juntar(itens: list[str], liga: str = " e ") -> str:
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + liga + itens[-1]


def maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _parte_do_dia(minutos: int) -> str:
    h = minutos // 60
    return "meio" if h == 12 else "manha" if h < 12 else "tarde" if h < 19 else "noite"


def hora(minutos: int, com_parte: bool = True) -> str:
    """540 vira 'nove da manhã'; 930 vira 'três e meia da tarde'; 720 vira 'meio-dia'."""
    h, m = minutos // 60, minutos % 60
    texto = "meio-dia" if h == 12 else "meia-noite" if h == 0 else numero(h if h < 13 else h - 12, True)
    if m == 30:
        texto += " e meia"
    elif m:
        texto += " e " + numero(m)
    return texto + (_SUFIXO[_parte_do_dia(minutos)] if com_parte else "")


def as_hora(minutos: int, com_parte: bool = True) -> str:
    h = minutos // 60
    return ("ao " if h == 12 else "à " if h in (0, 1, 13) else "às ") + hora(minutos, com_parte)


def das_as(abre: int, fecha: int) -> str:
    h = abre // 60
    return ("do " if h == 12 else "da " if h in (1, 13) else "das ") + hora(abre) + " " + as_hora(fecha)


def lista_de_horas(horas: list[int], liga: str = " e ") -> str:
    """[540, 780, 1110] vira 'às nove da manhã, à uma e às seis e meia da tarde'. Com liga=' ou ', vira pergunta.

    A parte do dia é dita uma vez, no último horário de cada parte.
    """
    itens = []
    for i, h in enumerate(horas):
        ultimo_da_parte = i + 1 == len(horas) or _parte_do_dia(horas[i + 1]) != _parte_do_dia(h)
        itens.append(as_hora(h, ultimo_da_parte))
    return juntar(itens, liga)


def dia(d: str, hoje: str, com_artigo: bool = False) -> str:
    """'hoje', 'amanhã' ou 'sexta-feira, dia oito'. Com artigo: 'na sexta-feira, dia oito'."""
    longe = cal.distancia(hoje, d)
    if longe == 0:
        return "hoje"
    if longe == 1:
        return "amanhã"
    _, mes, n = cal.partes(d)
    s = cal.semana(d)
    texto = _SEMANA[s] + ", dia " + ("primeiro" if n == 1 else numero(n))
    if mes != cal.partes(hoje)[1]:
        texto += " de " + _MESES[mes]
    return (("no " if s in (0, 6) else "na ") if com_artigo else "") + texto


def preco(centavos: int) -> str:
    reais, cent = centavos // 100, centavos % 100
    texto = "um real" if reais == 1 else numero(reais) + " reais"
    if cent:
        texto += " e " + numero(cent) + " centavos"
    return texto


def cumprimento(minutos: int) -> str:
    return "bom dia" if 5 * 60 <= minutos < 12 * 60 else "boa tarde" if 12 * 60 <= minutos < 18 * 60 else "boa noite"


def funcionamento(negocio: dict) -> str:
    """Monta 'de terça a sexta, das nove da manhã às sete da noite, e sábado, ...' a partir do cadastro."""
    ordem = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]
    grupos: list[tuple[list[str], list[str]]] = []
    for c in ordem:
        horario = negocio["funcionamento"][c]
        if not horario:
            grupos.append(([], []))          # dia fechado separa os grupos
        elif grupos and grupos[-1][1] == horario:
            grupos[-1][0].append(c)
        else:
            grupos.append(([c], horario))
    partes = []
    for dias, horario in grupos:
        if not dias:
            continue
        nomes = [_SEMANA_CURTA[c] for c in dias]
        quando = "de " + nomes[0] + " a " + nomes[-1] if len(nomes) > 2 else juntar(nomes)
        partes.append(quando + ", " + das_as(cal.minutos(horario[0]), cal.minutos(horario[1])))
    fechados = [_SEMANA_CURTA[c] for c in ["dom"] + ordem[:-1] if not negocio["funcionamento"][c]]
    texto = "O " + negocio["quem"] + " atende " + (", e ".join(partes) if len(partes) > 1 else "".join(partes)) + "."
    if fechados:
        texto += " " + maiuscula(juntar(fechados)) + " não abre."
    if negocio.get("feriados"):
        texto += " Em feriado nacional também não."
    return texto
