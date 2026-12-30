import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "provas"))
sys.path.insert(0, str(RAIZ / "testes"))

from secretaria.agenda import Agenda  # noqa: E402
from secretaria.atendente import Atendente  # noqa: E402
from secretaria.ouvido import ouvir  # noqa: E402

QUARTA = "2027-01-06"            # o "hoje" dos testes: quarta-feira
AGORA = (QUARTA, 10 * 60)        # dez da manhã
EU = "+5527999990001"


@pytest.fixture
def negocio():
    return json.loads((RAIZ / "dados" / "barbearia.json").read_text("utf-8"))


@pytest.fixture
def agenda(negocio):
    return Agenda(negocio)


class Conversa:
    """Uma ligação direto no atendente, sem servidor: cada fala passa pelo ouvido e devolve o que a secretária disse."""

    def __init__(self, negocio, agenda, telefone=EU, agora=AGORA):
        self.negocio, self.agenda, self.agora = negocio, agenda, agora
        self.atendente = Atendente(negocio, agenda, telefone)
        self.eventos = []
        self.fim = None
        self.ultima = " ".join(self.atendente.abrir(agora).falas)

    def diz(self, texto):
        ficha = ouvir(texto, self.agora[0], self.negocio["servicos"], self.atendente.esperando)
        return self._guarda(self.atendente.receber(ficha, self.agora))

    def tecla(self, digito):
        return self._guarda(self.atendente.tecla(digito, self.agora))

    def _guarda(self, r):
        self.eventos += [e["tipo"] for e in r.eventos]
        self.fim = r.fim or self.fim
        self.ultima = " ".join(r.falas)
        return self.ultima


@pytest.fixture
def conversa(negocio, agenda):
    def nova(**opcoes):
        return Conversa(negocio, agenda, **opcoes)
    return nova
