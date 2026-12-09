# Proposta: CSP automático dos serviços (Custo dos Serviços Prestados)

Data: 07/12/2026 · Situação: **etapas 1 a 3 programadas em 07/12/2026 (opção A)**; ver seção 7

## 1. Resposta curta: a lista de serviços já dá o CSP?

**Ainda não.** O cadastro de serviços (86 serviços, SV001 a SV086) guarda só **preços**: preço de venda, mínimo e máximo da tabela anual (Meu Ajudante/Engehall) e a categoria. A tabela não informa **tempo de execução** nem **material**, que são a base do custo.

Por exemplo, o SV001 "INSTALAÇÃO DE INTERRUPTOR SIMPLES ou PULSADOR" tem hoje: preço R$ 68,00 (faixa R$ 55 a R$ 80), categoria ILUMINAÇÃO. Nada sobre horas.

Para o sistema calcular o CSP, falta acrescentar a cada serviço duas informações, e à empresa dois valores mensais:

| Onde | Informação nova | De onde vem |
|---|---|---|
| Cada serviço | **Tempo padrão** (horas por unidade) | Experiência dos técnicos ou cronometragem |
| Cada serviço | **Insumos padrão** (R$ por unidade) | Fita, conectores, buchas, parafusos que vão "embutidos" no serviço |
| Empresa, por mês | **Custo-hora da mão de obra** | Folha dos técnicos ÷ horas produtivas |
| Empresa, por mês | **Custo-hora das ferramentas** | Depreciação + manutenção ÷ horas produtivas |

Fórmula por item vendido:

> **CSP = quantidade × [ tempo padrão × (custo-hora MOD + custo-hora ferramentas) + insumos padrão ]**

Observação: material que o cliente **compra** (o interruptor, o cabo, o disjuntor lançados como produto na venda) já entra no **CMV** pelo custo médio. Ele não entra no CSP, para não contar duas vezes.

## 2. Exemplo trabalhado (todos os números são EXEMPLO, não são da empresa)

### 2.1 Custo-hora da mão de obra (MOD)

| Item (exemplo) | Valor |
|---|---|
| Salário do técnico | R$ 2.800,00 |
| FGTS 8% | R$ 224,00 |
| Provisão de 13º (1/12) | R$ 233,33 |
| Provisão de férias + 1/3 (1/12 × 4/3) | R$ 311,11 |
| FGTS sobre as provisões (8%) | R$ 43,56 |
| Vale-transporte e alimentação | R$ 400,00 |
| **Custo mensal do técnico** | **R$ 4.012,00** |

Se a empresa estiver no **Anexo IV do Simples** (comum para instalações elétricas), a CPP de 20% + RAT incide à parte sobre salário e provisões: mais cerca de R$ 735,78 no exemplo, total R$ 4.747,78. No Anexo III ela já está no DAS. **Confira o anexo da empresa.** Se quem executa é o sócio, use o pró-labore + INSS dele.

Horas: 220 h contratadas × 70% produtivas (o resto é deslocamento, espera, compra de material, retrabalho) = **154 h**.

> **Custo-hora MOD = 4.012,00 ÷ 154 = R$ 26,05/h** (Anexo IV: R$ 30,83/h)

### 2.2 Custo-hora das ferramentas

| Ferramenta (exemplo) | Valor | Vida útil | Por mês |
|---|---|---|---|
| Parafusadeira/furadeira | R$ 900 | 36 meses | R$ 25,00 |
| Alicate amperímetro + multímetro | R$ 600 | 60 meses | R$ 10,00 |
| Kit de ferramentas manuais | R$ 1.200 | 36 meses | R$ 33,33 |
| Escada | R$ 800 | 60 meses | R$ 13,33 |
| Manutenção e reposição | | | R$ 50,00 |
| **Total** | | | **R$ 131,66** |

> **Custo-hora ferramentas = 131,66 ÷ 154 = R$ 0,85/h**

Repare que a ferramenta pesa pouco perto da mão de obra. O que decide o CSP é o **tempo padrão**.

### 2.3 CSP do SV001 Interruptor simples

Tempo padrão (exemplo): **0,5 h** (desligar o circuito, retirar o antigo, ligar o novo, testar). Insumos (exemplo): **R$ 2,00**.

| Parte | Cálculo | Valor |
|---|---|---|
| Mão de obra | 0,5 h × R$ 26,05 | R$ 13,03 |
| Ferramentas | 0,5 h × R$ 0,85 | R$ 0,43 |
| Insumos | | R$ 2,00 |
| **CSP por unidade** | | **R$ 15,46** |
| Preço de venda | | R$ 68,00 |
| **Lucro bruto** | | **R$ 52,54 (77%)** |

Se o tempo real for 1 h, o CSP sobe para R$ 28,90. Numa venda com 10 interruptores, o sistema multiplica: CSP = R$ 154,60.

### 2.4 Atalho para a primeira estimativa dos 86 tempos

A tabela de preços é feita, na prática, a partir de um "valor-hora de venda" do mercado. Dá para gerar uma **primeira sugestão** de tempo: tempo = preço médio ÷ valor-hora de referência. Exemplo: com R$ 136/h, o interruptor (R$ 68) daria 0,5 h. O sistema mostraria essa sugestão e você corrige os serviços que conhece. Começar pelos mais vendidos já resolve a maior parte.

## 3. O que muda no sistema

### 3.1 Cadastros
- **Serviço** ganha: `tempo padrão (h)` e `insumos padrão (R$)`. A lista de serviços mostra o CSP padrão e a margem (só para quem tem permissão de ver custos).
- Tela **"Tempos dos serviços"**: edição em grade por categoria, com a sugestão do item 2.4, para preencher os 86 de uma vez.
- Tela **"Custo-hora dos serviços"** (Administrador/Gerente), um registro por mês (competência): custo mensal da MOD, horas produtivas, custo mensal das ferramentas. O sistema calcula os dois custos-hora. Se o mês não tiver registro, usa o último informado. Assim vendas antigas ficam com o custo da época.

### 3.2 Na venda (faturamento)
- Ao **finalizar** a venda, no mesmo ponto em que hoje nasce o CMV, nasce um **CSPItem** por item de serviço, guardando a foto do cálculo: horas, custos-hora usados, MOD, ferramentas, insumos e total. A venda ganha o campo `csp` (como já tem `cmv`).
- Editar ou estornar a venda refaz ou apaga o CSP, como acontece com o CMV.
- Serviço sem tempo padrão: a venda passa normalmente, o CSP fica zero e aparece um aviso na lista de pendências para você completar o cadastro.

### 3.3 Contabilização (ponto que precisa da sua decisão)

Hoje a folha dos técnicos vai para **despesa** (6.1.01.001 Salários). Se o sistema lançar CSP a cada venda e a folha continuar em despesa, o mesmo salário aparece duas vezes na DRE. Há duas saídas:

**Opção A (recomendada): CSP lançado em cada venda, com conta redutora.**
- Novas contas: 5.1.02 Custos de produção dos serviços, com 5.1.02.001 MOD (salários e encargos dos técnicos), 5.1.02.002 Depreciação de ferramentas e equipamentos, e 5.1.02.900 (-) Custos apropriados aos serviços (redutora).
- A folha **dos técnicos** passa a ser lançada no Financeiro numa categoria ligada a 5.1.02.001. Folha administrativa continua em 6.1.
- Em cada venda: **D 5.1.01.002 CSP / C 5.1.02.900** (MOD + ferramentas) e **D CSP / C 5.1.02.900** para insumos padrão.
- No fim do mês, o saldo de 5.1.02 (real − apropriado) mostra a **ociosidade ou ineficiência**: se der muito positivo, o custo-hora ou os tempos estão baixos. O total de custos na DRE continua igual ao custo real, sem duplicar.
- A categoria CSP do Financeiro passa a ser "Uso exclusivo do Comercial", como foi feito com o CMV.

**Opção B: CSP só gerencial.**
- Nenhum lançamento contábil por venda. O CSP aparece na venda, na lista de serviços, no Painel (lucro bruto) e num relatório de margem por serviço.
- Na contabilidade, a folha dos técnicos e a depreciação das ferramentas são classificadas direto em conta de custo (5.1.02), pelo valor real.
- Mais simples, mas a DRE não mostra o CSP por venda nem a ociosidade separada.

### 3.4 Relatórios
- **Margem por venda**: receita − CMV − CSP.
- **Margem por serviço** no período: quantidade, receita, CSP, margem, por categoria.
- **Painel**: o lucro bruto passa a descontar o CSP.
- **Real × padrão** do mês (opção A): custo real da MOD × custo apropriado, para revisar tempos e custo-hora.

## 4. O que você precisa levantar

1. **Folha dos técnicos** (ou pró-labore do sócio que executa): salário, encargos, benefícios. Confirme o anexo do Simples.
2. **Horas produtivas**: anote por 1 a 2 meses as horas realmente gastas em serviços. Enquanto isso, use 70% das horas contratadas.
3. **Lista de ferramentas e equipamentos** com valor de compra, data e vida útil. Itens pequenos e baratos podem ficar como despesa.
4. **Tempo padrão** de cada serviço, começando pelos mais vendidos.
5. **Insumos padrão** por serviço (ou um valor por categoria).

## 5. Etapas sugeridas

1. **Cadastro**: campos no serviço, tela de custo-hora mensal, tela de tempos com sugestão, CSP e margem na lista de serviços.
2. **Venda**: CSPItem na finalização, campo `csp` na venda, margem por venda e por serviço, Painel.
3. **Contábil** (se escolher a opção A): contas 5.1.02, regra contábil do CSP, lançamento automático, CSP marcado como uso do Comercial.
4. **Opcional depois**: cadastro de técnicos e ferramentas para o sistema calcular sozinho o custo-hora do mês; insumos ligados a produtos do estoque (com baixa automática pelo custo médio); recálculo das vendas desde 01/04/2026.

## 6. Decisões pendentes

- Opção A ou B na contabilização (item 3.3).
- Insumos: valor fixo por serviço (mais simples, recomendado para começar) ou lista de produtos com baixa de estoque.
- Recalcular o CSP das vendas já feitas desde 01/04/2026 ou só a partir da implantação.

## 7. Situação (07/12/2026)

Eloi escolheu a **opção A**. Insumos como valor fixo por serviço; recálculo de vendas antigas por comando opcional.

Programado e gravado no PC (cópias em `correcoes/csp/`):
- **Cadastros > Custo dos serviços**: custo-hora por mês (MOD, horas produtivas, ferramentas). Vale do mês informado até o próximo registro. Permissão nova `cadastros.definir_custo_servicos` (Administrador e Gerente).
- **Cadastros > Serviços > Tempos e insumos (CSP)**: grade para preencher tempo e insumos dos 86 serviços, com sugestão por valor-hora de referência e botão para preencher os vazios.
- Serviço ganhou `tempo padrão (h)` e `insumos padrão (R$)`; lista e detalhe mostram CSP e lucro bruto para quem vê custos.
- Na finalização da venda nasce o **CSPItem** (foto do cálculo) e a venda guarda `csp`. Estorno apaga. Detalhe da venda mostra CSP, lucro bruto, margem e aviso de CSP incompleto.
- Contabilidade: contas 5.1.02.001 MOD, 5.1.02.002 ferramentas, 5.1.02.003 insumos, 5.1.02.900 (-) custos apropriados; papéis CSP e CSP_APROPRIADO; cada venda lança D 5.1.01.002 / C 5.1.02.900.
- Categoria "CSP" do Financeiro passa a ser uso do Comercial (migração financeiro 0029).
- Painel: margem bruta desconta o CSP. DRE gerencial mostra CSP e "custos dos serviços não apropriados".
- Comando `python manage.py recalcular_csp [--desde AAAA-MM-DD] [--aplicar]`.
- Migrações: cadastros 0009, comercial 0014, contabil 0007, financeiro 0029 (e a 0028, se ainda não rodou). 372 testes passam.

Falta fazer por Eloi: backup do banco, `python manage.py migrate`, informar o custo-hora do mês, preencher os tempos e insumos, criar no Financeiro as categorias da folha dos técnicos ligadas a 5.1.02.001 (e ferramentas/insumos em 5.1.02.002/003), e rodar `recalcular_csp --aplicar` se quiser o CSP nas vendas já feitas.
