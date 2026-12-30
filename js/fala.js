/* Secretária eletrônica · a fala: datas, horas e preços por extenso, do jeito que se diz ao telefone.
   A voz do outro lado lê texto. "15:30" ela pode ler de qualquer jeito; "três e meia da tarde", não. */
import * as cal from './calendario.js';

const ATE_19 = ['zero', 'um', 'dois', 'três', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze',
  'treze', 'quatorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove'];
const DEZENAS = ['', '', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa'];
const CENTENAS = ['', 'cento', 'duzentos', 'trezentos', 'quatrocentos', 'quinhentos', 'seiscentos', 'setecentos', 'oitocentos', 'novecentos'];
const SEMANA = ['domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado'];
const SEMANA_CURTA = { dom: 'domingo', seg: 'segunda', ter: 'terça', qua: 'quarta', qui: 'quinta', sex: 'sexta', sab: 'sábado' };
const MESES = ['', 'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const SUFIXO = { manha: ' da manhã', meio: '', tarde: ' da tarde', noite: ' da noite' };

export function numero(n, feminino = false) {
  if (n < 20) return feminino && (n === 1 || n === 2) ? (n === 1 ? 'uma' : 'duas') : ATE_19[n];
  if (n < 100) return DEZENAS[Math.floor(n / 10)] + (n % 10 ? ' e ' + numero(n % 10, feminino) : '');
  if (n === 100) return 'cem';
  if (n < 1000) return CENTENAS[Math.floor(n / 100)] + (n % 100 ? ' e ' + numero(n % 100, feminino) : '');
  return String(n);
}

const ult = (lista) => lista[lista.length - 1];

export const juntar = (itens, liga = ' e ') => (itens.length <= 1 ? itens.join('') : itens.slice(0, -1).join(', ') + liga + ult(itens));
export const maiuscula = (texto) => texto.slice(0, 1).toUpperCase() + texto.slice(1);

function parteDoDia(minutos) {
  const h = Math.floor(minutos / 60);
  return h === 12 ? 'meio' : h < 12 ? 'manha' : h < 19 ? 'tarde' : 'noite';
}

/* 540 vira 'nove da manhã'; 930 vira 'três e meia da tarde'; 720 vira 'meio-dia' */
export function hora(minutos, comParte = true) {
  const h = Math.floor(minutos / 60), m = minutos % 60;
  let texto = h === 12 ? 'meio-dia' : h === 0 ? 'meia-noite' : numero(h < 13 ? h : h - 12, true);
  if (m === 30) texto += ' e meia'; else if (m) texto += ' e ' + numero(m);
  return texto + (comParte ? SUFIXO[parteDoDia(minutos)] : '');
}

export function asHora(minutos, comParte = true) {
  const h = Math.floor(minutos / 60);
  return (h === 12 ? 'ao ' : h === 0 || h === 1 || h === 13 ? 'à ' : 'às ') + hora(minutos, comParte);
}

export function dasAs(abre, fecha) {
  const h = Math.floor(abre / 60);
  return (h === 12 ? 'do ' : h === 1 || h === 13 ? 'da ' : 'das ') + hora(abre) + ' ' + asHora(fecha);
}

/* [540, 780, 1110] vira 'às nove da manhã, à uma e às seis e meia da tarde'. Com liga ' ou ', vira pergunta.
   A parte do dia é dita uma vez, no último horário de cada parte. */
export function listaDeHoras(horas, liga = ' e ') {
  return juntar(horas.map((h, i) => asHora(h, i + 1 === horas.length || parteDoDia(horas[i + 1]) !== parteDoDia(h))), liga);
}

/* 'hoje', 'amanhã' ou 'sexta-feira, dia oito'. Com artigo: 'na sexta-feira, dia oito' */
export function dia(d, hoje, comArtigo = false) {
  const longe = cal.distancia(hoje, d);
  if (longe === 0) return 'hoje';
  if (longe === 1) return 'amanhã';
  const [, mes, n] = cal.partes(d), s = cal.semana(d);
  let texto = SEMANA[s] + ', dia ' + (n === 1 ? 'primeiro' : numero(n));
  if (mes !== cal.partes(hoje)[1]) texto += ' de ' + MESES[mes];
  return (comArtigo ? (s === 0 || s === 6 ? 'no ' : 'na ') : '') + texto;
}

export function preco(centavos) {
  const reais = Math.floor(centavos / 100), cent = centavos % 100;
  return (reais === 1 ? 'um real' : numero(reais) + ' reais') + (cent ? ' e ' + numero(cent) + ' centavos' : '');
}

export const cumprimento = (minutos) => (minutos >= 5 * 60 && minutos < 12 * 60 ? 'bom dia' : minutos >= 12 * 60 && minutos < 18 * 60 ? 'boa tarde' : 'boa noite');

/* monta 'de terça a sexta, das nove da manhã às sete da noite, e sábado, ...' a partir do cadastro */
export function funcionamento(negocio) {
  const ordem = ['seg', 'ter', 'qua', 'qui', 'sex', 'sab', 'dom'], grupos = [];
  for (const c of ordem) {
    const horario = negocio.funcionamento[c], ultimo = ult(grupos);
    if (!horario) grupos.push([[], null]); // dia fechado separa os grupos
    else if (ultimo && ultimo[1] && ultimo[1][0] === horario[0] && ultimo[1][1] === horario[1]) ultimo[0].push(c);
    else grupos.push([[c], horario]);
  }
  const partes = [];
  for (const [dias, horario] of grupos) {
    if (!dias.length) continue;
    const nomes = dias.map((c) => SEMANA_CURTA[c]);
    partes.push((nomes.length > 2 ? 'de ' + nomes[0] + ' a ' + ult(nomes) : juntar(nomes)) + ', ' + dasAs(cal.minutos(horario[0]), cal.minutos(horario[1])));
  }
  const fechados = ['dom', ...ordem.slice(0, -1)].filter((c) => !negocio.funcionamento[c]).map((c) => SEMANA_CURTA[c]);
  let texto = 'O ' + negocio.quem + ' atende ' + partes.join(', e ') + '.';
  if (fechados.length) texto += ' ' + maiuscula(juntar(fechados)) + ' não abre.';
  if ((negocio.feriados || []).length) texto += ' Em feriado nacional também não.';
  return texto;
}
