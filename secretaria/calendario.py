"""Contas com datas. Os dias andam como texto AAAA-MM-DD e as horas como minutos desde a meia-noite."""
from __future__ import annotations

from datetime import date, timedelta

CHAVES = ["dom", "seg", "ter", "qua", "qui", "sex", "sab"]   # o índice é o dia da semana, com domingo = 0


def partes(dia: str) -> tuple[int, int, int]:
    ano, mes, d = dia.split("-")
    return int(ano), int(mes), int(d)


def _data(dia: str) -> date:
    return date(*partes(dia))


def somar(dia: str, n: int) -> str:
    return (_data(dia) + timedelta(days=n)).isoformat()


def semana(dia: str) -> int:
    """Dia da semana, com domingo = 0 e sábado = 6."""
    return (_data(dia).weekday() + 1) % 7


def chave(dia: str) -> str:
    return CHAVES[semana(dia)]


def distancia(de: str, ate: str) -> int:
    return (_data(ate) - _data(de)).days


def montar(ano: int, mes: int, d: int) -> str | None:
    try:
        return date(ano, mes, d).isoformat()
    except ValueError:
        return None


def dia_e_mes(hoje: str, d: int, mes: int, ano: int | None) -> str | None:
    """'15 de janeiro': se o ano não foi dito, é a próxima vez que essa data acontece."""
    if ano is not None:
        return montar(ano, mes, d)
    este = partes(hoje)[0]
    achou = montar(este, mes, d)
    if achou is not None and achou >= hoje:
        return achou
    return montar(este + 1, mes, d)


def proximo_dia_do_mes(hoje: str, d: int) -> str | None:
    """'dia 15': o próximo dia 15, contando de hoje."""
    ano, mes, _ = partes(hoje)
    for _ in range(14):
        achou = montar(ano, mes, d)
        if achou is not None and achou >= hoje:
            return achou
        mes += 1
        if mes > 12:
            mes, ano = 1, ano + 1
    return None


def proxima_semana(hoje: str, dia_da_semana: int, que_vem: bool) -> str:
    """'sexta' é a próxima sexta depois de hoje. 'sexta da semana que vem' é a da semana seguinte, que começa na segunda."""
    hoje_e = semana(hoje)
    if que_vem:
        ate_segunda = (1 - hoje_e) % 7 or 7
        return somar(hoje, ate_segunda + (dia_da_semana - 1) % 7)
    return somar(hoje, (dia_da_semana - hoje_e) % 7 or 7)


def minutos(texto: str) -> int:
    h, m = texto.split(":")
    return int(h) * 60 + int(m)
