# Handover: preencher o iTree com árvores detectadas em imagens de satélite

Este é o pedido de contexto para o agente que vai **produzir as detecções a partir de imagens de
satélite e carregá-las no banco do iTree**. Leia tudo antes de começar. Ele resume decisões já
tomadas. Não as reabra; se algo aqui parecer errado, registre a dúvida e pergunte.

---

## 1. Missão

Transformar a análise de imagens de satélite de Fortaleza em **lotes de detecção** que obedeçam ao
contrato do iTree. Depois, enviá-los até que o inventário de pelo menos **um bairro piloto** tenha
árvores reais em vez de dados sintéticos.

Hoje o iTree tem a pilha completa: mapa, indicadores, 3-30-300, Onde plantar, Mudanças e pacote
para pesquisa. Mas as árvores no banco são **sintéticas** (`seed_demo`, `simular_deteccoes`). Seu
trabalho é o que faz a plataforma passar a valer.

## 2. Decisões que você deve respeitar

Fonte: [rumo do produto, 21/11/2026](../decisoes/2026-11-21-rumo-do-produto.md).

| Decisão | O que significa para você |
| --- | --- |
| Não há inventário oficial. A base vem de pesquisas existentes e do projeto de detecção (vídeo de rua e satélite). | Você é a fonte principal de árvores. |
| O iTree define o contrato e o projeto de detecção se adapta. | Não mude o contrato para caber no seu modelo. Adapte a sua saída. Uma mudança no contrato é uma proposta (ver seção 9). |
| A detecção **entra direto** no inventário, com selo de confiança e origem "via satélite". | Não há fila de aprovação prévia. A qualidade do que você manda aparece direto no mapa. |
| Os indicadores mostram **total e confirmadas** ("N árvores (M confirmadas)"). | Árvores suas nascem **não confirmadas**. Uma pessoa as promove depois. |
| Método oficial: regra **3-30-300** (DP-14). | As **copas** que você detectar são a medida principal do "30", hoje sem dado. |
| Usuários: pesquisa e ONGs. Nada é público por enquanto. | Pode usar imagens de qualquer licença que permita guardar recortes **internamente**. Registre a licença mesmo assim. |
| Hospedagem só para demonstração (DP-21 adiada). | Trabalhe contra a pilha local (ver seção 6). |

Regras permanentes do produto ([ciclo de melhoria](../melhoria/README.md)):

- **Nenhum número ambiental sem fonte e método.** Cada lote precisa de imagem, data, resolução e
  versão do modelo rastreáveis.
- **Dados de demonstração são sempre sintéticos e declarados.** Nunca misture lote de teste
  inventado com lote real. Lote de teste usa `projeto_origem` diferente (ex.: `teste-satelite`) e
  é apagado antes do lote real.
- Não antecipe decisões pendentes ([pendentes.md](../decisoes/pendentes.md)).
- Limites territoriais (bairros, regionais) vêm só de `importar_limites_fortaleza`.

## 3. O contrato

A referência completa é [deteccao-automatica.md](deteccao-automatica.md). A validação está em
`backend/itree/deteccao/contrato.py` e manda mais que o documento: em caso de dúvida, leia o
código. Pontos que importam no caso do satélite:

### Lote

| Campo | Como preencher para satélite |
| --- | --- |
| `id` | Estável e determinístico, ex. `sat-2026-10-15-bairro-meireles-v1`. Com o mesmo `projeto_origem` + `id`, o iTree responde **409**. Para reprocessar, use um `id` novo. |
| `projeto_origem` | Nome fixo do seu projeto, ex. `deteccao-arvores`. |
| `versao_modelo` | Versão exata do modelo (tag do git ou hash do checkpoint). |
| `sensor` | `satelite`. As árvores criadas ganham a origem `deteccao_satelite`. |
| `capturado_em` | **Data de aquisição da imagem**, não a data do processamento. |
| `area_coberta` | **Envie sempre**: o polígono que a imagem cobre de fato, recortado ao bairro e sem nuvem nem sombra. Sem ela não existe sinal de possível remoção. Com uma área maior que a vista de verdade, árvores existentes viram falsas remoções. |

### Detecção

| Campo | Satélite: o que fazer |
| --- | --- |
| `tipo` | `arvore`. Use `berco_vazio` e `toco` só se o modelo distinguir esses casos de forma confiável. Na dúvida, não envie. |
| `localizacao` | Centroide da copa em WGS 84 (EPSG:4326, longitude e latitude). Reprojete antes. |
| `incerteza_m` | **Obrigatório.** Combine a resolução do pixel, o erro de georreferenciamento da imagem e o deslocamento entre a copa e o tronco (fora do nadir). Na dúvida, superestime. O raio de junção com árvores existentes é `max(2 m, incerteza)`, com teto de 15 m. |
| `confianca` | Score de 0 a 1. **Calibre-o** (seção 7): as faixas do selo são baixa < 0,5 ≤ média < 0,8 ≤ alta. |
| `copa` | **Envie o polígono da copa** (`Polygon` válido, 4326). É o dado mais valioso do satélite: alimenta o "30" do 3-30-300. |
| `area_copa_m2` | Área calculada em projeção métrica (UTM 24S, EPSG:31984), não em graus. |
| `medidas.diametro_copa` | Diâmetro equivalente da copa, em `m`. |
| `medidas.altura` | **Só com modelo de superfície** (estéreo, LiDAR ou DSM), com `incerteza`. Sem ele, omita. |
| `medidas.dap` | **Omita.** O satélite não mede o DAP. Nunca derive o DAP por alometria só para preencher o campo. |
| `especies` | Só se o modelo tiver acurácia medida para espécies de Fortaleza. Se não tiver, omita. Uma espécie errada polui o catálogo. |
| `sinais` | `copa_rala` e `morta` só se o modelo for treinado para isso. São sinais aparentes, não diagnóstico. |
| `contexto` | `calcada`, `canteiro`, `praca`, `lote_privado` ou `outro`, se você cruzar com lotes ou vias. |
| `data_plantio_estimada` | Ano em que a árvore aparece pela primeira vez numa série histórica de imagens. Opcional e muito útil para a tela Mudanças. |
| `fotos` | Recorte da imagem em torno da copa (PNG, JPEG ou WebP, ≤ 10 MB). **`anonimizada: true` é obrigatório em cada foto**, mesmo no satélite, porque o contrato recusa a detecção sem ele. Confirme que a licença da imagem permite guardar recortes. Se não permitir, não envie fotos. |
| `id_rastreamento` | Use para juntar a mesma árvore entre recortes sobrepostos (tiles) no mesmo lote. |

Limites: 20 mil detecções por lote, corpo de até 100 MB e até 5 fotos por detecção. Lotes com até
200 detecções são processados na hora (201); acima disso, em segundo plano (202, consulte
`GET /api/v1/deteccoes/lotes/{id}`).

### O que o iTree faz com o lote (não tente replicar)

- **Junta** a detecção com uma árvore ativa dentro do raio. Nunca sobrescreve um dado confirmado
  por pessoa: espécie, medida medida ou importada e posição ficam como estão.
- **Cria** uma árvore não confirmada quando não há nenhuma perto.
- Abre um **sinal de possível remoção** para uma árvore conhecida, dentro de `area_coberta`, que o
  lote não viu. Nada é removido sozinho.
- Recusa uma detecção inválida uma a uma, com o motivo em `erros`, sem derrubar o lote. **Leia os
  `erros` de cada lote.**

## 4. Formato de entrega recomendado

Para satélite, prefira o **pacote ZIP**: os arquivos são grandes e o formato é fácil de auditar.

```text
sat-2026-10-15-meireles-v1.zip
├── lote.json              # o objeto "lote"
├── deteccoes.gpkg         # uma feição Point (4326) por detecção; copa/especies/medidas como texto JSON
└── recortes/*.png         # opcional, citados em fotos[].arquivo
```

Também vale `deteccoes.geojson`, com listas e objetos nativos. Os atalhos planos aceitos são
`id_deteccao`, `diametro_copa_m`, `altura_m` e `altura_incerteza_m`. A API JSON
(`POST /api/v1/deteccoes/lotes`) serve para lotes pequenos e para automação depois do piloto.

Guarde **junto do lote, no seu projeto**, um `metadados.json` com: provedor da imagem, ID da cena,
data e hora, resolução (GSD), bandas, licença, nuvem, versão do modelo, métricas de validação e o
script que gerou o lote. O contrato ainda não tem campo para isso (seção 9), mas a regra "nenhum
número sem fonte e método" exige que exista.

## 5. Plano de trabalho

1. **Ler** os documentos: [deteccao-automatica.md](deteccao-automatica.md), `contrato.py`,
   `juncao.py`, `servico.py`, [3-30-300.md](../indicadores/3-30-300.md) e
   [desenvolvimento.md](../desenvolvimento.md).
2. **Subir o iTree local** (seção 6) e importar os limites oficiais.
3. **Lote de fumaça:** de 5 a 10 detecções reais de um quarteirão, por pacote, com
   `projeto_origem=teste-satelite`. Confira no mapa: anel de "não confirmada", selo, origem
   "via satélite", copa e `erros` vazio. Apague-o depois.
4. **Escolher o bairro piloto**, com imagem recente, sem nuvem e com boa variedade de calçada,
   praça e lote. Se o usuário não indicar um, proponha 2 opções com o motivo de cada.
5. **Gerar o lote do bairro inteiro**, com `area_coberta` fiel.
6. **Importar** com `manage.py importar_deteccoes pacote.zip --usuario <conta de serviço>`, ou pela
   API com um token de integração (Administração › Integrações, escopo = o bairro). O valor do
   token aparece uma vez só. Nunca o grave em arquivo versionado, variável de ambiente nem log.
7. **Validar** (seção 7) e escrever o relatório (seção 8).
8. Só depois disso **ampliar** para outros bairros, com um lote por bairro.

## 6. Ambiente do iTree

- Repositório `RaulMedeiros/itree`, branch `main`. Pilha: Django 5.2 + PostGIS, Celery, S3 local
  (SeaweedFS, porta 8333) e web React. O passo a passo está em
  [desenvolvimento.md](../desenvolvimento.md) e no `README.md`.
- Banco próprio para você:
  `DATABASE_URL=postgis://itree:itree@localhost:5432/itree_satelite`. Não use o banco das capturas.
- Antes de qualquer lote, rode `manage.py importar_limites_fortaleza`: os bairros são o escopo do
  token e a unidade dos indicadores.
- Fotos precisam do S3 configurado. Sem ele, o lote com fotos recebe 503.
- **Se você alterar código do iTree**, siga o `CLAUDE.md`:
  - worktree e branch próprios;
  - commit, sem push nem PR;
  - **nunca `git stash`**;
  - verificação completa: ruff, makemigrations --check, pytest, spectacular, `pnpm gerar:api`,
    format, lint, typecheck, test.

  Seu trabalho principal **não** exige mudar o iTree.

## 7. Validação e calibração

O objetivo é que o selo de confiança signifique algo.

1. Separe uma **amostra estratificada** de umas 150 detecções do bairro: 50 por faixa de confiança.
2. Uma pessoa revisa cada uma (imagem de alta resolução ou ida a campo) e marca: árvore real ou
   não, posição até 3 m e copa coerente. No iTree, as verdadeiras são promovidas com
   **Confirmar árvore**.
3. Calcule a **precisão por faixa** e, se houver referência completa de uma área pequena, o
   **recall**.
4. Meta para o selo fazer sentido: alta ≥ 90 % de precisão, média ≥ 70 %. Se não bater, recalibre o
   score (Platt, isotônica) **no seu projeto**. Os limiares do iTree
   (`DETECCAO_CONFIANCA_MEDIA` e `DETECCAO_CONFIANCA_ALTA`) só mudam com decisão registrada.
5. Compare com o que já existe no banco para o bairro (pesquisas importadas, praças). Muitas
   **junções** em lugar de criações indicam que o raio está bom; muitas árvores duplicadas a 3–6 m
   uma da outra indicam `incerteza_m` subestimada.

## 8. O que entregar

- Os lotes importados no banco local, um por bairro, sem lote de teste residual.
- Um relatório em `docs/integracoes/deteccao-satelite-piloto.md`, com:
  - fonte e licença da imagem, data, GSD e modelo;
  - contagens do lote: criadas, juntadas, recusadas e os principais motivos de recusa;
  - precisão por faixa, recall se houver, e o método de validação;
  - cobertura de copa do bairro (soma das copas ÷ área do bairro), com fonte e método;
  - limitações conhecidas: sombra, palmeiras, copas fundidas, lotes privados;
  - recomendações para os próximos bairros.
- Os scripts de geração do lote versionados **no projeto de detecção**, não no iTree.
- Capturas de tela do bairro: mapa, ficha de uma árvore detectada, 3-30-300 e Mudanças. Siga
  `scripts/telas/gerar.sh` e veja a seção "Capturas" no `CLAUDE.md`.

## 9. Pontos em aberto: registre, não decida

- **Campos de proveniência da imagem no contrato** (`fonte_imagem`, `licenca`, `resolucao_m`,
  `cena_id`). Hoje eles não existem. Se fizerem falta, escreva uma proposta de mudança de contrato
  para o usuário aprovar. Não os acrescente por conta própria.
- **Cobertura de copa como medida principal do "30".** O código já separa
  `regra_3_30_300.parte_30`, mas ligar as copas detectadas a ela é um item de produto (F-13 no
  backlog). Entregue os dados e o número no relatório; a ligação fica para um ciclo do iTree.
- **Árvores em lote privado.** Elas entram no inventário, mas a operação (inspeção, poda) é outra
  conversa. Marque `contexto=lote_privado` sem tratamento especial.
- **ESA WorldCover** como referência de vegetação: o acesso à rede foi **recusado**. Não peça de
  novo.

## 10. Critério de pronto

- [ ] Um bairro piloto com árvores reais de satélite, origem "via satélite" e selo de confiança.
- [ ] `area_coberta` fiel e sinais de remoção revisados (zero falsos em massa).
- [ ] Precisão medida por faixa e relatório publicado no repositório.
- [ ] Nenhum dado sintético misturado; nenhum token ou segredo em arquivo.
- [ ] O usuário viu as capturas e aprovou ampliar para outros bairros.
