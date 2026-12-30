# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md) · Português

<img src="../img/hero.png" alt="Chartaurus, um app de trading gratuito para as suas próprias contas" width="100%">

Opere as suas próprias contas em um só app: moedas na Kraken, Binance, Coinbase, OKX, Bybit e Bitvavo, ações e ETFs dos EUA na Alpaca. O Chartaurus mostra o preço, a taxa e a perda possível antes de cada ordem e traz as ferramentas que costumam custar uma mensalidade. É gratuito e de código aberto, roda no seu próprio computador, e o seu dinheiro e as suas chaves ficam com você.

**Operar pode custar tudo o que você colocar, e de nenhuma estratégia daqui se sabe que dê lucro.** O Chartaurus não dá conselhos. Leia [SAFETY.md](../../SAFETY.md) antes de ativar as operações reais.

<table>
  <tr>
    <td width="50%"><img src="../img/app-trade.png" alt="Comprar ao lado do gráfico ao vivo"></td>
    <td width="50%"><img src="../img/app-preview.png" alt="Preço, taxa, perda no stop e cada verificação antes de a ordem sair"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-scanner.png" alt="O scanner"></td>
    <td width="50%"><img src="../img/app-connect.png" alt="As contas que você pode conectar"></td>
  </tr>
</table>

As ordens nestas imagens usam dinheiro de treino.

## Comece em três passos

1. Baixe o app para o seu sistema na [versão mais recente](https://github.com/SenseiIssei/Chartaurus/releases/latest) e abra.
2. Conecte a sua exchange ou corretora. O app orienta você e verifica o que a sua chave pode fazer. Ainda não tem conta, ou não se sente pronto? Comece com dinheiro de treino ou com a conta demo de uma exchange.
3. Escolha um mercado, digite um valor, veja a prévia e confirme. Para ordens reais, ative antes as operações reais, uma vez depois de cada início.

| Plataforma | Arquivo |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon e Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` ou `.rpm` |
| Linha de comando | `chartaurus-cli-<version>-<platform>`: `chartaurus` e o motor sem janela `pythia-server`, veja [cli/README.md](../../cli/README.md) |

As versões ainda não são assinadas. O Windows pergunta uma vez (Mais informações e depois Executar assim mesmo); no macOS, clique com o botão direito no app e escolha Abrir na primeira vez.

## O que dá para fazer

- **Comprar e vender.** Ordens a mercado, limitadas e stop em dólares ou euros, com stop-loss e alvo, em uma só página com o gráfico, o livro de ofertas e as suas posições. Um clique em um preço do livro preenche uma ordem limitada. Os stops ficam na exchange, então funcionam também com o Chartaurus fechado.
- **Manter o controle.** Você define o máximo que gasta por ordem e por dia. O botão Stop em cada página interrompe na hora novas compras, e você ainda pode vender.
- **Ler o mercado.** Candles ao vivo de 1 minuto a 1 dia para moedas, perpétuos e, com a sua própria chave gratuita da Alpaca, ações e ETFs dos EUA. Ferramentas de desenho, indicadores e visões do gráfico salvas com um nome, linhas das suas próprias fórmulas, padrões gráficos com o próprio histórico, livro de ofertas, mapa do mercado, scanner, notícias e calendário econômico.
- **Ser avisado.** Alertas de preço no app ou no seu chat do Telegram, Discord ou Slack, e com um servidor próprio também com todos os aparelhos desligados. A página Ideas lista a cada hora o que chama atenção, diz o que pesa contra e que as regras dela perderam dinheiro no nosso teste.
- **Planejar e rever.** Quanto comprar para a perda que você aceita, um diário de trading que separa habilidade de sorte, todas as contas em uma carteira e arquivos para a sua declaração de imposto.
- **Treinar primeiro.** Opere dias passados candle a candle, ou preços ao vivo com dinheiro de treino.
- **Automatizar, se quiser.** Os autopilotos usam dinheiro de treino até você decidir o contrário, cada um com o seu valor e a sua regra de perda. Os planos automáticos compram em intervalos regulares, mantêm uma composição ou arrastam um stop na sua conta; você confirma cada início digitando uma frase. Os bots de grade e de degraus só treinam.
- **Trazer a sua IA.** Conecte as ferramentas de uma exchange (MCP), deixe o seu programa de IA ler o Chartaurus ou pergunte ao assistente do Chartaurus. Nenhum deles pode enviar uma ordem: eles preparam, você confirma.

[docs/DAYTRADING.md](../DAYTRADING.md) compara cada ferramenta com o que os serviços pagos cobram. [docs/CONNECT.md](../CONNECT.md) diz o que funciona em cada exchange (ambos em inglês).

## O que a pesquisa encontrou até agora

<img src="../img/forward.png" alt="Retorno dos autopilotos em papel desde 15 de outubro de 2026 em comparação com o BTC" width="100%">

Os autopilotos em papel rodam desde 15 de outubro de 2026. O Bitcoin perdeu 44 % nesse período. O autopiloto principal está quase estável, com +0,3 %, porque suas regras o mantiveram em caixa na maior parte do tempo. Dois experimentos que apostam na alta de algumas moedas e na queda de outras sobem 28 % e 21 % desde 21 de outubro. Dois meses é pouco demais para chamar isso de habilidade, e ambos falharam no nosso teste mais rigoroso.

<img src="../img/research_funnel.png" alt="Tentativas contadas ao longo do tempo e o veredito de cada estudo" width="100%">

O laboratório documentou 258 estudos até agora. 128 falharam e 2 foram interrompidos antes de rodar. 16 passaram no teste que definiram para si, mas ainda não estão confirmados, 25 ainda estão sendo avaliados em papel e os outros 87 são medições e ferramentas.

<img src="../img/scoreboard.png" alt="Sharpe fora da amostra das estratégias testadas em comparação com o BTC e a barra de ruído" width="100%">

Por que tanto rigor? Teste milhares de ideias e algumas vão parecer brilhantes por pura sorte. A linha tracejada é o que a melhor de 7.661 estratégias aleatórias alcançaria: um Sharpe de cerca de 3,33 (retorno por unidade de risco). Nossas melhores carteiras ficam mais ou menos entre 1 e 1,3, e manter Bitcoin em 0,74. As linhas finas mostram quanto duas carteiras se movem conforme o momento da execução e quando o modelo delas é treinado de novo com dados praticamente iguais; uma salta entre 1,3 e 1,9. Um número assim não prova nada, e por isso elas continuam com dinheiro de treino.

<img src="../img/by_year.png" alt="Sharpe por ano de cinco carteiras que ainda rodam" width="100%">

Cada estudo é escrito antes da primeira execução e testado, com custos, em dados que não viu. Todos os vereditos estão em [`research/lab/README.md`](../../research/lab/README.md), e [`scripts/readme_charts.py`](../../scripts/readme_charts.py) desenha estes gráficos e cita a fonte de cada número.

## Segurança

- Uma instalação nova não envia nenhuma ordem real. Você ativa as operações reais em cada conta digitando uma frase, e cada reinício as desativa de novo.
- Cada ordem manual tem uma prévia, e só a sua confirmação a envia, uma única vez.
- As chaves ficam no chaveiro do sistema ou no ambiente do servidor. Elas nunca são registradas em log nem enviadas para a interface. Uma chave que pode sacar é recusada para ordens reais manuais, quando a exchange informa isso.
- O app e o motor não têm função de saque, depósito ou transferência.
- Com dinheiro real se compra e se vende, sem alavancagem. A venda a descoberto de ações fica desligada até você permitir. O Polymarket é só leitura.

A lista completa está em [SAFETY.md](../../SAFETY.md). Problemas de segurança vão por [SECURITY.md](../../SECURITY.md).

## Como é feito

<img src="../img/architecture.svg" alt="Chartaurus: a interface em cima, o motor em Rust, o laboratório e o gravador, os mercados embaixo" width="100%">

Um motor em Rust faz as operações, um app de desktop e uma interface web ficam por cima, e um laboratório em Python decide o que o motor pode operar. O gestor de risco fica na frente de cada ordem, com botão de emergência, limites de perda e tetos de exposição; se algo não estiver claro, ele recusa. Uma carteira do laboratório só chega a um autopiloto junto com suas evidências.

## Para desenvolvedores

Compilação, servidor, laboratório, verificações e estrutura de pastas estão no [README em inglês](../../README.md#for-developers).

## Licença

[MIT](../../LICENSE). Os dados de mercado seguem os termos de cada fonte. Se a Chartaurus for útil para você, dá para apoiar no [GitHub Sponsors](https://github.com/sponsors/SenseiIssei), [com PayPal](https://paypal.me/DevMercySF) ou [no Ko-fi](https://ko-fi.com/senseiissei).
