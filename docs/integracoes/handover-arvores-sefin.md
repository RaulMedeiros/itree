# Handover: árvores mapeadas pela SEFIN (2016 e 2023) no iTree

Escrito em 22/12/2026 sobre a `main` do iTree no commit `197b7f3`. Nada foi implementado. Este documento basta para executar: não depende da conversa que o gerou.

## 1. Resumo

A SEFIN publica as árvores de Fortaleza como pontos, em dois levantamentos aéreos: 660.671 em 2016 e 837.682 em 2023. Os pontos têm só posição, sem espécie, altura ou identificação comum entre os anos.

O trabalho é trazer os dois levantamentos para o iTree, com fonte e data, mostrá-los no mapa e contá-los por bairro.

**Regra central: ponto de levantamento não é `Arvore`.** Ele entra em tabela própria, como iluminação e edificações. Motivos:

- Importação cria `Arvore` com `confirmada=True`. Seriam 1,5 milhão de árvores "confirmadas" que ninguém conferiu, e isso mudaria todos os indicadores, inclusive o 3-30-300.
- Um ponto de 2016 pode ser uma árvore que já não existe.
- `Arvore` tem histórico por registro (pghistory), UUID e numeração. É peso demais para esse volume.

Transformar um ponto em árvore do inventário é um passo futuro, com revisão (seção 8).

## 2. O que foi verificado na fonte

Serviço: `https://geoserver.sefin.fortaleza.ce.gov.br/geoserver/ows` (WFS 2.0.0, sem token).

| | 2016 | 2023 |
|---|---|---|
| Camada | `AEROLEVANTAMENTO:arvore_2016` | `AEROLEVANTAMENTO:ARVORES_ISOLADAS_2023` |
| Total (`numberMatched`) | 660.671 | 837.682 |
| Geometria | Point, 2D | Point, 2D |
| Atributos | `CLASSE` = `ARVORE` | `CLASSE` = `ARVORE_ISOLADA` |
| Id da feição | `arvore_2016.<n>` | `ARVORES_ISOLADAS_2023.<n>` |
| SRC nativo | EPSG:31984 | EPSG:31984 |
| Data do levantamento | voos de 20, 23 e 27/12/2016 e 06/01/2017 | fotos em julho e laser em dezembro de 2023 |
| Licença | não declarada | não declarada |

As datas vêm dos metadados das imagens e dos modelos de elevação do mesmo servidor, não das camadas de árvores.

**Paginação**

- `count=10000&startIndex=N` funciona até a última página.
- A mesma página pedida duas vezes veio idêntica, e as duas primeiras não se repetem.
- A ordem é a textual do id (`1`, `10`, `100`...).
- `sortBy=the_geom` devolve erro 400. Não use.
- Uma página de 10 mil pontos tem cerca de 2 MB. São 67 páginas para 2016 e 84 para 2023, perto de 300 MB no total (estimativa).
- As respostas levaram de 8 a 26 s, medidas com oito pedidos ao mesmo tempo. A última página foi a mais lenta.

Exemplo de pedido:

```bash
curl -s "https://geoserver.sefin.fortaleza.ce.gov.br/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=AEROLEVANTAMENTO:ARVORES_ISOLADAS_2023&count=10000&startIndex=0&outputFormat=application/json&srsName=EPSG:31984"
```

**Os dois levantamentos não são comparáveis ponto a ponto**

Medido em um quadrado de 1 km² (x 551000 a 552000, y 9585000 a 9586000): 1.958 pontos em 2016 e 1.882 em 2023.

| Distância | Pontos de 2016 com um de 2023 até ela | Esperado por acaso |
|---|---|---|
| 0,5 m | 16,9% | 0,1% |
| 1 m | 31,5% | 0,6% |
| 2 m | 43,2% | 2,3% |
| 3 m | 46,9% | 5,2% |
| 5 m | 51,4% | 13,7% |

Mais da metade dos pontos de 2016 não tem par próximo em 2023, embora os totais sejam parecidos. É improvável que tudo seja corte. Mudança de critério e erro de posição são explicações possíveis, ainda não testadas. É um único quadrado e não representa a cidade.

**Não verificado:** o conjunto completo, duplicatas entre todas as páginas, pontos fora do município, precisão da posição e o critério de "árvore isolada".

## 3. Histórias

### H1. Importar um levantamento

> Como administrador, quero importar as árvores mapeadas pela SEFIN em um ano, para que o iTree guarde esse retrato com fonte e data, mesmo que o serviço saia do ar.

Critérios de aceite:

1. `manage.py importar_arvores_sefin --edicao 2016|2023` baixa e importa a edição.
2. O download grava um arquivo local compactado antes de tocar o banco. `--salvar-em <caminho>` mantém o arquivo; `--arquivo <caminho>` importa dele, sem rede.
3. O arquivo guarda id, classe e coordenadas originais em EPSG:31984. O banco guarda WGS 84 (RF-INT-003).
4. A importação para com erro claro, sem mudar o banco, se: o total recebido for diferente de `numberMatched`; `numberMatched` mudar entre páginas; houver id repetido; ou uma página falhar após as novas tentativas.
5. Ponto sem geometria, com coordenada inválida ou fora do município é descartado e **contado**. Lidos = importados + descartados.
6. Rodar de novo a mesma edição troca só os pontos dela, em uma transação. A outra edição não muda.
7. Cada execução registra fonte, URL, camada, licença, data de referência, data de ingestão, SHA-256, contagens e duração.
8. Nenhuma `Arvore`, `Observacao` ou `SinalRemocao` é criada ou alterada, e os indicadores existentes ficam iguais.
9. Só HTTPS e só o host da SEFIN são aceitos, inclusive em redirecionamento.
10. Os pontos são lidos em fluxo, sem carregar o levantamento inteiro na memória.

### H2. Ver os levantamentos no mapa

> Como pesquisador, quero ligar no mapa as árvores mapeadas em 2016 e em 2023, para comparar com a imagem e com o inventário.

Critérios de aceite:

1. Duas camadas independentes, desligadas por padrão: "Árvores mapeadas pela prefeitura, 2016" e "…, 2023".
2. Símbolo diferente do usado nas árvores do inventário e distinguível sem depender só da cor.
3. Pontos individuais a partir do zoom 15; abaixo dele o tile vem vazio e a tela avisa que é preciso aproximar.
4. Ao clicar: ano, bairro, fonte, data e a frase "Ponto de levantamento aéreo. Não foi conferido em campo e não informa a espécie."
5. A camada respeita `mapa.ler` e o escopo territorial do usuário.
6. Se a edição não foi importada, a camada aparece como indisponível, sem erro.

### H3. Contar por bairro

> Como pesquisador, quero o total de pontos por bairro em cada levantamento, para ter uma ordem de grandeza onde o inventário ainda é pequeno.

Critérios de aceite:

1. A ficha do bairro ganha um cartão "Árvores mapeadas pela prefeitura" com os totais de 2016 e 2023, fonte e datas.
2. O cartão **não** mostra diferença, saldo, percentual nem seta. Texto fixo: "Os levantamentos usaram áreas e possivelmente critérios diferentes. A diferença entre eles não mede perda nem ganho."
3. Os pontos não entram em "N árvores (M confirmadas)", em `contagem`, em "Mudanças" nem no 3-30-300.
4. Sem importação, o cartão vem com `sem_dado` e nota, nunca zero.
5. `GET /api/v1/levantamentos/resumo` devolve, por edição, total, descartes, fonte, licença e datas.

## 4. Desenho técnico

App nova: `backend/itree/levantamentos/`, seguindo `iluminacao` e `imoveis`.

```text
LevantamentoArvores (ModeloBase)   uma linha por execução
  edicao             "2016" | "2023"
  fonte, fonte_url, camada, licenca
  data_referencia    2016-12-20 | 2023-07-01 (precisão no texto da fonte)
  ingerido_em, arquivo_sha256, duracao_s
  informadas_pela_fonte, lidas, importadas
  sem_geometria, coordenada_invalida, fora_do_municipio
  metadados          src_original, datas dos voos, versão do WFS

PontoLevantado (models.Model)      id numérico, como Edificacao
  levantamento       FK, CASCADE
  id_fonte           texto, ex.: "arvore_2016.1"
  classe             texto
  geom               Point 4326, índice GiST
  bairro             FK Territorio, SET_NULL
  único: (levantamento, id_fonte)
```

O `id_fonte` identifica o ponto dentro de uma publicação. Ele não liga 2016 a 2023 e pode mudar se a SEFIN republicar a camada.

| Onde | O que fazer |
|---|---|
| `levantamentos/importacao.py` | Baixar, conferir e importar. Modelo: `iluminacao/importacao.py` |
| Limite do município e bairro | Reusar `LimiteDoMunicipio` e `ResolvedorDeBairro`. Mover o primeiro para `core/geo.py`, pois passa a ter dois usos |
| Troca dos pontos | `_raw_delete` só dos pontos da edição e `bulk_create` em blocos de 5.000 |
| `mapa/views.py` | Camadas `levantamento_2016` e `levantamento_2023` no dicionário do tile e em `ZOOM_MINIMO_INDIVIDUAL`; incluir em `mapa/camadas` |
| `config/urls.py` | `levantamentos/resumo` |
| `territorio/ficha.py` | Cartão novo, com contagem agregada em uma consulta |
| `apps/web/src/mapa/` | Módulo da camada, no modelo de `iluminacao.ts`, com testes |
| API gerada | Regenerar `openapi.yaml` e o cliente (`pnpm gerar:api`); não editar à mão |

**Não usar o conector WFS existente.** `conectores/clientes.py` pede tudo de uma vez e para em 20 mil feições (`ITREE_CONECTORES_MAX_FEICOES`), e a camada de referência vai ao mapa em GeoJSON. Paginar o conector é melhoria útil, mas é outro item (relacionado a M-37).

**Sem tarefa agendada.** Os levantamentos são retratos fixos. A importação é manual.

**Fora do pacote de pesquisa.** A licença não foi declarada. Os pontos não entram em exportação até a DP-10 e a DP-11 resolverem.

## 5. Testes

Sem rede: respostas do WFS simuladas, com dados sintéticos declarados.

- Paginação com última página incompleta; total divergente; id repetido; página com erro HTTP ou com XML de exceção no lugar de JSON.
- Conversão de EPSG:31984 para WGS 84 e bairro resolvido.
- Descartes contados e soma conferida.
- Reimportar 2016 preserva 2023; falha no meio preserva os pontos anteriores.
- Host não permitido e redirecionamento para outro host recusados.
- Total de `Arvore` e resposta dos indicadores iguais antes e depois.
- Tile vazio abaixo do zoom 15; permissão e escopo respeitados.
- Ficha com e sem importação; ausência de saldo no cartão.
- Web: camada desligada por padrão, texto do clique e estado indisponível.

**Teste com o dado real, uma vez:** importar as duas edições e anotar no PR contagens, descartes, tempo, tamanho das tabelas e tempo do tile no zoom 15 no bairro mais denso. As metas de desempenho saem dessa medição.

## 6. Documentos a atualizar

- `docs/integracoes/fontes-publicas.md`: duas linhas novas. A tabela já diz "não usar" para um GeoServer do Ipplan que dá 404; este é outro servidor, da SEFIN.
- `docs/decisoes/pendentes.md`: nota na DP-18. Ela diz que não há inventário oficial a importar. Existe um mapeamento oficial de pontos, sem espécie, que não substitui um inventário. Quem muda a decisão é o responsável pelo produto.
- `docs/decisoes/pendentes.md`, DP-10 e DP-11: licença e responsável da SEFIN a confirmar.
- `docs/melhoria/backlog.md`: item novo com o próximo id livre da série `F-`.
- `docs/melhoria/estimativas.md`: estimado e real.

## 7. Entrega

| PR | Conteúdo |
|---|---|
| 1 | H1: app, modelos, comando, testes, documentos da fonte |
| 2 | H2 e H3: tiles, camada no mapa, resumo e ficha do bairro |

Estimativa pela regra do repositório: app nova com modelos, API e tela, 300 a 400 mil tokens; mais 40 mil por PR; mais 20% de folga. Total de **456 a 576 mil tokens**.

O ambiente precisa liberar o host `geoserver.sefin.fortaleza.ce.gov.br` para o teste real. O restante roda sem ele.

## 8. Fora deste escopo

1. **Parear 2016 e 2023** para achar possíveis perdas. Antes é preciso medir, com imagem e campo, quantos sumiços são falsos.
2. **Promover ponto a árvore** do inventário, com revisão, foto ou detecção que confirme.
3. **Altura por ponto**, com os modelos de superfície e de terreno da mesma fonte.
4. **Lotes e autorizações de corte**, que ligam o ponto a um endereço e a um motivo.
5. **Espécie.** Esta fonte não traz.

## 9. Decisões para o responsável

| Decisão | Recomendação |
|---|---|
| Ponto vira `Arvore` já na importação? | Não. Tabela própria agora, promoção com revisão depois |
| Mostrar os totais de 2016 e 2023 lado a lado? | Sim, sempre com a nota e sem saldo |
| Usar antes de a SEFIN confirmar a licença? | Uso interno com fonte citada, sem redistribuir. Confirmar antes de abrir ao público |

## 10. Pedido para a sessão que vai executar

```text
Leia CLAUDE.md, docs/melhoria/README.md e este handover inteiro.
Implemente o PR 1 (H1). Não crie nem altere nenhuma Arvore.
Confira a seção 2 contra a fonte antes de codificar: se total, campos ou
paginação mudaram, pare e avise.
Rode a verificação completa do repositório e faça o teste com o dado real.
No PR, informe contagens, descartes, tempo e tamanho das tabelas.
Só comece o PR 2 depois de o PR 1 ser aceito.
```
