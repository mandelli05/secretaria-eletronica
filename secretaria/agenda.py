"""A agenda: o que está livre, e marcar, remarcar e cancelar sem deixar dois clientes no mesmo horário.

É a única parte que grava. Tudo o que o atendente propõe passa por `conferir` de novo aqui,
e a tabela `vagas` tem uma chave por dia e minuto: o próprio banco recusa o segundo cliente.
`agora` é sempre um par (dia AAAA-MM-DD, minutos desde a meia-noite).
"""
from __future__ import annotations

import sqlite3
import threading

from . import calendario as cal

Agora = tuple[str, int]


class Agenda:
    def __init__(self, negocio: dict, caminho: str = ":memory:"):
        self.negocio = negocio
        self.grade: int = negocio["grade_min"]
        self.servicos = {s["id"]: s for s in negocio["servicos"]}
        self._trava = threading.Lock()
        self._db = sqlite3.connect(caminho, check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS horarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT, dia TEXT NOT NULL, inicio INTEGER NOT NULL, fim INTEGER NOT NULL,
                servico TEXT NOT NULL, nome TEXT NOT NULL, telefone TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS vagas (
                dia TEXT NOT NULL, minuto INTEGER NOT NULL, horario INTEGER NOT NULL, PRIMARY KEY (dia, minuto));
            CREATE INDEX IF NOT EXISTS horarios_telefone ON horarios (telefone, dia);
        """)

    # ------------------------------------------------------------------ consultas

    def feriado(self, dia: str) -> bool:
        """Feriado de data fixa, cadastrado como mês-dia. Nesses dias a barbearia não abre."""
        return dia[5:] in self.negocio.get("feriados", [])

    def aberto(self, dia: str) -> tuple[int, int] | None:
        horario = None if self.feriado(dia) else self.negocio["funcionamento"][cal.chave(dia)]
        return (cal.minutos(horario[0]), cal.minutos(horario[1])) if horario else None

    def conferir_dia(self, dia: str, agora: Agora) -> str | None:
        if dia < agora[0]:
            return "passado"
        if cal.distancia(agora[0], dia) > self.negocio["horizonte_dias"]:
            return "longe"
        if not self.aberto(dia):
            return "fechado"
        return None

    def conferir(self, dia: str, inicio: int, servico: str, agora: Agora, ignorar: int | None = None) -> str | None:
        """Devolve o motivo da recusa, ou None se o horário pode ser marcado."""
        if servico not in self.servicos:
            return "servico"
        motivo = self.conferir_dia(dia, agora)
        if motivo:
            return motivo
        abre, fecha = self.aberto(dia)
        fim = inicio + self.servicos[servico]["minutos"]
        if inicio % self.grade:
            return "grade"
        if inicio < abre or fim > fecha:
            return "expediente"
        if dia == agora[0] and inicio < agora[1] + self.negocio["antecedencia_min"]:
            return "passado"
        for a, b in self.negocio["pausas"].get(cal.chave(dia), []):
            if inicio < cal.minutos(b) and fim > cal.minutos(a):
                return "pausa"
        ocupados = self._ocupados(dia, ignorar)
        if any(m in ocupados for m in range(inicio, fim, self.grade)):
            return "ocupado"
        return None

    def livres(self, dia: str, servico: str, agora: Agora, ignorar: int | None = None) -> list[int]:
        aberto = self.aberto(dia)
        if not aberto or servico not in self.servicos:
            return []
        return [m for m in range(aberto[0], aberto[1], self.grade)
                if self.conferir(dia, m, servico, agora, ignorar) is None]

    def proximo_dia_com_vaga(self, depois_de: str, servico: str, agora: Agora, ignorar: int | None = None) -> str | None:
        dia = max(depois_de, cal.somar(agora[0], -1))
        for _ in range(self.negocio["horizonte_dias"] + 1):
            dia = cal.somar(dia, 1)
            if self.conferir_dia(dia, agora) == "longe":
                return None
            if self.livres(dia, servico, agora, ignorar):
                return dia
        return None

    def do_telefone(self, telefone: str, agora: Agora) -> list[dict]:
        """Os horários que ainda vão acontecer, marcados por esse telefone."""
        if not telefone:
            return []
        linhas = self._db.execute(
            "SELECT * FROM horarios WHERE telefone = ? AND (dia > ? OR (dia = ? AND inicio >= ?)) ORDER BY dia, inicio",
            (telefone, agora[0], agora[0], agora[1])).fetchall()
        return [dict(x) for x in linhas]

    def nome_do_telefone(self, telefone: str) -> str | None:
        if not telefone:
            return None
        linha = self._db.execute("SELECT nome FROM horarios WHERE telefone = ? ORDER BY id DESC LIMIT 1",
                                 (telefone,)).fetchone()
        return linha["nome"] if linha else None

    def do_dia(self, dia: str) -> list[dict]:
        return [dict(x) for x in self._db.execute("SELECT * FROM horarios WHERE dia = ? ORDER BY inicio", (dia,))]

    def todos(self) -> list[dict]:
        return [dict(x) for x in self._db.execute("SELECT * FROM horarios ORDER BY dia, inicio")]

    def _ocupados(self, dia: str, ignorar: int | None) -> set[int]:
        linhas = self._db.execute("SELECT minuto FROM vagas WHERE dia = ? AND horario IS NOT ?", (dia, ignorar))
        return {x["minuto"] for x in linhas}

    # ------------------------------------------------------------------ mudanças

    def marcar(self, dia: str, inicio: int, servico: str, nome: str, telefone: str, agora: Agora) -> dict:
        with self._trava:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                motivo = self.conferir(dia, inicio, servico, agora)
                if motivo:
                    self._db.execute("ROLLBACK")
                    return {"ok": False, "motivo": motivo}
                fim = inicio + self.servicos[servico]["minutos"]
                novo = self._db.execute(
                    "INSERT INTO horarios (dia, inicio, fim, servico, nome, telefone) VALUES (?, ?, ?, ?, ?, ?)",
                    (dia, inicio, fim, servico, nome, telefone)).lastrowid
                self._ocupar(novo, dia, inicio, fim)
                self._db.execute("COMMIT")
            except sqlite3.IntegrityError:
                self._db.execute("ROLLBACK")
                return {"ok": False, "motivo": "ocupado"}
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return {"ok": True, "horario": self._um(novo)}

    def remarcar(self, id: int, telefone: str, dia: str, inicio: int, agora: Agora) -> dict:
        with self._trava:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                atual = self._db.execute("SELECT * FROM horarios WHERE id = ? AND telefone = ?", (id, telefone)).fetchone()
                if not atual:
                    self._db.execute("ROLLBACK")
                    return {"ok": False, "motivo": "nao_achei"}
                motivo = self.conferir(dia, inicio, atual["servico"], agora, ignorar=id)
                if motivo:
                    self._db.execute("ROLLBACK")
                    return {"ok": False, "motivo": motivo}
                fim = inicio + self.servicos[atual["servico"]]["minutos"]
                self._db.execute("DELETE FROM vagas WHERE horario = ?", (id,))
                self._db.execute("UPDATE horarios SET dia = ?, inicio = ?, fim = ? WHERE id = ?", (dia, inicio, fim, id))
                self._ocupar(id, dia, inicio, fim)
                self._db.execute("COMMIT")
            except sqlite3.IntegrityError:
                self._db.execute("ROLLBACK")
                return {"ok": False, "motivo": "ocupado"}
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return {"ok": True, "horario": self._um(id), "antes": dict(atual)}

    def cancelar(self, id: int, telefone: str) -> dict:
        with self._trava:
            self._db.execute("BEGIN IMMEDIATE")
            atual = self._db.execute("SELECT * FROM horarios WHERE id = ? AND telefone = ?", (id, telefone)).fetchone()
            if not atual:
                self._db.execute("ROLLBACK")
                return {"ok": False, "motivo": "nao_achei"}
            self._db.execute("DELETE FROM vagas WHERE horario = ?", (id,))
            self._db.execute("DELETE FROM horarios WHERE id = ?", (id,))
            self._db.execute("COMMIT")
        return {"ok": True, "horario": dict(atual)}

    def _ocupar(self, id: int, dia: str, inicio: int, fim: int) -> None:
        self._db.executemany("INSERT INTO vagas (dia, minuto, horario) VALUES (?, ?, ?)",
                             [(dia, m, id) for m in range(inicio, fim, self.grade)])

    def _um(self, id: int) -> dict:
        return dict(self._db.execute("SELECT * FROM horarios WHERE id = ?", (id,)).fetchone())
