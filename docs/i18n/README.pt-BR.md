# Chartaurus

[English](../../README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md) · Português

<img src="../img/hero.png" alt="Chartaurus, um cockpit de trading que começa com dinheiro de treino e conta cada tentativa" width="100%">

Teste ideias de trading em mercados reais sem arriscar um centavo. A Chartaurus oferece uma conta de treino, autopilotos que operam por você e um laboratório aberto que mostra quais ideias se sustentaram e quais não. É grátis, roda no seu próprio computador e não exige cadastro.

**Não se conhece nenhuma estratégia aqui que ganhe dinheiro.** A maioria das ideias que testamos falhou, e você pode ler todas. Leia [SAFETY.md](../../SAFETY.md) antes de conectar uma conta real.

<table>
  <tr>
    <td width="50%"><img src="../img/app-home.png" alt="Tela inicial"></td>
    <td width="50%"><img src="../img/app-autopilot.png" alt="Um autopiloto com dinheiro de treino"></td>
  </tr>
  <tr>
    <td width="50%"><img src="../img/app-research.png" alt="Cada carteira em papel e cada estudo com seu veredito"></td>
    <td width="50%"><img src="../img/app-realmoney.png" alt="A página que diz se há dinheiro real em operação"></td>
  </tr>
</table>

Home e Autopilot mostram dados de exemplo. Research mostra nossas próprias carteiras em papel em 22 de dezembro de 2026.

## Comece em três passos

1. Baixe o app para o seu sistema na [versão mais recente](https://github.com/SenseiIssei/Chartaurus/releases/latest) e abra.
2. Faça o tour rápido e escolha um valor de treino e o quanto o autopiloto deve ser cauteloso.
3. Veja ele operar a preços reais, ao lado do que teria rendido simplesmente manter Bitcoin.

| Plataforma | Arquivo |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon e Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` ou `.rpm` |
| Linha de comando | `chartaurus-cli-<version>-<platform>`: `pythia` e o motor sem janela `pythia-server`, veja [cli/README.md](../../cli/README.md) |

As versões ainda não são assinadas. O Windows pergunta uma vez (Mais informações e depois Executar assim mesmo); no macOS, clique com o botão direito no app e escolha Abrir na primeira vez.

## O que dá para fazer

- **Rodar autopilotos.** Cada um opera seu próprio valor até você parar ou a regra de perda dele agir. Rode vários lado a lado e compare.
- **Ver o que funciona e o que não.** A página Research lista cada estudo com um veredito em palavras simples, falhas tão abertamente quanto acertos. Conectada a um servidor que roda o laboratório, ela também mostra como as carteiras em papel estão agora.
- **Acompanhar os mercados.** Cripto, ações dos EUA e ETFs, com previsões conferidas depois com o que realmente aconteceu.
- **Receber avisos.** Eles chegam pelo Telegram ou por qualquer webhook, em inglês ou alemão.
- **Saber quando é de verdade.** Uma página diz se há dinheiro real operando, quanto ele pode perder no máximo e como parar. Tudo começa com dinheiro de treino, e só você pode mudar isso.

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

- Uma instalação nova não opera nada real. Os autopilotos começam em papel ou na conta demo de uma corretora.
- Operar de verdade exige suas próprias chaves e uma confirmação digitada por corretora. Nada se ativa sozinho.
- As chaves ficam no chaveiro do sistema ou no ambiente do servidor. Elas nunca são registradas em log nem enviadas à interface.
- O app e o motor não têm função de saque, depósito ou transferência. Dê às chaves de API só a permissão de operar.
- Com dinheiro real, cripto à vista só é comprada, e a venda a descoberto de ações fica desligada até você permitir. A conta de treino pode simular posições vendidas. O Polymarket é só leitura.

A lista completa está em [SAFETY.md](../../SAFETY.md). Problemas de segurança vão por [SECURITY.md](../../SECURITY.md).

## Como é feito

<img src="../img/architecture.svg" alt="Chartaurus: a interface em cima, o motor em Rust, o laboratório e o gravador, os mercados embaixo" width="100%">

Um motor em Rust faz as operações, um app de desktop e uma interface web ficam por cima, e um laboratório em Python decide o que o motor pode operar. O gestor de risco fica na frente de cada ordem, com botão de emergência, limites de perda e tetos de exposição; se algo não estiver claro, ele recusa. Uma carteira do laboratório só chega a um autopiloto junto com suas evidências.

## Para desenvolvedores

Compilação, servidor, laboratório, verificações e estrutura de pastas estão no [README em inglês](../../README.md#for-developers).

## Licença

[MIT](../../LICENSE). Os dados de mercado seguem os termos de cada fonte. Se a Chartaurus for útil para você, dá para [apoiar no Ko-fi](https://ko-fi.com/senseiissei).
