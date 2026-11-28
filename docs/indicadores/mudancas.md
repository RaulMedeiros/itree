# Mudanças: ganhos e perdas de árvores

Tela `/mudancas` e endpoint `GET /api/v1/mudancas` (objetivo "monitoramento de mudanças", decisão de
21/11/2026). Cálculo em `backend/itree/indicadores/mudancas.py`. Respeita o escopo territorial de
quem consulta e a escolha de contagem (`todas` ou `confirmadas`).

## O que entra

| Movimento | Regra |
| --- | --- |
| Plantadas | `data_plantio` dentro do período. Data só com mês ou ano vale pelo início do período. |
| Novas no cadastro | `criado_em` dentro do período, das que não entram em "plantadas" (nunca se conta a mesma árvore duas vezes). Separa a **detecção automática** do **cadastro e da importação**. |
| Removidas | Primeira vez em que o histórico (pghistory) mostra a árvore com situação `excluida`, dentro do período. |
| Aparentemente mortas | Primeira vez em que o histórico mostra a condição `morta`. Árvore que morre e depois é removida conta uma vez só, na primeira data. |
| Possíveis remoções | Sinais da detecção ainda pendentes de revisão, de árvores ativas. **Ficam fora das perdas e do saldo.** |
| Pontos de plantio possível | Berços vazios e tocos vistos pela detecção no período. Não são árvores; ficam fora do saldo. |
| Mudas da URBFOR | Fichas de 2022 com bairro identificado, pela data da ficha (ou início do mês). Não são árvores do inventário; ficam fora do saldo. |

**Saldo** = ganhos (plantadas + novas no cadastro) − perdas confirmadas (removidas + mortas).

Não são perdas: árvore `fundida` em outra (o registro duplicado some, a árvore continua) e
registro que já nasceu excluído ou morto (o evento de criação não é uma mudança).

## Ressalva obrigatória

O saldo depende da **cobertura do inventário** e das **passagens da detecção**: uma árvore só entra
como ganho quando é cadastrada, importada ou detectada, e só sai quando a remoção ou a morte é
registrada ou confirmada. Importar uma base antiga conta como "novas no cadastro", ainda que as
árvores sejam antigas na rua; é o campo de data de plantio que separa o que foi plantado no
período. Saldo positivo não prova que a cidade tem mais árvores.

## Desempenho

Uma consulta por tipo de movimento, agrupada por bairro e mês: o número de consultas não depende
da quantidade de bairros nem de registros (há teste). O histórico é lido numa só passada, só para as
árvores que hoje estão excluídas ou mortas, pelo índice de `pgh_obj_id`.
