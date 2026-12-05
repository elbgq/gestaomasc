# Proposta — App Contábil (Fase 4)

*12/11/2026 · Gestão MASC*

## 1. Objetivo e visão geral

A Fase 4 cria uma **nova app Django, `contabil`**, que transforma as operações do dia a dia em contabilidade de partidas dobradas, até o balancete e o balanço patrimonial.

A app fica ao lado de `comercial`, `financeiro`, `cadastros` e `relatorios` e não substitui nenhuma delas. Vendas, compras, títulos e caixa continuam funcionando como hoje. A app contábil recebe esses eventos e gera os lançamentos de débito e crédito, e também aceita lançamentos manuais.

| Parte | O que faz |
| --- | --- |
| Plano de contas | Árvore de contas com código estruturado, editável pela tela |
| Partidas dobradas | Lançamentos com débitos e créditos sempre iguais |
| Lançamentos automáticos | Contabiliza compra, venda, CMV, quitações, devoluções e estornos |
| Fechamento mensal | Bloqueia alterações em meses fechados |
| Relatórios | Diário, Razão, Balancete, Balanço e DRE contábil |

## 2. Plano de contas

O plano de contas é um modelo `ContaContabil` em árvore: cada conta aponta para a conta "mãe", e só as contas analíticas recebem valores.

| Campo | Descrição |
| --- | --- |
| Código | Estruturado por níveis, ex.: `1.1.01.001` |
| Nome | Ex.: Caixa, Fornecedores, CMV |
| Natureza | Ativo, Passivo, PL, Receita, Custo ou Despesa |
| Tipo | Sintética (só agrupa) ou analítica (recebe lançamento) |
| Conta mãe | Ligação com o nível acima |
| Ativa | Conta inativa não aparece para novos lançamentos |

Exemplo de estrutura simplificada para PME:

```
1 ATIVO
  1.1 Circulante
    1.1.01 Disponível
      1.1.01.001 Caixa
      1.1.01.002 Banco
    1.1.02 Clientes a receber
    1.1.03 Estoque de mercadorias
2 PASSIVO
  2.1 Circulante
    2.1.01 Fornecedores
3 PATRIMÔNIO LÍQUIDO
  3.1 Capital social
  3.2 Lucros ou prejuízos acumulados
4 RECEITAS
  4.1.01 Venda de mercadorias
  4.1.02 Prestação de serviços
  4.2.01 Receitas financeiras (juros e multas)
5 CUSTOS
  5.1.01 CMV
6 DESPESAS
  6.1.xx Aluguel, energia, salários...
```

O plano vem pronto por fixture e pode ser editado pela tela: criar, renomear e inativar contas. Uma conta que já tem lançamento não pode ser excluída, apenas inativada.

**Ligação com as categorias atuais.** As `FinanceiroCategoria` continuam existindo e ganham um campo `conta_contabil`. Assim, a categoria "Aluguel" aponta para a conta "6.1.02 Aluguel". No dia a dia continua-se escolhendo a categoria, e a contabilidade sabe em qual conta lançar. A DRE gerencial atual permanece disponível para comparação.

## 3. Partidas dobradas

Todo lançamento tem a soma dos débitos igual à soma dos créditos, e um lançamento desbalanceado não é gravado.

São dois modelos:

- **`LancamentoContabil`** (cabeçalho): número sequencial, data, histórico, origem (venda, compra, quitação, devolução, estorno ou manual) e vínculo com o documento que o gerou.
- **`PartidaContabil`** (linhas): conta analítica, débito ou crédito, valor e histórico complementar opcional.

Exemplo de uma venda a prazo de R$ 1.000,00 com custo de R$ 600,00:

| Conta | Débito | Crédito |
| --- | --- | --- |
| 1.1.02 Clientes a receber | 1.000,00 |  |
| 4.1.01 Venda de mercadorias |  | 1.000,00 |
| 5.1.01 CMV | 600,00 |  |
| 1.1.03 Estoque de mercadorias |  | 600,00 |
| **Total** | **1.600,00** | **1.600,00** |

A gravação passa por um serviço único, dentro de `transaction.atomic()`, que confere o equilíbrio, a existência de contas analíticas ativas e o período aberto. Essa regra é coberta por testes automatizados. Um lançamento nunca é apagado: correções são feitas por estorno (lançamento inverso).

## 4. Lançamentos automáticos

Um serviço `contabilizar(evento)` é chamado nos pontos em que o sistema já finaliza a compra, finaliza a venda, quita ou estorna um título e registra uma devolução.

| Evento | Débito | Crédito |
| --- | --- | --- |
| Compra a prazo | Estoque | Fornecedores |
| Venda a prazo | Clientes | Receita de vendas |
| Baixa do estoque na venda (CMV) | CMV | Estoque |
| Recebimento de cliente | Caixa/Banco | Clientes |
| Pagamento a fornecedor | Fornecedores | Caixa/Banco |
| Despesa paga | Despesa (pela categoria) | Caixa/Banco |
| Juros e multas recebidos | Caixa/Banco | Receitas financeiras |
| Transferência entre contas | Banco destino | Banco origem |
| Devolução de venda | Devoluções de vendas (redutora) | Clientes/Caixa |
| Devolução de compra | Fornecedores | Estoque |
| Estorno | Lançamento inverso ao original |  |

**Regras configuráveis.** As contas de cada evento ficam numa tabela `RegraContabil` (evento, conta de débito, conta de crédito). Se o contador preferir outra conta, a mudança é feita pela tela, sem alterar o código.

**Operações antigas.** Um comando `contabilizar_historico` gera os lançamentos das operações já registradas, a partir de uma data escolhida. Cada documento é contabilizado uma única vez, mesmo que o comando rode de novo.

## 5. Fechamento mensal

Cada mês é um `PeriodoContabil` (mês/ano, aberto ou fechado). Com o mês fechado, nenhum lançamento novo, edição ou estorno entra com data daquele mês, e correções vão para o mês aberto.

Fechar e reabrir um mês exige a permissão nova `contabil.fechar_periodo`, dentro do sistema de permissões que o Gestão MASC já tem. Ao fechar, o sistema mostra o balancete do mês para conferência.

## 6. Telas e relatórios

Um novo menu **Contabilidade** reúne as telas e os relatórios da app.

| Tela ou relatório | Conteúdo |
| --- | --- |
| Plano de contas | Árvore de contas com criação, edição e inativação |
| Lançamento manual | Linhas de débito e crédito, com o total conferido na tela |
| Livro Diário | Todos os lançamentos em ordem de data |
| Razão | Movimento e saldo de uma conta no período |
| Balancete de Verificação | Saldo anterior, débitos, créditos e saldo atual de cada conta |
| Balanço Patrimonial | Ativo, Passivo e PL numa data |
| DRE contábil | Resultado do período pelas contas de receita, custo e despesa |

Os relatórios usam o tema visual atual e podem ser impressos ou exportados.

## 7. Etapas de implementação

A implementação é dividida em cinco etapas, e cada uma já funciona sozinha e tem seus testes.

1. Plano de contas, fixture inicial e vínculo com as categorias financeiras.
2. Lançamento manual e relatórios Livro Diário, Razão e Balancete.
3. Lançamentos automáticos de compra, venda e CMV.
4. Lançamentos automáticos de quitação, juros e multas, transferências, devoluções e estornos, mais o comando `contabilizar_historico`.
5. Fechamento mensal, Balanço Patrimonial e DRE contábil.

**Pré-requisitos antes de começar:**

- [ ] Validar o plano de contas com o contador da empresa.
- [ ] Definir a data de início da contabilidade no sistema.
- [ ] Levantar o saldo de abertura nessa data: caixa, bancos, estoque, clientes e fornecedores.

## 8. Situação

- **Etapa 1 implementada em 04/12/2026** (detalhes em `CORRECOES.md`). Decisões: início em 01/04/2026; o Eloi é o contador e aprovou o plano padrão, que continua editável pela tela. Em relação ao exemplo da seção 2, o plano real separa em 4.2 as deduções da receita (devoluções, descontos e tributos sobre vendas, como contas redutoras) e põe as receitas financeiras e de aluguéis em 4.3. 
- **Etapa 2 implementada em 04/12/2026**: lançamento manual, estorno, Livro Diário, Razão e Balancete. O Eloi decidiu começar com saldo zero em 01/04/2026; os saldos de abertura podem ser lançados depois pela tela de lançamento, tipo "Saldos de abertura".
- **Etapa 3 implementada em 04/12/2026**: compra finalizada (Estoque e tributos a recuperar / Fornecedores) e venda finalizada (Clientes / Receitas, Descontos e Acréscimo, mais CMV / Estoque), com regras editáveis pela tela, pendências que não bloqueiam a operação e o comando `contabilizar_historico`, que foi antecipado da Etapa 4. Venda finalizada de novo é estornada e refeita só se mudou.
- **Etapa 4 implementada em 04/12/2026**: contas a pagar e a receber do Financeiro (pela categoria), quitações com juros, multa e desconto, estornos de quitação, entrada/sinal de venda, reembolsos, sangria/reforço/movimentos manuais (contra 1.1.01.004 Valores em trânsito) e devoluções de venda e de compra. Cada caixa tem sua conta contábil. Transferência entre caixas não existe no Financeiro e fica para quando for criada.
- **Etapa 5 implementada em 05/12/2026**: fechamento mensal (em ordem, com balancete de conferência e permissão `contabil.fechar_periodo`; documento com data em mês fechado é lançado no primeiro dia aberto), Balanço Patrimonial e DRE contábil. As cinco etapas da proposta estão concluídas. Falta do lado do Eloi lançar os saldos de abertura de 01/04/2026.

