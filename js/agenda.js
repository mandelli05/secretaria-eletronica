/* Secretária eletrônica · a agenda da página: o que está livre, e marcar, remarcar e cancelar sem deixar dois
   clientes no mesmo horário. No servidor ela fica num banco (secretaria/agenda.py); aqui, na memória.
   `agora` é sempre um par [dia AAAA-MM-DD, minutos desde a meia-noite]. */
import * as cal from './calendario.js';

export class Agenda {
  constructor(negocio, horarios = [], proximoId = null) {
    this.negocio = negocio;
    this.grade = negocio.grade_min;
    this.servicos = new Map(negocio.servicos.map((s) => [s.id, s]));
    this.horarios = horarios.map((x) => ({ ...x }));
    this.proximoId = proximoId ?? this.horarios.reduce((m, x) => Math.max(m, x.id), 0) + 1;
  }

  // ------------------------------------------------------------------ consultas

  /* feriado de data fixa, cadastrado como mês-dia. Nesses dias a barbearia não abre */
  feriado(dia) { return (this.negocio.feriados || []).includes(dia.slice(5)); }

  aberto(dia) {
    const horario = this.feriado(dia) ? null : this.negocio.funcionamento[cal.chave(dia)];
    return horario ? [cal.minutos(horario[0]), cal.minutos(horario[1])] : null;
  }

  conferirDia(dia, agora) {
    if (dia < agora[0]) return 'passado';
    if (cal.distancia(agora[0], dia) > this.negocio.horizonte_dias) return 'longe';
    if (!this.aberto(dia)) return 'fechado';
    return null;
  }

  /* devolve o motivo da recusa, ou null se o horário pode ser marcado */
  conferir(dia, inicio, servico, agora, ignorar = null) {
    if (!this.servicos.has(servico)) return 'servico';
    const motivo = this.conferirDia(dia, agora);
    if (motivo) return motivo;
    const [abre, fecha] = this.aberto(dia), fim = inicio + this.servicos.get(servico).minutos;
    if (inicio % this.grade) return 'grade';
    if (inicio < abre || fim > fecha) return 'expediente';
    if (dia === agora[0] && inicio < agora[1] + this.negocio.antecedencia_min) return 'passado';
    for (const [a, b] of this.negocio.pausas[cal.chave(dia)] || []) if (inicio < cal.minutos(b) && fim > cal.minutos(a)) return 'pausa';
    if (this.horarios.some((x) => x.dia === dia && x.id !== ignorar && inicio < x.fim && fim > x.inicio)) return 'ocupado';
    return null;
  }

  livres(dia, servico, agora, ignorar = null) {
    const aberto = this.aberto(dia), livres = [];
    if (!aberto || !this.servicos.has(servico)) return livres;
    for (let m = aberto[0]; m < aberto[1]; m += this.grade) if (this.conferir(dia, m, servico, agora, ignorar) === null) livres.push(m);
    return livres;
  }

  proximoDiaComVaga(depoisDe, servico, agora, ignorar = null) {
    const ontem = cal.somar(agora[0], -1);
    let dia = depoisDe > ontem ? depoisDe : ontem;
    for (let i = 0; i <= this.negocio.horizonte_dias; i++) {
      dia = cal.somar(dia, 1);
      if (this.conferirDia(dia, agora) === 'longe') return null;
      if (this.livres(dia, servico, agora, ignorar).length) return dia;
    }
    return null;
  }

  /* os horários que ainda vão acontecer, marcados por esse telefone */
  doTelefone(telefone, agora) {
    if (!telefone) return [];
    return this.horarios.filter((x) => x.telefone === telefone && (x.dia > agora[0] || (x.dia === agora[0] && x.inicio >= agora[1])))
      .sort((a, b) => (a.dia < b.dia ? -1 : a.dia > b.dia ? 1 : a.inicio - b.inicio)).map((x) => ({ ...x }));
  }

  nomeDoTelefone(telefone) {
    if (!telefone) return null;
    const meus = this.horarios.filter((x) => x.telefone === telefone);
    return meus.length ? meus.reduce((a, b) => (b.id > a.id ? b : a)).nome : null;
  }

  doDia(dia) { return this.horarios.filter((x) => x.dia === dia).sort((a, b) => a.inicio - b.inicio).map((x) => ({ ...x })); }

  todos() { return [...this.horarios].sort((a, b) => (a.dia < b.dia ? -1 : a.dia > b.dia ? 1 : a.inicio - b.inicio)).map((x) => ({ ...x })); }

  // ------------------------------------------------------------------ mudanças

  marcar(dia, inicio, servico, nome, telefone, agora) {
    const motivo = this.conferir(dia, inicio, servico, agora);
    if (motivo) return { ok: false, motivo };
    const novo = { id: this.proximoId++, dia, inicio, fim: inicio + this.servicos.get(servico).minutos, servico, nome, telefone };
    this.horarios.push(novo);
    return { ok: true, horario: { ...novo } };
  }

  remarcar(id, telefone, dia, inicio, agora) {
    const atual = this.horarios.find((x) => x.id === id && x.telefone === telefone);
    if (!atual) return { ok: false, motivo: 'nao_achei' };
    const motivo = this.conferir(dia, inicio, atual.servico, agora, id);
    if (motivo) return { ok: false, motivo };
    const antes = { ...atual };
    Object.assign(atual, { dia, inicio, fim: inicio + this.servicos.get(atual.servico).minutos });
    return { ok: true, horario: { ...atual }, antes };
  }

  cancelar(id, telefone) {
    const i = this.horarios.findIndex((x) => x.id === id && x.telefone === telefone);
    if (i < 0) return { ok: false, motivo: 'nao_achei' };
    const [atual] = this.horarios.splice(i, 1);
    return { ok: true, horario: { ...atual } };
  }
}
