/* Secretária eletrônica · o ouvido: lê a fala transcrita e preenche uma ficha. São regras, sem modelo nenhum.
   É a mesma lógica de secretaria/ouvido.py, e um teste confere que os dois dão a mesma ficha. */
import * as cal from './calendario.js';

export const ESPERA_NUMERO_SOLTO = ['hora', 'confirmar', 'mudar'];
const DEPOIS_DE_UMA = new Set(['hora', 'horas', 'e', 'da', 'de', 'semana', 'semanas']);
const ANTES_DE_UMA = new Set(['a', 'as', 'pela', 'pelas', 'da', 'das', 'ate']);

/* relativo: "mais cedo" ou "mais tarde" do que o horário que estava na conversa. junto: "a barba também", o serviço se soma ao que
   já estava pedido. duvida: a pessoa pediu tempo. sobra: junto de um sim, as palavras que o ouvido não entendeu */
export const fichaVazia = () => ({ intencao: null, sim: null, servico: null, dia: null, hora: null, periodo: null, desde: null,
  ate: null, ordinal: null, campo: null, nome: null, saudou: false, relativo: null, junto: false, duvida: false, sobra: [] });
export const temDado = (f) => [f.servico, f.dia, f.hora, f.periodo, f.desde, f.ate, f.ordinal, f.campo, f.nome, f.relativo].some((v) => v !== null && v !== undefined);
export const entendeu = (f) => f.intencao !== null || f.sim !== null || temDado(f) || f.saudou;

export const semAcento = (texto) => texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '');

/* minúsculas, sem acento, sem pontuação. Mantém 15:30 e 15/01 e, se pedido, as vírgulas */
export function limpar(texto, comVirgula = false) {
  let t = semAcento(texto.toLowerCase());
  if (comVirgula) t = t.replace(/[,;.!?]+/g, ' , ');
  t = t.replace(/(\d)\s*h\s*(\d{2})\b/g, '$1:$2'); // 15h30
  t = t.replace(/(\d)\s*(?:hrs|hs|h)\b/g, '$1:00'); // 15h
  t = t.replace(/(\d):(\d)/g, '$1\u00a7$2').replace(/(\d)\/(\d)/g, '$1\u00a6$2');
  t = t.replace(comVirgula ? /[^a-z0-9\u00a7\u00a6, ]+/g : /[^a-z0-9\u00a7\u00a6 ]+/g, ' ');
  return t.replaceAll('\u00a7', ':').replaceAll('\u00a6', '/').replace(/ +/g, ' ').trim();
}

const ult = (lista) => lista[lista.length - 1];
const escapar = (texto) => texto.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/* entre trechos que se sobrepõem fica o mais comprido. Devolve na ordem da frase */
function semSobrepor(achados) {
  const aceitos = [];
  for (const a of [...achados].sort((x, y) => (y[1] - y[0]) - (x[1] - x[0]) || x[0] - y[0])) {
    if (aceitos.every((b) => a[1] <= b[0] || a[0] >= b[1])) aceitos.push(a);
  }
  return aceitos.sort((x, y) => x[0] - y[0]);
}

function apagar(frase, trechos) {
  const letras = [...frase];
  for (const [ini, fim] of trechos) for (let i = ini; i < fim; i++) if (letras[i] !== ' ') letras[i] = 'x';
  return letras.join('');
}

function minutosDe(h, mi, periodo) {
  let hora = Number(h);
  const minuto = mi === undefined || mi === null ? 0 : mi === 'meia' ? 30 : Number(mi);
  if (hora > 23 || minuto > 59) return null;
  if (periodo === 'tarde' || periodo === 'noite') { if (hora < 12) hora += 12; } else if (!periodo && hora >= 1 && hora <= 7) hora += 12; // "às três" numa barbearia é três da tarde
  return hora * 60 + minuto;
}

export function criarOuvido(lingua) {
  const NUM = new Map(Object.entries(lingua.numeros)), DEZENAS = new Set(lingua.dezenas);
  const DIAS = new Map(Object.entries(lingua.dias)), MESES = new Map(Object.entries(lingua.meses));
  const re = (p, f = '') => new RegExp(p, f), todos = (p) => new RegExp(p, 'g');
  const SAUDACAO = re(lingua.saudacao), SIM_FRASES = todos(lingua.sim_frases), SIM = re(lingua.sim), NAO = re(lingua.nao), DUVIDA = re(lingua.duvida);
  const SIM_TODOS = todos(lingua.sim), NAO_NO_FIM = re('(?:' + lingua.nao + ')$'), ENCHE_SIM = lingua.sim_enchimento;
  const RELATIVO = todos(lingua.relativo), RELATIVO_NAO = re(lingua.relativo_nao), JUNTO = re(lingua.junto), EM_VEZ = re(lingua.em_vez);
  const DUVIDA_TODAS = todos(lingua.duvida), NAO_E_HORA = lingua.nao_e_hora;
  const PERIODOS = lingua.periodos.map(([nome, p]) => [nome, todos(p)]);
  const INTENCOES = lingua.intencoes.map(([nome, p]) => [nome, re(p)]);
  const ORDINAIS = lingua.ordinais.map(([n, p]) => [n, re(p)]), CAMPOS = lingua.campos.map(([nome, p]) => [nome, re(p)]);
  const SEM_SERVICO = todos(lingua.sem_servico), SO_SERVICO = re(lingua.so_servico);
  const NOME_ENCHIMENTO = new Set([...lingua.nome_enchimento, 'oi', 'ola', 'alo', 'opa', 'bom', 'boa', 'dia', 'tarde', 'noite', 'tudo', 'bem']);
  const NOME_FIM = new Set(lingua.nome_fim), NOME_PARTICULAS = new Set(lingua.nome_particulas);
  const PALAVRA = /[\p{L}\p{N}]+(?:[-'][\p{L}\p{N}]+)*/gu, SO_LETRAS = /^\p{L}+(?:[-']\p{L}+)*$/u;
  const MES = [...MESES.keys()].join('|'), SEMANA = [...DIAS.keys()].join('|'), PER = '(manha|tarde|noite)';

  // datas, na frase já com os números em algarismo
  const D_DEPOIS = todos('\\bdepois de amanha\\b'), D_AMANHA = todos('\\bamanha\\b'), D_HOJE = todos('\\bhoje\\b');
  const D_BARRA = todos('\\b(\\d{1,2})/(\\d{1,2})(?:/(\\d{2,4}))?\\b');
  const D_MES = todos('\\b(?:dia )?(\\d{1,2}) de (' + MES + ')\\b'), D_DIA = todos('\\bdia (\\d{1,2})\\b');
  const D_SEMANA = todos('\\b(' + SEMANA + ')s?(?: feiras?)?\\b');
  const D_DAQUI_DIAS = todos('\\bdaqui a (\\d{1,2}) dias?\\b'), D_DAQUI_SEMANAS = todos('\\bdaqui a (\\d{1,2}) semanas?\\b');
  const D_FIM_DE_SEMANA = todos('\\b(?:fim|final) de semana\\b');
  const SEMANA_QUE_VEM = re('\\b(semana que vem|proxima semana|outra semana|semana seguinte)\\b');
  // limites ("depois das cinco", "até as três")
  const L_DESDE = todos('\\b(?:depois|a partir|apos)(?: so)? (?:das|de|da|do|as|a) (\\d{1,2})(?::(\\d{2}))?\\b(?: e (meia)\\b)?(?: (?:horas? )?(?:da|de) ' + PER + '\\b)?');
  const L_ATE = todos('\\b(?:antes|ate) (?:das|de|da|do|as|a) (\\d{1,2})(?::(\\d{2}))?\\b(?: e (meia)\\b)?(?: (?:horas? )?(?:da|de) ' + PER + '\\b)?');
  const L_DESDE_MEIO_DIA = todos('\\b(?:depois|a partir) do meio dia\\b'), L_ATE_MEIO_DIA = todos('\\b(?:antes|ate) (?:do|o) meio dia\\b');
  const DAQUI_HORAS = todos('\\bdaqui a (\\d{1,2}|meia) horas?\\b');
  // horas: cada padrão devolve (hora, minuto, período)
  const T_RELOGIO = todos('\\b(\\d{1,2}):(\\d{2})\\b(?: (?:horas? )?(?:da|de|a) ' + PER + '\\b)?');
  const T_HORAS = todos('\\b(\\d{1,2}) horas?\\b(?: e (meia|\\d{1,2})\\b)?(?: (?:da|de|a) ' + PER + '\\b)?');
  const T_AS = todos('\\b(?:as|pelas|umas|pras|por volta das|por volta de|em torno das) (\\d{1,2})\\b' + NAO_E_HORA + '(?: e (meia|\\d{1,2})\\b)?(?: (?:horas? )?(?:da|de|a) ' + PER + '\\b)?');
  const T_A_UMA = todos('\\ba (1)\\b(?![:/]| dia| semana| mes| hora| pessoa| corte| barba| vez)(?: e (meia|\\d{1,2})\\b)?(?: (?:da|de) ' + PER + '\\b)?');
  const T_PERIODO = todos('\\b(\\d{1,2})(?: e (meia|\\d{1,2}))? (?:horas? )?(?:da|de) ' + PER + '\\b');
  const T_E_MEIA = todos('\\b(\\d{1,2}) e (meia)\\b'), T_MEIO_DIA = todos('\\bmeio dia\\b(?: e (meia)\\b)?'), T_SOLTO = todos('\\b(\\d{1,2})\\b' + NAO_E_HORA); // "dois horários" e "duas pessoas" não são hora
  const AS_DUAS = /^(?:quero |pode ser |faz |vou querer )?(?:as duas|os dois)$/, OS_DOIS = /\bos 2\b/g;

  /* 'vinte e cinco' vira '25', 'tres' vira '3', 'dia primeiro' vira 'dia 1' */
  function emAlgarismos(palavras) {
    const saida = [];
    for (let i = 0; i < palavras.length;) {
      const p = palavras[i], unidade = NUM.get(palavras[i + 2]) ?? 0;
      if (DEZENAS.has(p) && i + 2 < palavras.length && palavras[i + 1] === 'e' && unidade >= 1 && unidade <= 9) { saida.push(String(NUM.get(p) + unidade)); i += 3; }
      else if (p === 'primeiro' && (ult(saida) === 'dia' || (i + 2 < palavras.length && palavras[i + 1] === 'de' && MESES.has(palavras[i + 2])))) { saida.push('1'); i += 1; }
      else if (p === 'um' || p === 'uma') {
        // "uma coisa" e "qualquer um" não são uma hora. Só vira 1 com cara de hora ou de data por perto.
        const antes = saida.length ? ult(saida) : '', depois = i + 1 < palavras.length ? palavras[i + 1] : null;
        const vale = p === 'um' ? antes === 'dia' : depois === null || DEPOIS_DE_UMA.has(depois) || ANTES_DE_UMA.has(antes);
        saida.push(vale ? '1' : p); i += 1;
      } else { saida.push(NUM.has(p) ? String(NUM.get(p)) : p); i += 1; }
    }
    return saida;
  }

  function datas(n, hoje) {
    const achados = [], poe = (m, valor) => { if (valor) achados.push([m.index, m.index + m[0].length, valor]); };
    for (const m of n.matchAll(D_DEPOIS)) poe(m, cal.somar(hoje, 2));
    for (const m of n.matchAll(D_AMANHA)) poe(m, cal.somar(hoje, 1));
    for (const m of n.matchAll(D_HOJE)) poe(m, hoje);
    for (const m of n.matchAll(D_BARRA)) {
      let ano = m[3] ? Number(m[3]) : null;
      if (ano !== null && ano < 100) ano += 2000;
      poe(m, cal.diaEMes(hoje, Number(m[1]), Number(m[2]), ano));
    }
    for (const m of n.matchAll(D_MES)) poe(m, cal.diaEMes(hoje, Number(m[1]), MESES.get(m[2]), null));
    for (const m of n.matchAll(D_DIA)) poe(m, cal.proximoDiaDoMes(hoje, Number(m[1])));
    const queVem = SEMANA_QUE_VEM.test(n);
    for (const m of n.matchAll(D_SEMANA)) poe(m, cal.proximaSemana(hoje, DIAS.get(m[1]), queVem));
    for (const m of n.matchAll(D_DAQUI_DIAS)) poe(m, cal.somar(hoje, Number(m[1])));
    for (const m of n.matchAll(D_DAQUI_SEMANAS)) poe(m, cal.somar(hoje, 7 * Number(m[1])));
    for (const m of n.matchAll(D_FIM_DE_SEMANA)) poe(m, cal.proximaSemana(hoje, 6, false));
    return semSobrepor(achados);
  }

  function horas(n, periodo, numeroSolto) {
    const achados = [];
    const junta = (m, h, mi, per) => { const valor = minutosDe(h, mi, per || periodo); if (valor !== null) achados.push([m.index, m.index + m[0].length, valor]); };
    for (const padrao of [T_RELOGIO, T_HORAS, T_AS, T_A_UMA, T_PERIODO]) for (const m of n.matchAll(padrao)) junta(m, m[1], m[2], m[3]);
    for (const m of n.matchAll(T_E_MEIA)) junta(m, m[1], m[2], null);
    for (const m of n.matchAll(T_MEIO_DIA)) achados.push([m.index, m.index + m[0].length, 12 * 60 + (m[1] ? 30 : 0)]);
    if (numeroSolto) for (const m of n.matchAll(T_SOLTO)) junta(m, m[1], null, null);
    return semSobrepor(achados);
  }

  function limites(n, periodo) {
    let desde = null, ate = null;
    const trechos = [], marca = (m) => trechos.push([m.index, m.index + m[0].length]);
    for (const m of n.matchAll(L_DESDE)) { const v = minutosDe(m[1], m[2] || m[3], m[4] || periodo); if (v !== null) { desde = v; marca(m); } }
    for (const m of n.matchAll(L_ATE)) { const v = minutosDe(m[1], m[2] || m[3], m[4] || periodo); if (v !== null) { ate = v; marca(m); } }
    for (const m of n.matchAll(L_DESDE_MEIO_DIA)) { desde = 12 * 60; marca(m); }
    for (const m of n.matchAll(L_ATE_MEIO_DIA)) { ate = 12 * 60; marca(m); }
    for (const m of n.matchAll(DAQUI_HORAS)) marca(m);
    return [desde, ate, trechos];
  }

  /* vale a primeira palavra de sim ou de não. Na dúvida, não é sim.
     Um sim só conta no começo da fala ou em fala curta: "deixa eu ver se está certo" não confirma nada.
     Um não depois do sim desfaz o sim: no fim da fala ele nega ("pode não", "tá bom não"); no meio, fica a dúvida */
  function simOuNao(s) {
    const polar = s.replace(SIM_FRASES, 'sim'), mSim = SIM.exec(polar), mNao = NAO.exec(polar);
    if (mNao && (!mSim || mNao.index < mSim.index)) return false;
    if (!mSim || DUVIDA.test(polar)) return null;
    if (mNao) return NAO_NO_FIM.test(polar) ? false : null;
    const antes = polar.slice(0, mSim.index).split(' ').length - 1;
    return antes <= 2 || polar.split(' ').length <= 5 ? true : null;
  }

  /* "tem mais tarde?", "um pouco mais cedo". "O mais cedo possível" e "mais tarde eu ligo" não contam */
  function relativoDe(s) {
    if (RELATIVO_NAO.test(s) || DUVIDA.test(s)) return null;
    for (const m of s.matchAll(RELATIVO)) if (!m[1]) return m[2];
    return null;
  }

  /* as palavras que vieram junto de um sim e que o ouvido não entendeu. Entendida é a palavra de sim, a de enchimento
     ("por favor", "moça"), a que virou dado (dia, hora, serviço, nome) e o verbo do pedido ("pode marcar").
     `antes` e `depois` são a frase em algarismos, antes e depois de apagar as datas e as horas */
  function sobraDe(s, antes, depois, f, servicos) {
    const conhecidas = new Set(ENCHE_SIM);
    const guardar = (trecho) => { const palavras = trecho.split(' ').filter(Boolean); for (const p of [...palavras, ...emAlgarismos(palavras)]) conhecidas.add(p); };
    for (const padrao of [SIM_FRASES, SIM_TODOS, f.relativo ? RELATIVO : null, ...PERIODOS.map(([, p]) => p)]) {
      if (padrao) for (const m of s.matchAll(padrao)) guardar(m[0]);
    }
    for (const servico of servicos) for (const x of servico.sinonimos) if (new RegExp('\\b' + escapar(x) + '\\b').test(s)) guardar(x);
    if (f.intencao === 'marcar' || f.intencao === 'cancelar') guardar(INTENCOES.find(([nome]) => nome === f.intencao)[1].exec(s)[0]);
    if (f.nome) { guardar(limpar(f.nome)); for (const marca of lingua.nome_marcas) for (const p of marca) conhecidas.add(p); }
    const a = antes.split(' '), d = depois.split(' ');
    return d.filter((p, i) => a[i] === p && !conhecidas.has(p));
  }

  /* o serviço da fala. `s` vem com as vírgulas, que separam "barba não, corte" de "barba, não corte".
     "Só a barba" vale sozinho. Serviço negado sai da frase. Entre dois que casam, vale o do sinônimo mais comprido */
  function servicoDe(s, servicos) {
    const so = SO_SERVICO.exec(s);
    if (so) s = so[0];
    s = s.replace(SEM_SERVICO, ' ').replaceAll(',', ' ').replace(/ +/g, ' ').trim();
    const tamanho = new Map();
    for (const servico of servicos) {
      for (const x of servico.sinonimos) {
        if (x.length > (tamanho.get(servico.id) ?? 0) && new RegExp('\\b' + escapar(x) + '\\b').test(s)) tamanho.set(servico.id, x.length);
      }
    }
    if (tamanho.has('completo') || (tamanho.has('corte') && tamanho.has('barba'))) return 'completo';
    let melhor = null;
    for (const servico of servicos) if (tamanho.has(servico.id) && (melhor === null || tamanho.get(servico.id) > tamanho.get(melhor))) melhor = servico.id;
    return melhor;
  }

  function nomeDe(texto, esperando, temOutraCoisa) {
    const originais = texto.match(PALAVRA) || [], limpas = originais.map((p) => semAcento(p.toLowerCase()));
    let inicio = null;
    for (const marca of lingua.nome_marcas) {
      for (let i = 0; i + marca.length <= limpas.length; i++) {
        if (marca.every((p, j) => limpas[i + j] === p) && (inicio === null || i + marca.length > inicio)) inicio = i + marca.length;
      }
    }
    if (inicio === null) {
      if (esperando !== 'nome' || temOutraCoisa) return null;
      inicio = 0;
    }
    let i = inicio;
    while (i < limpas.length && NOME_ENCHIMENTO.has(limpas[i])) i++;
    const partes = [];
    for (; i < limpas.length && partes.length < 4; i++) {
      const p = limpas[i];
      if (!SO_LETRAS.test(originais[i]) || (NOME_FIM.has(p) && !NOME_PARTICULAS.has(p))) break;
      if (p.length < 2 && !NOME_PARTICULAS.has(p)) break;
      partes.push(NOME_PARTICULAS.has(p) ? originais[i].toLowerCase() : originais[i][0].toUpperCase() + originais[i].slice(1).toLowerCase());
    }
    while (partes.length && NOME_PARTICULAS.has(semAcento(ult(partes).toLowerCase()))) partes.pop();
    while (partes.length && NOME_PARTICULAS.has(semAcento(partes[0].toLowerCase()))) partes.shift();
    return partes.join(' ') || null;
  }

  /* preenche a ficha de uma fala. `hoje` é AAAA-MM-DD; `esperando` é a pergunta que estava no ar */
  return function ouvir(texto, hoje, servicos, esperando = null) {
    const f = fichaVazia();
    let s = limpar(texto);
    const semOi = s.replace(SAUDACAO, '').trim();
    if (semOi !== s) { f.saudou = true; s = semOi; }
    if (!s) return f;

    for (const [nome, padrao] of INTENCOES) if (padrao.test(s)) { f.intencao = nome; break; }
    f.sim = simOuNao(s);
    f.relativo = relativoDe(s);
    f.junto = JUNTO.test(s);
    f.duvida = f.sim !== false && DUVIDA.test(s);
    f.servico = servicoDe(limpar(texto, true).replace(SAUDACAO, ''), servicos);

    let ultimo = -1;
    for (const [nome, padrao] of PERIODOS) for (const m of s.matchAll(padrao)) if (m.index > ultimo) { ultimo = m.index; f.periodo = nome; }

    let n = emAlgarismos(s.split(' ')).join(' ');
    const emNumeros = n;
    if (esperando === 'servico' && AS_DUAS.test(s)) { f.servico = 'completo'; n = apagar(n, [[0, n.length]]); } // "as duas", respondendo qual serviço, não é hora
    const trechosDe = (padrao) => [...n.matchAll(padrao)].map((m) => [m.index, m.index + m[0].length]);
    n = apagar(n, trechosDe(OS_DOIS)); // "os dois" é corte e barba, nunca duas horas
    n = apagar(n, trechosDe(DUVIDA_TODAS)); // em "eu confirmo amanhã", amanhã não é o dia do horário
    const dias = datas(n, hoje), ditas = dias.filter((d) => !EM_VEZ.test(n.slice(0, d[0]))); // em "quinta em vez de sexta", sexta é o dia que sai
    if (ditas.length) f.dia = ult(ditas)[2];
    n = apagar(n, dias);
    const [desde, ate, trechos] = limites(n, f.periodo);
    f.desde = desde; f.ate = ate;
    n = apagar(n, trechos);
    const hs = horas(n, f.periodo, ESPERA_NUMERO_SOLTO.includes(esperando));
    if (hs.length) f.hora = ult(hs)[2];

    for (const [numero, padrao] of ORDINAIS) if (padrao.test(s)) { f.ordinal = numero; break; }
    for (const [nome, padrao] of CAMPOS) if (padrao.test(s)) { f.campo = nome; break; }

    // perguntado o nome, "pode colocar Maria" é nome; "depois das cinco" não é
    const outraCoisa = (f.intencao !== null && f.intencao !== 'marcar') || f.servico !== null || f.dia !== null || f.hora !== null
      || f.periodo !== null || f.desde !== null || f.ate !== null || f.ordinal !== null;
    f.nome = nomeDe(texto, esperando, outraCoisa);
    if (f.campo === 'nome' && f.nome) f.campo = null; // "no nome de Pedro" já traz o nome novo: não há o que perguntar

    if (f.sim === true) {
      f.sobra = sobraDe(s, emNumeros, apagar(n, hs), f, servicos);
      // "fechado", respondendo se pode confirmar, é um sim, e não pergunta sobre o expediente
      const eOSim = f.intencao === 'funcionamento' && ['fechado', 'fecha', 'fechou'].includes(SIM.exec(s.replace(SIM_FRASES, 'sim'))[0]);
      if (esperando === 'confirmar' && (eOSim || (!f.sobra.length && ['funcionamento', 'preco', 'endereco', 'meu_horario'].includes(f.intencao)))) f.intencao = null;
    }
    return f;
  };
}
