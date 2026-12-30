/* Secretária eletrônica · contas com datas. Os dias andam como texto AAAA-MM-DD e as horas como minutos desde a meia-noite. */

export const CHAVES = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sab']; // o índice é o dia da semana, com domingo = 0

const DIA_MS = 86400000, dois = (n) => String(n).padStart(2, '0');
const resto = (a, b) => ((a % b) + b) % b;

export const partes = (dia) => dia.split('-').map(Number);
const emMs = (dia) => { const [a, m, d] = partes(dia); return Date.UTC(a, m - 1, d); };
const deMs = (ms) => { const x = new Date(ms); return `${x.getUTCFullYear()}-${dois(x.getUTCMonth() + 1)}-${dois(x.getUTCDate())}`; };

export const somar = (dia, n) => deMs(emMs(dia) + n * DIA_MS);
/* dia da semana, com domingo = 0 e sábado = 6 */
export const semana = (dia) => new Date(emMs(dia)).getUTCDay();
export const chave = (dia) => CHAVES[semana(dia)];
export const distancia = (de, ate) => Math.round((emMs(ate) - emMs(de)) / DIA_MS);

export function montar(ano, mes, d) {
  if (!(mes >= 1 && mes <= 12 && d >= 1 && d <= 31 && ano >= 1 && ano <= 9999)) return null;
  const x = new Date(Date.UTC(ano, mes - 1, d));
  x.setUTCFullYear(ano); // anos abaixo de 100 não viram 19xx
  return x.getUTCMonth() === mes - 1 && x.getUTCDate() === d ? `${String(ano).padStart(4, '0')}-${dois(mes)}-${dois(d)}` : null;
}

/* '15 de janeiro': se o ano não foi dito, é a próxima vez que essa data acontece */
export function diaEMes(hoje, d, mes, ano) {
  if (ano !== null && ano !== undefined) return montar(ano, mes, d);
  const este = partes(hoje)[0], achou = montar(este, mes, d);
  return achou !== null && achou >= hoje ? achou : montar(este + 1, mes, d);
}

/* 'dia 15': o próximo dia 15, contando de hoje */
export function proximoDiaDoMes(hoje, d) {
  let [ano, mes] = partes(hoje);
  for (let i = 0; i < 14; i++) {
    const achou = montar(ano, mes, d);
    if (achou !== null && achou >= hoje) return achou;
    if (++mes > 12) { mes = 1; ano++; }
  }
  return null;
}

/* 'sexta' é a próxima sexta depois de hoje. 'sexta da semana que vem' é a da semana seguinte, que começa na segunda */
export function proximaSemana(hoje, diaDaSemana, queVem) {
  const hojeE = semana(hoje);
  if (queVem) return somar(hoje, (resto(1 - hojeE, 7) || 7) + resto(diaDaSemana - 1, 7));
  return somar(hoje, resto(diaDaSemana - hojeE, 7) || 7);
}

export const minutos = (texto) => { const [h, m] = texto.split(':').map(Number); return h * 60 + m; };
