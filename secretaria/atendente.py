"""O atendente: conduz a ligação. Pergunta o que falta, oferece horário, lê de volta e só grava depois do sim.

Ele recebe fichas (do ouvido, das teclas ou de um modelo de linguagem) e devolve falas.
Nunca escreve na agenda por conta própria: toda gravação sai de `_efetivar`, que só é chamado
depois de um sim dado com a leitura inteira ouvida. E esse sim não pode vir de um modelo.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import calendario as cal
from . import fala
from .agenda import Agenda, Agora
from .ouvido import Ficha, limpar

INFORMACOES = ("preco", "funcionamento", "endereco", "meu_horario")
INTENCOES = INFORMACOES + ("marcar", "remarcar", "cancelar", "pessoa", "despedida", "repetir")


@dataclass
class Resposta:
    falas: list[str] = field(default_factory=list)
    eventos: list[dict] = field(default_factory=list)
    fim: str | None = None            # "tchau" ou "pessoa"


class Atendente:
    def __init__(self, negocio: dict, agenda: Agenda, telefone: str = ""):
        self.negocio, self.agenda, self.telefone = negocio, agenda, telefone
        self.servicos = {s["id"]: s for s in negocio["servicos"]}
        self.quem: str = negocio["quem"]
        self.agora: Agora = ("", 0)
        self.nome: str | None = None
        self.esperando: str | None = None     # servico, dia, hora, nome, confirmar, mudar, mais, quer_marcar
        self.tropecos = 0
        self.ultimas: list[str] = []
        self.gravado: dict | None = None      # o último horário marcado ou remarcado nesta ligação
        self.ouviu_tudo = True
        self.chave_da_leitura = ""
        self._serviu = True
        self._informou: str | None = None
        self._quase_sim = False               # veio um sim com mais coisa na frase: não vale como sim
        self._pediu_tempo = False             # "vou pensar", "espera"
        self._zerar()

    def _zerar(self) -> None:
        self.fluxo: str | None = None         # marcar ou remarcar
        self.servico: str | None = None
        self.dia: str | None = None
        self.hora: int | None = None
        self.periodo: str | None = None
        self.desde: int | None = None
        self.ate: int | None = None
        self.alvo: dict | None = None         # o horário que vai ser remarcado ou cancelado
        self.ofertas: list[int] = []
        self.proposta: str | None = None      # marcar, remarcar ou cancelar: o que está esperando o sim
        self._relativo: str | None = None     # acabou de pedir "mais cedo" ou "mais tarde"

    def estado(self) -> dict:
        return {"fluxo": self.fluxo, "servico": self.servico, "dia": self.dia, "hora": self.hora,
                "nome": self.nome, "esperando": self.esperando, "proposta": self.proposta}

    # ------------------------------------------------------------------ entradas

    def abrir(self, agora: Agora) -> Resposta:
        self.agora = agora
        return self._guardar(Resposta([
            self.negocio["nome"] + ", " + fala.cumprimento(agora[1]) + ".",
            "Aqui é a secretária eletrônica. Eu marco, remarco e cancelo horário.",
            "O que você precisa?"]))

    def tecla(self, digito: str, agora: Agora) -> Resposta:
        """Zero chama uma pessoa. Um é sim, dois é não."""
        ficha = {"0": Ficha(intencao="pessoa"), "1": Ficha(sim=True), "2": Ficha(sim=False)}.get(digito, Ficha())
        return self.receber(ficha, agora)

    def interrompeu(self, ouvido: str) -> None:
        """A pessoa falou por cima. Se cortou a leitura antes da hora, o sim que vier não vale."""
        if self.esperando == "confirmar" and limpar(self.chave_da_leitura) not in limpar(ouvido):
            self.ouviu_tudo = False

    def receber(self, f: Ficha, agora: Agora, de_modelo: bool = False) -> Resposta:
        """Uma fala de quem ligou, já em ficha. `de_modelo` avisa que a ficha veio de um modelo de linguagem."""
        self.agora = agora
        f = self._sanear(f)
        if de_modelo and self.esperando == "confirmar":
            # O sim que grava tem que ter sido ouvido pelas regras ou apertado no teclado.
            # Um modelo pode corrigir dia, hora ou serviço, e a leitura recomeça. Confirmar, não.
            f.sim = None if f.sim is True else f.sim
            f.intencao = None if f.intencao in ("cancelar", "marcar") else f.intencao
        # "Sim, mas...": veio mais coisa na frase e o ouvido não entendeu, ou veio um pedido solto ("depois do almoço?").
        # Na dúvida, não é sim: os dados da fala ainda valem, o sim não.
        self._quase_sim = self.esperando == "confirmar" and f.sim is True and (
            bool(f.sobra) or (f.periodo is not None and f.hora is None) or f.desde is not None or f.ate is not None
            or f.ordinal is not None)
        if self._quase_sim:
            f.sim = None
        r = Resposta()
        if f.intencao == "pessoa":
            return self._passar(r, "Vou passar para o " + self.quem + ". Um instante.")
        if f.intencao == "repetir" and not replace(f, campo=None).tem_dado:      # "pode repetir a hora?" também é repetir
            r.falas = list(self.ultimas) or ["Pode falar."]
            return r
        self._pediu_tempo = f.duvida
        self._serviu = f.entendeu
        if f.entendeu:
            self._decidir(f, r)
        else:
            self._tropeco(r, "Não peguei tudo." if self._quase_sim else None)
        if self._serviu:
            self.tropecos = 0
        return self._guardar(r)

    def _sanear(self, f: Ficha) -> Ficha:
        """A ficha pode vir de um modelo de linguagem. O que não tem cara de dado válido é jogado fora."""
        def inteiro(v, minimo, maximo):
            return v if isinstance(v, int) and not isinstance(v, bool) and minimo <= v <= maximo else None

        def texto(v):
            return v if isinstance(v, str) else None

        dia = texto(f.dia)
        if dia is not None:
            pedacos = dia.split("-")
            valido = len(dia) == 10 and len(pedacos) == 3 and all(x.isdigit() for x in pedacos)
            dia = dia if valido and cal.montar(int(pedacos[0]), int(pedacos[1]), int(pedacos[2])) == dia else None
        nome = " ".join(texto(f.nome).split())[:60] if texto(f.nome) else None
        return Ficha(
            intencao=f.intencao if f.intencao in INTENCOES else None,
            sim=f.sim if isinstance(f.sim, bool) else None,
            servico=f.servico if texto(f.servico) in self.servicos else None,
            dia=dia, hora=inteiro(f.hora, 0, 1439),
            periodo=f.periodo if f.periodo in ("manha", "tarde", "noite") else None,
            desde=inteiro(f.desde, 0, 1439), ate=inteiro(f.ate, 0, 1439), ordinal=inteiro(f.ordinal, -1, 9),
            campo=f.campo if f.campo in ("dia", "hora", "servico", "nome") else None,
            nome=nome or None, saudou=f.saudou is True,
            relativo=f.relativo if f.relativo in ("cedo", "tarde") else None, junto=f.junto is True, duvida=f.duvida is True,
            sobra=[x for x in f.sobra if isinstance(x, str)][:20] if isinstance(f.sobra, list) else [])

    # ------------------------------------------------------------------ a decisão de cada fala

    def _decidir(self, f: Ficha, r: Resposta) -> None:
        e = self.esperando
        if f.intencao in INFORMACOES:
            self._informar(f, r)
            return self._retomar(r)
        if e == "confirmar":
            return self._na_confirmacao(f, r)
        if e == "mudar":
            return self._no_mudar(f, r)
        if f.intencao == "cancelar":
            if self.fluxo:
                return self._desistir(r)
            return self._propor_cancelar(r, f)
        if f.intencao == "remarcar":
            if self.fluxo:
                return self._no_mudar(f, r)
            return self._comecar_remarcar(f, r)
        if f.intencao == "despedida" and not f.tem_dado:
            return self._tchau(r)
        if e in ("mais", "quer_marcar") and f.sim is False and not f.tem_dado and f.intencao is None:
            return self._tchau(r)
        if e == "quer_marcar" and f.sim is True and not f.tem_dado:
            self.fluxo = "marcar"
            return self._andar(r)
        if f.intencao == "marcar" or self.fluxo or f.servico or f.dia or f.hora is not None \
                or f.periodo or f.desde is not None or f.ate is not None:
            if not self.fluxo:
                self.fluxo = "marcar"
            if not self._absorver(f) and f.intencao is None and not self._respondeu(f, e):
                return self._solto(f, r)
            return self._andar(r)
        if e == "mais" and f.sim is True:
            r.falas.append("Pode falar.")
            self.esperando = None
            return
        return self._solto(f, r)

    def _respondeu(self, f: Ficha, e: str | None) -> bool:
        """Dentro de um fluxo, a fala trouxe alguma coisa que serve para a pergunta que estava no ar?"""
        return bool(f.servico or f.dia or f.hora is not None or f.periodo or f.desde is not None
                    or f.ate is not None or (e == "nome" and f.nome))

    def _solto(self, f: Ficha, r: Resposta) -> None:
        """Um sim, um não ou um oi que não responde à pergunta que estava no ar."""
        e = self.esperando
        if e == "hora" and f.campo == "dia":               # "pode ser outro dia?", no meio das ofertas
            self.dia, self.hora, self.ofertas = None, None, []
            self._andar(r)
        elif e == "hora" and f.sim is True and len(self.ofertas) > 1 and f.campo != "hora":
            self._tropeco(r, "Qual deles: " + fala.lista_de_horas(self.ofertas, " ou ") + "?")
        elif e == "hora" and (f.sim is False or f.campo == "hora"):
            self.ofertas = []
            r.falas.append("Tudo bem. Que horas fica melhor para você?")
        elif e in ("servico", "dia", "hora", "nome"):
            self._tropeco(r)
        else:
            if f.nome:
                self.nome = f.nome
            self.esperando = None
            r.falas.append(("Oi! " if f.saudou else "") + "Você quer marcar, remarcar ou cancelar um horário?")

    # ------------------------------------------------------------------ informações

    def _informar(self, f: Ficha, r: Resposta) -> None:
        hoje = self.agora[0]
        self._informou = f.intencao
        if f.intencao == "preco":
            if f.servico or self.servico:
                s = self.servicos[f.servico or self.servico]
                r.falas.append(fala.maiuscula(s["artigo"]) + " " + s["nome"] + " custa " + fala.preco(s["preco"]) + ".")
            else:
                todos = self.negocio["servicos"]
                itens = [s["artigo"] + " " + s["nome"] + (" custa " if s is todos[0] else " ") + fala.preco(s["preco"])
                         for s in todos]
                r.falas.append(fala.maiuscula(fala.juntar(itens)) + ".")
        elif f.intencao == "funcionamento":
            if f.dia:
                aberto = self.agenda.aberto(f.dia)
                quando = self._quando(f.dia)
                if aberto:
                    r.falas.append(quando + " o " + self.quem + " atende " + fala.das_as(aberto[0], aberto[1]) + ".")
                else:
                    r.falas.append(quando + " a barbearia não abre.")
            else:
                r.falas.append(fala.funcionamento(self.negocio))
        elif f.intencao == "endereco":
            r.falas.append("A " + self.negocio["nome"] + " fica " + self.negocio["endereco_falado"] + ".")
        else:
            meus = self.agenda.do_telefone(self.telefone, self.agora)
            if not meus:
                if self.esperando != "confirmar":     # no meio da leitura, "que horas ficou?" só pede para ler de novo
                    r.falas.append("Não achei horário marcado neste número.")
            else:
                marcado = " marcada para " if self.servicos[meus[0]["servico"]]["artigo"] == "a" else " marcado para "
                r.falas.append("Você tem " + self._servico_dia_hora(meus[0], marcado) + ".")
                if len(meus) > 1:
                    r.falas.append("E tem mais " + fala.numero(len(meus) - 1) + " depois desse.")

    def _retomar(self, r: Resposta) -> None:
        """Depois de responder uma pergunta, volta para o que estava fazendo."""
        if self.proposta == "cancelar":
            return self._propor_cancelar(r)
        if self.esperando == "mudar":
            r.falas.append("Quer mudar o dia, a hora ou o serviço?")
        elif self.fluxo:
            self._andar(r)
        elif self.gravado or self.esperando == "mais" or self._informou == "meu_horario":
            r.falas.append("Posso ajudar em mais alguma coisa?")
            self.esperando = "mais"
        else:
            r.falas.append("Quer marcar um horário?")
            self.esperando = "quer_marcar"

    # ------------------------------------------------------------------ marcar e remarcar

    def _absorver(self, f: Ficha) -> bool:
        """Guarda o que a fala trouxe. Devolve se mudou serviço, dia, hora ou nome."""
        mudou = False
        if f.servico and f.servico != self.servico and self.fluxo != "remarcar":
            if not (f.junto and self.servico):
                self.servico, mudou = f.servico, True
            elif {f.servico, self.servico} == {"corte", "barba"} and "completo" in self.servicos:
                self.servico, mudou = "completo", True      # "a barba também": soma com o corte que já estava pedido
        if f.dia and f.dia != self.dia:
            self.dia, self.ofertas, mudou = f.dia, [], True
        base = None                         # "tem mais tarde?": mais tarde do que a hora que estava na conversa
        if f.relativo and f.hora is None:
            base = self.hora if self.hora is not None else (
                (max if f.relativo == "tarde" else min)(self.ofertas) if self.ofertas else None)
        if base is not None:
            grade = self.negocio["grade_min"]
            self.periodo = None
            self.desde, self.ate = (base + grade, None) if f.relativo == "tarde" else (None, base - grade)
            self.hora, self.ofertas, self._relativo, mudou = None, [], f.relativo, True
        elif f.periodo and f.hora is None:
            self.periodo = f.periodo
            if self.hora is not None and not self._cabe(self.hora):
                self.hora, mudou = None, True
        if f.desde is not None:
            self.desde = f.desde
        if f.ate is not None:
            self.ate = f.ate
        if (f.desde is not None or f.ate is not None) and f.hora is None and self.hora is not None \
                and not self._cabe(self.hora):
            self.hora, mudou = None, True
        if f.hora is not None and f.hora != self.hora:
            self.hora, mudou = f.hora, True
        if self.esperando == "hora" and self.hora is None and self.ofertas and f.hora is None:
            if f.ordinal is not None:
                i = f.ordinal - 1 if f.ordinal > 0 else len(self.ofertas) - 1
                if 0 <= i < len(self.ofertas):
                    self.hora, mudou = self.ofertas[i], True
            elif f.sim is True and len(self.ofertas) == 1:
                self.hora, mudou = self.ofertas[0], True
        if f.nome and f.nome != self.nome:
            self.nome, mudou = f.nome, True
        return mudou

    def _cabe(self, hora: int) -> bool:
        if self.periodo == "manha" and hora >= 12 * 60:
            return False
        if self.periodo == "tarde" and hora < 12 * 60:
            return False
        if self.periodo == "noite" and hora < 18 * 60:
            return False
        if self.desde is not None and hora < self.desde:
            return False
        if self.ate is not None and hora > self.ate:
            return False
        return True

    def _andar(self, r: Resposta) -> None:
        """O próximo passo do fluxo: perguntar o que falta, oferecer horário ou ler de volta."""
        agenda, agora, hoje = self.agenda, self.agora, self.agora[0]
        ignorar = self.alvo["id"] if self.alvo else None
        self.proposta = None
        if not self.servico:
            return self._perguntar(r, "servico", "Qual serviço: " + self._lista_de_servicos() + "?")
        if not self.dia:
            return self._perguntar(r, "dia", "Para que dia você quer passar?" if self.fluxo == "remarcar" else "Para que dia?")
        motivo = agenda.conferir_dia(self.dia, agora)
        if motivo:
            texto = {"passado": "Esse dia já passou.",
                     "longe": "Eu só marco até " + fala.numero(self.negocio["horizonte_dias"]) + " dias para a frente.",
                     "fechado": self._quando(self.dia) + (" é feriado, e" if agenda.feriado(self.dia) else "")
                     + " a barbearia não abre."}[motivo]
            self.dia = self.hora = None
            return self._perguntar(r, "dia", texto, "Que outro dia fica bom?")
        livres = agenda.livres(self.dia, self.servico, agora, ignorar)
        if not livres:
            outro = agenda.proximo_dia_com_vaga(self.dia, self.servico, agora, ignorar)
            if not outro:
                self._passar(r, "Não tenho vaga nos próximos dias. Vou passar para o " + self.quem + ".")
                return
            r.falas.append(fala.maiuscula(fala.dia(self.dia, hoje)) + " não tem mais vaga para "
                           + self.servicos[self.servico]["nome"] + ".")
            self.dia, self.hora = outro, None
            livres = agenda.livres(self.dia, self.servico, agora, ignorar)
        if self.hora is None:
            return self._oferecer(r, livres)
        motivo = agenda.conferir(self.dia, self.hora, self.servico, agora, ignorar)
        if motivo:
            return self._recusar_hora(r, motivo, livres)
        if self.fluxo == "marcar" and not self.nome:
            self.nome = agenda.nome_do_telefone(self.telefone)
            if not self.nome:
                return self._perguntar(r, "nome", "Em nome de quem?")
        self._ler(r)

    def _perguntar(self, r: Resposta, o_que: str, *falas: str) -> None:
        r.falas.extend(falas)
        self.esperando = o_que

    def _oferecer(self, r: Resposta, livres: list[int]) -> None:
        hoje = self.agora[0]
        cabem = [h for h in livres if self._cabe(h)]
        relativo, self._relativo = self._relativo, None
        if not cabem:
            if relativo:
                r.falas.append(("Mais tarde" if relativo == "tarde" else "Mais cedo") + " que isso não tenho vaga.")
            elif self.periodo == "noite":
                r.falas.append("À noite a barbearia não abre.")
            else:
                r.falas.append("Nesse horário não tenho vaga " + fala.dia(self.dia, hoje, True) + ".")
            self.periodo = self.desde = self.ate = relativo = None
            cabem = livres
        # quem pediu mais tarde ou mais cedo quer os horários mais perto do que estava na conversa
        self.ofertas = cabem[:3] if relativo == "tarde" else cabem[-3:] if relativo == "cedo" else self._tres(cabem)
        quando = fala.maiuscula(fala.dia(self.dia, hoje))
        if len(self.ofertas) == 1:
            r.falas.append(quando + ", só tenho " + fala.as_hora(self.ofertas[0]) + ". Serve?")
        else:
            r.falas.append(quando + ", tenho " + fala.lista_de_horas(self.ofertas) + ". Qual fica melhor?")
        self.esperando = "hora"

    @staticmethod
    def _tres(horas: list[int]) -> list[int]:
        """Até três horários para oferecer: um cedo, um no meio e um tarde."""
        if len(horas) <= 3:
            return list(horas)
        manha = [h for h in horas if h < 12 * 60]
        tarde = [h for h in horas if h >= 12 * 60]
        if manha and tarde:
            terceiro = tarde[-1] if len(tarde) > 1 else manha[-1]
            return sorted({manha[0], tarde[0], terceiro})
        return [horas[0], horas[len(horas) // 2], horas[-1]]

    def _recusar_hora(self, r: Resposta, motivo: str, livres: list[int]) -> None:
        hoje, pedida = self.agora[0], self.hora
        self.hora = None
        self.esperando = "hora"
        if motivo == "expediente":
            aberto = self.agenda.aberto(self.dia)
            r.falas.append("Nesse horário a barbearia está fechada.")
            r.falas.append(self._quando(self.dia) + " o " + self.quem + " atende "
                           + fala.das_as(aberto[0], aberto[1]) + ". Que horas fica bom?")
            self.ofertas = []
            return
        if motivo == "grade":
            grade = self.negocio["grade_min"]
            perto = [h for h in (pedida // grade * grade, pedida // grade * grade + grade) if h in livres]
            r.falas.append("Eu marco de meia em meia hora." if grade == 30 else "Eu só marco em hora cheia.")
        else:
            perto = []
            r.falas.append("Esse horário já passou." if motivo == "passado"
                           else fala.maiuscula(fala.as_hora(pedida)) + " não tenho vaga.")
        if not perto:
            antes = [h for h in livres if h < pedida]
            depois = [h for h in livres if h > pedida]
            perto = antes[-1:] + depois[:1]
        self.ofertas = perto
        if len(perto) == 1:
            r.falas.append("Tenho " + fala.as_hora(perto[0]) + ". Serve?")
        else:
            r.falas.append("Tenho " + fala.lista_de_horas(perto, " ou ") + ". Serve algum?")

    def _ler(self, r: Resposta, curto: bool = False) -> None:
        """A leitura de volta. Depois dela, só um sim grava."""
        hoje = self.agora[0]
        s = self.servicos[self.servico]
        quando = fala.dia(self.dia, hoje) + ", " + fala.as_hora(self.hora)
        if curto and self.fluxo == "remarcar":
            r.falas.append("Só para garantir: " + self._seu(s) + " sai de " + fala.dia(self.alvo["dia"], hoje) + ", "
                           + fala.as_hora(self.alvo["inicio"]) + ", e vai para " + quando + ".")
        elif curto:
            r.falas.append("Só para garantir: " + s["nome"] + ", " + quando + ".")
        elif self.fluxo == "remarcar":
            r.falas.append("Então eu passo " + self._seu(s) + " de " + fala.dia(self.alvo["dia"], hoje) + ", "
                           + fala.as_hora(self.alvo["inicio"]) + ", para " + quando + ".")
        else:
            r.falas.append("Então fica assim: " + s["nome"] + ", " + quando + ", no nome de " + self.nome + ".")
        r.falas.append("Posso confirmar?")
        self.proposta, self.esperando = self.fluxo, "confirmar"
        self.ouviu_tudo, self.chave_da_leitura = True, fala.hora(self.hora)

    def _comecar_remarcar(self, f: Ficha, r: Resposta) -> None:
        meus = self.agenda.do_telefone(self.telefone, self.agora)
        if not meus:
            r.falas.append("Não achei horário marcado neste número. Quer marcar um?")
            self.esperando = "quer_marcar"
            return
        self._zerar()
        self.fluxo, self.alvo = "remarcar", meus[0]
        self.servico, self.nome = meus[0]["servico"], meus[0]["nome"]
        r.falas.append("Achei o seu horário: " + self._servico_dia_hora(meus[0]) + ".")
        if f.dia == meus[0]["dia"] and f.hora in (None, meus[0]["inicio"]):
            f.dia = f.hora = None             # "meu horário de sexta" fala do horário antigo, não do novo
        self._absorver(f)
        self._andar(r)

    # ------------------------------------------------------------------ cancelar

    def _propor_cancelar(self, r: Resposta, f: Ficha | None = None) -> None:
        meus = [self.alvo] if self.proposta == "cancelar" and self.alvo else self.agenda.do_telefone(self.telefone, self.agora)
        if f and len(meus) > 1:               # "quero cancelar o de sábado": entre os horários do telefone, o que bate
            meus = [h for h in meus if self._e_esse(h, f)] or meus
        if not meus:
            r.falas.append("Não achei horário marcado neste número.")
            r.falas.append("Posso ajudar em mais alguma coisa?")
            self.esperando = "mais"
            return
        self._zerar()
        self.alvo, self.proposta, self.esperando = meus[0], "cancelar", "confirmar"
        r.falas.append("Achei o seu horário: " + self._servico_dia_hora(meus[0]) + ".")
        r.falas.append("Posso cancelar?")
        self.ouviu_tudo, self.chave_da_leitura = True, fala.hora(meus[0]["inicio"])

    # ------------------------------------------------------------------ a confirmação

    def _na_confirmacao(self, f: Ficha, r: Resposta) -> None:
        if f.intencao == "despedida" and f.sim is not True and not f.tem_dado:
            return self._tchau(r)
        quase = "Não peguei tudo." if self._quase_sim else None
        if self.proposta == "cancelar":
            if f.intencao == "remarcar":
                self.proposta = None
                return self._comecar_remarcar(f, r)
            if f.sim is False:
                self._zerar()
                r.falas.append("Tudo bem, continua marcado.")
                r.falas.append("Posso ajudar em mais alguma coisa?")
                self.esperando = "mais"
            elif not self._e_esse(self.alvo, f):      # "sim, o de sábado", e o horário lido era o de sexta
                outro = [h for h in self.agenda.do_telefone(self.telefone, self.agora)
                         if h["id"] != self.alvo["id"] and self._e_esse(h, f)]
                if len(outro) == 1:
                    self.alvo = outro[0]
                    r.falas.append("Achei o outro: " + self._servico_dia_hora(self.alvo) + ".")
                    r.falas.append("Posso cancelar?")
                    self.ouviu_tudo, self.chave_da_leitura = True, fala.hora(self.alvo["inicio"])
                else:
                    self._tropeco(r, "Só para garantir.")
            elif f.sim is True:
                self._se_ouviu(r)
            elif f.intencao == "cancelar":      # "cancela" ainda não é um sim: lê de novo e pergunta
                self._tropeco(r, "Só para garantir.")
            else:
                self._tropeco(r, quase)
            return
        if self._absorver(f):
            return self._andar(r)
        if f.intencao == "remarcar" or f.campo:
            return self._no_mudar(f, r)
        if f.sim is False or f.intencao == "cancelar":      # antes do sim: "pode cancelar" não confirma
            r.falas.append("Tudo bem, não " + ("mexi" if self.fluxo == "remarcar" else "marquei") + ".")
            r.falas.append("Quer mudar o dia, a hora ou o serviço?" if self.fluxo == "marcar" else "Quer outro dia ou outra hora?")
            self.esperando, self.proposta = "mudar", None
            return
        if f.sim is True:
            return self._se_ouviu(r)
        self._tropeco(r, quase)

    def _e_esse(self, h: dict, f: Ficha) -> bool:
        """A fala combina com este horário já marcado? Dia, hora ou serviço diferente, ou pedido de outra coisa, não combina."""
        do_periodo = {"manha": h["inicio"] < 12 * 60, "tarde": h["inicio"] >= 12 * 60, "noite": h["inicio"] >= 18 * 60}
        return (f.dia in (None, h["dia"]) and f.hora in (None, h["inicio"]) and f.servico in (None, h["servico"])
                and do_periodo.get(f.periodo, True) and f.relativo is None and f.campo is None and f.ordinal is None
                and f.desde is None and f.ate is None and f.intencao != "marcar")

    def _se_ouviu(self, r: Resposta) -> None:
        if self.ouviu_tudo:
            return self._efetivar(r)
        if self.proposta == "cancelar":
            r.falas.append("Só para garantir: é para cancelar " + self._servico_dia_hora(self.alvo) + ".")
            r.falas.append("Posso cancelar?")
            self.ouviu_tudo = True
        else:
            self._ler(r, curto=True)

    def _no_mudar(self, f: Ficha, r: Resposta) -> None:
        if f.intencao == "despedida" and not f.tem_dado:
            return self._tchau(r)
        if f.intencao == "cancelar" or (f.sim is False and not f.tem_dado):
            return self._desistir(r)
        if not self._absorver(f):
            if f.campo == "dia":
                self.dia = self.hora = None
            elif f.campo == "hora" or f.intencao == "remarcar":
                self.hora = None
            elif f.campo == "servico" and self.fluxo == "marcar":
                self.servico = None
            elif f.campo == "nome" and self.fluxo == "marcar":
                self.nome = None
                return self._perguntar(r, "nome", "Em nome de quem?")
            else:
                r.falas.append("O que você quer mudar: o dia, a hora ou o serviço?" if self.fluxo == "marcar"
                               else "Você quer outro dia ou outra hora?")
                self.esperando = "mudar"
                return
        self._andar(r)

    def _desistir(self, r: Resposta) -> None:
        self._zerar()
        r.falas.append("Tudo bem, não mexi em nada.")
        r.falas.append("Posso ajudar em mais alguma coisa?")
        self.esperando = "mais"

    # ------------------------------------------------------------------ a única parte que grava

    def _efetivar(self, r: Resposta) -> None:
        hoje = self.agora[0]
        if self.proposta == "cancelar":
            feito = self.agenda.cancelar(self.alvo["id"], self.telefone)
            if not feito["ok"]:
                r.falas.append("Não achei mais esse horário.")
            else:
                r.eventos.append({"tipo": "cancelou", "horario": feito["horario"]})
                r.falas.append("Cancelado.")
                if self.gravado and self.gravado["id"] == feito["horario"]["id"]:
                    self.gravado = None
        elif self.proposta == "remarcar":
            feito = self.agenda.remarcar(self.alvo["id"], self.telefone, self.dia, self.hora, self.agora)
            if not feito["ok"]:
                return self._falhou(r)
            r.eventos.append({"tipo": "remarcou", "horario": feito["horario"], "antes": feito["antes"]})
            r.falas.append("Remarcado! Ficou para " + fala.dia(self.dia, hoje) + ", " + fala.as_hora(self.hora) + ".")
            self.gravado = feito["horario"]
        else:
            feito = self.agenda.marcar(self.dia, self.hora, self.servico, self.nome, self.telefone, self.agora)
            if not feito["ok"]:
                return self._falhou(r)
            r.eventos.append({"tipo": "marcou", "horario": feito["horario"]})
            r.falas.append("Marcado! " + fala.maiuscula(self.servicos[self.servico]["nome"]) + " "
                           + fala.dia(self.dia, hoje, True) + ", " + fala.as_hora(self.hora) + ".")
            self.gravado = feito["horario"]
        self._zerar()
        r.falas.append("Posso ajudar em mais alguma coisa?")
        self.esperando = "mais"

    def _falhou(self, r: Resposta) -> None:
        """Entre a leitura e o sim, alguém pegou o horário. A agenda recusou; oferece outro."""
        r.falas.append("Esse horário acabou de ser ocupado.")
        self.hora, self.proposta = None, None
        self._andar(r)

    # ------------------------------------------------------------------ fim da ligação e tropeços

    def _tchau(self, r: Resposta) -> None:
        hoje = self.agora[0]
        if self.fluxo and not self.gravado:
            r.falas.append("Tudo bem, não marquei nada." if self.fluxo == "marcar" else "Tudo bem, não mexi em nada.")
        ate = "Até logo!"
        if self.gravado:
            longe = fala.dia(self.gravado["dia"], hoje)
            ate = "Até mais tarde!" if longe == "hoje" else "Até " + longe.split(",")[0] + "!"
        r.falas.append("A " + self.negocio["nome"] + " agradece a ligação. " + ate)
        r.fim = "tchau"

    def _passar(self, r: Resposta, texto: str) -> Resposta:
        r.falas.append(texto)
        r.fim = "pessoa"
        return r

    def _tropeco(self, r: Resposta, dica: str | None = None) -> None:
        """Não entendeu, ou a fala não servia para a pergunta. No terceiro seguido, passa para uma pessoa."""
        self._serviu = False
        self.tropecos += 1
        if self.tropecos >= 3:
            self._passar(r, "Vou passar para o " + self.quem + ", que ele resolve. Um instante.")
            return
        if not dica and self._pediu_tempo and self.esperando == "confirmar":
            dica = "Sem pressa."
        r.falas.append(dica or self._dica())
        if self.tropecos == 2:
            r.falas.append("Se preferir falar com o " + self.quem + ", aperte zero.")
        if self.esperando == "confirmar":       # o sim tem que vir logo depois da leitura: lê de novo
            if self.proposta == "cancelar":
                r.falas.append("É para cancelar " + self._servico_dia_hora(self.alvo) + ".")
                r.falas.append("Posso cancelar?")
                self.ouviu_tudo, self.chave_da_leitura = True, fala.hora(self.alvo["inicio"])
            else:
                self._ler(r, curto=True)

    def _dica(self) -> str:
        e = self.esperando
        if e == "servico":
            return "Não entendi o serviço. Pode ser " + self._lista_de_servicos() + "."
        if e == "dia":
            return "Não entendi o dia. Pode dizer, por exemplo, amanhã ou sexta-feira."
        if e == "hora":                                     # o exemplo é uma hora que ela acabou de oferecer
            return "Não entendi a hora. Pode dizer, por exemplo, " + (fala.hora(self.ofertas[0]) if self.ofertas else "três da tarde") + "."
        if e == "nome":
            return "Não entendi o nome. Pode repetir só o primeiro nome?"
        if e == "confirmar":
            return "Não entendi. Pode dizer sim ou não, ou apertar um para sim e dois para não."
        if e == "mudar":
            return "Não entendi. Quer mudar o dia, a hora ou o serviço?"
        return "Não entendi. Você quer marcar, remarcar ou cancelar um horário?"

    # ------------------------------------------------------------------ ajudas

    def _guardar(self, r: Resposta) -> Resposta:
        self.ultimas = list(r.falas)
        return r

    def _lista_de_servicos(self) -> str:
        return fala.juntar([s["nome"] for s in self.negocio["servicos"]], " ou ")

    def _quando(self, dia: str) -> str:
        """'Na sexta-feira, dia oito,' ou 'Hoje': o começo de uma frase sobre um dia."""
        texto = fala.maiuscula(fala.dia(dia, self.agora[0], True))
        return texto + ("," if "," in texto else "")

    def _seu(self, s: dict) -> str:
        return ("a sua " if s["artigo"] == "a" else "o seu ") + s["nome"]

    def _servico_dia_hora(self, h: dict, liga: str = ", ") -> str:
        return self.servicos[h["servico"]]["nome"] + liga + fala.dia(h["dia"], self.agora[0]) + ", " + fala.as_hora(h["inicio"])
