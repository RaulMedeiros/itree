# Telas do painel web

Capturas do painel web em 1440 × 900, em modo demonstração. **Os dados
operacionais são sintéticos**: árvores, ocorrências, inspeções, tarefas, pessoas
e alertas são inventados, e as fotos são ilustrações geradas por código. Nada
disso representa a realidade de Fortaleza.

Os limites territoriais e o contexto, ao contrário, são **dados públicos reais,
com fonte**: os 121 bairros e as 12 regionais oficiais (Fortaleza em Mapas,
Ipplan), as áreas verdes (praças, parques e unidades de conservação) e a
arborização do entorno por bairro (IBGE, Censo 2022). Sem acesso a essas
fontes, o `gerar.sh` volta a três bairros sintéticos.

- **Mapa base.** O mapa usa os tiles padrão do OpenStreetMap, sobre ruas
  reais de Fortaleza. Os bairros, árvores e ocorrências desenhados por cima
  são fictícios.
- **Autor "Sistema" na auditoria.** Os dados foram semeados por script, fora de
  uma requisição; em uso real, o autor é a pessoa logada.
- **Como refazer.** Para atualizar as imagens depois de mudar a interface, use
  [`scripts/telas/`](../../scripts/telas/README.md).

As especificações de cada tela estão em [`docs/specs/web/`](../specs/web/).

## Visão geral (W-06)

Cartões em destaque com ícone e variação contra o período anterior (só para
indicadores do período), mapa resumido do território pela condição aparente,
alertas e pendências que levam às listas filtradas e gráfico mensal com
tabela equivalente. Quando não há base de cálculo, o cartão mostra "Sem
dados" em vez de zero. Cada cartão explica como é calculado.

![Visão geral](01-visao-geral.png)

Página completa:

![Visão geral — página completa](01b-visao-geral-completa.png)

## Mapa (W-02)

O mapa base (OpenStreetMap) aparece dessaturado, e os dados ganham o
destaque. As cores e formas seguem as regras de
[`docs/melhoria/direcao-visual.md`](../melhoria/direcao-visual.md):

- **Árvores:** a cor indica a condição aparente e o contorno indica a origem
  da localização.
- **Ocorrências:** triângulos coloridos pela prioridade.
- **Agrupamentos:** mostram a contagem.
- **Bairros:** aparecem com o nome.
- **Painel e legenda:** flutuam sobre o mapa, e a legenda lista só as camadas
  ativas.

![Mapa](02-mapa.png)

Árvore selecionada, com foto, proveniência e medidas:

![Mapa com árvore selecionada](03-mapa-selecao.png)

Tarefas em aberto (quadrados; vermelho = atrasada) e alertas ambientais
(losango e área hachurada em violeta, separados das ocorrências):

![Mapa com tarefas e alertas](04-mapa-alertas-tarefas.png)

Em zoom afastado, o mapa de calor mostra a densidade das árvores mapeadas pela prefeitura
(SEFIN, 2023); as árvores do inventário aparecem uma a uma a partir do zoom 15:

![Mapa de calor no zoom afastado](02b-mapa-grupos.png)

Bairro escolhido na busca, em destaque:

![Bairro em destaque](33-mapa-bairro-destaque.png)

Seleção por área, com resumo por condição, lista, criação de tarefas e exportação:

![Seleção por área](34-mapa-selecao-area.png)

Áreas verdes oficiais (praças, parques e unidades de conservação do Fortaleza em
Mapas, dado real com fonte) sobre os bairros oficiais:

![Áreas verdes](35-mapa-areas-verdes.png)

Arborização do entorno por bairro (IBGE, Censo 2022), sobre os 121 bairros oficiais
de Fortaleza (Fortaleza em Mapas, Ipplan):

![Censo por bairro](37-mapa-censo.png)

Camada conectada: atendimentos do Plano de Arborização (Fortaleza em Mapas, id 534,
SEUMA), sincronizada por um conector como camada de referência. É contexto, não
inventário, e não cria árvores:

![Camada conectada](38-mapa-camada-conectada.png)

Iluminação pública (SEINF, dados abertos, CC BY-SA): 148.760 pontos de serviço
reais, visíveis a partir do zoom 15:

![Iluminação pública](39-mapa-iluminacao.png)

Árvores próximas à iluminação (raio provisório de 3 m, DP-22). Os postes são reais;
as árvores são as sintéticas da demonstração, algumas postas de propósito perto de
postes e marcadas no endereço:

![Árvores próximas à iluminação](40-arvores-iluminacao.png)

Mapa base de satélite (opção do seletor, só com provedor configurado): na demonstração, o
Sentinel-2 cloudless 2016 da EOX, de 10 m, que mostra manchas de vegetação e não árvores
individuais. As camadas do iTree ganham contornos brancos para ler sobre a imagem.

![Mapa com base de satélite](47-mapa-satelite.png)

Mudas doadas por espécie (URBFOR, 2022, dados abertos):

![Mudas doadas](41-analises-mudas.png)

Ficha do bairro com mais árvores: mapa do bairro, cartões de indicadores com fonte e data (os
sem dado dizem o motivo), gráficos e posição entre os bairros que pedem atenção. A lista de bairros
traz busca, mini-indicadores e o mapa do Censo. A camada "Ilha de calor (UrbVerde)" é um WMS e só
aparece ligada (zoom 12). As capturas 42 a 44 existem no roteiro; as imagens saem na próxima
execução de `scripts/telas/gerar.sh`.

![Ficha do bairro](42-ficha-bairro.png)
![Mapa com a ilha de calor](43-mapa-ilha-calor.png)
![Lista de bairros](44-bairros.png)

Notificações no cabeçalho:

![Notificações](36-notificacoes.png)

## Inventário (W-03)

Lista de árvores com proveniência da espécie e da localização:

![Lista de árvores](05-arvores.png)

Ficha da árvore: resumo, medidas com origem e método, e histórico auditado:

![Ficha — resumo](06-arvore-resumo.png)
![Ficha — medidas](07-arvore-medidas.png)
![Ficha — histórico](08-arvore-historico.png)

Evidências (enviadas direto ao armazenamento por URL pré-assinada) e
sugestões de IA, que só alteram o cadastro com decisão de um revisor:

![Ficha — evidências](09-arvore-evidencias.png)
![Ficha — sugestões de IA](10-arvore-sugestao-ia.png)

Galeria da árvore: linha do tempo com a condição em degraus e as medidas, mosaico de miniaturas
(fotos da árvore, das inspeções e das ocorrências) e a imagem de referência da espécie. As fotos
da semeadura são **ilustrações sintéticas** geradas com o Pillow, com o selo "Ilustração". A
comparação mostra duas fotos com a barra deslizante.

![Ficha — galeria](45-arvore-galeria.png)
![Ficha — comparar antes e depois](46-arvore-comparar.png)

Catálogo de espécies: as espécies do escopo, mais frequentes primeiro, e o
detalhe com referências externas reais (Wikipedia, Wikimedia Commons, GBIF),
com autoria e licença de cada imagem. A ficha da árvore mostra o cartão da
espécie. As espécies são reais; as contagens de árvores são da semeadura
sintética.

![Catálogo de espécies](31-especies.png)
![Detalhe da espécie](32-especie-detalhe.png)

Importação em lote, com pré-visualização antes de criar qualquer registro e
desfazer por lote:

![Importações](11-importacoes.png)
![Nova importação](12-importacao-nova.png)

Possíveis duplicidades (nada é fundido automaticamente) e qualidade de dados
por regras explícitas:

![Possíveis duplicidades](13-duplicidades.png)
![Qualidade de dados](14-qualidade.png)

## Ocorrências (W-04)

![Ocorrências](15-ocorrencias.png)

Detalhe com fluxo de estados, prioridade operacional separada do risco
confirmado e histórico de encaminhamentos:

![Detalhe da ocorrência](16-ocorrencia-detalhe.png)

## Inspeções (W-05)

Fila de revisão das inspeções recebidas do aplicativo de campo:

![Inspeções](17-inspecoes.png)

Revisão: comparação com o cadastro e com a inspeção anterior, sinais
apresentados como possibilidades e validação seletiva:

![Revisão de inspeção](18-inspecao-revisao.png)

## Equipes e tarefas (W-07)

![Equipes e tarefas](19-equipes-tarefas.png)

## Alertas ambientais (W-08)

Sinais externos (INPE/MapBiomas), com vocabulário que nunca afirma infração e
triagem humana:

![Alertas](20-alertas.png)
![Detalhe do alerta](21-alerta-detalhe.png)

## Análises e relatórios (W-09)

Análises com período, definição e fonte, e exportações com metadados:

![Análises e relatórios](22-analises.png)

## Administração (W-10)

![Usuários](23-admin-usuarios.png)
![Detalhe do usuário — papéis e escopo territorial](24-admin-usuario-detalhe.png)
![Equipes](25-admin-equipes.png)
![Territórios](26-admin-territorios.png)
![Catálogo de espécies](27-admin-especies.png)
![Tipos de ocorrência](28-admin-tipos-ocorrencia.png)
![Integrações — ingestões de alertas](29-admin-integracoes.png)
![Auditoria](30-admin-auditoria.png)

## População, renda e IDH por bairro

Rendimento médio do responsável pelo domicílio por bairro (IBGE, Censo 2022), um dos
indicadores do seletor da camada de população (densidade, árvores por 1.000
habitantes, rendimento e IDH 2010):

![Rendimento por bairro](48-mapa-renda-por-bairro.png)

Árvores cadastradas por 1.000 habitantes (provisório, DP-14; conta só as árvores
cadastradas):

![Árvores por 1.000 habitantes](49-analises-pessoas-arvore.png)

Árvores por 1.000 habitantes × rendimento, um ponto por bairro (descritivo, sem
causalidade):

![Árvores × renda](50-analises-arvores-renda.png)

## Onde plantar

Cenário de priorização por bairro (não é índice oficial, DP-14), com pesos ajustáveis:

![Onde plantar](51-planejamento.png)

Cenário "Equidade", com um bairro aberto no painel:

![Onde plantar, equidade](52-planejamento-equidade.png)

## Celular (390 px)

| Menu | Mapa | Camadas | Árvores |
| --- | --- | --- | --- |
| ![Menu](m07-menu.png) | ![Mapa](m02-mapa.png) | ![Camadas](m03-mapa-camadas.png) | ![Árvores](m04-arvores.png) |

Revisão de inspeção com a barra de decisão fixa no rodapé:

![Revisão no celular](m06-inspecao-revisao.png)

Também: [visão geral](m01-visao-geral.png), [ficha da árvore](m05-arvore-ficha.png) e
[ficha do bairro](m08-bairro.png), em página inteira.

## Linha do tempo no mapa

Situação numa data passada (árvores pela data de cadastro no iTree e condição da
última inspeção validada até a data; dados sintéticos):

![Linha do tempo](53-mapa-linha-tempo.png)

Comparar a data escolhida com hoje (cortina):

![Comparar com hoje](54-mapa-comparar.png)

Celular, seleção em lote com a barra de ações no rodapé:

![Seleção no celular](m11-arvores-selecao.png)

## Detecção automática

Lote de detecções (simulado e declarado), com o resultado de cada detecção no mapa:

![Lote de detecções](55-deteccoes-lote.png)

Árvore detectada por vídeo de rua, ainda não confirmada, com origem e confiança:

![Árvore detectada](56-arvore-detectada.png)

## Imóveis, uso do solo e regra 3-30-300

Bloco 3-30-300 e macrozoneamento na ficha do bairro (o "3" usa árvores sintéticas):

![Ficha do bairro com 3-30-300](58-ficha-bairro-3-30-300.png)

Edificações (Google Open Buildings) com a legenda oficial do uso por lote (SEFIN):

![Edificações](59-mapa-edificacoes.png)

"300": edificações a até 300 m de área verde de pelo menos 0,5 ha, por bairro:

![3-30-300 no mapa](60-mapa-3-30-300.png)

## Monitorar mudanças e dados para pesquisa

Ganhos e perdas de árvores por bairro, com saldo e ressalvas (dados sintéticos):

![Mudanças](62-mudancas.png)

Data de plantio na ficha da árvore, com precisão e fonte:

![Data de plantio](63-arvore-data-plantio.png)

Pacote para pesquisa: GeoPackage, CSV, dicionário, fontes com citação e metadados:

![Pacote para pesquisa](64-pacote-pesquisa.png)

## Árvores mapeadas pela prefeitura (SEFIN)

Pontos dos aerolevantamentos da SEFIN, importados do GeoServer oficial: 645.963 em 2016 e
742.410 em 2023, só com posição (sem espécie). Não são árvores do inventário: não entram em
contagens, mudanças nem no 3-30-300 ([fonte](../integracoes/fontes-publicas.md)).

Mapa de calor da cidade, com a edição de 2023 (o seletor na legenda troca para 2016):

![Calor SEFIN 2023](65-mapa-calor-sefin-2023.png)

![Calor SEFIN 2016](66-mapa-calor-sefin-2016.png)

Mais perto, no zoom 13 (Meireles, Aldeota e arredores):

![Calor SEFIN no zoom 13](67-mapa-calor-sefin-zoom13.png)

As duas camadas de pontos no zoom de rua: 2016 em anel, 2023 em ponto cheio. Os anos não são
comparáveis ponto a ponto:

![Pontos de 2016 e 2023](68-mapa-levantamentos-2016-2023.png)

Clique num ponto: ano, bairro, fonte, data e a ressalva de que não foi conferido em campo:

![Ponto do levantamento selecionado](69-mapa-levantamento-clique.png)

Na ficha do bairro, os totais de cada levantamento, sem saldo nem percentual:

![Ficha do bairro com os levantamentos](70-ficha-bairro-levantamentos.png)
