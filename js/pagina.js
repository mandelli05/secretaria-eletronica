/* Secretária eletrônica · a página: o aparelho, a ligação pelo navegador, a agenda de papel e o que passa pelo fio.
   O roteiro é o mesmo do servidor (ouvido, atendente, agenda e fala), rodando aqui sem servidor nenhum. */
import { Agenda } from './agenda.js';
import { Atendente } from './atendente.js';
import * as cal from './calendario.js';
import * as fala from './fala.js';
import * as linha from './linha.js';
import { criarOuvido, entendeu, fichaVazia } from './ouvido.js';

const $ = (s) => document.querySelector(s), calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const cria = (tag, props = {}, ...filhos) => { const e = Object.assign(document.createElement(tag), props); e.append(...filhos); return e; };
const EU = '+5527999990001', BARBEARIA = '+552730000000';
const SEMANA = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'], MESES = ['', 'jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const hhmm = (m) => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
const ddmm = (dia) => { const [, m, d] = cal.partes(dia); return `${d} de ${MESES[m]}`; };
const quando = (dia, hoje) => { const longe = cal.distancia(hoje, dia); return (longe === 0 ? 'hoje' : longe === 1 ? 'amanhã' : SEMANA[cal.semana(dia)]) + ', ' + ddmm(dia); };

let negocio, ouvir, agenda, atendente = null, comVoz = true, viaVoz = false, diaNaTela = null, numeroDaLigacao = 0;

/* a hora de Brasília, que é a da barbearia. `?agora=2027-01-06T10:00` fixa o relógio, para testar */
function agora() {
  const fixo = new URLSearchParams(location.search).get('agora');
  if (fixo && /^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(fixo)) return [fixo.slice(0, 10), cal.minutos(fixo.slice(11))];
  const partes = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date());
  const v = Object.fromEntries(partes.map((p) => [p.type, p.value]));
  return [`${v.year}-${v.month}-${v.day}`, Number(v.hour) % 24 * 60 + Number(v.minute)];
}

/* horários ocupados de exemplo: para o mesmo dia, sempre os mesmos */
function semear(hoje) {
  for (let i = 0; i < 16; i++) {
    const dia = cal.somar(hoje, i), aberto = agenda.aberto(dia);
    if (!aberto) continue;
    let semente = [...dia].reduce((s, c) => (Math.imul(s, 31) + c.charCodeAt(0)) >>> 0, 7);
    const sorteio = () => (semente = (Math.imul(semente, 1664525) + 1013904223) >>> 0) / 4294967296;
    for (let m = aberto[0]; m < aberto[1]; m += 30) {
      const s = sorteio();
      if (s < 0.38) agenda.marcar(dia, m, s < 0.08 ? 'completo' : 'corte', 'ocupado', '', [hoje, 0]);
    }
  }
}

// ------------------------------------------------------------------ o aparelho

const SEGMENTOS = { a: '6,4 22,4 19,8 9,8', b: '23,5 23,23 19,21 19,9', c: '23,25 23,43 19,39 19,27', d: '6,44 22,44 19,40 9,40', e: '5,25 5,43 9,39 9,27', f: '5,5 5,23 9,21 9,9', g: '7,24 9,21.5 19,21.5 21,24 19,26.5 9,26.5' };
const ACESOS = ['abcdef', 'bc', 'abged', 'abgcd', 'fgbc', 'afgcd', 'afgedc', 'abc', 'abcdefg', 'abfgcd'];
function contador() {
  const n = Math.min(99, agenda.horarios.filter((x) => x.telefone === EU).length), svg = $('#contador');
  svg.innerHTML = [Math.floor(n / 10), n % 10].map((d, i) => `<g transform="translate(${4 + i * 28} 2)">` + Object.entries(SEGMENTOS).map(([s, p]) =>
    `<polygon points="${p}" class="seg${ACESOS[d].includes(s) ? ' acesa' : ''}"/>`).join('') + '</g>').join('');
  svg.setAttribute('aria-label', `${n} ${n === 1 ? 'horário marcado' : 'horários marcados'} nesta visita`);
}

function estado(nome, texto) {
  $('#aparelho').dataset.estado = nome;
  $('#situacao').textContent = texto;
  const naLinha = nome !== 'parada' && nome !== 'fim';
  $('#ligar').textContent = naLinha ? 'Desligar' : nome === 'fim' ? 'Ligar de novo' : 'Ligar para a barbearia';
  document.querySelectorAll('.teclas button').forEach((b) => { b.disabled = !atendente; });
  $('#vez').hidden = !atendente;
}

/* o toque de chamada do telefone brasileiro: 425 Hz, um segundo */
function toque() {
  try {
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio || !comVoz) return;
    const c = new Audio(), o = c.createOscillator(), g = c.createGain(), t = c.currentTime;
    o.frequency.value = 425; g.gain.setValueAtTime(0, t); g.gain.setValueAtTime(0.05, t + 0.05); g.gain.setValueAtTime(0, t + 1.0);
    o.connect(g).connect(c.destination); o.start(t); o.stop(t + 1.05); o.onended = () => c.close();
  } catch { /* sem som de chamada, a ligação segue */ }
}

// ------------------------------------------------------------------ a voz dela

const sintese = window.speechSynthesis;
let vozes = [], falando = null;
const pegarVozes = () => { vozes = sintese ? sintese.getVoices().filter((v) => /^pt[-_]BR/i.test(v.lang)) : []; };
pegarVozes(); sintese?.addEventListener?.('voiceschanged', pegarVozes);
/* com a voz ligada, o leitor de tela não repete a fala por cima dela */
const anunciar = () => $('#diz').setAttribute('aria-live', comVoz && sintese ? 'off' : 'polite');

/* fala as frases uma por vez, como o servidor manda. `depois` roda quando a última termina */
function dizer(frases, depois) {
  const texto = frases.join(' ');
  $('#diz').textContent = texto;
  estado('falando', 'Ela está falando');
  const u = { frases, ditas: 0, ate: 0, inicio: performance.now(), muda: !sintese || !comVoz };
  falando = u;
  const comeco = performance.now(), leitura = calmo ? 0 : Math.min(1600, 350 + 14 * texto.length); // o tempo de bater o olho na legenda
  const acabou = u.acabou = () => {
    if (falando !== u) return;
    clearTimeout(u.limite);
    const falta = leitura - (performance.now() - comeco); // a voz "terminou" depressa demais: o navegador não falou nada
    if (falta > 0 && !u.esperou) { u.esperou = true; u.limite = setTimeout(acabou, falta); return; }
    falando = null; depois();
  };
  if (u.muda) { u.esperou = true; u.limite = setTimeout(acabou, leitura); return; }
  const proxima = () => {
    if (falando !== u) return;
    clearTimeout(u.limite);
    if (u.ditas === frases.length) { acabou(); return; }
    const frase = frases[u.ditas], som = new SpeechSynthesisUtterance(frase), seguir = () => { if (u.som === som) { u.som = null; u.ditas++; u.ate = 0; proxima(); } };
    som.lang = 'pt-BR'; som.rate = 1.03; som.voice = vozes.find((v) => /francisca|luciana|google/i.test(v.name)) || vozes[0] || null;
    som.onboundary = (e) => { u.ate = Math.max(u.ate, e.charIndex + (e.charLength || 0)); };
    som.onend = som.onerror = seguir;
    u.som = som; u.inicio = performance.now();
    u.limite = setTimeout(seguir, 2500 + 110 * frase.length); // se o navegador não avisar que a frase terminou
    sintese.speak(som);
  };
  sintese.cancel(); proxima();
}

/* a voz para. Se quem ligou falou por cima, no microfone, o atendente fica sabendo até onde ela tinha chegado.
   Quem escreve ou toca numa resposta leu a fala inteira na tela, então não conta como interrupção. */
function calar(porCima) {
  const u = falando;
  if (!u) return;
  falando = null; clearTimeout(u.limite); u.som = null;
  if (u.muda) return;
  sintese.cancel();
  if (!porCima || !atendente || u.ditas >= u.frases.length) return;
  const passou = performance.now() - u.inicio, frase = u.frases[u.ditas], ate = Math.min(frase.length, u.ate || Math.floor(passou / 70));
  const ouvido = [...u.frases.slice(0, u.ditas), frase.slice(0, ate).replace(/\s*\S*$/, '')].join(' ').trim();
  noFio('de', linha.interrupt(ouvido, Math.round(passou)));
  atendente.interrompeu(ouvido);
}

// ------------------------------------------------------------------ a ligação

async function ligar() {
  if (atendente || $('#aparelho').dataset.estado === 'chamando') return desligar();
  if (sintese && comVoz) { sintese.cancel(); sintese.speak(new SpeechSynthesisUtterance('')); } // no iPhone, a voz só fala se for acordada por um toque
  const esta = ++numeroDaLigacao;
  toque(); estado('chamando', 'Chamando');
  $('#diz').textContent = 'Chamando a Barbearia do Nilo.'; $('#ouviu').hidden = true; $('#prontas').hidden = true;
  await espera(calmo ? 50 : 1250);
  if (esta !== numeroDaLigacao || $('#aparelho').dataset.estado !== 'chamando') return;
  atendente = new Atendente(negocio, agenda, EU); viaVoz = false;
  $('#fio').replaceChildren(); $('#gravado').hidden = true;
  const caixa = $('#aparelho').getBoundingClientRect(); // se a conversa não cabe embaixo do aparelho, sobe o aparelho
  if (caixa.top > 60 && caixa.bottom + 330 > innerHeight) $('#aparelho').scrollIntoView({ block: 'start', behavior: calmo ? 'auto' : 'smooth' });
  noFio('de', linha.setup(EU, BARBEARIA, 'CA' + String(esta).padStart(4, '0')));
  responder(atendente.abrir(agora()));
}

function desligar() {
  numeroDaLigacao++; pararDeOuvir(); calar(false);
  atendente = null;
  estado('parada', 'No gancho');
  $('#diz').textContent = 'Você desligou. Pode ligar de novo quando quiser.'; $('#prontas').hidden = true; $('#ouviu').hidden = true;
}

function responder(r) {
  for (const q of linha.quadros(r)) noFio('para', q);
  for (const e of r.eventos) gravou(e);
  if (atendente.dia && atendente.dia !== diaNaTela) mostrarAgenda(atendente.dia);
  sugerir(r.fim ? null : atendente.esperando || 'abertura');
  const esta = numeroDaLigacao;
  dizer(r.falas, () => {
    if (esta !== numeroDaLigacao) return;
    if (r.fim) return encerrar(r.fim);
    estado('ouvindo', 'Sua vez de falar');
    if (viaVoz) ouvirMicrofone();
    return undefined;
  });
}

function encerrar(motivo) {
  noFio('de', linha.calou()); noFio('para', linha.fim(motivo));
  atendente = null; pararDeOuvir();
  estado('fim', 'Ligação encerrada');
  $('#ouviu').hidden = false; $('#ouviu').classList.remove('ouvindo');
  $('#ouviu').textContent = motivo === 'pessoa' ? 'Aqui a ligação acaba. No telefone de verdade, ela seguiria para o telefone do Nilo.' : 'Ela desligou.';
}

/* uma fala de quem ligou, do microfone, do teclado ou de uma resposta pronta */
function ouviu(texto) {
  texto = texto.trim();
  if (!texto || !atendente) return;
  calar(false); pararDeOuvir();
  const o = $('#ouviu'); o.hidden = false; o.classList.remove('ouvindo'); o.textContent = `Você disse: “${texto}”`;
  const [hoje] = agora(), pergunta = atendente.esperando, ficha = ouvir(texto, hoje, negocio.servicos, pergunta);
  noFio('de', linha.prompt(texto));
  const r = atendente.receber(ficha, agora());
  mostrarFicha(`“${texto}”`, ficha, hoje, pergunta === 'confirmar' && ficha.sim === true ? { valeu: !atendente.quaseSim && r.eventos.length > 0, quase: atendente.quaseSim } : null);
  responder(r);
}

function tecla(digito) {
  if (!atendente) return;
  calar(false); pararDeOuvir();
  const o = $('#ouviu'); o.hidden = false; o.classList.remove('ouvindo'); o.textContent = `Você apertou ${digito}.`;
  noFio('de', linha.dtmf(digito));
  mostrarFicha(`a tecla ${digito}`, { intencao: digito === '0' ? 'pessoa' : null, sim: digito === '1' ? true : digito === '2' ? false : null }, agora()[0], null);
  responder(atendente.tecla(digito, agora()));
}

const GRAVOU = { marcou: 'Entrou na agenda', remarcou: 'Mudou na agenda', cancelou: 'Saiu da agenda' };
function gravou(e) {
  const h = e.horario, [hoje] = agora();
  contador();
  mostrarAgenda(h.dia, e.tipo === 'cancelou' ? null : h.id);
  $('#gravado-tira').textContent = `${agenda.servicos.get(h.servico).nome} ${h.nome}`;
  $('#gravado-tira').classList.toggle('riscada', e.tipo === 'cancelou');
  $('#gravado-texto').textContent = `${GRAVOU[e.tipo]}: ${quando(h.dia, hoje)}, ${hhmm(h.inicio)}.`;
  $('#gravado').hidden = false;
}

// ------------------------------------------------------------------ o microfone

const Ouvido = window.SpeechRecognition || window.webkitSpeechRecognition;
let escuta = null;
function pararDeOuvir() { if (escuta) { const e = escuta; escuta = null; e.onend = null; try { e.abort(); } catch { /* já tinha parado */ } } $('#microfone').classList.remove('ouvindo'); }
function ouvirMicrofone() {
  if (!Ouvido || !atendente) return;
  if (escuta) { escuta.stop(); return; }
  calar(true);
  const o = new Ouvido(); o.lang = 'pt-BR'; o.interimResults = true; o.maxAlternatives = 1;
  let texto = '', erro = '';
  o.onresult = (e) => { texto = [...e.results].map((x) => x[0].transcript).join(' '); const p = $('#ouviu'); p.hidden = false; p.classList.add('ouvindo'); p.textContent = texto; };
  o.onerror = (e) => { erro = e.error; };
  o.onend = () => {
    escuta = null; $('#microfone').classList.remove('ouvindo'); $('#microfone').setAttribute('aria-label', 'Falar');
    if (texto.trim()) { viaVoz = true; return ouviu(texto); }
    if (erro === 'not-allowed' || erro === 'service-not-allowed') { viaVoz = false; $('#dica').textContent = 'O navegador não liberou o microfone. Escreva o que você falaria'; }
    else if (atendente && erro !== 'aborted') $('#dica').textContent = 'Não ouvi nada. Toque no microfone e fale, ou escreva';
    return undefined;
  };
  try { o.start(); } catch { return; }
  escuta = o; $('#microfone').classList.add('ouvindo'); $('#microfone').setAttribute('aria-label', 'Parar de ouvir');
  if (atendente) estado('ouvindo', 'Ouvindo você');
}

// ------------------------------------------------------------------ respostas prontas

function sugerir(pergunta) {
  const meu = agenda.horarios.some((x) => x.telefone === EU), cancelando = atendente?.proposta === 'cancelar';
  const falas = !pergunta ? [] : {
    abertura: ['Quero marcar um corte amanhã de manhã', 'Tem horário sábado às dez?', meu ? 'Quero cancelar meu horário' : 'Quanto custa a barba?', 'Quero falar com o Nilo'],
    servico: ['Corte', 'Só a barba', 'Os dois'],
    dia: ['Amanhã', 'Sexta', 'Sábado de manhã'],
    hora: ['O primeiro', 'Tem mais tarde?', 'Pode ser outro dia?'],
    nome: ['Carlos', 'É a Márcia'],
    confirmar: cancelando ? ['Sim, pode cancelar', 'Não, deixa como está'] : ['Sim', 'Pode ser mais tarde?', 'Sim, mas aceita cartão?', 'Deixa eu pensar'],
    mudar: ['A hora', 'O dia', 'Não quero mais'],
    mais: ['Não, obrigado', meu ? 'Quero remarcar meu horário' : 'Quero marcar um corte sábado', 'Que horas vocês fecham?'],
    quer_marcar: ['Sim', 'Não, obrigado'],
  }[pergunta] || [];
  $('#prontas').hidden = !falas.length;
  $('#falas').replaceChildren(...falas.map((f) => cria('li', {}, cria('button', { type: 'button', textContent: f, onclick: () => ouviu(f) }))));
}

// ------------------------------------------------------------------ a agenda de papel

function mostrarAgenda(dia, novo = null) {
  diaNaTela = dia;
  const [hoje, minuto] = agora(), aberto = agenda.aberto(dia), longe = cal.distancia(hoje, dia);
  $('#quando').textContent = quando(dia, hoje);
  $('#antes').disabled = longe <= 0; $('#depois').disabled = longe >= negocio.horizonte_dias;
  const linhas = [];
  if (!aberto) linhas.push(cria('li', { className: 'fechado', textContent: agenda.feriado(dia) ? 'Feriado. A barbearia não abre.' : 'Fechado. O Nilo atende de terça a sábado.' }));
  else {
    const doDia = agenda.doDia(dia), pausas = (negocio.pausas[cal.chave(dia)] || []).map(([a, b]) => [cal.minutos(a), cal.minutos(b)]);
    for (let m = aberto[0]; m < aberto[1]; m += negocio.grade_min) {
      const h = doDia.find((x) => x.inicio === m), li = cria('li', {}, cria('time', { textContent: hhmm(m) }));
      if (dia === hoje && m < minuto) li.classList.add('passou');
      if (h) {
        const minha = h.telefone === EU, dupla = h.fim - h.inicio > negocio.grade_min;
        li.append(cria('span', { className: 'tira' + (minha ? ' minha' : '') + (dupla ? ' dupla' : '') + (h.id === novo ? ' nova' : ''),
          textContent: minha ? `${agenda.servicos.get(h.servico).nome} ${h.nome}` : 'ocupado' }));
        if (dupla) { li.style.minHeight = '60px'; m += negocio.grade_min; }
      } else if (pausas.some(([a, b]) => m >= a && m < b)) li.append(cria('span', { className: 'pausa', textContent: 'almoço' }));
      linhas.push(li);
    }
  }
  const ol = $('#horas'), meu = linhas.find((li) => li.querySelector('.nova')) || linhas.find((li) => li.querySelector('.minha'));
  ol.replaceChildren(...linhas);
  if (ol.scrollHeight > ol.clientHeight) ol.scrollTop = meu ? meu.offsetTop - ol.clientHeight / 2 : 0; // no computador a lista rola por dentro
}

// ------------------------------------------------------------------ por dentro: a ficha e o fio

const QUER = { marcar: 'marcar um horário', remarcar: 'remarcar', cancelar: 'cancelar', meu_horario: 'saber do próprio horário', preco: 'saber o preço',
  funcionamento: 'saber quando abre', endereco: 'saber o endereço', pessoa: 'falar com uma pessoa', despedida: 'encerrar a ligação', repetir: 'ouvir de novo' };
const PERIODO = { manha: 'de manhã', tarde: 'à tarde', noite: 'à noite' }, ORDEM = { 1: 'o primeiro', 2: 'o segundo', 3: 'o terceiro', '-1': 'o último' };

function emPalavras(f, hoje) {
  const linhas = [];
  if (f.intencao) linhas.push(['Quer', QUER[f.intencao] || f.intencao]);
  if (f.sim === true || f.sim === false) linhas.push(['Sim ou não', f.sim ? 'sim' : 'não']);
  if (f.servico) linhas.push(['Serviço', agenda.servicos.get(f.servico)?.nome || f.servico]);
  if (f.dia) linhas.push(['Dia', hoje ? `${fala.dia(f.dia, hoje)} (${ddmm(f.dia)})` : f.dia.split('-').reverse().slice(0, 2).join('/')]);
  if (f.hora !== null && f.hora !== undefined) linhas.push(['Hora', typeof f.hora === 'number' ? hhmm(f.hora) : f.hora]);
  if (f.periodo && !f.relativo) linhas.push(['Parte do dia', PERIODO[f.periodo]]);
  if (f.desde !== null && f.desde !== undefined) linhas.push(['A partir de', typeof f.desde === 'number' ? hhmm(f.desde) : f.desde]);
  if (f.ate !== null && f.ate !== undefined) linhas.push(['Até', typeof f.ate === 'number' ? hhmm(f.ate) : f.ate]);
  if (f.relativo) linhas.push(['Pediu', f.relativo === 'tarde' ? 'mais tarde do que estava na conversa' : 'mais cedo do que estava na conversa']);
  if (f.ordinal) linhas.push(['Da oferta', ORDEM[f.ordinal] || String(f.ordinal)]);
  if (f.campo) linhas.push(['Quer mudar', { dia: 'o dia', hora: 'a hora', servico: 'o serviço', nome: 'o nome' }[f.campo]]);
  if (f.nome) linhas.push(['Nome', f.nome]);
  if (f.junto && f.servico) linhas.push(['Somar', 'ao serviço que já estava pedido']);
  if (f.duvida) linhas.push(['Pediu tempo', 'sim']);
  return linhas;
}

/* `sim` só vem quando a fala respondeu "posso confirmar?" com um sim: diz se esse sim valeu */
function mostrarFicha(dito, ficha, hoje, sim) {
  const cheia = { ...fichaVazia(), ...ficha };
  const linhas = [['Você disse', dito], ...emPalavras(cheia, hoje)];
  if (sim && cheia.sobra.length) linhas.push(['Sobrou na frase', cheia.sobra.map((p) => `“${p}”`).join(', ')]);
  if (sim) linhas.push(['O sim valeu?', sim.valeu ? 'Sim. Não sobrou nada na frase, e ela gravou.' : sim.quase ? 'Não. Veio mais coisa junto do sim.' : 'Ainda não. Ela vai ler de novo.']);
  if (!entendeu(cheia) && !cheia.duvida) linhas.push(['Entendeu', 'Nada. Ela vai pedir de novo.']);
  else if (linhas.length === 1) linhas.push(['Entendeu', 'Só um cumprimento.']);
  $('#ficha').replaceChildren(...linhas.map(([t, d]) => cria('div', {}, cria('dt', { textContent: t }), cria('dd', { textContent: d }))));
}

function noFio(lado, quadro) {
  const ol = $('#fio');
  ol.append(cria('li', { className: lado, textContent: JSON.stringify(quadro) }));
  ol.scrollTop = ol.scrollHeight;
}

// ------------------------------------------------------------------ a prova

const PERGUNTA = { abertura: 'No começo da ligação', servico: 'Qual serviço?', dia: 'Para que dia?', hora: 'Que horas?', nome: 'Em nome de quem?', confirmar: 'Posso confirmar?', mais: 'Mais alguma coisa?' };
const mil = (n) => n.toLocaleString('pt-BR');
async function prova() {
  const r = await fetch('provas/resultado.json').then((x) => (x.ok ? x.json() : null)).catch(() => null);
  if (!r) { $('.prova').hidden = true; return; }
  const f = r.falas, s = r.sim, frase = (d) => emPalavras({ ...fichaVazia(), ...d }, null).map(([t, v]) => `${t.toLowerCase()}: ${v}`).join('; ') || 'nada';
  const erro = (e) => `<li><b>“${e.fala}”</b><span>${e.esperando ? 'Respondendo “' + PERGUNTA[e.esperando] + '”. ' : ''}Era ${frase(e.certo)}. Ela entendeu ${frase(e.disse)}.</span></li>`;
  const barra = (titulo, a, n) => `<div class="barra"><span><b>${titulo}</b><b>${a} de ${n}</b></span><i style="--v:${Math.round(100 * a / n)}"></i></div>`;
  const gravacoes = (x) => x.marcou + x.remarcou + x.cancelou, aspas = (lista) => lista.map((x) => `“${x}”`).join(', ');
  const exemplos = ['claro que não', 'pode ser mais tarde?', 'ok google, que horas são'].filter((x) => s.antes.falsos.includes(x));
  $('#prova').innerHTML = `
    <h3>A prova das falas</h3>
    <p>São ${f.total} falas do jeito que se fala ao telefone, escritas depois que as regras do ouvido estavam prontas e corrigidas uma vez só. Uma ficha só conta como certa se a intenção, o serviço, o dia, a hora e o nome saírem todos iguais ao gabarito.</p>
    ${barra('Fichas certas na primeira correção', f.primeira, f.total)}
    <table class="tabela">${Object.entries(f.por_pergunta).map(([k, [a, n]]) => `<tr><td>${PERGUNTA[k]}</td><td>${a} de ${n}</td></tr>`).join('')}</table>
    <p>Os defeitos que a prova mostrou foram consertados depois, e hoje são ${f.depois} de ${f.total}. O número que vale é o primeiro, porque depois dele as regras já tinham visto as falas.</p>
    <p>As falas foram escritas por quem fez as regras, e em texto. Numa ligação de verdade ainda entra o erro de quem transcreve a voz, e esse a prova não mede.</p>
    <details><summary>Ver as ${f.erros.length} falas que ela errou</summary><ul class="erros">${f.erros.map(erro).join('')}</ul></details>
    <h3>A prova do sim</h3>
    <p>O erro mais caro de quem grava numa agenda é ouvir sim onde não tinha. A primeira regra aceitava qualquer fala que começasse com palavra de sim. Num ensaio com ${s.antes.nao_eram_sim} respostas que parecem sim e não são, ela gravou em ${s.antes.sim_falso}: ${aspas(exemplos)}.</p>
    <p>A regra foi refeita: o sim só grava se não sobrar na frase nenhuma palavra que o ouvido não entendeu. Com ela pronta, vieram ${s.primeira.nao_eram_sim + s.primeira.eram_sim} respostas novas, corrigidas uma vez só.</p>
    ${barra('Gravou sem ter ouvido um sim', s.primeira.sim_falso, s.primeira.nao_eram_sim)}
    ${barra('Era sim, e ela pediu de novo', s.primeira.sim_perdido, s.primeira.eram_sim)}
    <p>O segundo número é o preço da cautela: uma pergunta a mais. Depois da correção entraram as palavras de sim que faltavam, como ${s.primeira.perdidos.filter((x) => !s.depois.perdidos.includes(x)).slice(2, 4).map((x) => `“${x}”`).join(' e ')}, e hoje ela pede de novo em ${s.depois.sim_perdido} de ${s.depois.eram_sim}. O primeiro número continua em ${s.depois.sim_falso} de ${s.depois.nao_eram_sim}.</p>
    <h3>O caos e o sabotador</h3>
    <p>Entender errado é esperado. Gravar errado, não. Para conferir, um programa sorteia ligações com gente que muda de ideia, fala qualquer coisa e aperta tecla errada, e olha a agenda depois de cada resposta.</p>
    <ul class="numeros">
      <li><b>${r.caos.quebras} de ${mil(gravacoes(r.caos))}</b><span>gravações fora das regras, em ${mil(r.caos.ligacoes)} ligações sorteadas e ${mil(r.caos.falas)} falas.</span></li>
      <li><b>${gravacoes(r.so_lixo)}</b><span>horários gravados por um modelo sabotador em ${mil(r.so_lixo.do_modelo)} fichas inventadas, com quem ligou falando só coisa sem sentido.</span></li>
      <li><b>${mil(r.igual.fichas)}</b><span>falas e ${r.igual.ligacoes} ligações em que o JavaScript desta página respondeu igual ao Python do servidor.</span></li>
    </ul>`;
}

// ------------------------------------------------------------------ começo

$('#ligar').addEventListener('click', ligar);
$('#microfone').addEventListener('click', ouvirMicrofone);
$('#escreve').addEventListener('submit', (e) => { e.preventDefault(); const c = $('#campo'), t = c.value; c.value = ''; ouviu(t); });
document.querySelectorAll('.teclas button').forEach((b) => b.addEventListener('click', () => tecla(b.dataset.tecla)));
$('#antes').addEventListener('click', () => mostrarAgenda(cal.somar(diaNaTela, -1)));
$('#depois').addEventListener('click', () => mostrarAgenda(cal.somar(diaNaTela, 1)));
$('#som').addEventListener('click', (e) => {
  comVoz = !comVoz; e.currentTarget.setAttribute('aria-pressed', comVoz); e.currentTarget.textContent = comVoz ? 'Voz ligada' : 'Voz desligada';
  anunciar();
  if (!comVoz && falando && !falando.muda) { const u = falando; sintese.cancel(); clearTimeout(u.limite); u.som = null; u.muda = true; u.limite = setTimeout(u.acabou, 300); }
});
$('#copiar').addEventListener('click', async (e) => {
  try { await navigator.clipboard.writeText($('#comandos').textContent); e.currentTarget.textContent = 'Copiado'; } catch { e.currentTarget.textContent = 'Selecione e copie o texto acima'; }
});
anunciar();
if (!Ouvido) { $('#microfone').classList.add('sem-ouvido'); $('#vez').classList.add('so-escrita'); $('#dica').textContent = 'Seu navegador não ouve voz. Escreva o que você falaria'; }

Promise.all(['dados/barbearia.json', 'dados/lingua.json'].map((u) => fetch(u).then((r) => { if (!r.ok) throw new Error(u); return r.json(); }))).then(([n, lingua]) => {
  negocio = n; ouvir = criarOuvido(lingua); agenda = new Agenda(negocio);
  const [hoje] = agora();
  semear(hoje); contador();
  let dia = hoje;
  for (let i = 0; i < 8 && !agenda.aberto(dia); i++) dia = cal.somar(dia, 1);
  mostrarAgenda(dia);
  $('#ligar').disabled = false; document.documentElement.dataset.pronto = '1';
  prova();
}).catch(() => { $('#diz').textContent = 'Não consegui carregar a página inteira. Recarregue para tentar de novo.'; });
