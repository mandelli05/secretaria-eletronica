/* Secretária eletrônica · as mensagens do fio. São as do ConversationRelay, da Twilio, montadas do mesmo jeito
   que o servidor monta (secretaria/linha.py) e que o telefone de mentira manda (secretaria/telefone.py). */

/* as falas viram mensagens `text`, uma por frase, para a voz começar na primeira. A despedida não pode ser cortada */
export const quadros = (r) => r.falas.map((frase, i) => {
  const ultima = i + 1 === r.falas.length;
  return { type: 'text', token: frase + (ultima ? '' : ' '), last: ultima, ...(r.fim ? { interruptible: false } : {}) };
});
export const fim = (motivo) => ({ type: 'end', handoffData: `{"motivo": "${motivo}"}` });

export const setup = (de, para, ligacao) => ({ type: 'setup', sessionId: 'VX' + ligacao.slice(2), accountSid: 'AC0001', callSid: ligacao,
  from: de, to: para, direction: 'inbound', callStatus: 'RINGING', customParameters: {} });
export const prompt = (texto) => ({ type: 'prompt', voicePrompt: texto, lang: 'pt-BR', last: true });
export const dtmf = (digito) => ({ type: 'dtmf', digit: digito });
export const interrupt = (ouvido, milissegundos) => ({ type: 'interrupt', utteranceUntilInterrupt: ouvido, durationUntilInterruptMs: milissegundos });
export const calou = () => ({ type: 'info', name: 'agentSpeaking', value: 'off' });
