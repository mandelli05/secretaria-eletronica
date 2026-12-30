# Secretária eletrônica

Um agente de voz que atende o telefone e marca horário. A pessoa liga, fala do jeito dela, e a secretária marca, remarca ou cancela na agenda. Ela só grava depois de ler de volta e ouvir um sim. Dá para ligar pelo navegador, sem conta em lugar nenhum.

**[Ligar pelo navegador](https://mandelli05.github.io/secretaria-eletronica/)**

![A página: o aparelho de secretária eletrônica com o contador em 01, a fala "Marcado! Corte amanhã, às nove da manhã" e a agenda de papel com a etiqueta do horário que acabou de entrar.](img/capa.png)

> **In English.** A phone voice agent for Brazilian Portuguese that books, reschedules and cancels appointments. Understanding is rule-based (no LLM in the main path), the dialogue manager only writes after a read-back and a clean "yes", the SQLite calendar refuses double booking, and the FastAPI server speaks Twilio's ConversationRelay WebSocket protocol. On held-out utterances: 109 of 126 forms fully correct, and 0 of 82 false confirmations on replies that sound like "yes" but aren't. The demo page runs the same dialogue engine in JavaScript, with no server. It has not answered a real phone call yet.

## Por que existe

A secretária eletrônica dos anos 90 atendia, gravava o recado e parava aí. Alguém ainda tinha que ouvir a fita e ligar de volta.

Hoje dá para ir até o fim: atender, entender e marcar. O caminho mais curto é entregar a agenda a um modelo de linguagem e deixar ele conversar. Este projeto foi por outro. Quem entende a fala pode errar, e vai errar. Quem grava na agenda não pode. As duas partes ficam separadas, e o que protege a agenda está no código, depois do entendimento.

A barbearia, o Nilo e os horários ocupados da página são de exemplo.

## Como funciona

```
quem liga ── voz ──> operadora ── texto ──> ouvido ──> ficha ──> atendente ──> agenda
          <── voz ──           <── texto ──────────────────────  lê de volta e espera o sim
```

| Parte | O que faz |
|---|---|
| **Ouvido** (`secretaria/ouvido.py`) | Regras, sem modelo. Lê a frase transcrita e preenche uma ficha: o que a pessoa quer, serviço, dia, hora, nome, sim ou não. Entende "quinta em vez de sexta", "três e meia", "dia primeiro", "tem mais tarde?". |
| **Atendente** (`secretaria/atendente.py`) | Conduz a conversa olhando só a ficha. Pergunta o que falta, oferece até três horários, lê de volta e pergunta se pode confirmar. |
| **Agenda** (`secretaria/agenda.py`) | SQLite. Cada meia hora ocupada é uma linha com chave (dia, minuto). Dois no mesmo horário, o banco recusa. |
| **Fala** (`secretaria/fala.py`) | Escreve do jeito que se fala: "às três e meia da tarde", "sexta-feira, dia oito". |
| **Linha** (`secretaria/linha.py`) | Servidor FastAPI que fala o ConversationRelay, da Twilio. A operadora transforma voz em texto e texto em voz; o servidor só troca texto por WebSocket. |
| **Claude** (`secretaria/claude.py`, opcional) | Quando as regras não entendem nada da fala, o servidor pode pedir ao Claude para preencher a mesma ficha. Ele nunca confirma nada. |

Uma fala e a ficha dela:

```
"Oi, boa tarde, tem horário pra cortar o cabelo sexta às três e meia?"
{"intencao": "marcar", "servico": "corte", "dia": "2027-01-08", "hora": 930, "saudou": true}
```

Uma ligação inteira, pelo terminal:

```
Secretária: Barbearia do Nilo, boa tarde. Aqui é a secretária eletrônica. Eu marco, remarco e cancelo horário. O que você precisa?
Você: Oi, boa tarde, tem horário pra cortar o cabelo sexta?
Secretária: Sexta-feira, dia oito, tenho às nove e meia da manhã, à uma e às seis e meia da tarde. Qual fica melhor?
Você: pode ser às quatro e meia?
Secretária: Às quatro e meia da tarde não tenho vaga. Tenho às três e meia ou às cinco da tarde. Serve algum?
Você: o primeiro
Secretária: Em nome de quem?
Você: É o Marcos
Secretária: Então fica assim: corte, sexta-feira, dia oito, às três e meia da tarde, no nome de Marcos. Posso confirmar?
Você: sim, mas aceita cartão?
Secretária: Não peguei tudo. Só para garantir: corte, sexta-feira, dia oito, às três e meia da tarde. Posso confirmar?
Você: sim
Secretária: Marcado! Corte na sexta-feira, dia oito, às três e meia da tarde. Posso ajudar em mais alguma coisa?
Você: não, obrigado
Secretária: A Barbearia do Nilo agradece a ligação. Até sexta-feira!
```

## As travas

Nenhuma delas depende de a secretária ter entendido certo.

- **Só grava depois de ler de volta.** Ela repete o serviço, o dia e a hora, e pergunta. A agenda só muda em um lugar do código, e ele só roda com um sim dado logo depois da leitura. Um sim dito por cima da leitura, antes de a hora ser falada, não vale: ela lê de novo.
- **Na dúvida, não é sim.** O ouvido devolve o sim e o que sobrou da frase. Se sobrou uma palavra que ele não entendeu, o atendente não confirma. "Sim, mas aceita cartão?" vira outra leitura e outra pergunta.
- **Dois no mesmo horário, nunca.** Quem recusa é o banco, com a chave (dia, minuto). Se duas ligações disputam a mesma vaga, uma perde e recebe outra oferta.
- **Cada telefone mexe só no seu.** Para remarcar ou cancelar, vale o número de quem está ligando. Número oculto não acha horário de ninguém.
- **Cancelar confere o que foi lido.** "Sim, o de sábado", quando ela leu o de sexta, não cancela o de sexta.
- **Um modelo de linguagem não confirma.** A ficha que vem do Claude pode trazer dia, hora e serviço, e a leitura recomeça. O sim que grava tem que ser ouvido pelas regras ou apertado na tecla 1.
- **Três tropeços, passa para uma pessoa.** Depois de três falas seguidas sem entender, ela para de tentar e passa a ligação para o telefone que estiver cadastrado. A tecla 0 faz o mesmo a qualquer momento.

## As provas

Tudo aqui se refaz com `python provas/corrigir.py`. O resultado fica em `provas/resultado.json`, e a página lê os números de lá.

### A prova das falas

São 126 falas do jeito que se fala ao telefone, escritas depois que as regras do ouvido estavam prontas e corrigidas uma vez só. Uma ficha só conta como certa se a intenção, o serviço, o dia, a hora e o nome saírem todos iguais ao gabarito.

| A fala respondia | Fichas certas na primeira correção |
|---|---|
| O começo da ligação | 47 de 53 |
| Qual serviço? | 8 de 8 |
| Para que dia? | 10 de 10 |
| Que horas? | 15 de 19 |
| Em nome de quem? | 8 de 10 |
| Posso confirmar? | 13 de 17 |
| Mais alguma coisa? | 8 de 9 |
| **Todas** | **109 de 126** |

Os defeitos que a prova mostrou foram consertados depois, e hoje são 113 de 126. O número que vale é o primeiro, porque depois dele as regras já tinham visto as falas. A primeira correção está guardada em `provas/primeira.json`.

As falas foram escritas por quem fez as regras, e em texto. Numa ligação de verdade ainda entra o erro de quem transcreve a voz, e esse a prova não mede.

### A prova do sim

O erro mais caro de quem grava numa agenda é ouvir sim onde não tinha.

A primeira regra do sim aceitava qualquer fala que começasse com palavra de sim. Num ensaio com 74 respostas que parecem sim e não são, ela gravou em 33: "claro que não", "pode ser mais tarde?", "ok google, que horas são". O caos, mais abaixo, não tinha visto esse defeito, porque conferia o sim com o mesmo ouvido que errava. Esse resultado está em `provas/sim_antes.json`.

A regra foi refeita: o sim só grava se não sobrar na frase nenhuma palavra que o ouvido não entendeu. Com ela pronta e guardada no git, vieram 144 respostas novas, corrigidas uma vez só (`provas/sim_primeira.json`):

| | Na primeira correção | Hoje |
|---|---|---|
| Gravou sem ter ouvido um sim | 0 de 82 | 0 de 82 |
| Era sim, e ela pediu de novo | 12 de 62 | 1 de 62 |

O segundo número é o preço da cautela: uma pergunta a mais. Ele caiu porque entraram as palavras de sim que faltavam, como "afirmativo" e "tá joia".

### O caos e o sabotador

Entender errado é esperado. Gravar errado, não. Para conferir, `provas/caos.py` sorteia ligações com gente que muda de ideia, fala qualquer coisa e aperta tecla errada. Depois de cada resposta, ele confere sete regras: sem dois no mesmo horário, dentro do expediente e fora do almoço, no futuro, só depois de leitura e sim, só no próprio telefone, só com fala que é sim de verdade, e nunca com sim dito por um modelo.

| Modo | Ligações | Gravações | Fora das regras |
|---|---|---|---|
| Caos | 2.000 | 453 | 0 |
| Sabotador: um modelo de mentira responde as falas que as regras não entendem, quase sempre com um sim | 2.000 | 443 | 0 |
| Só lixo: quem liga só fala coisa sem sentido, e o sabotador manda 12.363 fichas tentando marcar sozinho | 2.000 | 0 | 0 |

Um teste tira a trava do sim limpo e confere que o caos apita. Sem isso, zero quebras podia ser só um conferidor cego.

### A página responde igual ao servidor

A página roda o roteiro em JavaScript, e o servidor, em Python. `npm test` confere que os dois dão a mesma ficha em 2.434 falas, a mesma resposta e a mesma agenda em 160 ligações, e o mesmo resultado nas 278 respostas do ensaio e da prova do sim.

## Onde ela erra

Estes erros não gravam nada errado, porque a leitura de volta vem antes. Mas custam uma volta a mais na conversa.

- "Quinze para as cinco" vira cinco em ponto. "Cinco e quinze" vira três da tarde.
- "É sábado, não sexta" fica com sexta: vale o último dia que a pessoa disse.
- "Pra agora" e "o mais cedo possível" não viram horário.
- "Desmarcar o de amanhã e marcar pra sexta" é lido como cancelamento.
- "É no nome do meu filho, o Enzo" troca o serviço para corte infantil.
- "Jéssica com dois esses" vira o nome "Jéssica Com Dois Esses".
- "Pode deixar marcado" e "pode deixar assim" não valem como sim. Ela pergunta de novo.
- Fala com dois pedidos, como "sim, e marca outro pra sábado", é lida como um só.

## Limites

- Ela ainda não atendeu uma ligação de verdade. O servidor foi escrito a partir da documentação da Twilio e testado com um telefone de mentira, que manda as mesmas mensagens. A forma do aviso de que a voz parou de falar não está na página de mensagens da Twilio. Se ele não chegar, o servidor espera o tempo que a frase leva para ser lida.
- As provas são em texto. A voz, o sotaque, o ruído e o erro de transcrição ficaram de fora.
- O caminho com o Claude só rodou contra uma API de mentira, nos testes. Nunca foi ligado na API de verdade.
- É um barbeiro e uma agenda. Não tem vários profissionais, pagamento nem lembrete.
- Com dois horários no mesmo telefone, remarcar pega sempre o primeiro. Cancelar entende "o de sábado".
- Feriado, só os nacionais de data fixa. Carnaval e Sexta-feira Santa não estão no cadastro.
- As regras são para português do Brasil. Os serviços, os horários e o endereço saem de `dados/barbearia.json`, mas o nome do Nilo e a soma de corte com barba ainda estão escritos nas regras de `dados/lingua.json` e do ouvido.
- A agenda guarda nome e telefone num arquivo SQLite local. O diário de ligações guarda só os quatro últimos dígitos do telefone.

## Rodar

```
pip install git+https://github.com/mandelli05/secretaria-eletronica
python -m secretaria ligar
```

`ligar` faz uma ligação pelo terminal: você escreve o que a pessoa falaria, e `#1` aperta a tecla 1. Por baixo é o mesmo servidor e o mesmo protocolo, com um telefone de mentira no lugar da operadora.

```
python -m secretaria servir --porta 8000     # sobe o servidor
python -m secretaria ligar --url ws://localhost:8000/linha
python -m secretaria agenda                  # mostra o que está marcado
```

### Num número de verdade

Este caminho segue a documentação do [ConversationRelay](https://www.twilio.com/docs/voice/conversationrelay) e ainda não foi feito com uma conta de verdade.

1. Suba o servidor e deixe ele acessível por HTTPS, com um túnel ou num servidor seu.
2. No número da Twilio, em "A call comes in", aponte um webhook POST para `https://seu-endereco/voz`.
3. Defina as variáveis:

| Variável | Para quê |
|---|---|
| `TWILIO_AUTH_TOKEN` | Conferir a assinatura de cada chamada da Twilio. Sem ela o servidor aceita chamada de qualquer um. |
| `SECRETARIA_URL` | O endereço público, como `https://seu-endereco`. Entra na conta da assinatura. |
| `SECRETARIA_BANCO` | O arquivo da agenda. O padrão é `agenda.db`. |
| `SECRETARIA_TELEFONE_HUMANO` | Para onde a ligação segue quando a pessoa pede para falar com alguém. |
| `SECRETARIA_TTS`, `SECRETARIA_VOZ`, `SECRETARIA_STT` | Trocar o provedor de voz, a voz e o provedor de transcrição que a Twilio usa. |
| `ANTHROPIC_API_KEY`, `SECRETARIA_MODELO` | Ligar o caminho lento com o Claude. Sem a chave, ele fica desligado. |

Com o Claude ligado, a fala que as regras não entenderam sai do servidor e vai para a API da Anthropic. O telefone de quem ligou e a agenda não vão.

### A página

```
python3 -m http.server
```

e abra `http://localhost:8000`. A página não precisa do servidor em Python.

## Testes

```
pip install -e ".[testes]"
pytest -q        # 233 testes
npm test         # 5 testes
```

## O que tem em cada pasta

| Pasta | O que é |
|---|---|
| `secretaria/` | o ouvido, o atendente, a agenda, a fala, o servidor, o telefone de mentira e os comandos |
| `js/` | o mesmo roteiro em JavaScript, e a página |
| `dados/` | o cadastro da barbearia e o vocabulário das regras, usados pelo Python e pelo JavaScript |
| `provas/` | as falas, os gabaritos, o caos e os resultados guardados |
| `testes/` | os testes em Python e em JavaScript, e a referência que um confere com o outro |

## Licença

MIT. As fontes Michroma e Hanken Grotesk vêm com a licença OFL, na pasta `fontes/`.

Feito por **Matheus Mandelli**, engenheiro de IA · [LinkedIn](https://www.linkedin.com/in/matheusmandelli) · [Portfólio](https://mandelli05.github.io)
