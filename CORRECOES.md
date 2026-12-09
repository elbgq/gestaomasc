# Correções aplicadas (10/10/2026)

Cada problema abaixo foi primeiro reproduzido por um teste automatizado que falhava no código anterior e passa agora. Para rodar os testes:

```bash
python manage.py test comercial financeiro relatorios
```

Depois de copiar os arquivos, rode `python manage.py migrate` (há uma migração nova, `comercial/migrations/0005_compraitem_quantidade_decimal.py`).

---

## CMV também é exclusivo do Comercial (07/12/2026)

**Rode `python manage.py migrate`** (migração nova: `financeiro/0028_cmv_uso_comercial`).

| O que mudou | Onde |
|---|---|
| A categoria CMV passa a ser "Uso exclusivo do Comercial" e some do Novo lançamento e das contas manuais. O CMV já é calculado em cada venda (custo médio) e o DRE e a contabilidade já o contam; um CMV lançado à mão no Financeiro entraria duas vezes. O CSP continua disponível, porque o custo dos serviços não é calculado pelo sistema | `financeiro/migrations/0028_cmv_uso_comercial.py` |
| 1 teste novo (350 no total, todos passando) | `financeiro/tests.py` |

---

## Categorias do Comercial fora do Novo lançamento do Financeiro (06/12/2026)

**Rode `python manage.py migrate`** (migração nova: `financeiro/0027_categoria_uso_comercial`).

| O que mudou | Onde |
|---|---|
| Nova marcação na categoria financeira: "Uso exclusivo do Comercial". A migração marca as categorias que o Comercial usa: Compras, Receita de Vendas, Vendas de Produtos e Venda de servicos (pelo nome, sem acento, e por já aparecerem em títulos de venda, compra ou devolução). Devoluções de vendas/compras já nascem marcadas quando o sistema as cria | `financeiro/models.py` (`uso_comercial`, `do_comercial`, `para_lancamento_manual`), `financeiro/migrations/0027_categoria_uso_comercial.py`, `comercial/services.py`, `comercial/models.py`, `comercial/views/views_vendas.py`, `comercial/services/devolucoes.py` |
| As categorias marcadas não aparecem no Novo lançamento, nas contas a pagar/receber manuais, na categoria padrão do contato, no Alterar Categoria de títulos manuais e na sugestão de categoria. Ao editar um registro antigo que já usa uma delas, a categoria atual continua na lista. Títulos gerados por vendas/compras, relatórios, DRE e contabilidade não mudam | `financeiro/forms.py` (`CategoriaManualMixin`), `financeiro/services.py` (`categoria_sugerida`), `financeiro/views_titulos.py`, `cadastros/forms.py` |
| A marcação aparece no formulário da categoria (dá para desmarcar ou marcar outra) e como selo "Comercial" na lista de categorias | `financeiro/views_categoria.py`, `financeiro/templates/financeiro/categoria_list.html` |
| 7 testes novos (349 no total, todos passando) | `financeiro/tests.py` (`CategoriaUsoComercialTests`) |

---

## Contabilidade só para o Administrador (05/12/2026)

**Rode `python manage.py migrate`** (migração nova: `core/0009_contabil_so_administrador`).

| O que mudou | Onde |
|---|---|
| O módulo Contabilidade (plano de contas, lançamentos, Diário, Razão, Balancete, Balanço, DRE contábil, regras, pendências e fechamento) passa a ser só do grupo Administrador (e de superusuários). O grupo Financeiro, que até agora consultava, perde o acesso; Gerente, Vendedor e Compras/Estoque já não tinham. A migração tira as permissões do app contabil de todos os grupos que não sejam o Administrador. A contabilização automática continua acontecendo para as operações de qualquer usuário | `core/grupos.py`, `core/migrations/0009_contabil_so_administrador.py` |
| Testes ajustados: Financeiro e Gerente recebem 403 nas telas da Contabilidade | `contabil/tests.py` |

---

## Contabilidade, Etapa 5: fechamento mensal, Balanço Patrimonial e DRE contábil (05/12/2026)

**Rode `python manage.py migrate`** (migrações novas: `contabil/0006_fechamento_mensal`, `core/0008_permissoes_fechamento_contabil`).

| O que mudou | Onde |
|---|---|
| Fechamento mensal: lista dos meses desde o início da contabilidade, com balancete de cada um. Fechar mostra antes o balancete do mês, o resultado e as pendências. Os meses fecham em ordem, só depois de terminados, e reabrem do último para trás, com motivo; fica registrado quem fechou e reabriu | `contabil/models.py` (`PeriodoContabil`), `contabil/periodos.py`, `contabil/views.py` (`fechamento`, `periodo_fechar`, `periodo_reabrir`), `contabil/templates/contabil/fechamento.html`, `periodo_fechar.html` |
| Mês fechado: nenhum lançamento novo nem estorno com data dele. Lançamento automático de documento com data em mês fechado vai para o primeiro dia aberto, com a data original no histórico; documento alterado é estornado e refeito no mês aberto | `contabil/services.py` (`_conferir`), `contabil/automatico.py` (`sincronizar`) |
| Balanço Patrimonial numa data: Ativo, Passivo e PL pela árvore do plano, com o resultado ainda não encerrado no PL e aviso se não fechar | `contabil/relatorios.py` (`balanco`), `contabil/templates/contabil/balanco.html` |
| DRE contábil do período pelas contas do plano: receita bruta, deduções, receita líquida, custos, lucro bruto, despesas operacionais, resultado operacional, receitas e despesas financeiras, outras receitas, resultado antes do IRPJ/CSLL e resultado líquido, com % sobre a receita líquida e link para o Razão de cada conta. A DRE gerencial dos Relatórios continua como estava | `contabil/relatorios.py` (`dre`), `contabil/templates/contabil/dre.html` |
| Permissões: fechar e reabrir exigem a permissão nova `contabil.fechar_periodo` (grupo Administrador); Financeiro consulta os meses, o Balanço e a DRE. Menu ganhou Balanço Patrimonial, DRE contábil e Fechamento mensal | `core/permissoes.py`, `core/migrations/0008_permissoes_fechamento_contabil.py`, `core/templates/partials/sidebar.html` |
| 11 testes novos | `contabil/tests.py` |

---

## Contabilidade, Etapa 4: financeiro, quitações, juros e devoluções (04/12/2026)

**Rode `python manage.py migrate`** (migrações novas: `contabil/0005_contabilizacao_financeiro`, `financeiro/0026_caixa_conta_contabil`) e depois `python manage.py contabilizar_historico --aplicar`, que agora também contabiliza as contas a pagar e a receber, os movimentos de caixa e as devoluções já registrados desde 01/04/2026. Rodar de novo não duplica.

| O que mudou | Onde |
|---|---|
| Contas a pagar e a receber criadas no Financeiro (Lançamentos e contas manuais): despesa D conta da categoria / C Contas a pagar diversas; receita D Clientes a receber / C conta da categoria, na data do lançamento. Alterar, reclassificar a categoria, cancelar ou excluir estorna e refaz. Os títulos de compra, venda e devolução não geram lançamento próprio (já estão no documento) | `contabil/automatico.py` (`montar_titulo`), `contabil/signals.py` |
| Quitação: pagamento D Fornecedores ou Contas a pagar (conforme a origem do título) e D Juros e multas pagos / C Caixa e C Descontos obtidos; recebimento D Caixa e D Descontos concedidos / C Clientes e C Juros e multas recebidos. Estorno da quitação faz o lançamento inverso. Quitação parcial: o título se divide e o lançamento acompanha | `contabil/automatico.py` (`montar_movimento`) |
| Outros movimentos de caixa: entrada/sinal da venda (D Caixa / C Clientes), reembolsos de devolução, estorno da entrada de venda, e sangria, reforço e movimentos manuais contra 1.1.01.004 Valores em trânsito (conta nova, para o contador reclassificar). Movimento manual alterado ou excluído é estornado e refeito | `contabil/automatico.py`, `contabil/plano_padrao.py` |
| Cada caixa do Financeiro tem uma conta contábil, ligada pelo nome (bancos e maquininhas em 1.1.01.002, aplicações em 1.1.01.003, demais em 1.1.01.001), trocável na tela de regras. Categoria ou caixa criado sem conta recebe a sugerida | `financeiro/models.py` (`Caixa.conta_contabil`), `financeiro/migrations/0026_caixa_conta_contabil.py`, `contabil/signals.py` |
| Devolução de venda: D Devoluções de vendas / C Clientes (abatido e reembolsado) e C Adiantamentos de clientes (crédito), mais D Estoque / C CMV pelo custo do que volta à prateleira. Devolução de compra: D Fornecedores e D Adiantamentos a fornecedores (crédito) / C Estoque e C tributos a recuperar. Cancelar a devolução estorna | `contabil/automatico.py` (`montar_devolucao`), `comercial/services/devolucoes.py` |
| Regras de contabilização: 11 papéis novos (contas a pagar e a receber, caixa, contrapartida de sangria/reforço, juros, descontos, devoluções e créditos) e a conta de cada caixa, agrupados na tela | `contabil/models.py`, `contabil/views.py` (`regras`), `contabil/templates/contabil/regras.html`, `contabil/migrations/_dados.py` |
| Origens novas no Diário: "Conta a pagar/receber" e "Movimento de caixa" (quitações aparecem como "Quitação"). Pendências e detalhe do lançamento ligam a títulos, movimentos e devoluções | `contabil/models.py`, `contabil/automatico.py` |
| 19 testes novos | `contabil/tests.py` |

Não há transferência entre caixas no Financeiro hoje (a origem existe no cadastro, mas nenhuma tela a cria); quando houver, entra como D caixa de destino / C caixa de origem. O saldo inicial dos caixas não é lançado: entra nos saldos de abertura.

---

## Contabilidade, Etapa 3: lançamentos automáticos de compra, venda e CMV (04/12/2026)

**Rode `python manage.py migrate`** (migrações novas: `contabil/0004_contabilizacao_automatica`, `core/0007_permissoes_regras_contabeis`). A partir daí, toda compra e toda venda finalizada com data a partir de 01/04/2026 gera o seu lançamento contábil sozinha. Para contabilizar as que já foram finalizadas antes desta versão: `python manage.py contabilizar_historico` (só mostra) e depois `python manage.py contabilizar_historico --aplicar` (grava). Rodar de novo não duplica.

| O que mudou | Onde |
|---|---|
| Compra finalizada (à vista, parcelada ou pelas duplicatas da nota): D Estoque pelo custo, D ICMS / PIS e COFINS / IPI a recuperar quando a empresa tem o crédito (`COMPRA_CREDITOS`), C Fornecedores pelo total da nota. Data = data da compra | `contabil/automatico.py` (`montar_compra`), `comercial/views/views_compras.py` |
| Venda finalizada (à vista ou parcelada): D Clientes pelo total, C Receita de mercadorias e C Receita de serviços pelos itens, D Descontos concedidos e C acréscimo pelo desconto/acréscimo da venda, e D CMV / C Estoque pelo CMV gravado. Um lançamento por venda, na data de emissão | `contabil/automatico.py` (`montar_venda`), `comercial/views/views_vendas.py` |
| Venda finalizada de novo: se nada mudou, o lançamento fica; se mudou, o antigo é estornado na data dele e um novo é gravado. Venda estornada/cancelada: o lançamento é estornado. Cada documento tem no máximo um lançamento ativo | `contabil/automatico.py` (`sincronizar`) |
| Regras de contabilização: qual conta faz cada papel (Clientes, Receita de mercadorias, CMV, Estoque, Fornecedores...), trocáveis pela tela sem mexer no código. Conta usada numa regra não pode ser excluída; inativá-la mostra aviso. Conta nova 1.1.04.003 IPI a recuperar | `contabil/models.py` (`RegraContabil`), `contabil/views.py` (`regras`), `contabil/plano_padrao.py` |
| A contabilização nunca bloqueia a venda ou a compra: se faltar regra ou a conta estiver inativa, o documento vai para Contabilidade > Pendências, com o motivo e botão para reprocessar | `contabil/models.py` (`PendenciaContabil`), `contabil/views.py` (`pendencias`, `pendencia_reprocessar`) |
| Configuração: opção "Contabilizar compras e vendas automaticamente" (ligada). Desligada, nada é lançado na finalização; o comando `contabilizar_historico` acerta depois | `contabil/models.py`, `contabil/forms.py`, `contabil/templates/contabil/configuracao.html` |
| Comando `contabilizar_historico [--desde AAAA-MM-DD] [--aplicar]` para compras e vendas já registradas | `contabil/management/commands/contabilizar_historico.py` |
| Detalhe do lançamento mostra o documento de origem com link; a tela de estorno avisa quando o lançamento é automático | `contabil/templates/contabil/lancamento_detalhe.html`, `lancamento_estornar.html` |
| Permissões: Administrador troca as regras e vê as pendências; Financeiro consulta as regras. Menu ganhou Pendências e Regras de contabilização | `core/permissoes.py`, `core/migrations/0007_permissoes_regras_contabeis.py`, `core/templates/partials/sidebar.html`, `contabil/admin.py` |
| 22 testes novos | `contabil/tests.py` |

Quitações de títulos, entradas/sinal recebidos, juros e multas, transferências e devoluções ainda não são contabilizados (Etapa 4). Até lá, Clientes e Fornecedores acumulam o valor das vendas e compras.

---

## Contabilidade, Etapa 2: lançamentos, Diário, Razão e Balancete (04/12/2026)

**Rode `python manage.py migrate`** (migrações novas: `contabil/0003_lancamentos`, `core/0006_permissoes_lancamentos_contabeis`). A contabilidade começa com saldo zero em 01/04/2026; os saldos de abertura podem ser lançados depois, com o tipo "Saldos de abertura". Nada muda em vendas, compras, títulos e caixa (a contabilização automática é a Etapa 3).

| O que mudou | Onde |
|---|---|
| Modelos `LancamentoContabil` (número sequencial, data, histórico, origem, documento de origem, usuário, vínculo de estorno) e `PartidaContabil` (conta, débito ou crédito, valor, complemento). Lançamento não é alterado nem excluído | `contabil/models.py`, `contabil/migrations/0003_lancamentos.py` |
| Serviço único de gravação: confere débitos = créditos, ao menos um débito e um crédito, contas analíticas e ativas, valor > 0 com 2 casas e data a partir do início da contabilidade; grava tudo ou nada | `contabil/services.py` (`registrar_lancamento`) |
| Estorno: lançamento novo com débitos e créditos invertidos, data igual ou posterior à do original, motivo opcional; o original fica marcado como estornado. Não estorna duas vezes nem estorna um estorno. Passa mesmo se a conta foi inativada depois | `contabil/services.py` (`estornar_lancamento`), `contabil/views.py` (`lancamento_estornar`) |
| Tela "Novo lançamento": linhas com conta, débito, crédito e complemento; aceita 1.234,56; soma e mostra a diferença enquanto se digita; "Mais uma linha"; tipo Manual ou Saldos de abertura | `contabil/forms.py`, `contabil/templates/contabil/lancamento_form.html` |
| Livro Diário (período e origem), Razão (saldo anterior, movimento, contrapartida, saldo acumulado D/C; numa sintética soma as de baixo) e Balancete de Verificação (saldo anterior, débitos, créditos, saldo atual, sintéticas somando as analíticas, aviso de conferido). Os três têm botão Imprimir, que esconde o menu e os filtros | `contabil/relatorios.py`, `contabil/templates/contabil/diario.html`, `razao.html`, `balancete.html` |
| Conta com lançamento não pode ser excluída, nem ter o código trocado, nem virar sintética | `contabil/models.py` (`clean`), `contabil/views.py` (`motivos_para_manter`) |
| Permissões: Administrador lança, consulta e estorna; grupo Financeiro consulta Diário, Razão e Balancete. Menu Contabilidade ganhou Novo lançamento, Livro Diário, Razão e Balancete. Lançamentos aparecem no admin só para consulta | `core/permissoes.py`, `core/migrations/0006_permissoes_lancamentos_contabeis.py`, `core/templates/partials/sidebar.html`, `contabil/admin.py` |
| 24 testes novos | `contabil/tests.py` |

---

## Contabilidade, Etapa 1: plano de contas (04/12/2026)

**Rode `python manage.py migrate`** (migrações novas: `contabil/0001_initial`, `contabil/0002_plano_padrao`, `financeiro/0025_conta_contabil`, `core/0005_permissoes_contabil`). Nada muda em vendas, compras, títulos e caixa. Esta etapa não gera lançamentos nem relatórios (etapas 2 a 5 da `PROPOSTA_APP_CONTABIL.md`).

| O que mudou | Onde |
|---|---|
| App nova `contabil` (menu **Contabilidade**): modelo `ContaContabil` em árvore (código por níveis, nome, natureza, sintética/analítica, conta mãe, redutora, ativa) e `ConfiguracaoContabil` (registro único com a data de início) | `contabil/models.py`, `gestaomasc/settings.py`, `gestaomasc/urls.py` |
| Plano padrão para PME com 109 contas (68 analíticas), carregado pela migração; depois disso é editado só pela tela | `contabil/plano_padrao.py`, `contabil/migrations/0002_plano_padrao.py` |
| Data de início da contabilidade: **01/04/2026** (editável em Contabilidade > Configuração) | `contabil/models.py` (`DATA_INICIO_PADRAO`), `contabil/views.py` (`configuracao`) |
| Tela do plano de contas: filtros (ativas/inativas, natureza, busca), criar conta (com "+" na sintética, que sugere o próximo código), editar/renomear, inativar/reativar, excluir | `contabil/views.py`, `contabil/templates/contabil/` |
| Regras: a conta mãe precisa ser sintética; o código fica um nível abaixo da mãe (ex.: 6.1.01.012); a natureza vem da mãe; conta mãe não muda depois de criada; inativar uma conta também inativa as de baixo; reativar exige a mãe ativa; conta com contas abaixo ou com categoria ligada não é excluída (só inativada). Os lançamentos das próximas etapas entram na mesma proteção | `contabil/models.py` (`clean`), `contabil/views.py` (`conta_inativar`, `conta_excluir`) |
| `FinanceiroCategoria.conta_contabil` (só contas analíticas). As 19 categorias existentes foram ligadas automaticamente pela regra de sugestão (nome, grupo DRE, tipo). Ex.: Compras → 1.1.03.001 Estoque de mercadorias; Aluguel de terceiros → 6.1.01.004 Aluguel | `financeiro/models.py`, `financeiro/migrations/0025_conta_contabil.py`, `contabil/plano_padrao.py` (`codigo_sugerido`) |
| Tela "Categorias e contas" para revisar e trocar o vínculo de todas as categorias de uma vez, com a sugestão do sistema ao lado | `contabil/views.py` (`vinculo_categorias`), `contabil/templates/contabil/vinculo_categorias.html` |
| Cadastro de categoria ganhou o campo "Conta contábil"; em branco, o sistema escolhe a sugerida. A lista de categorias mostra a conta. O menu Financeiro > "Plano de Contas" passou a se chamar **Categorias** (o plano de contas agora é o contábil) | `financeiro/views_categoria.py`, `financeiro/templates/financeiro/categoria_list.html`, `core/templates/partials/sidebar.html` |
| Permissões: Administrador tem tudo da contabilidade; grupo Financeiro só consulta; demais grupos não veem o menu. Rotas novas no mapa | `core/permissoes.py`, `core/grupos.py`, `core/migrations/0005_permissoes_contabil.py` |
| 33 testes novos | `contabil/tests.py` |

---

## Quitação de título vencido sem juros e multa (04/12/2026)

Sem migração. Vale para contas a pagar e a receber, nas telas "Pagar" e "Quitar".

| O que mudou | Onde |
|---|---|
| A tela avisa "Título vencido" com os dias de atraso na data informada (recalcula ao trocar a data) | `financeiro/templates/financeiro/_quitacao_campos.html`, `financeiro/views_titulos.py` (`contexto_quitacao`) |
| Título vencido com juros e multa zerados só é quitado se o usuário marcar "Confirmo a quitação sem juros e sem multa"; sem a marcação, a quitação é recusada com mensagem | `financeiro/services.py` (`quitar_titulo`, parâmetro `confirmar_atraso`), `financeiro/views_titulos.py` (`ler_quitacao`), `financeiro/views_contas_pagar.py` |
| A confirmação fica gravada no histórico (observação) do título: data e hora, usuário, data do pagamento, dias de atraso e vencimento | `financeiro/services.py` |
| 5 testes novos; 2 testes antigos passaram a marcar a confirmação (pagavam título vencido sem encargos) | `financeiro/tests.py` (`QuitacaoEmAtrasoTests`) |

---

## Saldo do caixa ao pagar títulos e na sangria (04/12/2026)

Sem migração. A quitação de contas a pagar já recusava pagamento acima do saldo total do Caixa Principal; agora a regra olha a data do pagamento e a tela mostra o saldo antes de confirmar.

| O que mudou | Onde |
|---|---|
| Pagamento recusado se deixar o caixa negativo na data do pagamento ou em qualquer dia seguinte que já tenha movimentos (vale para data retroativa). A mensagem mostra o disponível e o necessário | `financeiro/services.py` (`saldo_disponivel`, `verificar_saldo_para_saida`, `quitar_titulo`) |
| Telas "Pagar" (Contas a Pagar) e "Quitar" (Títulos) mostram o saldo disponível hoje e avisam, enquanto se digita, quando o total passa dele. Recebimentos não mudam | `financeiro/views_titulos.py` (`contexto_quitacao`), `financeiro/views_contas_pagar.py`, `financeiro/templates/financeiro/_quitacao_campos.html` |
| Sangria sem saldo é recusada; a tela mostra o saldo disponível | `financeiro/views_caixa.py` (`caixa_sangria`), `financeiro/templates/financeiro/caixa_sangria.html` |
| 6 testes novos | `financeiro/tests.py` (`SaldoNaQuitacaoTests`) |

Ficaram sem verificação de saldo, de propósito: estornos (desfazem um movimento já lançado) e o estorno da entrada de venda.

---

## Nova tela de login (13/11/2026)

A tela de entrada foi redesenhada: topo "ERP MASC" em turquesa escuro e tela dividida em fundo turquesa. À esquerda fica o cartão de login (selo MASC, Usuário, Senha, Entrar). À direita fica a frase "Bem-vindo ao ERP MASC" com um desenho do Painel num notebook e do login num celular. O desenho usa números de exemplo, porque a tela de login é pública. Abaixo de 992px de largura (celular e tablet em pé) a parte da direita some e a frase aparece em cima do cartão.

- `core/templates/registration/login.html`: virou página própria (não estende mais o `base.html`, então não tem menu nem rodapé). Carrega Bootstrap, Bootstrap Icons e o `masc_tema.css`. Mantém os avisos (`partials/messages.html`, usado pelo `csrf_falhou` quando a tela expira), o `next`, os atributos de celular nos campos e a trava contra o segundo toque no "Entrar".
- `core/static/css/masc_tema.css`: novo bloco "TELA DE LOGIN NOVA" com as classes `.login-*` e `.lv-*` (desenho da direita), antes do bloco de impressão. As regras antigas `body:not(:has(.erp-sidebar))` ficaram para as outras telas sem menu (ex.: página expirada).
- "Esqueceu sua senha?" orienta a falar com o administrador, já que o sistema não envia e-mail de troca de senha.

No PythonAnywhere: copiar os dois arquivos, rodar `python manage.py collectstatic` e clicar em Reload.

---

## Coluna "Ações" com ícones pequenos (12/11/2026)

Os botões de texto da coluna "Ações" (Detalhes, Editar, Excluir, Quitar...) viraram botões só com ícone, de 30px (32px no celular), com as mesmas cores. O nome da ação continua na página como dica (`title`), `aria-label` e texto oculto (`visually-hidden`), então os testes que procuram "Editar"/"Excluir" seguem valendo. "Detalhes" ficou turquesa (`btn-info`) em todas as telas (antes era azul em Compras, Contas a pagar, Contas a receber e Devoluções).

| Ação | Ícone |
|---|---|
| Detalhes / Detalhar / Ver / Ver título | `bi-eye` |
| Editar / Editar venda | `bi-pencil-square` |
| Excluir | `bi-trash` |
| Quitar | `bi-cash-coin` |
| Quitado (desativado) | `bi-check2-circle` |
| Vincular itens | `bi-link-45deg` |
| Registrar devolução | `bi-arrow-return-left` |

- `core/static/css/masc_tema.css`: novas regras `.btn-acao` e `.col-acoes` no fim do arquivo (coluna estreita, ícones sem quebrar linha).
- Templates alterados: `cadastros/produto_list`, `servico_list`, `contato_list`; `comercial/venda_list`, `compras_list`, `meta_list`, `devolucao_list`, `posvenda_list`; `financeiro/categoria_list`, `caixa_list`, `caixa_historico`, `caixa_detalhe`, `contas_pagar_lista`, `receber_list`, `titulo_list`, `lancamento_list`.
- `financeiro/lancamento_list.html`: corrigido o atributo solto `"text-center"` na div das ações; o `btn-group` virou `d-flex gap-1` como nas outras telas.
- `financeiro/pagar_list.html` não foi alterado: nenhuma view usa esse template.
- Os botões do topo das telas (Novo Produto, Importar CSV...) não mudaram.

Sem migração. 221 testes passando. No PythonAnywhere: copiar os arquivos, rodar `python manage.py collectstatic --noinput` e clicar em Reload na aba Web.

---

## Login no celular: erro CSRF e tela sem responsividade (12/11/2026)

- `core/templates/base.html`: faltava `<meta name="viewport">`. Sem ela o celular mostrava a versão de computador encolhida (campos minúsculos e as regras de celular do CSS nunca valiam). Vale para todas as telas.
- `core/templates/registration/login.html`: formulário ocupa a largura do celular, rótulos "Usuário" e "Senha", `autocomplete`/`autocapitalize="none"` (o teclado não põe a 1ª letra maiúscula), mensagem de usuário/senha inválidos e botão "Entrar" que se desativa após o toque (o 2º toque reenviava o código de segurança já usado e dava 403).
- `core/static/css/masc_tema.css`: no login, conteúdo sem a margem de 250px do menu, campos com fonte 16px (iPhone não dá zoom) e menos margem em telas pequenas.
- `gestaomasc/settings.py`: `ALLOWED_HOSTS` + `HOSTS_EXTRAS` do .env; `CSRF_TRUSTED_ORIGINS` gerado a partir deles (https e http); `CSRF_FAILURE_VIEW = "core.views.csrf_falhou"`.
- `core/views.py` `csrf_falhou` + `core/templates/403_csrf.html`: se o CSRF falha no login, volta para a tela de entrada com aviso "A tela de entrada tinha expirado"; nas demais telas mostra "Esta página expirou" em vez do "Proibido (403)".
- `gestaomasc/urls.py`: login com `redirect_authenticated_user=True` (quem já entrou vai direto ao início).

No PythonAnywhere: copiar os arquivos, rodar `python manage.py collectstatic --noinput` e clicar em Reload na aba Web.

---

## Devolução de compras (28/10/2026)

Sem migração nova além das da devolução de vendas (abaixo): um único `python manage.py migrate` cobre as duas.

| O que mudou | Onde |
|---|---|
| Botão **Registrar devolução ao fornecedor** no detalhe da compra confirmada; tela com a quantidade de cada item (na unidade da nota, convertida pelo fator de conversão), saldo em estoque, motivo, acerto e NF-e de devolução, com resumo antes de confirmar. O detalhe da compra lista as devoluções e o total devolvido | `comercial/views/views_devolucoes.py` (`devolucao_compra_criar`), `comercial/templates/comercial/devolucao_compra_form.html`, `compras_detalhe.html`, `comercial/views/views_compras.py` (`compra_detalhe`), `comercial/urls.py`, `core/permissoes.py` |
| Regras: só compra confirmada; não devolve mais que o comprado nem mais que o saldo em estoque; valor pela nota (produtos, frete, IPI, ST, menos desconto), proporcional à quantidade | `comercial/services/devolucoes.py` (`itens_devolviveis_compra`, `planejar_devolucao_compra`) |
| Estoque: saída `DEVOLUCAO_COMPRA` pelo custo com que o item entrou; o **preço médio é recalculado** como se aquela entrada não tivesse existido (ex.: 20 a R$ 6,00, devolve 4 que custaram R$ 5,00 → 16 a R$ 6,25). O recálculo pelo histórico (`recalcular_preco_medio`) faz a mesma conta. Produtos com preço automático acompanham | `comercial/models.py` (`preco_medio_apos_saida`, `MovimentacaoEstoque.save`, `Estoque.recalcular_preco_medio`) |
| Financeiro: abate as duplicatas em aberto da compra, da última para a primeira. O que já foi pago vira **reembolso do fornecedor** (entrada no Caixa Principal) ou **crédito com o fornecedor** (conta a receber origem "Devolução de compra", categoria "Devoluções de compras"). Não entra no DRE (a compra também não entra) | `comercial/services/devolucoes.py` (`registrar_devolucao_compra`) |
| Cancelar devolução de compra: a mercadoria volta pelo mesmo custo (o preço médio volta ao que era), as duplicatas voltam ao valor anterior, o reembolso sai de novo do caixa e o crédito é cancelado. Recusa se a duplicata abatida já foi paga ou o crédito já foi recebido. O cancelamento de venda e de compra agora usa a mesma função | `comercial/services/devolucoes.py` (`cancelar_devolucao`), `devolucao_detalhe.html`, `devolucao_cancelar.html` |
| Painel, bloco Estoque: cartões "Devolvido a fornecedores" e "Perdas com devoluções" (custo do que o cliente devolveu sem condição de revenda; só para quem vê custo) | `relatorios/services/painel.py` (`_devolucoes_estoque`), `relatorios/templates/relatorios/painel.html` |
| Relatório de movimentações: nomes e filtro "Devoluções" incluem as de compra | `relatorios/services/estoque_service.py` |
| Permissão: a mesma da devolução de venda (Administrador e Gerente). O grupo Compras/Estoque não registra devolução | `core/permissoes.py` |
| Testes: preço médio, abatimento, reembolso, crédito, limites (comprado e saldo), fator de conversão, cancelamento (e quando é recusado), permissões, DRE e Painel | `comercial/tests.py` (`DevolucaoCompraTests`) |

---

## Devolução de vendas (28/10/2026)

Rode `python manage.py migrate` (migrações novas `financeiro/0024_origem_devolucao.py`, `comercial/0013_devolucoes.py` e `core/0004_permissoes_devolucao.py`). A migração do `core` só dá as permissões de devolução ao Administrador e ao Gerente; o resto dos grupos fica como está. A proposta está em `PROPOSTA_DEVOLUCOES.md`. A devolução de compra fica para a próxima etapa.

| O que mudou | Onde |
|---|---|
| Modelos **Devolucao** (tipo venda ou compra, motivo, data, acerto, valores, NF-e de devolução), **DevolucaoItem** (quantidade, valor líquido, custo do CMV, "volta ao estoque") e **DevolucaoTitulo** (parcelas abatidas e crédito gerado, para o cancelamento saber o que desfazer) | `comercial/models.py`, `comercial/migrations/0013_devolucoes.py` |
| Regras: só venda finalizada; não devolve mais que o vendido (devoluções parciais somam); valor líquido de cada item com rateio do desconto e acréscimo da venda; venda devolvida por inteiro fecha no total exato | `comercial/services/devolucoes.py` (`itens_devolviveis`, `planejar_devolucao_venda`) |
| Estoque: o produto volta pelo custo com que saiu na venda (entrada `DEVOLUCAO_VENDA`). Sem condição de revenda, entra e sai na hora como perda (`PERDA_DEVOLUCAO`). Serviço não mexe no estoque | `comercial/services/devolucoes.py` (`registrar_devolucao_venda`), `relatorios/services/estoque_service.py`, `relatorios/forms.py` (filtro "Devoluções" nas movimentações) |
| Financeiro: o valor abate as parcelas em aberto da venda, da última para a primeira (inteira fica "cancelado", parcial tem o valor reduzido, com nota na observação). O que o cliente já pagou vira **reembolso** (saída no Caixa Principal, origem "Devolução", confere o saldo) ou **crédito do cliente** (conta a pagar origem "Devolução de venda", categoria "Devoluções de vendas", só o vencimento é editável) | `comercial/services/devolucoes.py`, `financeiro/models.py`, `financeiro/migrations/0024_origem_devolucao.py`, `financeiro/views_contas_pagar.py` |
| **Cancelar devolução**: tira de novo do estoque o que voltou, devolve as parcelas ao valor anterior, estorna o reembolso no caixa e cancela o crédito. Recusa se a parcela abatida já foi recebida ou o crédito já foi pago | `comercial/services/devolucoes.py` (`cancelar_devolucao`), `comercial/views/views_devolucoes.py` |
| Telas: botão **Registrar devolução** no detalhe da venda finalizada (e no pós-venda do tipo "Pedido de devolução"); tela com a quantidade de cada item, "volta ao estoque?", motivo, acerto e NF-e, e um **resumo do impacto** antes de confirmar; aviso (sem bloquear) quando a venda tem mais de 7, 30 ou 90 dias; **Comercial > Devoluções** com filtros e total; detalhe com itens, parcelas, caixa e botão de cancelar. O detalhe da venda mostra as devoluções e o total devolvido | `comercial/views/views_devolucoes.py`, `comercial/urls.py`, `comercial/templates/comercial/devolucao_form.html`, `devolucao_detalhe.html`, `devolucao_list.html`, `devolucao_cancelar.html`, `venda_detalhe.html`, `posvenda_list.html`, `posvenda_form.html`, `core/templates/partials/sidebar.html`, `comercial/admin.py` (só consulta) |
| NF-e de devolução (emitida fora do sistema): número, chave (44 números) e XML. Enviando o XML, a chave e o número são lidos dele; o XML pode ser baixado no detalhe | `comercial/forms.py` (`DevolucaoVendaForm`), `comercial/services/devolucoes.py` (`dados_do_xml`) |
| Venda com devolução não pode mais ser editada, parcelada de novo nem estornada (o estorno devolveria ao estoque o que já voltou) | `comercial/views/views_vendas.py` |
| **DRE**, pela data da devolução: linha "Devoluções de Vendas" nas deduções (com link para a lista), CMV das vendas menos o custo dos produtos devolvidos, e "Perdas com Devoluções" nas despesas operacionais. A receita bruta não muda | `relatorios/services/dre_service.py` (`devolucoes_de_vendas`), `relatorios/templates/relatorios/dre/dre.html`, `relatorios/views/dre.py` |
| **Painel**: cartão "Devoluções" no bloco Vendas (valor, variação, % do faturamento e faturamento líquido); a margem bruta passa a ser sobre o faturamento líquido; no bloco Clientes, devoluções do período por motivo e os clientes que mais devolveram | `relatorios/services/painel.py`, `relatorios/views/painel.py`, `relatorios/templates/relatorios/painel.html` |
| Permissões: registrar e ver devoluções, Administrador e Gerente; cancelar, `change_devolucao` | `core/permissoes.py`, `core/migrations/0004_permissoes_devolucao.py` |
| Correção à parte: o botão "Finalizar Venda" do detalhe de venda em rascunho apontava para uma rota que não existe e a página dava erro; agora é "Editar / Finalizar Venda" | `comercial/templates/comercial/venda_detalhe.html` |
| Testes: resumo sem gravar, parcial com abatimento, reembolso, crédito, perda, limite do vendido, rateio do desconto, cancelamento (e quando é recusado), bloqueios da venda, XML, permissões, DRE, competência e Painel | `comercial/tests.py` (`DevolucaoVendaTests`), `relatorios/tests.py` (`DevolucaoNoDreEPainelTests`) |

---

## Painel de indicadores, fase 4: meta de faturamento e pós-venda (28/10/2026)

Rode `python manage.py migrate` (migrações novas `comercial/0012_meta_posvenda.py` e `core/0003_permissoes_posvenda_meta.py`). A migração do `core` só acrescenta as permissões novas aos grupos; o resto fica como está.

| O que mudou | Onde |
|---|---|
| Tela **Metas de faturamento** (Comercial > Metas de faturamento): uma meta por mês | `comercial/models.py` (`MetaFaturamento`), `comercial/forms.py`, `comercial/views/views_posvenda.py`, `comercial/templates/comercial/meta_list.html`, `meta_form.html` |
| No bloco Vendas do Painel, barra da meta do mês com o vendido, quanto falta, quanto vender por dia nos dias que restam e a projeção no ritmo do mês. No período "Mês anterior" mostra a meta daquele mês. Sem meta cadastrada, aparece o link para cadastrar | `relatorios/services/painel.py` (`bloco_meta`), `relatorios/templates/relatorios/painel.html` |
| Tela **Pós-venda** (Comercial > Pós-venda): registro de contato com o cliente, garantia, reclamação e pedido de devolução, com data para retornar, situação (aberto ou resolvido) e solução. Filtros por situação (inclusive "retorno atrasado"), tipo e cliente. Botão "Registrar pós-venda" no detalhe da venda finalizada, que já traz o cliente e a venda. O pedido de devolução é só o registro: estoque e financeiro não mudam | `comercial/models.py` (`PosVenda`), `comercial/forms.py`, `comercial/views/views_posvenda.py`, `comercial/templates/comercial/posvenda_list.html`, `posvenda_form.html`, `venda_detalhe.html`, `comercial/urls.py`, `core/templates/partials/sidebar.html` |
| No bloco Clientes do Painel, os pós-vendas abertos (os de retorno atrasado primeiro) e o que foi registrado e resolvido no período. Retorno atrasado entra nos alertas do topo | `relatorios/services/painel.py` (`bloco_clientes`), `relatorios/views/painel.py` (`alertas`) |
| Permissões: Administrador e Gerente cuidam das metas e do pós-venda; o Vendedor pode ver, registrar e editar pós-venda | `core/grupos.py`, `core/permissoes.py`, `core/migrations/0003_permissoes_posvenda_meta.py` |
| Testes: meta e projeção, pós-venda no Painel, registro a partir da venda, validações e permissões | `relatorios/tests.py` (`PainelTests`), `comercial/tests.py` (`PosVendaEMetaTests`) |

---

## Painel de indicadores, fase 3: Clientes (27/10/2026)

Sem migração nova: basta copiar os arquivos e reiniciar o servidor. O bloco usa a permissão `relatorios.painel_clientes`, criada na fase 1; hoje só o Administrador a tem.

| O que mudou | Onde |
|---|---|
| Bloco **Clientes** no Painel, seguindo o período escolhido: clientes que compraram (com variação) e quantos estão ativos (compraram nos últimos 90 dias), clientes novos (primeira compra caiu no período), recompra (clientes do período que já compraram mais de uma vez) e inadimplência (receber vencido sobre o total em aberto) | `relatorios/services/painel.py` (`bloco_clientes`), `relatorios/views/painel.py` |
| Curva ABC do período (A até 80% do faturamento, B até 95%, C o resto), com os 10 maiores e quanto somam | idem |
| Clientes parados: compravam e não compram há 90 dias, com telefone e data da última compra, os que mais compraram primeiro | idem |
| Maiores devedores (valor vencido, títulos e dias de atraso, com telefone) e atraso médio dos títulos recebidos no período (pagos em dia contam zero) | idem |
| Testes do bloco e do que cada perfil vê | `relatorios/tests.py` (`PainelTests`) |

---

## Painel de indicadores, fase 2 (27/10/2026)

Sem migração nova: basta copiar os arquivos e reiniciar o servidor.

| O que mudou | Onde |
|---|---|
| **Fluxo de caixa projetado** no bloco Financeiro: gráfico do saldo previsto dia a dia nos próximos 90 dias (saldo dos caixas + a receber − a pagar, só títulos pendentes que vencem de hoje em diante) e tabela com entradas, saídas e saldo em 30, 60 e 90 dias. Mostra o menor saldo previsto e a data. Se o saldo previsto ficar negativo, a área fica vermelha e entra um alerta no topo ("Saldo previsto fica negativo em dd/mm") | `relatorios/services/painel.py` (`fluxo_projetado`), `relatorios/views/painel.py` (`alertas`), `relatorios/templates/relatorios/painel.html` |
| **Resultado do período** no bloco Financeiro: receita líquida, lucro bruto, despesas operacionais e lucro líquido (com a margem líquida), pelas mesmas contas da DRE, seguindo o período escolhido e comparando com o anterior. Link "Abrir a DRE do período". Só aparece para quem pode ver a DRE (`relatorios.ver_gerencial`). A variação do lucro só é mostrada quando o período anterior teve lucro | `relatorios/services/painel.py` (`bloco_resultado`, usa `dre_service.dre_por_periodo`), `relatorios/views/painel.py` |
| Testes: projeção (vencidos e pagos ficam fora, data em que fica negativo, alerta na tela), resultado igual ao da DRE, quem vê o resultado | `relatorios/tests.py` (`PainelTests`) |

---

## Painel de indicadores, fase 1 (27/10/2026)

Rode `python manage.py migrate` (migrações novas `relatorios/0002_permissoes_painel.py`, `core/0002_permissoes_painel.py`, `comercial/0011_indices_painel.py` e `financeiro/0023_indices_painel.py`). A migração do `core` só acrescenta as permissões do Painel aos grupos; o resto dos grupos fica como está.

| O que mudou | Onde |
|---|---|
| Tela **Painel** (`/relatorios/painel/`), que vira a página inicial de quem pode ver ao menos um bloco. Quem não pode continua vendo a tela de boas-vindas. Link "Painel" no topo do menu | `relatorios/views/painel.py`, `relatorios/templates/relatorios/painel.html`, `relatorios/templates/relatorios/painel/_cartao.html`, `relatorios/urls.py`, `core/views.py`, `gestaomasc/urls.py`, `core/templates/partials/sidebar.html` |
| Filtro de período (Hoje, 7 dias, Mês, Mês anterior, 12 meses), sempre comparado com o período anterior de mesmo tamanho. Faixa de alertas com o que pede ação hoje | `relatorios/services/painel.py` (`periodo`), `relatorios/views/painel.py` (`alertas`) |
| Bloco **Financeiro** (aproveita o antigo Dashboard Financeiro): saldo dos caixas, a receber e a pagar em 30 dias, vencidos, gráfico de entradas x saídas de 6 meses (agora numa consulta só) e lista de vencidos e vencendo em 7 dias. O endereço antigo `financeiro/dashboard/` leva ao Painel | `relatorios/services/painel.py` (`bloco_financeiro`), `financeiro/views_caixa.py` (`dashboard_financeiro` só redireciona). O arquivo `financeiro/templates/financeiro/dashboard.html` não é mais usado e pode ser apagado |
| Bloco **Vendas**: faturamento, quantidade e ticket médio com variação, margem bruta (só com "ver custos"; mesmo CMV da DRE), rascunhos, gráfico de faturamento por dia (por mês em 12 meses) contra o período anterior, formas de pagamento, produtos x serviços, descontos, 10 itens que mais faturaram, vendas por vendedor. Datas pela emissão da venda, como na DRE | `relatorios/services/painel.py` (`bloco_vendas`) |
| Bloco **Estoque**: valor do estoque e quanto tempo ele dura no ritmo de saída dos últimos 90 dias (só com "ver custos"), produtos abaixo do mínimo, zerados, parados há 90 dias (sem nenhuma movimentação), compras do período, compras a confirmar, itens importados sem vínculo, produtos na Revisão de preços | `relatorios/services/painel.py` (`bloco_estoque`) |
| Permissões por bloco: `relatorios.painel_financeiro`, `painel_vendas`, `painel_estoque`, `painel_clientes` (este para a fase 3). Administrador vê tudo; Gerente vê Vendas e Estoque (continua com as telas do Financeiro); Financeiro vê o bloco Financeiro; Compras/Estoque vê Estoque; Vendedor não tem Painel | `relatorios/models.py`, `core/grupos.py`, `core/permissoes.py` |
| Desempenho: cada bloco fica 5 minutos guardado em memória (o link "Atualizar agora" recalcula na hora); contas feitas no banco; índices novos em vendas (status, emissão), títulos (status, vencimento) e movimentações de estoque (produto, data) | `relatorios/services/painel.py` (`em_cache`), `comercial/models.py`, `financeiro/models.py` |
| Gráficos com Chart.js 4.4.7 guardado no projeto (funciona sem internet), nas cores do tema | `core/static/vendor/chart.umd.min.js` |
| Comando novo para os saldos de estoque em dobro: `python manage.py corrigir_saldos_estoque` mostra o que mudaria; com `--aplicar` refaz saldo e preço médio pelas movimentações (a mesma rotina dos estornos) | `comercial/management/commands/corrigir_saldos_estoque.py` |
| Testes: períodos, blocos de vendas e estoque, o que cada perfil vê, cache, comando de saldos; os testes do dashboard antigo passaram a olhar o Painel | `relatorios/tests.py` (`PainelTests`), `comercial/tests.py` (`CorrigirSaldosEstoqueTests`), `financeiro/tests.py`, `core/tests.py` |

---

## Venda: modal "Escolher item" com coluna Item única (26/10/2026)

Não há migração. Basta copiar os arquivos e recarregar a tela de venda.

| O que mudou | Onde |
|---|---|
| As colunas **Produto** e **Serviço** viraram uma coluna só, **Item**, com 45% da largura. Ela mostra o item escolhido com o selo Produto ou Serviço. Os campos produto/serviço continuam no formulário, escondidos, então a gravação e as validações não mudaram | `comercial/templates/comercial/_form_itens_venda.html`, `comercial/forms.py` (sem as classes do Select2) |
| Clicar no item da linha, em **➕ Adicionar Item** ou teclar **F2** abre o modal **Escolher item**: abas Produtos e Serviços, busca sem acento por nome, código, marca ou código de barras, ↑ ↓ e Enter para escolher. Produtos mostram código, marca, unidade, estoque, preço e quanto já está na venda; **só aparecem produtos com estoque disponível** (mesma regra do formulário). Serviços têm botões de filtro pelas categorias da tabela de preços | `comercial/templates/comercial/venda_form.html` (seções 4 e 9 do script) |
| Escolher um produto que já está em outra linha soma 1 na quantidade, como o leitor de código de barras. A linha nova só é criada quando um item é escolhido (não sobra linha vazia). Quantidade começa em 1 e o preço vem do cadastro, como antes | `venda_form.html` |
| API da lista do modal (carregada a cada abertura, com o estoque do momento), liberada para quem pode criar ou editar venda | `comercial/views/views_vendas.py` (`api_itens_venda`), `comercial/urls.py`, `core/permissoes.py` |
| Testes: só produtos com estoque, serviços com categoria, tela com o modal, edição mostrando o item gravado, vendedor acessa a API | `comercial/tests.py` (`EscolherItemVendaTests`), `core/tests.py` |

---

## Serviços: reajuste anual pela tabela de preços médios em PDF e categorias (26/10/2026)

Há uma migração nova (`cadastros/migrations/0008_categoria_tabela_servicos.py`) e uma biblioteca nova para ler o PDF. Depois de copiar os arquivos, rode:

```bash
pip install -r requirements.txt
python manage.py migrate
```

Depois abra **Cadastros > Reajuste de serviços**, envie a tabela em PDF, confira a prévia e clique em **Aplicar as linhas marcadas**. Com a tabela 2026 (testado numa cópia do banco): 85 serviços reajustados, 1 só com categoria/faixa (SV078, preço igual), 8 categorias criadas, nenhum serviço faltando.

| O que mudou | Onde |
|---|---|
| Cadastro **Categoria de serviço** e campo **Categoria** no serviço. As categorias vêm dos grupos da tabela (Iluminação, Ponto de utilização, Quadros...) e são criadas na primeira aplicação | `cadastros/models.py` (`CategoriaServico`, `Servico.categoria`), `cadastros/admin.py` |
| Serviço guarda **preço mínimo e máximo** da tabela, **ano da tabela**, **data do último reajuste** e a **descrição como está na tabela** (é o vínculo, já que a tabela não tem código) | `cadastros/models.py` (`Servico`) |
| **Histórico de reajustes** (preço anterior, novo, data, usuário, observação), mostrado no detalhe do serviço | `cadastros/models.py` (`ReajusteServico`), `servico_detail.html` |
| Tela **Reajuste de serviços**: envia o PDF, mostra cada linha da tabela ao lado do serviço do ERP com preço atual, faixa, preço novo e variação (vermelho acima de 40% ou queda), por categoria. Cada linha tem caixinha; só as marcadas são gravadas. Linha que não casa exato oferece "Vincular a SVxxx" (nome parecido) ou "Criar serviço novo" com o próximo código SV. Serviços do ERP que não estão na tabela aparecem listados no fim | `cadastros/views.py` (`reajuste_servicos`), `cadastros/templates/cadastros/reajuste_servicos.html`, `cadastros/urls.py` |
| Regra da leitura e do casamento: compara a descrição sem acentos, maiúsculas e espaços; preço = médio publicado. Se a tabela tiver erro (mínimo maior que o máximo, ou médio fora da faixa), usa (mínimo + máximo) / 2 e mostra o aviso na linha. Na tabela 2026: SV053 Disjuntor trifásico fica R$ 125,00 (a tabela diz R$ 115,00, abaixo do mínimo R$ 120,00); SV034 Interfone 2 chamadas fica R$ 195,00 | `cadastros/tabela_servicos.py` |
| SV038 recebe a descrição completa da tabela ("... WIFI (sem ponto elétrico )") ao aplicar, com a opção "Usar a descrição da tabela" marcada | tela de reajuste |
| Comando `python manage.py importar_tabela_servicos tabela.pdf [--aplicar]` com a mesma regra (sem `--aplicar` só mostra) | `cadastros/management/commands/importar_tabela_servicos.py` |
| Lista de serviços: coluna e filtro **Categoria**, botão **Reajuste pela tabela (PDF)**. Formulário do serviço: categoria, mínimo e máximo | `servico_list.html`, `servico_form.html`, `cadastros/forms.py` |
| Permissão nova **Pode reajustar preços de serviços pela tabela**, dada aos grupos Administrador e Gerente pela migração; link no menu Cadastros | `cadastros/models.py`, `core/permissoes.py`, `core/templates/partials/sidebar.html` |
| Biblioteca `pypdf` (lê o PDF, sem programas externos) | `requirements.txt` |
| 6 testes novos | `cadastros/tests.py` |

---

## Produtos: código de barras na lista e no detalhe (26/10/2026)

Não há migração.

| O que mudou | Onde |
|---|---|
| Lista de produtos ganhou a coluna **EAN** (traço quando o produto não tem) | `cadastros/templates/cadastros/produto_list.html` |
| Detalhe do produto mostra o **Código de barras (EAN)**, ou o aviso "Sem código de barras". Abaixo aparecem os códigos das notas dos fornecedores que o leitor da venda também aceita (só os da unidade, não os da caixa) | `cadastros/templates/cadastros/produto_detail.html`, `cadastros/views.py` (`ProdutoDetailView`) |
| 2 testes novos | `cadastros/tests.py` |

---

## Venda: cadastro rápido de cliente e leitor de código de barras (24/10/2026)

Não há migração. O grupo Vendedor já tinha a permissão de cadastrar contatos, então ele usa as duas novidades sem ajuste.

| O que mudou | Onde |
|---|---|
| Botão **➕ Novo** ao lado do campo Cliente abre uma janela com nome, CPF/CNPJ, telefone e e-mail. O cliente é gravado sem sair da tela (tipo Cliente, documento com pontuação) e já fica selecionado; os itens digitados não se perdem. CPF/CNPJ já cadastrado não duplica: se for de um cliente, a janela oferece "Usar o cliente ..." | `comercial/templates/comercial/venda_form.html`, `cadastros/forms.py` (`ClienteRapidoForm`), `cadastros/views.py` (`contato_create_ajax`), `cadastros/urls.py` |
| Campo **📷 Código de barras** acima dos itens, com o cursor nele ao abrir a venda. O leitor USB digita o código e tecla Enter; o produto entra na primeira linha vazia (ou numa linha nova) com quantidade 1, preço e aviso de estoque. Ler de novo o mesmo produto soma 1 na quantidade. Código desconhecido, repetido em dois produtos ou produto sem estoque mostra aviso em vermelho com um bipe | `venda_form.html`, `comercial/views/views_vendas.py` (`api_produto_codigo`), `comercial/urls.py` |
| Busca do código: EAN do produto; depois o EAN da nota do fornecedor (só o da unidade, não o da caixa); por último o código interno (CodOrigem) | `comercial/views/views_vendas.py` (`produtos_por_codigo`) |
| Enter dentro de um campo da venda não salva mais a venda (o leitor termina cada leitura com Enter). Para salvar, use o botão | `venda_form.html` |
| Rotas novas no mapa de permissões | `core/permissoes.py` |
| 12 testes novos | `cadastros/tests.py`, `comercial/tests.py`, `core/tests.py` |

---

## Juros, Multas e Descontos: lançamentos nas tabelas e cores (23/10/2026)

Não há migração.

| O que mudou | Onde |
|---|---|
| "Contas recebidas" com cartão verde, no mesmo padrão de "Contas pagas" (vermelho) | `relatorios/templates/relatorios/financeiro/juros_multas.html`, `_juros_tabela.html` |
| Lançamentos e contas manuais em categorias de Despesas Financeiras entram em "Contas pagas", e os de Receitas Financeiras em "Contas recebidas", com Origem "Lançamento" ou "Manual" e a categoria abaixo da descrição. O valor vai na coluna Multa quando a categoria fala em multa; senão, em Juros. O bloco separado "Lançados à mão" saiu | `relatorios/services/juros_service.py`, templates acima, `relatorios/forms.py`, `relatorios/views/juros.py` (CSV) |
| Rodapé de cada tabela: subtotal das quitações (bate com Juros e multas / Descontos do DRE), subtotal dos lançamentos (bate com Despesas ou Receitas financeiras lançadas) e total | `_juros_tabela.html` |
| Links do DRE para as linhas lançadas abrem a tabela certa | `relatorios/templates/relatorios/dre/dre.html` |
| 1 teste novo e testes ajustados | `relatorios/tests.py` |

---

## DRE: Receitas e Despesas Financeiras (23/10/2026)

Não há migração.

| O que mudou | Onde |
|---|---|
| No DRE, "Outras Receitas" e "Outras Despesas" viram **Receitas Financeiras** e **(-) Despesas Financeiras**, com as linhas de juros, multas, descontos e lançamentos financeiros dentro de cada uma. Receitas patrimoniais (ex.: aluguel recebido) não são financeiras e aparecem à parte, em "Outras Receitas (patrimoniais)", só quando houver valor. O resultado antes do IR/CSLL não muda | `relatorios/services/dre_service.py`, `relatorios/templates/relatorios/dre/dre.html` |
| Relatório Juros, Multas e Descontos: textos dos blocos citam os novos nomes; "Contas pagas" com as cores de Contas a Pagar | `relatorios/templates/relatorios/financeiro/juros_multas.html`, `_juros_tabela.html` |
| Testes ajustados aos novos nomes | `relatorios/tests.py` |

---

## Juros, multas e descontos: relatório de origem (23/10/2026)

Opção A da proposta "Juros, multas e descontos no Financeiro". Não há migração.

| O que mudou | Onde |
|---|---|
| Relatório novo **Relatórios → Juros, Multas e Descontos**: por período (data da quitação), lista cada conta paga e recebida com juros, multa ou desconto (contato, título, origem, vencimento, dias de atraso, valor, juros, multa, desconto, total e movimento de caixa), com totais por coluna. Um terceiro bloco lista lançamentos e contas manuais em categorias de Receitas ou Despesas Financeiras (ex.: "Juros Recebidos"). Filtro "Mostrar" por bloco e botão "Exportar CSV" (abre no Excel) | `relatorios/services/juros_service.py`, `relatorios/views/juros.py`, `relatorios/forms.py` (`FiltroJurosForm`), `relatorios/urls.py`, `relatorios/templates/relatorios/financeiro/juros_multas.html`, `_juros_tabela.html` |
| Permissão: mesma do DRE ("Pode ver DRE e relatório de CMV"); link no menu Relatórios | `core/permissoes.py`, `core/templates/partials/sidebar.html` |
| DRE: as linhas de juros, multas e descontos viram links para o relatório no mesmo período. Outras Receitas e Outras Despesas ganham as linhas "Receitas patrimoniais", "Receitas financeiras lançadas" e "Despesas financeiras lançadas", que antes só apareciam somadas no total | `relatorios/services/dre_service.py`, `relatorios/views/dre.py`, `relatorios/templates/relatorios/dre/dre.html` |
| Detalhes do título: título quitado mostra sempre o quadro "Quitação" (valor quitado, juros, multa, desconto e total pago ou recebido), mesmo com zero | `financeiro/templates/financeiro/titulo_detalhe.html` |
| Parcelas da compra (Contas a Pagar): colunas "Juros/Multa", "Desconto" e "Total Pago", com link para o título | `financeiro/templates/financeiro/conta_detalhe.html`, `financeiro/models.py` (`juros_e_multa`) |
| 7 testes novos (os totais do relatório batem com as linhas do DRE) | `relatorios/tests.py` (`JurosMultasRelatorioTests`), `financeiro/tests.py` |

---

## Função do usuário no admin (23/10/2026)

Sem migração. A função é o nome dos grupos do usuário; para mudar a função, troque os grupos em "Permissões".

| O que mudou | Onde |
|---|---|
| Lista de usuários do admin ganhou a coluna "Função" (ex.: "Gerente, Financeiro"; "Sem função" quando não há grupo; "Superusuário" para superusuários) | `core/admin.py` (`UsuarioAdmin.funcao`, `list_display`) |
| A função aparece no cadastro do usuário, logo abaixo do nome de usuário (só ao editar) | `core/admin.py` (`get_fieldsets`, `readonly_fields`) |
| 2 testes novos | `core/tests.py` (`CadastroDeUsuariosDelegadoTest`) |

---

## Novo visual "híbrido sóbrio" (22/10/2026)

Sem migração. Visual escolhido entre as três propostas (opção C): neumorfismo suave nas superfícies (fundo, cartões, abas, campos) e um toque de claymorfismo nos botões e etiquetas, mantendo o verde e o preto. Tudo fica num arquivo CSS novo carregado depois do Bootstrap; **para voltar ao visual antigo basta apagar a linha do `masc_tema.css` no `base.html`**. Depois de copiar, recarregue o navegador com Ctrl+F5.

Cores: fundo `#e6efe9` (menta acinzentado) no lugar do `#a9ebbd`; cartões `#fbfdfb`; verde `#2e7d32`/`#1b5e20` e menu `#2b2727` como antes. Tons novos: azul-petróleo `#2f6f8f` (botões primários, como Detalhes e Nova Venda, no lugar do azul do Bootstrap), turquesa `#2a8a86` (info), âmbar `#f2b84b` (pendente/atenção), vermelho `#c62828` (vencido/excluir).

| O que mudou | Onde |
|---|---|
| Tema completo por variáveis do Bootstrap 5.3: cartões em relevo, cabeçalhos de cartão em tom claro da mesma cor (verde = receitas, vermelho = despesas), cabeçalho de tabela verde claro em letra pequena (inclui os `table-dark`), botões com relevo, etiquetas em pílula, campos afundados, abas em formato de interruptor, paginação, janelas, Select2 e calendário | `core/static/css/masc_tema.css` (novo) |
| Liga o tema; o menu destaca em verde a tela aberta e deixa o grupo dela aberto | `core/templates/base.html` |
| **Texto de comentário aparecia na tela** abaixo do campo Categoria (Contas a Receber/Pagar, Lançamentos): comentário de várias linhas com `{# #}`, que o Django só aceita em uma linha. Trocado por `{% comment %}` | `financeiro/templates/financeiro/_sugestao_categoria.html` |

Os 143 testes continuam passando. Telas conferidas com a base real: Contas a Receber, Contas a Pagar, Lançamentos, Vendas, Nova Venda, Novo Título a Receber, Produtos, Contatos, Caixa, DRE, início e login.

---

## Preço de venda automático (21/10/2026)

Rode `python manage.py migrate` (migração nova `cadastros/migrations/0007_preco_automatico.py`). Ela marca como **manual** todo produto que já tem preço (nada muda de um dia para o outro) e dá a permissão nova "Pode revisar preços de venda e alterar o markup" aos grupos Administrador e Gerente.

Regra: preço automático = custo médio do estoque × (1 + markup), arredondado aos centavos. Markup inicial 62%, tolerância do aviso 5%, os dois alteráveis em Cadastros → Revisão de preços.

Depois do migrate, os produtos que estão com preço R$ 0,00 mas já têm custo (34 na base de 21/10) continuam automáticos e com preço zero até a próxima compra. Para calculá-los já: `python manage.py recalcular_precos_venda` (só mostra) e `python manage.py recalcular_precos_venda --aplicar` (grava; não mexe nos manuais).

| O que mudou | Onde |
|---|---|
| Campo "Preço manual" no produto e tabela de configuração (markup e tolerância, um registro só) | `cadastros/models.py` (`Produto.preco_manual`, `custo_medio`, `preco_sugerido`, `situacao_preco`, `ConfiguracaoPreco`) |
| Regra única de recálculo; manual nunca é alterado | `cadastros/precos.py` (`atualizar_preco_venda`) |
| O preço automático acompanha o custo a cada entrada de compra/NF-e e a cada recálculo do estoque (estornos, correções) | `comercial/models.py` (`MovimentacaoEstoque.save`, `Estoque.recalcular_preco_medio`) |
| Ao finalizar compra (à vista, parcelada, duplicatas): aviso com os preços que mudaram e os que ficaram para conferir | `comercial/views/views_compras.py` (`registrar_compra`, `resumo_precos`, `avisar_precos`) |
| Formulário: custo, sugerido e botão "Voltar ao automático"; preço digitado diferente do sugerido torna o produto manual, com aviso | `cadastros/forms.py` (`ProdutoForm.clean`), `cadastros/views.py`, `cadastros/templates/cadastros/produto_form.html` |
| Selos "manual", "fora do sugerido" (manual além da tolerância) e "abaixo do custo" na lista e no detalhe; custo e selos de custo só para quem tem "ver custos" | `cadastros/templates/cadastros/_selo_preco.html`, `produto_list.html`, `produto_detail.html` |
| Tela Revisão de preços: altera markup/tolerância (recalcula os automáticos), lista sinalizados ou todos os manuais, aplica o sugerido em lote | `cadastros/views.py` (`revisao_precos`), `cadastros/urls.py`, `cadastros/templates/cadastros/revisao_precos.html`, `core/permissoes.py`, `core/templates/partials/sidebar.html` |
| Importação de produtos por CSV marca o preço da planilha como manual | `cadastros/views.py` (`importar_produtos`) |
| Tela de venda avisa quando o preço de cadastro está abaixo do custo (sem mostrar o custo ao vendedor) | `comercial/views/views_vendas.py` (`api_preco`), `comercial/templates/comercial/venda_form.html` |
| Comando para simular/aplicar o preço automático | `cadastros/management/commands/recalcular_precos_venda.py` |
| **Avisos do sistema passam a aparecer na tela.** Nenhum template exibia as mensagens (`messages.success/error/warning`), então avisos como "Existem itens pendentes" nunca apareciam | `core/templates/partials/messages.html`, `core/templates/base.html` |
| 14 testes novos | `cadastros/tests.py` (`PrecoVendaAutomaticoTests`, `PrecoVendaPermissoesTests`) |

---

## Cadastro de usuários delegado ao gerente (21/10/2026)

Sem migração. Para delegar: no usuário do gerente, marque "Membro da equipe" e dê as permissões "auth | usuário | Can view/add/change user" e "auth | grupo | Can view group". Não dê "delete user" (para tirar o acesso, desmarque "Ativo") nem as de alterar grupos.

| O que mudou | Onde |
|---|---|
| Quem cadastra usuários sem ser superusuário não vê os campos "Superusuário" e "Permissões do usuário" | `core/admin.py` (`UsuarioAdmin.get_fieldsets`) |
| O grupo Administrador não aparece na lista de grupos para ele, e o sistema recusa se for enviado | `core/admin.py` (`formfield_for_manytomany`, `GRUPOS_RESERVADOS`) |
| Superusuários e membros do grupo Administrador somem da lista para ele, e ele não consegue abrir, alterar, excluir nem trocar a senha dessas contas | `core/admin.py` (`get_queryset`, `has_*_permission`) |
| Superusuário continua vendo e alterando tudo | — |
| 5 testes novos (4 deles falham sem a proteção) | `core/tests.py` (`CadastroDeUsuariosDelegadoTest`) |

---

## Permissões de usuários (21/10/2026)

Usa os usuários, grupos e permissões do próprio Django. Rode `python manage.py migrate` (migrações novas `cadastros/migrations/0006_permissoes.py`, `comercial/migrations/0010_permissoes.py`, `financeiro/migrations/0022_permissoes.py`, `relatorios/migrations/0001_permissoes.py` e `core/migrations/0001_grupos_padrao.py`, que cria os 5 grupos). Superusuários continuam com acesso total.

Para liberar alguém: em `/admin/` → Usuários, crie o usuário e marque um ou mais grupos (Administrador, Gerente, Vendedor, Compras/Estoque, Financeiro). Os grupos podem ser ajustados em `/admin/` → Grupos. Só quem tem "Membro da equipe" marcado entra no admin. `python manage.py criar_grupos --redefinir` volta os grupos ao padrão.

| O que mudou | Onde |
|---|---|
| Mapa único "tela → permissão" para as 85 rotas de cadastros, comercial, financeiro e relatórios. Rota fora do mapa fica bloqueada | `core/permissoes.py` |
| Middleware confere a permissão antes de abrir a tela; sem permissão aparece "Você não tem acesso a esta tela" (403) | `core/middleware.py` (`PermissaoMiddleware`), `gestaomasc/settings.py` (MIDDLEWARE), `core/templates/403.html` |
| Permissões especiais: importar CSV, unificar contato, importar NF-e, emitir recibo, ver custos/CMV, quitar título, estornar quitação, alterar categoria de título, operar caixa, relatórios comerciais e gerenciais | `Meta.permissions` em `cadastros/models.py`, `comercial/models.py`, `financeiro/models.py`; `relatorios/models.py` (`Relatorio`, sem tabela) |
| 5 grupos padrão e o comando para recriá-los | `core/grupos.py`, `core/migrations/0001_grupos_padrao.py`, `core/management/commands/criar_grupos.py` |
| Menu mostra só as telas liberadas e esconde o módulo inteiro quando nada dele está liberado; mostra o nome do usuário e, para membros da equipe, o link "Usuários e permissões" | `core/templates/partials/sidebar.html`, `core/templatetags/permissoes.py` (`{% pode %}`) |
| Botões Novo, Editar, Excluir, Quitar, Estornar, Alterar Categoria, Abrir/Fechar caixa, Sangria, Reforço, Importar e Unificar somem para quem não tem a permissão | 20 templates em `cadastros/`, `comercial/` e `financeiro/templates/` |
| Preço médio do estoque só aparece para quem pode ver custos | `comercial/templates/comercial/estoque_list.html`, `comercial/views/views_estoque.py` (`ajax_estoque`) |
| Removida a pasta `gestaomasc/core_s/` (tentativa antiga, não usada) | — |
| Testes existentes passam a logar como superusuário; 16 testes novos (todas as rotas mapeadas, menu e acesso por perfil, botões, custo escondido) | `core/tests.py`, `cadastros/tests.py`, `comercial/tests.py`, `financeiro/tests.py`, `relatorios/tests.py` |

---

## CMV que faltava nas vendas (20/10/2026)

Rode `python manage.py corrigir_cmv` para ver o que muda e `python manage.py corrigir_cmv --aplicar` para gravar.

| O que mudou | Onde |
|---|---|
| Comando que cria o CMV dos itens de produto de vendas finalizadas que têm saída de estoque mas não têm CMV (pelo custo médio da saída) e acerta o CMV total gravado em cada venda. No seu banco: venda V000001, 58 un. do CHUMBADOR CONE JAQUETA 3/8 (R$ 100,34); CMV total das vendas V000001 e V000002, que estava zerado | `comercial/management/commands/corrigir_cmv.py` |
| 1 teste novo | `comercial/tests.py` (`CorrigirCMVTests`) |

---

## Relatório de Movimentações de Estoque (20/10/2026)

Novo relatório em Relatórios > Movimentações de Estoque. Não precisa de migração.

| O que mudou | Onde |
|---|---|
| Filtros por período, produto, tipo (entrada/saída) e origem (compra, venda, estorno, ajuste) | `relatorios/forms.py` (`FiltroMovimentacaoEstoqueForm`) |
| Resumo por produto (saldo inicial, entradas, saídas, saldo final, valor das entradas e custo das saídas) e lista das movimentações com link para a compra ou venda | `relatorios/services/estoque_service.py`, `relatorios/views/estoque.py`, `relatorios/templates/relatorios/estoque/movimentacoes.html`, `relatorios/urls.py` |
| Link no menu | `core/templates/partials/sidebar.html` |
| Detalhe da compra mostra o CNPJ/CPF do fornecedor e o detalhe da venda, o CPF/CNPJ do cliente | `compras_detalhe.html`, `venda_detalhe.html` |
| Menu lateral pode ser recolhido também no computador | `core/templates/base.html`, `core/static/css/masc_style.css` |
| 2 testes novos | `relatorios/tests.py` (`MovimentacaoEstoqueTests`) |

---

## CPF/CNPJ sempre com máscara (20/10/2026)

Rode `python manage.py migrate` (migração nova `cadastros/migrations/0005_documento_com_mascara.py`, que põe a pontuação nos documentos gravados só com números).

| O que mudou | Onde |
|---|---|
| Fornecedor criado pela importação da NF-e grava o CNPJ com a pontuação | `comercial/services/xml_importer.py`, `cadastros/models.py` (`formatar_documento`) |
| O cadastro do contato grava o CPF/CNPJ com a pontuação mesmo se for digitado só com números | `cadastros/forms.py` (`ContatoForm.clean_documento`) |
| 2 testes novos | `cadastros/tests.py` (`DocumentoContatoTests`), `comercial/tests.py` |

---

## Unificar contatos duplicados (20/10/2026)

Não precisa de migração.

| O que mudou | Onde |
|---|---|
| Excluir um contato que tem compras, vendas, contas ou lançamentos não dá mais erro: a tela mostra o que está ligado a ele e oferece unificar | `cadastros/views.py` (`contato_delete`) |
| "Unificar com outro" no detalhe do contato: escolhe o contato que fica, todos os registros passam para ele (compras, contas, lançamentos, vendas, códigos de produto do fornecedor), telefone, e-mail, documento e categoria que faltarem são copiados, e o duplicado é apagado | `cadastros/services.py` (`unificar_contatos`), `cadastros/views.py` (`contato_unificar`), `cadastros/forms.py` (`ContatoUnificarForm`), `cadastros/urls.py`, `contato_unificar.html`, `contato_detail.html` |
| 2 testes novos | `cadastros/tests.py` (`UnificarContatoTests`) |

---

## Módulo Relatórios (20/10/2026)

Itens 1 a 11 de `REVISAO_RELATORIOS.md`. Rode `python manage.py migrate` (migração nova `financeiro/migrations/0021_grupo_custos.py`, que também passa as categorias "CMV" e "CSP" de Despesas com Vendas para o grupo novo Custos).

| O que mudou | Onde |
|---|---|
| Compras por Período soma o valor de cada item na nota (produtos + frete + seguro + outras despesas + IPI + ICMS-ST - desconto) e só compras confirmadas. A tela mostra o valor dos produtos e o total na nota | `relatorios/services/compras_service.py`, `relatorios/templates/relatorios/compras/por_periodo.html` |
| Vendas por Período só com vendas finalizadas; o total geral usa a mesma conta das linhas (com o desconto do item) e mostra à parte o desconto e o acréscimo da venda | `relatorios/services/vendas_service.py`, `relatorios/templates/relatorios/vendas/por_periodo.html` |
| CMV - Relatório inclui o último dia do período e só vendas finalizadas; a consulta passou para o serviço | `relatorios/services/cmv_service.py`, `relatorios/views/cmv.py` |
| Desconto e acréscimo da venda entram no total da venda (e com ele no contas a receber). Desconto maior que os itens ou valores negativos são recusados. A tela da venda atualiza o total ao digitar; detalhe e recibo mostram itens, desconto e acréscimo | `comercial/models.py` (`Venda.atualizar_total`, `total_itens`), `comercial/views/views_vendas.py` (`conferir_desconto_venda`), `comercial/forms.py`, `venda_form.html`, `venda_detalhe.html`, `venda_recibo.html` |
| DRE: acréscimo da venda entra na receita bruta e desconto da venda nas deduções | `relatorios/services/dre_service.py`, `relatorios/templates/relatorios/dre/dre.html` |
| DRE: grupo novo "Custos (CMV/CSP lançados à mão)", mostrado logo abaixo do CMV, com aviso para não repetir o CMV que o estoque já calcula | `financeiro/models.py`, `financeiro/migrations/0021_grupo_custos.py`, `dre_service.py`, `dre.html` |
| Filtro de fornecedor aparece em Compras; filtros listam só fornecedores (ou só clientes) e quem já tem compra (ou venda) | `relatorios/forms.py`, `compras/por_periodo.html` |
| Os quatro relatórios avisam quando a data inicial é depois da final | `relatorios/forms.py` (`PeriodoMixin`), `relatorios/templates/relatorios/_erros_filtro.html` |
| Número da nota da compra aparece como foi gravado (antes saía "C000000" quando não era só número) | `comercial/models.py` (`Compra.numero_formatado`) |
| 11 testes novos | `relatorios/tests.py`, `comercial/tests.py` (`VendaDescontoTests`) |

---

## Categoria certa nos lançamentos (20/10/2026)

Rode `python manage.py migrate` (migrações novas `cadastros/migrations/0004_contato_categoria_padrao.py` e `financeiro/migrations/0020_observacao_titulo.py`).

| O que mudou | Onde |
|---|---|
| Cadastro do contato ganhou "Categoria financeira padrão" | `cadastros/models.py` (`Contato.categoria_padrao`), `cadastros/forms.py`, `cadastros/templates/cadastros/contato_form.html` |
| Novo lançamento, nova conta a receber e edição de conta a pagar manual: ao escolher o contato, a categoria vem preenchida com a padrão dele (ou, sem padrão, com a última usada) e a tela mostra qual é. Se o usuário salvar com outra categoria, a tela pede confirmação | `financeiro/services.py` (`categoria_sugerida`), `financeiro/views_titulos.py` (`api_categoria_sugerida`), `financeiro/templates/financeiro/_sugestao_categoria.html`, `lancamento_form.html`, `receber_form.html`, `conta_pagar_form.html` |
| "Alterar Categoria" no detalhe do título, também para título já quitado: troca só a categoria, sem estorno e sem mexer no caixa. Se o título veio de um lançamento, o lançamento também muda (o DRE lê o lançamento). Fica registrado no histórico do título quem trocou, quando e de qual para qual | `financeiro/services.py` (`reclassificar_categoria`), `financeiro/views_titulos.py` (`titulo_reclassificar`), `titulo_reclassificar.html`, `titulo_detalhe.html`, `financeiro/models.py` (`observacao`) |
| 5 testes novos | `financeiro/tests.py` (`CategoriaSugeridaTests`) |

---

## Quitação com juros, multa, desconto e pagamento parcial (20/10/2026)

Item 17 de `REVISAO_FINANCEIRO.md`. Rode `python manage.py migrate` (migração nova `financeiro/migrations/0019_juros_multa_desconto.py`).

| O que mudou | Onde |
|---|---|
| As telas "Pagar" e "Quitar" pedem valor quitado, juros, multa e desconto, e mostram o total. O caixa recebe o total (valor + juros + multa − desconto); o título guarda cada parte | `financeiro/services.py` (`quitar_titulo`), `financeiro/views_titulos.py` (`ler_quitacao`), `financeiro/templates/financeiro/_quitacao_campos.html`, `titulo_confirmar_quitacao.html`, `pagar_quitacao.html` |
| Pagamento parcial: o título fica com o valor quitado e o restante vira um título novo em aberto, com o mesmo vencimento e "(saldo)" na descrição | `financeiro/services.py` (`quitar_titulo`) |
| Valores negativos, acima do título, desconto maior que o valor ou texto inválido são recusados com mensagem | `financeiro/services.py`, `financeiro/views_titulos.py` |
| O estorno devolve o total que saiu do caixa (com juros e multa) e zera os acréscimos | `financeiro/services.py` (`estornar_quitacao`) |
| Detalhe do título mostra juros, multa, desconto e total | `titulo_detalhe.html`, `titulo_estornar_quitacao.html` |
| DRE: juros e multas pagos e descontos concedidos entram em Outras Despesas; juros e multas recebidos e descontos obtidos, em Outras Receitas, pela data da quitação | `relatorios/services/dre_service.py` (`acrescimos_das_quitacoes`), `relatorios/templates/relatorios/dre/dre.html` |
| 6 testes novos | `financeiro/tests.py` (`QuitacaoAcrescimosTests`), `relatorios/tests.py` |

---

## DRE por competência (20/10/2026)

Item 16 de `REVISAO_FINANCEIRO.md`. Rode `python manage.py migrate` (migrações novas `financeiro/migrations/0017_grupos_dre_juntos.py` e `0018_corrigir_grupos_dre_antigos.py`).

| O que mudou | Onde |
|---|---|
| Contas a pagar e a receber criadas direto (manuais) entram no DRE pela data do lançamento, mesmo que pagas em outro mês. Títulos de venda, compra e lançamento continuam de fora (já entram pela venda, pelo CMV e pelo lançamento). Título cancelado não entra | `relatorios/services/dre_service.py` (`valores_por_grupo_dre`) |
| Três categorias suas tinham códigos de grupo antigos que o DRE não reconhecia, e os valores ficavam de fora sem aviso: ICMS a Recolher, PIS_COFINS e IRPJ_CSSL (R$ 1.269,00 em 2026). A migração passa essas categorias para ICMS, PIS/COFINS e IRPJ/CSLL; Juros Recebidos e Multas Pagas vão para Receitas e Despesas Financeiras | `financeiro/migrations/0018_corrigir_grupos_dre_antigos.py` |
| Grupos novos "PIS/COFINS (juntos)" e "IRPJ/CSLL (juntos)", para impostos lançados num valor só | `financeiro/models.py` (`GRUPO_DRE_CHOICES`) |
| Lançamento com grupo "Receita Bruta" passa a entrar na receita bruta (antes era ignorado) | `relatorios/services/dre_service.py` |
| As linhas IRPJ e CSLL do DRE apareciam vazias | `relatorios/services/dre_service.py`, `relatorios/templates/relatorios/dre/dre.html` |
| O DRE avisa quais categorias ficaram de fora por não ter grupo | `relatorios/templates/relatorios/dre/dre.html` |
| 4 testes novos | `relatorios/tests.py` |

---

## Financeiro: quitação, travas, caixa e relatórios (20/10/2026)

Etapas 2 a 7 da proposta de `REVISAO_FINANCEIRO.md` (itens 5 a 15). Rode `python manage.py migrate` (migração nova `financeiro/migrations/0016_origem_estorno.py`, só acrescenta as origens "Entrada de Venda" e "Estorno" ao movimento de caixa) e depois, uma vez, `python manage.py vincular_quitacoes` para ver o que muda e `python manage.py vincular_quitacoes --aplicar` para gravar.

| O que mudou | Onde |
|---|---|
| Uma única rotina de quitação para "Pagar" (Contas a Pagar) e "Quitar" (Títulos): grava no Caixa Principal, liga o movimento ao título, usa a data informada (padrão: hoje, data local), confere o saldo antes de pagar e roda numa transação | `financeiro/services.py:32` (`quitar_titulo`), `financeiro/views_contas_pagar.py:233`, `financeiro/views_titulos.py:87` |
| Estorno de quitação: botão "Estornar Quitação" no detalhe do título. Lança o movimento inverso no caixa (o original fica no histórico) e volta o título para em aberto | `financeiro/services.py:70` (`estornar_quitacao`), `financeiro/views_titulos.py:113`, `financeiro/templates/financeiro/titulo_estornar_quitacao.html`, `titulo_detalhe.html` |
| Título pago não pode ser editado nem excluído (conta a pagar, conta a receber e lançamento); é preciso estornar a quitação antes | `financeiro/views_contas_pagar.py:22` e `:47`, `financeiro/views_receber.py:90` e `:111`, `financeiro/views_lancamento.py:142` e `:162` |
| Excluir lançamento exclui o título dele. Editar lançamento trocando despesa por receita (ou o contrário) troca o título | `financeiro/views_lancamento.py:84` (`sincronizar_titulo`), `:162` |
| Conta a receber de venda ou de lançamento só sai pela origem; na edição só o vencimento pode mudar (igual a Contas a Pagar) | `financeiro/views_receber.py:90`, `financeiro/forms.py` (`ReceberVencimentoForm`), `templates/financeiro/receber_vencimento_form.html` |
| Caixa não abre duas vezes. A abertura mostra o saldo do sistema e avisa se o valor contado for diferente (não altera o saldo) | `financeiro/views_caixa.py:30`, `caixa_abrir.html` |
| Movimento manual sempre tem caixa (o campo "Origem", que era ignorado, virou "Caixa") e não aceita valor zero ou negativo. Editar e excluir movimento manual saíram da lista de caixas (abriam o movimento com o número do caixa) e foram para o detalhe do caixa | `financeiro/views_caixa.py:233`, `caixa_form.html`, `caixa_list.html`, `caixa_detalhe.html`, `caixa_movimento_detalhe.html`, `caixa_confirm_delete.html` |
| Painel e histórico mostram o mesmo saldo da tela do caixa (saldo inicial + movimentos) | `financeiro/services.py:23` (`saldo_geral`), `financeiro/views_caixa.py:207` e `:291`, `caixa_historico.html` |
| Gráfico do painel usa os meses do calendário (antes pulava mês) | `financeiro/views_caixa.py:327` |
| Contas a Pagar: totais separados em "em aberto" e "pagos"; filtros hoje, amanhã e vencidos mostram só títulos pendentes | `financeiro/views_contas_pagar.py:78-110`, `contas_pagar_lista.html` |
| Coluna Vencimento das despesas avulsas aparecia vazia | `contas_pagar_lista.html` |
| Botão do movimento no detalhe da conta de compra abria o caixa errado | `conta_detalhe.html` |
| Botão "Editar Venda" em Contas a Receber nunca aparecia | `receber_list.html` |
| Estorno de venda com entrada (sinal): devolve a entrada uma vez só, com uma saída no caixa. A entrada da venda agora entra no Caixa Principal e fica ligada ao título. Hoje nenhuma tela chama esse estorno e a venda não tem campo de entrada; a correção deixa o código certo para quando tiver | `comercial/views/views_vendas.py:298` e `:417` |
| Comando que liga os títulos já quitados ao movimento de caixa. Sem `--aplicar` só mostra o que mudaria | `financeiro/management/commands/vincular_quitacoes.py` |
| 14 testes novos | `financeiro/tests.py` (`FluxoFinanceiroTests`), `comercial/tests.py` |

---

## Financeiro: telas que davam erro (19/10/2026)

Itens 1 a 4 de `REVISAO_FINANCEIRO.md`. Não há migração.

| Problema | Onde foi corrigido |
|---|---|
| Painel financeiro dava erro sempre (filtrava por `esta_pago`, que é método) | `financeiro/views_caixa.py` (`dashboard_financeiro`) |
| "Pagar" no detalhe da conta de compra dava erro (link para `pagar_list`, que não existe); a tela de excluir conta manual tinha o mesmo erro | `financeiro/templates/financeiro/pagar_quitacao.html`, `financeiro/templates/financeiro/pagar_confirm_delete.html` |
| Tela do caixa dava erro depois de aberto; fechar, sangria e reforço não tinham rota. Agora têm, e os valores são validados (vazio ou negativo é recusado) e calculados em Decimal | `financeiro/urls.py`, `financeiro/views_caixa.py` (`ler_valor`, `caixa_abrir`, `caixa_fechar`, `caixa_sangria`, `caixa_reforco`) |
| Nova conta a receber e editar conta a receber davam erro (faltava `{% load widget_tweaks %}`) | `financeiro/templates/financeiro/receber_form.html` |
| 5 testes novos | `financeiro/tests.py` (`TelasFinanceiroTests`) |

---

## Importação de NF-e: dados fiscais (etapa C, 19/10/2026)

Rode `python manage.py migrate` (migrações novas: `cadastros/migrations/0003_dados_fiscais.py` e `comercial/migrations/0009_dados_fiscais.py`) e depois, uma vez, `python manage.py reprocessar_fiscal_nfe` para preencher as compras já importadas.

| O que mudou | Onde |
|---|---|
| Cada item importado guarda CFOP, CEST, origem, CST/CSOSN do ICMS, base e alíquota do ICMS, base do ICMS-ST, alíquota do IPI e CST do PIS e da COFINS | `comercial/models.py` (`CompraItem`), `comercial/services/xml_importer.py` (`_dados_fiscais`) |
| Produto criado pela nota recebe também o CEST; cadastro de produto ganhou o campo | `cadastros/models.py`, `cadastros/forms.py`, `comercial/views/views_compras.py` (`criar_produto_do_item`) |
| Detalhe da compra mostra a chave de acesso, o botão "Baixar XML" e NCM, CFOP, CST, ICMS, IPI e ST por item | `comercial/templates/comercial/compras_detalhe.html`, `comercial/views/views_compras.py` (`compra_xml`) |
| Comando que relê o XML guardado e preenche os dados fiscais das compras antigas, sem mexer em valores, estoque ou financeiro | `comercial/management/commands/reprocessar_fiscal_nfe.py` |
| 5 testes novos | `comercial/tests.py` (`ImportacaoXmlFiscalTests`) |
| Total do item passa a ser o valor dos produtos da nota (vProd); antes o arredondamento de quantidade × preço podia deixar o total 1 centavo diferente da nota e esconder a opção das duplicatas | `comercial/services/xml_importer.py` (`_usar_total_da_nota`) |
| Comando para corrigir compra importada antes da etapa B: recalcula total, custo das entradas, custo médio atual dos produtos e parcelas pendentes. Sem `--aplicar` só mostra o que mudaria | `comercial/management/commands/corrigir_compra_nfe.py` |

Para a compra 8: `python manage.py corrigir_compra_nfe 8` (confere) e depois `python manage.py corrigir_compra_nfe 8 --aplicar` (grava).

---

## Importação de NF-e: custo e duplicatas (etapa B, 19/10/2026)

Rode `python manage.py migrate` (migração nova: `comercial/migrations/0007_importacao_nfe_custos_duplicatas.py`).

**Regime tributário:** no `.env`, `COMPRA_CREDITOS` diz quais tributos a empresa recupera como crédito e por isso saem do custo do estoque. Simples Nacional: deixe sem a linha. Lucro Presumido: em geral `COMPRA_CREDITOS=ICMS`. Lucro Real: em geral `COMPRA_CREDITOS=ICMS,PIS,COFINS` (indústria que credita IPI acrescenta `IPI`). Confirme com o contador.

| O que mudou | Onde |
|---|---|
| Lê de cada item frete, seguro, outras despesas, desconto, IPI, ICMS-ST + FCP-ST, ICMS, PIS e COFINS | `comercial/services/xml_importer.py:99`, `comercial/models.py:109` |
| Total da compra (e das contas a pagar) passa a ser o total da nota: produtos + despesas + IPI + ST − desconto; aviso se não bater com o total da NF-e | `comercial/models.py:139`, `comercial/services/xml_importer.py:259` |
| Custo no estoque = total do item na nota − créditos do regime, dividido pela quantidade convertida | `comercial/models.py:154` |
| Duplicatas da nota gravadas na compra; na confirmação, a opção "Conforme as duplicatas da nota" gera as contas a pagar com os vencimentos e valores do fornecedor (só aparece quando as duplicatas somam o total) | `comercial/models.py:169` (`CompraDuplicata`), `comercial/views/views_compras.py:285` |
| Tela de confirmação mostra total do item na nota, custo unitário no estoque e as duplicatas | `comercial/templates/comercial/compras_confirmar.html` |
| Finalizar à vista pela tela de confirmação podia ser barrado pelo navegador (campo de data oculto obrigatório) | `comercial/templates/comercial/compras_confirmar.html` |
| 7 testes novos | `comercial/tests.py` (`ImportacaoXmlCustoTests`) |
| Produto criado pela nota ficava sem código de origem (`codor`), por isso aparecia em branco no estoque; agora recebe o código do fornecedor, e a migração `0008` preenche os produtos já criados | `comercial/views/views_compras.py` (`criar_produto_do_item`), `comercial/migrations/0008_preencher_codor_produtos_importados.py` |

Compras lançadas à mão continuam iguais (sem despesas, o total é a soma dos produtos).

---

## Importação de NF-e do fornecedor (etapa A, 19/10/2026)

Depois de copiar os arquivos, rode `python manage.py migrate` (migrações novas: `cadastros/migrations/0002_produto_ean_produto_ncm.py` e `comercial/migrations/0006_importacao_nfe.py`). Opcional: coloque `EMPRESA_CNPJ=00000000000000` (só números) no `.env` para recusar notas emitidas para outro CNPJ.

Como usar: **Compras → Importar**, envie o XML da nota autorizada → confira a tela de vínculo (escolha o produto, "Criar produto novo" ou ajuste o **Fator**, ex.: 50 se 1 CX = 50 UN) → **Confirmar Compra** → à vista ou parcelado.

| O que mudou | Onde |
|---|---|
| Importação dava erro sempre (buscava o fornecedor por `cnpj`, campo que não existe); agora busca por `documento`, com ou sem pontuação, e cria o fornecedor com tipo "Fornecedor" | `comercial/services/xml_importer.py:31` |
| Só aceita nota autorizada (com protocolo da SEFAZ), recusa homologação e, com `EMPRESA_CNPJ`, nota de outro destinatário | `comercial/services/xml_importer.py:121` a `:155` |
| Chave de acesso gravada na compra e usada para bloquear nota repetida; XML guardado junto | `comercial/models.py:23`, `comercial/services/xml_importer.py:158` |
| Item guarda código do fornecedor, EAN, NCM e unidade da nota | `comercial/models.py:97` |
| Vínculo automático: pelo vínculo já gravado do fornecedor, ou pelo código de barras | `comercial/services/xml_importer.py:48` (`sugerir_vinculo`) |
| Vínculo código do fornecedor → produto gravado para as próximas notas (tabela nova, também no admin) | `comercial/models.py:133` (`ProdutoFornecedor`), `comercial/views/views_compras.py:676` |
| Fator de conversão: estoque recebe quantidade × fator e custo ÷ fator | `comercial/models.py:123`, `comercial/views/views_compras.py:693` (`registrar_compra`) |
| Criar produto novo direto do item da nota (descrição, unidade, EAN, NCM) | `comercial/views/views_compras.py:665` |
| Tela de vínculo refeita (mostrava `compra.contato`, que não existe, e o modal de produto não funcionava); compra finalizada não pode ser revinculada | `comercial/templates/comercial/vincular_itens.html`, `comercial/views/views_compras.py:578` |
| Tela de confirmação mostra o produto e quanto entra no estoque | `comercial/templates/comercial/compras_confirmar.html` |
| Preço unitário do item com 4 casas, para o total bater com a nota | `comercial/models.py:95` |
| Produto ganhou EAN e NCM no cadastro | `cadastros/models.py:30`, `cadastros/forms.py:10` |
| 13 testes novos com XMLs de exemplo | `comercial/tests.py` (`ImportacaoXmlTests`) |

---

## Ação necessária: estoque já gravado em dobro

A finalização de compra somava cada item **duas vezes** no estoque. Numa cópia do seu banco, 22 produtos têm saldo diferente do histórico de movimentações (a maioria exatamente o dobro). Para ver a lista:

```bash
python manage.py verificar_estoque
```

O comando só mostra as diferenças, não altera nada. As compras novas já entram certas; os saldos antigos precisam ser ajustados por você (por inventário ou recalculando a partir das movimentações).

---

## Compras

| Problema | Onde foi corrigido |
|---|---|
| Estoque somado duas vezes na finalização (a função atualizava o saldo e a movimentação somava de novo) | `comercial/views/views_compras.py:632` (`registrar_compra`) |
| Era possível finalizar a mesma compra duas vezes, duplicando estoque e títulos | `comercial/views/views_compras.py:285` (`compra_pode_finalizar`), usada nas linhas 212 e 244 |
| Parcelas da compra não somavam o total (ex.: 100 em 3x virava 99,99) | `comercial/views/views_compras.py:258` |
| Títulos e movimentações não apareciam no detalhe da compra | `comercial/views/views_compras.py:225` e `:271` (grava `compra=`), `:307` (filtro do detalhe) |
| "Encerrar" parcelado pela tela de confirmação dava erro (`TypeError`) | `comercial/views/views_compras.py:354` |
| Salvar uma compra nova dava erro de URL (`NoReverseMatch`) | `comercial/views/views_compras.py:70` |
| Editar compra finalizada chamava `compra.estornar()`, que não existe | `comercial/views/views_compras.py:86` (compra finalizada agora não é editável) |
| Caixa "confirmada" no formulário marcava a compra sem lançar estoque nem financeiro | `comercial/forms.py:212` |
| Quantidade da compra era inteira (KG, LT e MT perdiam a fração) | `comercial/models.py:91` + migração `0005` |

## Vendas

| Problema | Onde foi corrigido |
|---|---|
| Finalizar venda à vista dava erro (`venda.contato` não existe) | `comercial/views/views_vendas.py:303`, `:332`, `:362` |
| Venda à vista nunca ficava "finalizada" | `comercial/views/views_vendas.py:148` |
| Cada novo "Salvar" de uma venda baixava o estoque de novo | `comercial/views/views_estoque.py:201` (`registrar_cmv` estorna a baixa anterior antes de lançar a nova) |
| Editar venda finalizada perdia a baixa dos itens não alterados | `comercial/views/views_vendas.py:252` (`processar_itens_venda` não mexe mais no estoque; tudo passa por `registrar_cmv`) |
| Parcelas da venda somavam mais que o total (ajuste aplicado duas vezes) | `comercial/views/views_vendas.py:356` |
| Bloqueio de edição com parcela recebida não funcionava; parcelas não apareciam no detalhe (filtro procurava `"VendaProduto"`) | `comercial/views/views_vendas.py:36` (`titulos_da_venda`), usada nas linhas 97, 195, 224, 378 e 418 |
| Recebimentos no caixa não apareciam no detalhe da venda | `comercial/views/views_vendas.py:199` |
| Estorno de venda dava erro (`referencia_id` não existe no título) | `comercial/views/views_vendas.py:418` e `:422` |
| Estorno alterava o custo médio do produto | `comercial/models.py:203` e `:138` (entrada de estorno devolve só a quantidade) |

## Financeiro

| Problema | Onde foi corrigido |
|---|---|
| Era possível pagar o mesmo título duas vezes | `financeiro/views_contas_pagar.py:229` |
| Após pagar, a tela dava erro (`pagar_list` não existe) | `financeiro/views_contas_pagar.py:255` |
| Pagamento não entrava no saldo do caixa | `financeiro/views_contas_pagar.py:239` |
| Detalhe da conta de compra dava erro (`referencia_id`) | `financeiro/views_contas_pagar.py:281` |
| Quitar título sem "Caixa Principal" cadastrado dava erro 500 | `financeiro/views_titulos.py:103` |
| Quitar título a receber sem categoria dava erro | `financeiro/views_titulos.py:137` |

## Relatórios

| Problema | Onde foi corrigido |
|---|---|
| DRE ignorava receitas patrimoniais (`RECEITAS_PATRIMONIAIS` × `RECEITA_PATRIMONIAL`) | `relatorios/services/dre_service.py:86` |
| DRE somava vendas em rascunho | `relatorios/services/dre_service.py:11` e `:107` |
| DRE, vendas e CMV por período ignoravam as vendas do último dia | `relatorios/services/dre_service.py:11`, `relatorios/services/vendas_service.py:8`, `relatorios/services/cmv_service.py:9` |
| Filtro por número no relatório de vendas dava erro (`numero_nota` não existe em Venda) | `relatorios/services/vendas_service.py:15` |

## Outros

| Problema | Onde foi corrigido |
|---|---|
| Consulta de estoque por AJAX dava erro para produto inexistente | `comercial/views/views_estoque.py:158` |
| Signal de criação de estoque definido duas vezes | `comercial/signals.py:12` |
| `print()` de depuração no middleware e em views | `core/middleware.py:9`, `comercial/views/views_vendas.py`, `comercial/views/views_compras.py`, `financeiro/views_titulos.py` |

## Arquivos novos

- `comercial/tests.py`, `financeiro/tests.py`, `relatorios/tests.py`: 25 testes
- `comercial/migrations/0005_compraitem_quantidade_decimal.py`
- `comercial/management/commands/verificar_estoque.py`

## Não alterado

- `comercial/services.py` tem uma cópia antiga de `registrar_compra` com o mesmo erro, mas o Python nunca a carrega porque a pasta `comercial/services/` tem o mesmo nome. Pode ser apagado.
- Numeração sequencial de vendas, validação de CPF/CNPJ e ativação de permissões ficaram para as Fases 1 e 2 do README, porque mudam regras ou dados existentes.
