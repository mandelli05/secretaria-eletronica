"""O ouvido: lê a fala transcrita e preenche uma ficha. São regras, sem modelo nenhum.

A ficha diz o que a pessoa quer (intenção) e os dados que ela deu: serviço, dia, hora,
nome. O ouvido não decide nada e não olha a agenda. Quem conduz a conversa é o atendente.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import calendario as cal


def achar_dados() -> Path:
    aqui = Path(__file__).resolve().parent
    for pasta in (aqui / "dados", aqui.parent / "dados"):
        if (pasta / "lingua.json").exists():
            return pasta
    raise FileNotFoundError("não achei a pasta dados/")


LINGUA = json.loads((achar_dados() / "lingua.json").read_text("utf-8"))

_NUM = LINGUA["numeros"]
_DEZENAS = set(LINGUA["dezenas"])
_DIAS = LINGUA["dias"]
_MESES = LINGUA["meses"]
_SAUDACAO = re.compile(LINGUA["saudacao"])
_PERIODOS = [(nome, re.compile(padrao)) for nome, padrao in LINGUA["periodos"]]
_INTENCOES = [(nome, re.compile(padrao)) for nome, padrao in LINGUA["intencoes"]]
_SIM_FRASES = re.compile(LINGUA["sim_frases"])
_SIM = re.compile(LINGUA["sim"])
_NAO = re.compile(LINGUA["nao"])
_DUVIDA = re.compile(LINGUA["duvida"])
_NAO_NO_FIM = re.compile("(?:" + LINGUA["nao"] + ")$")
_ENCHE_SIM = set(LINGUA["sim_enchimento"])
_RELATIVO = re.compile(LINGUA["relativo"])
_RELATIVO_NAO = re.compile(LINGUA["relativo_nao"])
_JUNTO = re.compile(LINGUA["junto"])
_EM_VEZ = re.compile(LINGUA["em_vez"])
_NAO_E_HORA = LINGUA["nao_e_hora"]
_ORDINAIS = [(n, re.compile(padrao)) for n, padrao in LINGUA["ordinais"]]
_CAMPOS = [(nome, re.compile(padrao)) for nome, padrao in LINGUA["campos"]]
_SEM_SERVICO = re.compile(LINGUA["sem_servico"])
_SO_SERVICO = re.compile(LINGUA["so_servico"])
_NOME_MARCAS = LINGUA["nome_marcas"]
_NOME_ENCHIMENTO = set(LINGUA["nome_enchimento"]) | {
    "oi", "ola", "alo", "opa", "bom", "boa", "dia", "tarde", "noite", "tudo", "bem"}
_NOME_FIM = set(LINGUA["nome_fim"])
_NOME_PARTICULAS = set(LINGUA["nome_particulas"])

_PALAVRA = re.compile(r"[^\W_]+(?:[-'][^\W_]+)*")
_SO_LETRAS = re.compile(r"^[^\W\d_]+(?:[-'][^\W\d_]+)*$")
_MES = "|".join(_MESES)
_SEMANA = "|".join(_DIAS)
_PER = r"(manha|tarde|noite)"

# datas, na frase já com os números em algarismo
_D_DEPOIS = re.compile(r"\bdepois de amanha\b")
_D_AMANHA = re.compile(r"\bamanha\b")
_D_HOJE = re.compile(r"\bhoje\b")
_D_BARRA = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_D_MES = re.compile(r"\b(?:dia )?(\d{1,2}) de (" + _MES + r")\b")
_D_DIA = re.compile(r"\bdia (\d{1,2})\b")
_D_SEMANA = re.compile(r"\b(" + _SEMANA + r")s?(?: feiras?)?\b")
_D_DAQUI_DIAS = re.compile(r"\bdaqui a (\d{1,2}) dias?\b")
_D_DAQUI_SEMANAS = re.compile(r"\bdaqui a (\d{1,2}) semanas?\b")
_D_FIM_DE_SEMANA = re.compile(r"\b(?:fim|final) de semana\b")
_SEMANA_QUE_VEM = re.compile(r"\b(semana que vem|proxima semana|outra semana|semana seguinte)\b")

# limites ("depois das cinco", "até as três")
_L_DESDE = re.compile(r"\b(?:depois|a partir|apos)(?: so)? (?:das|de|da|do|as|a) (\d{1,2})(?::(\d{2}))?\b(?: e (meia)\b)?(?: (?:horas? )?(?:da|de) " + _PER + r"\b)?")
_L_ATE = re.compile(r"\b(?:antes|ate) (?:das|de|da|do|as|a) (\d{1,2})(?::(\d{2}))?\b(?: e (meia)\b)?(?: (?:horas? )?(?:da|de) " + _PER + r"\b)?")
_L_DESDE_MEIO_DIA = re.compile(r"\b(?:depois|a partir) do meio dia\b")
_L_ATE_MEIO_DIA = re.compile(r"\b(?:antes|ate) (?:do|o) meio dia\b")
_DAQUI_HORAS = re.compile(r"\bdaqui a (\d{1,2}|meia) horas?\b")

# horas: cada padrão devolve (hora, minuto, período)
_T_RELOGIO = re.compile(r"\b(\d{1,2}):(\d{2})\b(?: (?:horas? )?(?:da|de|a) " + _PER + r"\b)?")
_T_HORAS = re.compile(r"\b(\d{1,2}) horas?\b(?: e (meia|\d{1,2})\b)?(?: (?:da|de|a) " + _PER + r"\b)?")
_T_AS = re.compile(r"\b(?:as|pelas|umas|pras|por volta das|por volta de|em torno das) (\d{1,2})\b" + _NAO_E_HORA + r"(?: e (meia|\d{1,2})\b)?(?: (?:horas? )?(?:da|de|a) " + _PER + r"\b)?")
_T_A_UMA = re.compile(r"\ba (1)\b(?![:/]| dia| semana| mes| hora| pessoa| corte| barba| vez)(?: e (meia|\d{1,2})\b)?(?: (?:da|de) " + _PER + r"\b)?")
_T_PERIODO = re.compile(r"\b(\d{1,2})(?: e (meia|\d{1,2}))? (?:horas? )?(?:da|de) " + _PER + r"\b")
_T_E_MEIA = re.compile(r"\b(\d{1,2}) e (meia)\b")
_T_MEIO_DIA = re.compile(r"\bmeio dia\b(?: e (meia)\b)?")
_T_SOLTO = re.compile(r"\b(\d{1,2})\b" + _NAO_E_HORA)      # "dois horários" e "duas pessoas" não são hora
_AS_DUAS = re.compile(r"^(?:quero |pode ser |faz |vou querer )?(?:as duas|os dois)$")
_OS_DOIS = re.compile(r"\bos 2\b")

ESPERA_NUMERO_SOLTO = ("hora", "confirmar", "mudar")
_DEPOIS_DE_UMA = {"hora", "horas", "e", "da", "de", "semana", "semanas"}
_ANTES_DE_UMA = {"a", "as", "pela", "pelas", "da", "das", "ate"}


@dataclass
class Ficha:
    intencao: str | None = None   # marcar, remarcar, cancelar, meu_horario, preco, funcionamento, endereco, pessoa, despedida, repetir
    sim: bool | None = None
    servico: str | None = None
    dia: str | None = None        # AAAA-MM-DD
    hora: int | None = None       # minutos desde a meia-noite
    periodo: str | None = None    # manha, tarde, noite
    desde: int | None = None      # "depois das cinco"
    ate: int | None = None        # "até as três"
    ordinal: int | None = None    # "o primeiro", "o último" (-1)
    campo: str | None = None      # o que a pessoa quer mudar: dia, hora, servico, nome
    nome: str | None = None
    saudou: bool = False
    relativo: str | None = None   # "mais cedo" ou "mais tarde" do que o horário que estava na conversa: cedo, tarde
    junto: bool = False           # "a barba também", "junto": o serviço dito se soma ao que já estava pedido
    duvida: bool = False          # "vou pensar", "espera": a pessoa pediu tempo
    sobra: list[str] = field(default_factory=list)   # junto de um sim, as palavras que o ouvido não entendeu

    @property
    def tem_dado(self) -> bool:
        return any(v is not None for v in (self.servico, self.dia, self.hora, self.periodo, self.desde,
                                           self.ate, self.ordinal, self.campo, self.nome, self.relativo))

    @property
    def entendeu(self) -> bool:
        return self.intencao is not None or self.sim is not None or self.tem_dado or self.saudou

    def dados(self) -> dict:
        return asdict(self)


def sem_acento(texto: str) -> str:
    return re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", texto))


def limpar(texto: str, com_virgula: bool = False) -> str:
    """Minúsculas, sem acento, sem pontuação. Mantém 15:30 e 15/01 e, se pedido, as vírgulas."""
    t = sem_acento(texto.lower())
    if com_virgula:
        t = re.sub(r"[,;.!?]+", " , ", t)
    t = re.sub(r"(\d)\s*h\s*(\d{2})\b", r"\1:\2", t)       # 15h30
    t = re.sub(r"(\d)\s*(?:hrs|hs|h)\b", r"\1:00", t)      # 15h
    t = re.sub(r"(\d):(\d)", "\\1\u00a7\\2", t)
    t = re.sub(r"(\d)/(\d)", "\\1\u00a6\\2", t)
    t = re.sub(r"[^a-z0-9\u00a7\u00a6, ]+" if com_virgula else r"[^a-z0-9\u00a7\u00a6 ]+", " ", t)
    t = t.replace("\u00a7", ":").replace("\u00a6", "/")
    return re.sub(r" +", " ", t).strip()


def _em_algarismos(palavras: list[str]) -> list[str]:
    """'vinte e cinco' vira '25', 'tres' vira '3', 'dia primeiro' vira 'dia 1'."""
    saida: list[str] = []
    i = 0
    while i < len(palavras):
        p = palavras[i]
        if (p in _DEZENAS and i + 2 < len(palavras) and palavras[i + 1] == "e"
                and 1 <= _NUM.get(palavras[i + 2], 0) <= 9):
            saida.append(str(_NUM[p] + _NUM[palavras[i + 2]]))
            i += 3
        elif p == "primeiro" and ((saida and saida[-1] == "dia") or (
                i + 2 < len(palavras) and palavras[i + 1] == "de" and palavras[i + 2] in _MESES)):
            saida.append("1")
            i += 1
        elif p in ("um", "uma"):
            # "uma coisa" e "qualquer um" não são uma hora. Só vira 1 com cara de hora ou de data por perto.
            antes = saida[-1] if saida else ""
            depois = palavras[i + 1] if i + 1 < len(palavras) else None
            vale = antes == "dia" if p == "um" else (depois is None or depois in _DEPOIS_DE_UMA or antes in _ANTES_DE_UMA)
            saida.append("1" if vale else p)
            i += 1
        elif p in _NUM:
            saida.append(str(_NUM[p]))
            i += 1
        else:
            saida.append(p)
            i += 1
    return saida


def _sem_sobrepor(achados: list[tuple]) -> list[tuple]:
    """Entre trechos que se sobrepõem fica o mais comprido. Devolve na ordem da frase."""
    aceitos: list[tuple] = []
    for a in sorted(achados, key=lambda x: (-(x[1] - x[0]), x[0])):
        if all(a[1] <= b[0] or a[0] >= b[1] for b in aceitos):
            aceitos.append(a)
    return sorted(aceitos, key=lambda x: x[0])


def _apagar(frase: str, trechos: list[tuple]) -> str:
    letras = list(frase)
    for ini, fim, *_ in trechos:
        for i in range(ini, fim):
            if letras[i] != " ":
                letras[i] = "x"
    return "".join(letras)


def _datas(n: str, hoje: str) -> list[tuple]:
    achados: list[tuple] = []
    for m in _D_DEPOIS.finditer(n):
        achados.append((m.start(), m.end(), cal.somar(hoje, 2)))
    for m in _D_AMANHA.finditer(n):
        achados.append((m.start(), m.end(), cal.somar(hoje, 1)))
    for m in _D_HOJE.finditer(n):
        achados.append((m.start(), m.end(), hoje))
    for m in _D_BARRA.finditer(n):
        ano = int(m.group(3)) if m.group(3) else None
        if ano is not None and ano < 100:
            ano += 2000
        d = cal.dia_e_mes(hoje, int(m.group(1)), int(m.group(2)), ano)
        if d:
            achados.append((m.start(), m.end(), d))
    for m in _D_MES.finditer(n):
        d = cal.dia_e_mes(hoje, int(m.group(1)), _MESES[m.group(2)], None)
        if d:
            achados.append((m.start(), m.end(), d))
    for m in _D_DIA.finditer(n):
        d = cal.proximo_dia_do_mes(hoje, int(m.group(1)))
        if d:
            achados.append((m.start(), m.end(), d))
    que_vem = _SEMANA_QUE_VEM.search(n) is not None
    for m in _D_SEMANA.finditer(n):
        achados.append((m.start(), m.end(), cal.proxima_semana(hoje, _DIAS[m.group(1)], que_vem)))
    for m in _D_DAQUI_DIAS.finditer(n):
        achados.append((m.start(), m.end(), cal.somar(hoje, int(m.group(1)))))
    for m in _D_DAQUI_SEMANAS.finditer(n):
        achados.append((m.start(), m.end(), cal.somar(hoje, 7 * int(m.group(1)))))
    for m in _D_FIM_DE_SEMANA.finditer(n):
        achados.append((m.start(), m.end(), cal.proxima_semana(hoje, 6, False)))
    return _sem_sobrepor(achados)


def _minutos(h: str, mi: str | None, periodo: str | None) -> int | None:
    hora = int(h)
    minuto = 0 if mi is None else 30 if mi == "meia" else int(mi)
    if hora > 23 or minuto > 59:
        return None
    if periodo in ("tarde", "noite"):
        if hora < 12:
            hora += 12
    elif periodo is None and 1 <= hora <= 7:
        hora += 12   # "às três" numa barbearia é três da tarde
    return hora * 60 + minuto


def _horas(n: str, periodo: str | None, numero_solto: bool) -> list[tuple]:
    achados: list[tuple] = []

    def junta(m, h, mi, per):
        valor = _minutos(h, mi, per or periodo)
        if valor is not None:
            achados.append((m.start(), m.end(), valor))

    for m in _T_RELOGIO.finditer(n):
        junta(m, m.group(1), m.group(2), m.group(3))
    for m in _T_HORAS.finditer(n):
        junta(m, m.group(1), m.group(2), m.group(3))
    for m in _T_AS.finditer(n):
        junta(m, m.group(1), m.group(2), m.group(3))
    for m in _T_A_UMA.finditer(n):
        junta(m, m.group(1), m.group(2), m.group(3))
    for m in _T_PERIODO.finditer(n):
        junta(m, m.group(1), m.group(2), m.group(3))
    for m in _T_E_MEIA.finditer(n):
        junta(m, m.group(1), m.group(2), None)
    for m in _T_MEIO_DIA.finditer(n):
        achados.append((m.start(), m.end(), 12 * 60 + (30 if m.group(1) else 0)))
    if numero_solto:
        for m in _T_SOLTO.finditer(n):
            junta(m, m.group(1), None, None)
    return _sem_sobrepor(achados)


def _limites(n: str, periodo: str | None) -> tuple[int | None, int | None, list[tuple]]:
    desde = ate = None
    trechos: list[tuple] = []
    for m in _L_DESDE.finditer(n):
        valor = _minutos(m.group(1), m.group(2) or m.group(3), m.group(4) or periodo)
        if valor is not None:
            desde = valor
            trechos.append((m.start(), m.end()))
    for m in _L_ATE.finditer(n):
        valor = _minutos(m.group(1), m.group(2) or m.group(3), m.group(4) or periodo)
        if valor is not None:
            ate = valor
            trechos.append((m.start(), m.end()))
    for m in _L_DESDE_MEIO_DIA.finditer(n):
        desde = 12 * 60
        trechos.append((m.start(), m.end()))
    for m in _L_ATE_MEIO_DIA.finditer(n):
        ate = 12 * 60
        trechos.append((m.start(), m.end()))
    for m in _DAQUI_HORAS.finditer(n):
        trechos.append((m.start(), m.end()))
    return desde, ate, trechos


def _sim_ou_nao(s: str) -> bool | None:
    """Vale a primeira palavra de sim ou de não. Na dúvida, não é sim.

    Um sim só conta no começo da fala ou em fala curta: "deixa eu ver se está certo" não confirma nada.
    Um não depois do sim desfaz o sim: no fim da fala ele nega ("pode não", "tá bom não"); no meio, fica a dúvida.
    """
    polar = _SIM_FRASES.sub("sim", s)
    m_sim, m_nao = _SIM.search(polar), _NAO.search(polar)
    if m_nao and (not m_sim or m_nao.start() < m_sim.start()):
        return False
    if not m_sim or _DUVIDA.search(polar):
        return None
    if m_nao:
        return False if _NAO_NO_FIM.search(polar) else None
    palavras = polar.split(" ")
    antes = len(polar[:m_sim.start()].split(" ")) - 1
    return True if antes <= 2 or len(palavras) <= 5 else None


def _relativo(s: str) -> str | None:
    """"Tem mais tarde?", "um pouco mais cedo". "O mais cedo possível" e "mais tarde eu ligo" não contam."""
    if _RELATIVO_NAO.search(s) or _DUVIDA.search(s):
        return None
    for m in _RELATIVO.finditer(s):
        if not m.group(1):
            return m.group(2)
    return None


def _sobra(s: str, antes: str, depois: str, f: Ficha, servicos: list[dict]) -> list[str]:
    """As palavras que vieram junto de um sim e que o ouvido não entendeu.

    Entendida é a palavra de sim, a de enchimento ("por favor", "moça"), a que virou dado (dia, hora,
    serviço, nome) e o verbo do pedido ("pode marcar"). `antes` e `depois` são a frase em algarismos,
    antes e depois de apagar as datas e as horas. Sobrou palavra, o atendente não trata o sim como sim.
    """
    conhecidas = set(_ENCHE_SIM)

    def guardar(trecho: str) -> None:
        palavras = trecho.split()
        conhecidas.update(palavras)
        conhecidas.update(_em_algarismos(palavras))

    for padrao in (_SIM_FRASES, _SIM, _RELATIVO if f.relativo else None, *(p for _, p in _PERIODOS)):
        for m in (padrao.finditer(s) if padrao else ()):
            guardar(m.group(0))
    for servico in servicos:
        for x in servico["sinonimos"]:
            if re.search(r"\b" + re.escape(x) + r"\b", s):
                guardar(x)
    if f.intencao in ("marcar", "cancelar"):
        guardar(dict(_INTENCOES)[f.intencao].search(s).group(0))
    if f.nome:
        guardar(limpar(f.nome))
        for marca in _NOME_MARCAS:
            conhecidas.update(marca)
    return [b for a, b in zip(antes.split(" "), depois.split(" ")) if a == b and b not in conhecidas]


def _servico(s: str, servicos: list[dict]) -> str | None:
    """O serviço da fala. `s` vem com as vírgulas, que separam "barba não, corte" de "barba, não corte".

    "Só a barba" vale sozinho. Serviço negado sai da frase. Entre dois que casam, vale o do sinônimo
    mais comprido ('meu filho' ganha de 'corte').
    """
    so = _SO_SERVICO.search(s)
    if so:
        s = so.group(0)
    s = re.sub(r" +", " ", _SEM_SERVICO.sub(" ", s).replace(",", " ")).strip()
    tamanho: dict[str, int] = {}
    for servico in servicos:
        for x in servico["sinonimos"]:
            if len(x) > tamanho.get(servico["id"], 0) and re.search(r"\b" + re.escape(x) + r"\b", s):
                tamanho[servico["id"]] = len(x)
    if "completo" in tamanho or ("corte" in tamanho and "barba" in tamanho):
        return "completo"
    melhor = None
    for servico in servicos:
        if servico["id"] in tamanho and (melhor is None or tamanho[servico["id"]] > tamanho[melhor]):
            melhor = servico["id"]
    return melhor


def _nome(texto: str, esperando: str | None, tem_outra_coisa: bool) -> str | None:
    originais = _PALAVRA.findall(texto)
    limpas = [sem_acento(p.lower()) for p in originais]
    inicio = None
    for marca in _NOME_MARCAS:
        for i in range(len(limpas) - len(marca) + 1):
            if limpas[i:i + len(marca)] == marca and (inicio is None or i + len(marca) > inicio):
                inicio = i + len(marca)
    if inicio is None:
        if esperando != "nome" or tem_outra_coisa:
            return None
        inicio = 0
    i = inicio
    while i < len(limpas) and limpas[i] in _NOME_ENCHIMENTO:
        i += 1
    partes: list[str] = []
    while i < len(limpas) and len(partes) < 4:
        p = limpas[i]
        if not _SO_LETRAS.match(originais[i]) or (p in _NOME_FIM and p not in _NOME_PARTICULAS):
            break
        if len(p) < 2 and p not in _NOME_PARTICULAS:
            break
        partes.append(originais[i].lower() if p in _NOME_PARTICULAS else originais[i][0].upper() + originais[i][1:].lower())
        i += 1
    while partes and sem_acento(partes[-1].lower()) in _NOME_PARTICULAS:
        partes.pop()
    while partes and sem_acento(partes[0].lower()) in _NOME_PARTICULAS:
        partes.pop(0)
    return " ".join(partes) or None


def ouvir(texto: str, hoje: str, servicos: list[dict], esperando: str | None = None) -> Ficha:
    """Preenche a ficha de uma fala. `hoje` é AAAA-MM-DD; `esperando` é a pergunta que estava no ar."""
    f = Ficha()
    s = limpar(texto)
    sem_oi = _SAUDACAO.sub("", s).strip()
    if sem_oi != s:
        f.saudou = True
        s = sem_oi
    if not s:
        return f

    for nome, padrao in _INTENCOES:
        if padrao.search(s):
            f.intencao = nome
            break

    f.sim = _sim_ou_nao(s)
    f.relativo = _relativo(s)
    f.junto = _JUNTO.search(s) is not None
    f.duvida = f.sim is not False and _DUVIDA.search(s) is not None

    f.servico = _servico(_SAUDACAO.sub("", limpar(texto, True)), servicos)

    ultimo = -1
    for nome, padrao in _PERIODOS:
        for m in padrao.finditer(s):
            if m.start() > ultimo:
                ultimo, f.periodo = m.start(), nome

    n = em_algarismos = " ".join(_em_algarismos(s.split(" ")))
    if esperando == "servico" and _AS_DUAS.match(s):
        f.servico = "completo"            # "as duas", respondendo qual serviço, não é hora
        n = _apagar(n, [(0, len(n))])
    n = _apagar(n, [m.span() for m in _OS_DOIS.finditer(n)])      # "os dois" é corte e barba, nunca duas horas
    n = _apagar(n, [m.span() for m in _DUVIDA.finditer(n)])       # em "eu confirmo amanhã", amanhã não é o dia do horário
    datas = _datas(n, hoje)
    ditas = [d for d in datas if not _EM_VEZ.search(n[:d[0]])]    # em "quinta em vez de sexta", sexta é o dia que sai
    if ditas:
        f.dia = ditas[-1][2]
    n = _apagar(n, datas)
    f.desde, f.ate, trechos = _limites(n, f.periodo)
    n = _apagar(n, trechos)
    horas = _horas(n, f.periodo, esperando in ESPERA_NUMERO_SOLTO)
    if horas:
        f.hora = horas[-1][2]

    for numero, padrao in _ORDINAIS:
        if padrao.search(s):
            f.ordinal = numero
            break
    for nome, padrao in _CAMPOS:
        if padrao.search(s):
            f.campo = nome
            break

    # perguntado o nome, "pode colocar Maria" é nome; "depois das cinco" não é
    outra_coisa = (f.intencao not in (None, "marcar") or f.servico is not None or f.dia is not None
                   or f.hora is not None or f.periodo is not None or f.desde is not None
                   or f.ate is not None or f.ordinal is not None)
    f.nome = _nome(texto, esperando, outra_coisa)
    if f.campo == "nome" and f.nome:
        f.campo = None            # "no nome de Pedro" já traz o nome novo: não há o que perguntar

    if f.sim is True:
        f.sobra = _sobra(s, em_algarismos, _apagar(n, horas), f, servicos)
        # "fechado", respondendo se pode confirmar, é um sim, e não pergunta sobre o expediente
        e_o_sim = f.intencao == "funcionamento" and _SIM.search(_SIM_FRASES.sub("sim", s)).group(0) in ("fechado", "fecha", "fechou")
        if esperando == "confirmar" and (e_o_sim or (not f.sobra and f.intencao in ("funcionamento", "preco", "endereco", "meu_horario"))):
            f.intencao = None
    return f
