/* O JavaScript da página tem que dar a mesma resposta que o Python do servidor.
   testes/referencia.json é gravado pelo Python (testes/gerar_referencia.py). */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { Agenda } from '../js/agenda.js';
import { Atendente } from '../js/atendente.js';
import * as fala from '../js/fala.js';
import * as linha from '../js/linha.js';
import { criarOuvido, fichaVazia } from '../js/ouvido.js';

const ler = (caminho) => JSON.parse(readFileSync(new URL('../' + caminho, import.meta.url), 'utf8'));
const negocio = ler('dados/barbearia.json'), ouvir = criarOuvido(ler('dados/lingua.json')), ref = ler('testes/referencia.json');
/* o arquivo guarda as fichas e os estados sem os campos vazios */
const enxuta = (d) => Object.fromEntries(Object.entries(d).filter(([, v]) => v !== null));

test(`o ouvido preenche a mesma ficha em ${ref.ouvido.length} falas`, () => {
  for (const c of ref.ouvido) {
    assert.deepEqual(ouvir(c.fala, c.hoje, negocio.servicos, c.esperando ?? null), { ...fichaVazia(), ...c.ficha }, `${JSON.stringify(c.fala)} em ${c.hoje}, esperando ${c.esperando}`);
  }
});

test('a fala diz números, horas, dias e preços do mesmo jeito', () => {
  const f = ref.fala;
  for (const [n, fem, texto] of f.numero) assert.equal(fala.numero(n, fem), texto);
  for (const [m, hora, semParte, asHora] of f.hora) assert.deepEqual([fala.hora(m), fala.hora(m, false), fala.asHora(m)], [hora, semParte, asHora]);
  for (const [a, b, texto] of f.das_as) assert.equal(fala.dasAs(a, b), texto);
  for (const [horas, liga, texto] of f.lista) assert.equal(fala.listaDeHoras(horas, liga), texto);
  for (const [d, hoje, artigo, texto] of f.dia) assert.equal(fala.dia(d, hoje, artigo), texto);
  for (const [c, texto] of f.preco) assert.equal(fala.preco(c), texto);
  for (const [m, texto] of f.cumprimento) assert.equal(fala.cumprimento(m), texto);
  assert.equal(fala.funcionamento(negocio), f.funcionamento);
});

const total = ref.ligacoes.reduce((n, g) => n + g.ligacoes.length, 0);
test(`o atendente responde e grava igual em ${total} ligações`, () => {
  for (const [g, grupo] of ref.ligacoes.entries()) {
    const agenda = new Agenda(negocio);
    for (const [l, ligacao] of grupo.ligacoes.entries()) {
      const atendente = new Atendente(negocio, agenda, ligacao.telefone), agora = ligacao.agora, onde = `grupo ${g}, ligação ${l}`;
      assert.deepEqual(atendente.abrir(agora).falas, ligacao.abertura, onde);
      for (const [p, passo] of ligacao.passos.entries()) {
        if ('interrompeu' in passo) { atendente.interrompeu(passo.interrompeu); continue; }
        const r = 'tecla' in passo ? atendente.tecla(passo.tecla, agora)
          : 'ficha' in passo ? atendente.receber(passo.ficha, agora, passo.de_modelo)
            : atendente.receber(ouvir(passo.fala, agora[0], negocio.servicos, atendente.esperando), agora);
        assert.deepEqual({ falas: r.falas, eventos: r.eventos, fim: r.fim }, passo.resposta, `${onde}, passo ${p}: ${JSON.stringify(passo.fala ?? passo.tecla ?? passo.ficha)}`);
        assert.deepEqual(enxuta(atendente.estado()), passo.estado, `${onde}, passo ${p}`);
      }
    }
    assert.deepEqual(agenda.todos(), grupo.depois, `agenda do grupo ${g}`);
  }
});

test(`depois da leitura de volta, as ${ref.sim.length} respostas do ensaio e da prova do sim gravam ou não gravam igual`, () => {
  const EU = '+5527999990001', agora = ['2027-01-06', 600];
  for (const c of ref.sim) {
    const agenda = new Agenda(negocio), atendente = new Atendente(negocio, agenda, EU);
    const dizer = (texto) => atendente.receber(ouvir(texto, agora[0], negocio.servicos, atendente.esperando), agora);
    atendente.abrir(agora);
    if (c.cena === 'cancelar') { agenda.marcar('2027-01-08', 16 * 60, 'corte', 'Carlos', EU, agora); dizer('quero cancelar meu horário'); }
    else { dizer('quero marcar um corte sexta às quatro da tarde'); dizer('Carlos'); }
    const r = dizer(c.fala);
    assert.deepEqual({ falas: r.falas, eventos: r.eventos, depois: agenda.todos() }, { falas: c.falas, eventos: c.eventos, depois: c.depois }, `${c.cena}: ${JSON.stringify(c.fala)}`);
  }
});

test('a página mostra no fio as mesmas mensagens que o servidor e o telefone de mentira trocam', () => {
  for (const [r, quadros] of ref.fio.quadros) assert.deepEqual(linha.quadros(r), quadros);
  assert.deepEqual(linha.fim('tchau'), ref.fio.fim);
  assert.deepEqual([linha.setup('+5527999990001', '+552730000000', 'CA0001'), linha.prompt('quero marcar um corte'), linha.dtmf('1'),
    linha.interrupt('Então fica assim', 900)], ref.fio.telefone);
});
