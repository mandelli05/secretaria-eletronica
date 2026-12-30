/* Secretária eletrônica · o atendente: conduz a ligação. Pergunta o que falta, oferece horário, lê de volta e só
   grava depois do sim. É a mesma lógica de secretaria/atendente.py; um teste roda as mesmas ligações nos dois.

   Ele recebe fichas (do ouvido, das teclas ou de um modelo de linguagem) e devolve falas. Nunca escreve na agenda
   por conta própria: toda gravação sai de `efetivar`, que só é chamado depois de um sim dado com a leitura inteira
   ouvida. E esse sim não pode vir de um modelo. */
import * as cal from './calendario.js';
import * as fala from './fala.js';
import { entendeu, fichaVazia, limpar, temDado } from './ouvido.js';

const INFORMACOES = ['preco', 'funcionamento', 'endereco', 'meu_horario'];
const INTENCOES = [...INFORMACOES, 'marcar', 'remarcar', 'cancelar', 'pessoa', 'despedida', 'repetir'];
const resposta = (falas = []) => ({ falas, eventos: [], fim: null });

export class Atendente {
  constructor(negocio, agenda, telefone = '') {
    Object.assign(this, { negocio, agenda, telefone, quem: negocio.quem, agora: ['', 0], nome: null,
      esperando: null, // servico, dia, hora, nome, confirmar, mudar, mais, quer_marcar
      tropecos: 0, ultimas: [],
      gravado: null, // o último horário marcado ou remarcado nesta ligação
      ouviuTudo: true, chaveDaLeitura: '', serviu: true, informou: null,
      quaseSim: false, // veio um sim com mais coisa na frase: não vale como sim
      pediuTempo: false }); // "vou pensar", "espera"
    this.servicos = new Map(negocio.servicos.map((s) => [s.id, s]));
    this.zerar();
  }

  zerar() {
    Object.assign(this, { fluxo: null, // marcar ou remarcar
      servico: null, dia: null, hora: null, periodo: null, desde: null, ate: null,
      alvo: null, // o horário que vai ser remarcado ou cancelado
      ofertas: [],
      proposta: null, // marcar, remarcar ou cancelar: o que está esperando o sim
      relativo: null }); // acabou de pedir "mais cedo" ou "mais tarde"
  }

  estado() {
    return { fluxo: this.fluxo, servico: this.servico, dia: this.dia, hora: this.hora, nome: this.nome, esperando: this.esperando, proposta: this.proposta };
  }

  // ------------------------------------------------------------------ entradas

  abrir(agora) {
    this.agora = agora;
    return this.guardar(resposta([this.negocio.nome + ', ' + fala.cumprimento(agora[1]) + '.',
      'Aqui é a secretária eletrônica. Eu marco, remarco e cancelo horário.', 'O que você precisa?']));
  }

  /* zero chama uma pessoa. Um é sim, dois é não */
  tecla(digito, agora) {
    const f = fichaVazia();
    if (digito === '0') f.intencao = 'pessoa'; else if (digito === '1') f.sim = true; else if (digito === '2') f.sim = false;
    return this.receber(f, agora);
  }

  /* a pessoa falou por cima. Se cortou a leitura antes da hora, o sim que vier não vale */
  interrompeu(ouvido) {
    if (this.esperando === 'confirmar' && !limpar(ouvido).includes(limpar(this.chaveDaLeitura))) this.ouviuTudo = false;
  }

  /* uma fala de quem ligou, já em ficha. `deModelo` avisa que a ficha veio de um modelo de linguagem */
  receber(ficha, agora, deModelo = false) {
    this.agora = agora;
    const f = this.sanear(ficha), r = resposta();
    if (deModelo && this.esperando === 'confirmar') {
      // O sim que grava tem que ter sido ouvido pelas regras ou apertado no teclado.
      // Um modelo pode corrigir dia, hora ou serviço, e a leitura recomeça. Confirmar, não.
      if (f.sim === true) f.sim = null;
      if (f.intencao === 'cancelar' || f.intencao === 'marcar') f.intencao = null;
    }
    // "Sim, mas...": veio mais coisa na frase e o ouvido não entendeu, ou veio um pedido solto ("depois do almoço?").
    // Na dúvida, não é sim: os dados da fala ainda valem, o sim não.
    this.quaseSim = this.esperando === 'confirmar' && f.sim === true && (f.sobra.length > 0 || (f.periodo !== null && f.hora === null)
      || f.desde !== null || f.ate !== null || f.ordinal !== null);
    if (this.quaseSim) f.sim = null;
    if (f.intencao === 'pessoa') return this.passar(r, 'Vou passar para o ' + this.quem + '. Um instante.');
    if (f.intencao === 'repetir' && !temDado({ ...f, campo: null })) { r.falas = this.ultimas.length ? [...this.ultimas] : ['Pode falar.']; return r; } // "pode repetir a hora?" também é repetir
    this.pediuTempo = f.duvida;
    this.serviu = entendeu(f);
    if (this.serviu) this.decidir(f, r); else this.tropeco(r, this.quaseSim ? 'Não peguei tudo.' : null);
    if (this.serviu) this.tropecos = 0;
    return this.guardar(r);
  }

  /* a ficha pode vir de um modelo de linguagem. O que não tem cara de dado válido é jogado fora */
  sanear(f) {
    const inteiro = (v, minimo, maximo) => (Number.isInteger(v) && v >= minimo && v <= maximo ? v : null);
    const texto = (v) => (typeof v === 'string' ? v : null);
    let dia = texto(f.dia);
    if (dia !== null) {
      const pedacos = dia.split('-');
      const valido = dia.length === 10 && pedacos.length === 3 && pedacos.every((x) => /^\d+$/.test(x));
      dia = valido && cal.montar(Number(pedacos[0]), Number(pedacos[1]), Number(pedacos[2])) === dia ? dia : null;
    }
    const nome = texto(f.nome) ? texto(f.nome).trim().split(/\s+/).join(' ').slice(0, 60) : null;
    return { intencao: INTENCOES.includes(f.intencao) ? f.intencao : null,
      sim: typeof f.sim === 'boolean' ? f.sim : null,
      servico: texto(f.servico) !== null && this.servicos.has(f.servico) ? f.servico : null,
      dia, hora: inteiro(f.hora, 0, 1439),
      periodo: ['manha', 'tarde', 'noite'].includes(f.periodo) ? f.periodo : null,
      desde: inteiro(f.desde, 0, 1439), ate: inteiro(f.ate, 0, 1439), ordinal: inteiro(f.ordinal, -1, 9),
      campo: ['dia', 'hora', 'servico', 'nome'].includes(f.campo) ? f.campo : null,
      nome: nome || null, saudou: f.saudou === true,
      relativo: ['cedo', 'tarde'].includes(f.relativo) ? f.relativo : null, junto: f.junto === true, duvida: f.duvida === true,
      sobra: Array.isArray(f.sobra) ? f.sobra.filter((x) => typeof x === 'string').slice(0, 20) : [] };
  }

  // ------------------------------------------------------------------ a decisão de cada fala

  decidir(f, r) {
    const e = this.esperando;
    if (INFORMACOES.includes(f.intencao)) { this.informar(f, r); return this.retomar(r); }
    if (e === 'confirmar') return this.naConfirmacao(f, r);
    if (e === 'mudar') return this.noMudar(f, r);
    if (f.intencao === 'cancelar') return this.fluxo ? this.desistir(r) : this.proporCancelar(r, f);
    if (f.intencao === 'remarcar') return this.fluxo ? this.noMudar(f, r) : this.comecarRemarcar(f, r);
    if (f.intencao === 'despedida' && !temDado(f)) return this.tchau(r);
    if ((e === 'mais' || e === 'quer_marcar') && f.sim === false && !temDado(f) && f.intencao === null) return this.tchau(r);
    if (e === 'quer_marcar' && f.sim === true && !temDado(f)) { this.fluxo = 'marcar'; return this.andar(r); }
    if (f.intencao === 'marcar' || this.fluxo || f.servico || f.dia || f.hora !== null || f.periodo || f.desde !== null || f.ate !== null) {
      if (!this.fluxo) this.fluxo = 'marcar';
      if (!this.absorver(f) && f.intencao === null && !this.respondeu(f, e)) return this.solto(f, r);
      return this.andar(r);
    }
    if (e === 'mais' && f.sim === true) { r.falas.push('Pode falar.'); this.esperando = null; return undefined; }
    return this.solto(f, r);
  }

  /* dentro de um fluxo, a fala trouxe alguma coisa que serve para a pergunta que estava no ar? */
  respondeu(f, e) {
    return Boolean(f.servico || f.dia || f.hora !== null || f.periodo || f.desde !== null || f.ate !== null || (e === 'nome' && f.nome));
  }

  /* um sim, um não ou um oi que não responde à pergunta que estava no ar */
  solto(f, r) {
    const e = this.esperando;
    if (e === 'hora' && f.campo === 'dia') { this.dia = null; this.hora = null; this.ofertas = []; this.andar(r); } // "pode ser outro dia?", no meio das ofertas
    else if (e === 'hora' && f.sim === true && this.ofertas.length > 1 && f.campo !== 'hora') this.tropeco(r, 'Qual deles: ' + fala.listaDeHoras(this.ofertas, ' ou ') + '?');
    else if (e === 'hora' && (f.sim === false || f.campo === 'hora')) { this.ofertas = []; r.falas.push('Tudo bem. Que horas fica melhor para você?'); }
    else if (['servico', 'dia', 'hora', 'nome'].includes(e)) this.tropeco(r);
    else {
      if (f.nome) this.nome = f.nome;
      this.esperando = null;
      r.falas.push((f.saudou ? 'Oi! ' : '') + 'Você quer marcar, remarcar ou cancelar um horário?');
    }
  }

  // ------------------------------------------------------------------ informações

  informar(f, r) {
    this.informou = f.intencao;
    if (f.intencao === 'preco') {
      if (f.servico || this.servico) {
        const s = this.servicos.get(f.servico || this.servico);
        r.falas.push(fala.maiuscula(s.artigo) + ' ' + s.nome + ' custa ' + fala.preco(s.preco) + '.');
      } else {
        const todos = this.negocio.servicos;
        r.falas.push(fala.maiuscula(fala.juntar(todos.map((s, i) => s.artigo + ' ' + s.nome + (i === 0 ? ' custa ' : ' ') + fala.preco(s.preco)))) + '.');
      }
    } else if (f.intencao === 'funcionamento') {
      if (f.dia) {
        const aberto = this.agenda.aberto(f.dia), quando = this.quando(f.dia);
        r.falas.push(aberto ? quando + ' o ' + this.quem + ' atende ' + fala.dasAs(aberto[0], aberto[1]) + '.' : quando + ' a barbearia não abre.');
      } else r.falas.push(fala.funcionamento(this.negocio));
    } else if (f.intencao === 'endereco') {
      r.falas.push('A ' + this.negocio.nome + ' fica ' + this.negocio.endereco_falado + '.');
    } else {
      const meus = this.agenda.doTelefone(this.telefone, this.agora);
      if (!meus.length) { if (this.esperando !== 'confirmar') r.falas.push('Não achei horário marcado neste número.'); } // no meio da leitura, "que horas ficou?" só pede para ler de novo
      else {
        const marcado = this.servicos.get(meus[0].servico).artigo === 'a' ? ' marcada para ' : ' marcado para ';
        r.falas.push('Você tem ' + this.servicoDiaHora(meus[0], marcado) + '.');
        if (meus.length > 1) r.falas.push('E tem mais ' + fala.numero(meus.length - 1) + ' depois desse.');
      }
    }
  }

  /* depois de responder uma pergunta, volta para o que estava fazendo */
  retomar(r) {
    if (this.proposta === 'cancelar') return this.proporCancelar(r);
    if (this.esperando === 'mudar') r.falas.push('Quer mudar o dia, a hora ou o serviço?');
    else if (this.fluxo) this.andar(r);
    else if (this.gravado || this.esperando === 'mais' || this.informou === 'meu_horario') { r.falas.push('Posso ajudar em mais alguma coisa?'); this.esperando = 'mais'; }
    else { r.falas.push('Quer marcar um horário?'); this.esperando = 'quer_marcar'; }
    return undefined;
  }

  // ------------------------------------------------------------------ marcar e remarcar

  /* guarda o que a fala trouxe. Devolve se mudou serviço, dia, hora ou nome */
  absorver(f) {
    let mudou = false;
    if (f.servico && f.servico !== this.servico && this.fluxo !== 'remarcar') {
      if (!(f.junto && this.servico)) { this.servico = f.servico; mudou = true; }
      else if ([f.servico, this.servico].sort().join() === 'barba,corte' && this.servicos.has('completo')) { this.servico = 'completo'; mudou = true; } // "a barba também": soma com o corte que já estava pedido
    }
    if (f.dia && f.dia !== this.dia) { this.dia = f.dia; this.ofertas = []; mudou = true; }
    let base = null; // "tem mais tarde?": mais tarde do que a hora que estava na conversa
    if (f.relativo && f.hora === null) base = this.hora !== null ? this.hora : this.ofertas.length ? (f.relativo === 'tarde' ? Math.max : Math.min)(...this.ofertas) : null;
    if (base !== null) {
      const grade = this.negocio.grade_min;
      this.periodo = null;
      if (f.relativo === 'tarde') { this.desde = base + grade; this.ate = null; } else { this.desde = null; this.ate = base - grade; }
      this.hora = null; this.ofertas = []; this.relativo = f.relativo; mudou = true;
    } else if (f.periodo && f.hora === null) {
      this.periodo = f.periodo;
      if (this.hora !== null && !this.cabe(this.hora)) { this.hora = null; mudou = true; }
    }
    if (f.desde !== null) this.desde = f.desde;
    if (f.ate !== null) this.ate = f.ate;
    if ((f.desde !== null || f.ate !== null) && f.hora === null && this.hora !== null && !this.cabe(this.hora)) { this.hora = null; mudou = true; }
    if (f.hora !== null && f.hora !== this.hora) { this.hora = f.hora; mudou = true; }
    if (this.esperando === 'hora' && this.hora === null && this.ofertas.length && f.hora === null) {
      if (f.ordinal !== null) {
        const i = f.ordinal > 0 ? f.ordinal - 1 : this.ofertas.length - 1;
        if (i >= 0 && i < this.ofertas.length) { this.hora = this.ofertas[i]; mudou = true; }
      } else if (f.sim === true && this.ofertas.length === 1) { this.hora = this.ofertas[0]; mudou = true; }
    }
    if (f.nome && f.nome !== this.nome) { this.nome = f.nome; mudou = true; }
    return mudou;
  }

  cabe(hora) {
    if (this.periodo === 'manha' && hora >= 12 * 60) return false;
    if (this.periodo === 'tarde' && hora < 12 * 60) return false;
    if (this.periodo === 'noite' && hora < 18 * 60) return false;
    if (this.desde !== null && hora < this.desde) return false;
    if (this.ate !== null && hora > this.ate) return false;
    return true;
  }

  /* o próximo passo do fluxo: perguntar o que falta, oferecer horário ou ler de volta */
  andar(r) {
    const { agenda, agora } = this, hoje = agora[0], ignorar = this.alvo ? this.alvo.id : null;
    this.proposta = null;
    if (!this.servico) return this.perguntar(r, 'servico', 'Qual serviço: ' + this.listaDeServicos() + '?');
    if (!this.dia) return this.perguntar(r, 'dia', this.fluxo === 'remarcar' ? 'Para que dia você quer passar?' : 'Para que dia?');
    let motivo = agenda.conferirDia(this.dia, agora);
    if (motivo) {
      const texto = { passado: 'Esse dia já passou.',
        longe: 'Eu só marco até ' + fala.numero(this.negocio.horizonte_dias) + ' dias para a frente.',
        fechado: this.quando(this.dia) + (agenda.feriado(this.dia) ? ' é feriado, e' : '') + ' a barbearia não abre.' }[motivo];
      this.dia = this.hora = null;
      return this.perguntar(r, 'dia', texto, 'Que outro dia fica bom?');
    }
    let livres = agenda.livres(this.dia, this.servico, agora, ignorar);
    if (!livres.length) {
      const outro = agenda.proximoDiaComVaga(this.dia, this.servico, agora, ignorar);
      if (!outro) { this.passar(r, 'Não tenho vaga nos próximos dias. Vou passar para o ' + this.quem + '.'); return undefined; }
      r.falas.push(fala.maiuscula(fala.dia(this.dia, hoje)) + ' não tem mais vaga para ' + this.servicos.get(this.servico).nome + '.');
      this.dia = outro; this.hora = null;
      livres = agenda.livres(this.dia, this.servico, agora, ignorar);
    }
    if (this.hora === null) return this.oferecer(r, livres);
    motivo = agenda.conferir(this.dia, this.hora, this.servico, agora, ignorar);
    if (motivo) return this.recusarHora(r, motivo, livres);
    if (this.fluxo === 'marcar' && !this.nome) {
      this.nome = agenda.nomeDoTelefone(this.telefone);
      if (!this.nome) return this.perguntar(r, 'nome', 'Em nome de quem?');
    }
    return this.ler(r);
  }

  perguntar(r, oQue, ...falas) { r.falas.push(...falas); this.esperando = oQue; }

  oferecer(r, livres) {
    const hoje = this.agora[0];
    let cabem = livres.filter((h) => this.cabe(h)), relativo = this.relativo;
    this.relativo = null;
    if (!cabem.length) {
      if (relativo) r.falas.push((relativo === 'tarde' ? 'Mais tarde' : 'Mais cedo') + ' que isso não tenho vaga.');
      else r.falas.push(this.periodo === 'noite' ? 'À noite a barbearia não abre.' : 'Nesse horário não tenho vaga ' + fala.dia(this.dia, hoje, true) + '.');
      this.periodo = this.desde = this.ate = relativo = null;
      cabem = livres;
    }
    // quem pediu mais tarde ou mais cedo quer os horários mais perto do que estava na conversa
    this.ofertas = relativo === 'tarde' ? cabem.slice(0, 3) : relativo === 'cedo' ? cabem.slice(-3) : Atendente.tres(cabem);
    const quando = fala.maiuscula(fala.dia(this.dia, hoje));
    r.falas.push(this.ofertas.length === 1 ? quando + ', só tenho ' + fala.asHora(this.ofertas[0]) + '. Serve?'
      : quando + ', tenho ' + fala.listaDeHoras(this.ofertas) + '. Qual fica melhor?');
    this.esperando = 'hora';
  }

  /* até três horários para oferecer: um cedo, um no meio e um tarde */
  static tres(horas) {
    if (horas.length <= 3) return [...horas];
    const manha = horas.filter((h) => h < 12 * 60), tarde = horas.filter((h) => h >= 12 * 60);
    if (manha.length && tarde.length) {
      const terceiro = tarde.length > 1 ? tarde[tarde.length - 1] : manha[manha.length - 1];
      return [...new Set([manha[0], tarde[0], terceiro])].sort((a, b) => a - b);
    }
    return [horas[0], horas[Math.floor(horas.length / 2)], horas[horas.length - 1]];
  }

  recusarHora(r, motivo, livres) {
    const pedida = this.hora;
    this.hora = null;
    this.esperando = 'hora';
    if (motivo === 'expediente') {
      const aberto = this.agenda.aberto(this.dia);
      r.falas.push('Nesse horário a barbearia está fechada.');
      r.falas.push(this.quando(this.dia) + ' o ' + this.quem + ' atende ' + fala.dasAs(aberto[0], aberto[1]) + '. Que horas fica bom?');
      this.ofertas = [];
      return;
    }
    let perto = [];
    if (motivo === 'grade') {
      const grade = this.negocio.grade_min, base = Math.floor(pedida / grade) * grade;
      perto = [base, base + grade].filter((h) => livres.includes(h));
      r.falas.push(grade === 30 ? 'Eu marco de meia em meia hora.' : 'Eu só marco em hora cheia.');
    } else r.falas.push(motivo === 'passado' ? 'Esse horário já passou.' : fala.maiuscula(fala.asHora(pedida)) + ' não tenho vaga.');
    if (!perto.length) perto = [...livres.filter((h) => h < pedida).slice(-1), ...livres.filter((h) => h > pedida).slice(0, 1)];
    this.ofertas = perto;
    r.falas.push(perto.length === 1 ? 'Tenho ' + fala.asHora(perto[0]) + '. Serve?' : 'Tenho ' + fala.listaDeHoras(perto, ' ou ') + '. Serve algum?');
  }

  /* a leitura de volta. Depois dela, só um sim grava */
  ler(r, curto = false) {
    const hoje = this.agora[0], s = this.servicos.get(this.servico), quando = fala.dia(this.dia, hoje) + ', ' + fala.asHora(this.hora);
    const antigo = () => fala.dia(this.alvo.dia, hoje) + ', ' + fala.asHora(this.alvo.inicio);
    if (curto && this.fluxo === 'remarcar') r.falas.push('Só para garantir: ' + this.seu(s) + ' sai de ' + antigo() + ', e vai para ' + quando + '.');
    else if (curto) r.falas.push('Só para garantir: ' + s.nome + ', ' + quando + '.');
    else if (this.fluxo === 'remarcar') r.falas.push('Então eu passo ' + this.seu(s) + ' de ' + antigo() + ', para ' + quando + '.');
    else r.falas.push('Então fica assim: ' + s.nome + ', ' + quando + ', no nome de ' + this.nome + '.');
    r.falas.push('Posso confirmar?');
    this.proposta = this.fluxo; this.esperando = 'confirmar';
    this.ouviuTudo = true; this.chaveDaLeitura = fala.hora(this.hora);
  }

  comecarRemarcar(f, r) {
    const meus = this.agenda.doTelefone(this.telefone, this.agora);
    if (!meus.length) { r.falas.push('Não achei horário marcado neste número. Quer marcar um?'); this.esperando = 'quer_marcar'; return; }
    this.zerar();
    this.fluxo = 'remarcar'; this.alvo = meus[0];
    this.servico = meus[0].servico; this.nome = meus[0].nome;
    r.falas.push('Achei o seu horário: ' + this.servicoDiaHora(meus[0]) + '.');
    if (f.dia === meus[0].dia && (f.hora === null || f.hora === meus[0].inicio)) f.dia = f.hora = null; // "meu horário de sexta" fala do horário antigo, não do novo
    this.absorver(f);
    this.andar(r);
  }

  // ------------------------------------------------------------------ cancelar

  proporCancelar(r, f = null) {
    let meus = this.proposta === 'cancelar' && this.alvo ? [this.alvo] : this.agenda.doTelefone(this.telefone, this.agora);
    if (f && meus.length > 1) { const batem = meus.filter((h) => this.eEsse(h, f)); if (batem.length) meus = batem; } // "quero cancelar o de sábado": entre os horários do telefone, o que bate
    if (!meus.length) {
      r.falas.push('Não achei horário marcado neste número.', 'Posso ajudar em mais alguma coisa?');
      this.esperando = 'mais';
      return;
    }
    this.zerar();
    this.alvo = meus[0]; this.proposta = 'cancelar'; this.esperando = 'confirmar';
    r.falas.push('Achei o seu horário: ' + this.servicoDiaHora(meus[0]) + '.', 'Posso cancelar?');
    this.ouviuTudo = true; this.chaveDaLeitura = fala.hora(meus[0].inicio);
  }

  // ------------------------------------------------------------------ a confirmação

  naConfirmacao(f, r) {
    if (f.intencao === 'despedida' && f.sim !== true && !temDado(f)) return this.tchau(r);
    const quase = this.quaseSim ? 'Não peguei tudo.' : null;
    if (this.proposta === 'cancelar') {
      if (f.intencao === 'remarcar') { this.proposta = null; return this.comecarRemarcar(f, r); }
      if (f.sim === false) {
        this.zerar();
        r.falas.push('Tudo bem, continua marcado.', 'Posso ajudar em mais alguma coisa?');
        this.esperando = 'mais';
      } else if (!this.eEsse(this.alvo, f)) { // "sim, o de sábado", e o horário lido era o de sexta
        const outro = this.agenda.doTelefone(this.telefone, this.agora).filter((h) => h.id !== this.alvo.id && this.eEsse(h, f));
        if (outro.length === 1) {
          this.alvo = outro[0];
          r.falas.push('Achei o outro: ' + this.servicoDiaHora(this.alvo) + '.', 'Posso cancelar?');
          this.ouviuTudo = true; this.chaveDaLeitura = fala.hora(this.alvo.inicio);
        } else this.tropeco(r, 'Só para garantir.');
      } else if (f.sim === true) this.seOuviu(r);
      else if (f.intencao === 'cancelar') this.tropeco(r, 'Só para garantir.'); // "cancela" ainda não é um sim: lê de novo e pergunta
      else this.tropeco(r, quase);
      return undefined;
    }
    if (this.absorver(f)) return this.andar(r);
    if (f.intencao === 'remarcar' || f.campo) return this.noMudar(f, r);
    if (f.sim === false || f.intencao === 'cancelar') { // antes do sim: "pode cancelar" não confirma
      r.falas.push('Tudo bem, não ' + (this.fluxo === 'remarcar' ? 'mexi' : 'marquei') + '.');
      r.falas.push(this.fluxo === 'marcar' ? 'Quer mudar o dia, a hora ou o serviço?' : 'Quer outro dia ou outra hora?');
      this.esperando = 'mudar'; this.proposta = null;
      return undefined;
    }
    if (f.sim === true) return this.seOuviu(r);
    return this.tropeco(r, quase);
  }

  /* a fala combina com este horário já marcado? Dia, hora ou serviço diferente, ou pedido de outra coisa, não combina */
  eEsse(h, f) {
    const doPeriodo = { manha: h.inicio < 12 * 60, tarde: h.inicio >= 12 * 60, noite: h.inicio >= 18 * 60 };
    return (f.dia === null || f.dia === h.dia) && (f.hora === null || f.hora === h.inicio) && (f.servico === null || f.servico === h.servico)
      && (f.periodo === null || doPeriodo[f.periodo]) && f.relativo === null && f.campo === null && f.ordinal === null
      && f.desde === null && f.ate === null && f.intencao !== 'marcar';
  }

  seOuviu(r) {
    if (this.ouviuTudo) return this.efetivar(r);
    if (this.proposta === 'cancelar') {
      r.falas.push('Só para garantir: é para cancelar ' + this.servicoDiaHora(this.alvo) + '.', 'Posso cancelar?');
      this.ouviuTudo = true;
    } else this.ler(r, true);
    return undefined;
  }

  noMudar(f, r) {
    if (f.intencao === 'despedida' && !temDado(f)) return this.tchau(r);
    if (f.intencao === 'cancelar' || (f.sim === false && !temDado(f))) return this.desistir(r);
    if (!this.absorver(f)) {
      if (f.campo === 'dia') this.dia = this.hora = null;
      else if (f.campo === 'hora' || f.intencao === 'remarcar') this.hora = null;
      else if (f.campo === 'servico' && this.fluxo === 'marcar') this.servico = null;
      else if (f.campo === 'nome' && this.fluxo === 'marcar') { this.nome = null; return this.perguntar(r, 'nome', 'Em nome de quem?'); }
      else {
        r.falas.push(this.fluxo === 'marcar' ? 'O que você quer mudar: o dia, a hora ou o serviço?' : 'Você quer outro dia ou outra hora?');
        this.esperando = 'mudar';
        return undefined;
      }
    }
    return this.andar(r);
  }

  desistir(r) {
    this.zerar();
    r.falas.push('Tudo bem, não mexi em nada.', 'Posso ajudar em mais alguma coisa?');
    this.esperando = 'mais';
  }

  // ------------------------------------------------------------------ a única parte que grava

  efetivar(r) {
    const hoje = this.agora[0];
    if (this.proposta === 'cancelar') {
      const feito = this.agenda.cancelar(this.alvo.id, this.telefone);
      if (!feito.ok) r.falas.push('Não achei mais esse horário.');
      else {
        r.eventos.push({ tipo: 'cancelou', horario: feito.horario });
        r.falas.push('Cancelado.');
        if (this.gravado && this.gravado.id === feito.horario.id) this.gravado = null;
      }
    } else if (this.proposta === 'remarcar') {
      const feito = this.agenda.remarcar(this.alvo.id, this.telefone, this.dia, this.hora, this.agora);
      if (!feito.ok) return this.falhou(r);
      r.eventos.push({ tipo: 'remarcou', horario: feito.horario, antes: feito.antes });
      r.falas.push('Remarcado! Ficou para ' + fala.dia(this.dia, hoje) + ', ' + fala.asHora(this.hora) + '.');
      this.gravado = feito.horario;
    } else {
      const feito = this.agenda.marcar(this.dia, this.hora, this.servico, this.nome, this.telefone, this.agora);
      if (!feito.ok) return this.falhou(r);
      r.eventos.push({ tipo: 'marcou', horario: feito.horario });
      r.falas.push('Marcado! ' + fala.maiuscula(this.servicos.get(this.servico).nome) + ' ' + fala.dia(this.dia, hoje, true) + ', ' + fala.asHora(this.hora) + '.');
      this.gravado = feito.horario;
    }
    this.zerar();
    r.falas.push('Posso ajudar em mais alguma coisa?');
    this.esperando = 'mais';
    return undefined;
  }

  /* entre a leitura e o sim, alguém pegou o horário. A agenda recusou; oferece outro */
  falhou(r) {
    r.falas.push('Esse horário acabou de ser ocupado.');
    this.hora = null; this.proposta = null;
    this.andar(r);
  }

  // ------------------------------------------------------------------ fim da ligação e tropeços

  tchau(r) {
    const hoje = this.agora[0];
    if (this.fluxo && !this.gravado) r.falas.push(this.fluxo === 'marcar' ? 'Tudo bem, não marquei nada.' : 'Tudo bem, não mexi em nada.');
    let ate = 'Até logo!';
    if (this.gravado) {
      const longe = fala.dia(this.gravado.dia, hoje);
      ate = longe === 'hoje' ? 'Até mais tarde!' : 'Até ' + longe.split(',')[0] + '!';
    }
    r.falas.push('A ' + this.negocio.nome + ' agradece a ligação. ' + ate);
    r.fim = 'tchau';
  }

  passar(r, texto) { r.falas.push(texto); r.fim = 'pessoa'; return r; }

  /* não entendeu, ou a fala não servia para a pergunta. No terceiro seguido, passa para uma pessoa */
  tropeco(r, dica = null) {
    this.serviu = false;
    this.tropecos += 1;
    if (this.tropecos >= 3) { this.passar(r, 'Vou passar para o ' + this.quem + ', que ele resolve. Um instante.'); return; }
    if (!dica && this.pediuTempo && this.esperando === 'confirmar') dica = 'Sem pressa.';
    r.falas.push(dica || this.dica());
    if (this.tropecos === 2) r.falas.push('Se preferir falar com o ' + this.quem + ', aperte zero.');
    if (this.esperando === 'confirmar') { // o sim tem que vir logo depois da leitura: lê de novo
      if (this.proposta === 'cancelar') {
        r.falas.push('É para cancelar ' + this.servicoDiaHora(this.alvo) + '.', 'Posso cancelar?');
        this.ouviuTudo = true; this.chaveDaLeitura = fala.hora(this.alvo.inicio);
      } else this.ler(r, true);
    }
  }

  dica() {
    const e = this.esperando;
    if (e === 'servico') return 'Não entendi o serviço. Pode ser ' + this.listaDeServicos() + '.';
    if (e === 'dia') return 'Não entendi o dia. Pode dizer, por exemplo, amanhã ou sexta-feira.';
    if (e === 'hora') return 'Não entendi a hora. Pode dizer, por exemplo, ' + (this.ofertas.length ? fala.hora(this.ofertas[0]) : 'três da tarde') + '.'; // uma hora que ela acabou de oferecer
    if (e === 'nome') return 'Não entendi o nome. Pode repetir só o primeiro nome?';
    if (e === 'confirmar') return 'Não entendi. Pode dizer sim ou não, ou apertar um para sim e dois para não.';
    if (e === 'mudar') return 'Não entendi. Quer mudar o dia, a hora ou o serviço?';
    return 'Não entendi. Você quer marcar, remarcar ou cancelar um horário?';
  }

  // ------------------------------------------------------------------ ajudas

  guardar(r) { this.ultimas = [...r.falas]; return r; }

  listaDeServicos() { return fala.juntar(this.negocio.servicos.map((s) => s.nome), ' ou '); }

  /* 'Na sexta-feira, dia oito,' ou 'Hoje': o começo de uma frase sobre um dia */
  quando(dia) {
    const texto = fala.maiuscula(fala.dia(dia, this.agora[0], true));
    return texto + (texto.includes(',') ? ',' : '');
  }

  seu(s) { return (s.artigo === 'a' ? 'a sua ' : 'o seu ') + s.nome; }

  servicoDiaHora(h, liga = ', ') {
    return this.servicos.get(h.servico).nome + liga + fala.dia(h.dia, this.agora[0]) + ', ' + fala.asHora(h.inicio);
  }
}
