# Handover: app iOS de captura 3D (nuvem de pontos) para árvores urbanas

Este é o pedido de contexto para o agente que vai **desenvolver o app em Swift**. O app captura
vídeo e profundidade com iPhones que têm LiDAR, reconstrói a cena em 3D e detecta árvores e outros
elementos. Os resultados alimentam duas coisas: uma **base de dados para análise posterior** e o
inventário do **iTree**.

Leia tudo antes de começar. As decisões citadas já foram tomadas; o que está em aberto aparece na
seção 10, e não cabe a você decidir.

---

## 1. Missão

Construir um app de campo que, numa caminhada pela calçada, produza:

1. **Captura bruta reprodutível**: quadros RGB, profundidade, poses da câmera, intrinsecos e GPS.
   Com ela, qualquer reconstrução pode ser refeita depois.
2. **Reconstrução 3D georreferenciada**: nuvem de pontos e, se for o caso, malha.
3. **Detecções por objeto**: árvores com posição, altura, diâmetro de copa e **DAP medido na nuvem**.
   Também berços vazios, tocos, postes, fiação e outros elementos.
4. **Uma base de dados para análise posterior** (seção 6), separada do iTree.
5. **Lotes de detecção** que obedecem ao contrato do iTree (seção 5), para o inventário.

O app é um **projeto separado**, em repositório próprio. O repositório do iTree (`RaulMedeiros/itree`)
não deve receber código Swift.

## 2. Contexto do produto

- O iTree é a plataforma de árvores urbanas de Fortaleza. Ele tem backend Django/PostGIS e web
  React, com mapa, indicadores, regra 3-30-300, Onde plantar, Mudanças e pacote para pesquisa.
- Não existe inventário oficial. As árvores vêm de pesquisas existentes e do projeto de detecção,
  que trabalha com **vídeo de rua** e **satélite**. Este app é a parte "vídeo de rua", com a
  vantagem do LiDAR. Decisões: [rumo do produto, 21/11/2026](../decisoes/2026-11-21-rumo-do-produto.md).
- A detecção **entra direto** no inventário, com selo de confiança e origem, e nasce **não
  confirmada**. Uma pessoa a confirma depois, por revisão ou inspeção.
- Os usuários são pesquisa e ONGs. Nada é público por enquanto, e a hospedagem é só de
  demonstração. A interface móvel do iTree **não** é foco agora. Este app é a ferramenta de
  captura, não um cliente do iTree para o cidadão.
- O handover irmão, para satélite, está em [handover-deteccao-satelite.md](handover-deteccao-satelite.md).
  As duas fontes chegam pelo mesmo contrato.

Regras permanentes do produto:

- **Nenhum número sem fonte e método.** Cada medida leva o método, a incerteza, o aparelho e a
  versão do modelo.
- **Dados de teste são sintéticos e declarados**, com `projeto_origem` próprio. Nunca os misture
  com captura real.
- **LGPD em primeiro lugar** (seção 7).
- Limites territoriais vêm só da fonte oficial (`importar_limites_fortaleza` no iTree).

## 3. Escopo técnico

### Aparelhos

- iPhone Pro e Pro Max com **LiDAR** (do 12 Pro em diante) e iPad Pro com LiDAR.
- Sem LiDAR, o app deve recusar o modo 3D com uma mensagem clara. Um modo só RGB fica para depois:
  ele exige reconstrução por fotogrametria no servidor.
- A versão mínima do iOS é escolha sua; registre o motivo. iOS 17 ou mais é o razoável.

### Pilha sugerida

| Função | Tecnologia |
| --- | --- |
| Interface | SwiftUI |
| Rastreamento e profundidade | ARKit: `ARWorldTrackingConfiguration` com `frameSemantics` `.sceneDepth` ou `.smoothedSceneDepth`, mais `confidenceMap` |
| Malha, opcional | `sceneReconstruction = .meshWithClassification` |
| Acúmulo e visualização da nuvem | Metal ou RealityKit |
| Detecção e segmentação no aparelho | Core ML e Vision |
| Anonimização | Vision (rostos) e um modelo de placas |
| Posição | CoreLocation: GPS com `horizontalAccuracy` e bússola. `ARGeoTrackingConfiguration` só onde a Apple a oferece; **confira se cobre Fortaleza** e não conte com ela |
| Envio | `URLSession` em segundo plano, com retomada |
| Testes | Swift Testing ou XCTest, mais **sessões ARKit gravadas** (Reality Composer ou gravação do Xcode) reproduzidas em CI |

> Para compilar e testar é preciso **macOS com Xcode** e um aparelho com LiDAR. Os containers Linux
> em nuvem não compilam o app iOS. Planeje com o usuário onde roda o build.

### Fluxo de captura

1. **Início da sessão.** O operador escolhe o bairro (lista dos limites oficiais, vinda da API do
   iTree ou de um arquivo empacotado) e o app registra o aparelho, a versão e as condições (hora,
   luz).
2. **Caminhada.** O operador anda devagar pela calçada, com a câmera para as árvores. O app mostra
   em tempo real:
   - a cobertura;
   - a qualidade do rastreamento (`ARCamera.TrackingState`);
   - a precisão do GPS;
   - um aviso de "devagar" ou "aponte para o tronco".
3. **Quadros-chave.** O app grava RGB, profundidade, confiança, pose e intrinsecos em
   quadros-chave, selecionados por deslocamento e rotação, não em todos os quadros.
4. **Fim da sessão.** O app fecha o pacote local, anonimiza, calcula os produtos e enfileira o
   envio.

### Produtos por árvore

| Medida | Método esperado |
| --- | --- |
| Posição | Centro do tronco a cerca de 1,30 m, transformado para WGS 84 pela pose fundida ao GPS. A `incerteza_m` vem da precisão do GPS combinada com a deriva do rastreamento. |
| DAP | Ajuste de círculo ou cilindro (RANSAC) na fatia da nuvem entre 1,25 e 1,35 m do solo. A incerteza vem do resíduo do ajuste. **Recuse a medida** com menos de cerca de 40 % da circunferência vista. |
| Altura | Do solo, por plano local, até o ponto mais alto do segmento. O LiDAR do iPhone alcança cerca de 5 m, então a altura de árvore grande é **estimada** e deve levar uma incerteza grande, ou ser omitida. |
| Diâmetro e polígono de copa | Projeção dos pontos do segmento no plano horizontal. A mesma limitação de alcance vale aqui. |
| Interferências | Fiação, poste e fachada perto da copa, pela classificação da malha ou pelo modelo. |
| Sinais | Inclinação do tronco (ângulo do eixo do cilindro), galhos secos e copa rala, se o modelo for treinado para isso. São sinais **aparentes**, não diagnóstico. |
| Espécie | Só com um modelo de acurácia medida para Fortaleza. Mande até 3 candidatas com probabilidade, ou omita. |

## 4. Arquitetura recomendada

```text
iPhone (app) ──► serviço de captura (seu backend) ──► armazenamento de objetos (brutos, LAZ/COPC)
                         │                        └─► banco de análise (PostGIS)  ← análise posterior
                         └─► iTree  POST /api/v1/deteccoes/lotes  (token de integração)
```

- **O app nunca guarda o token de integração do iTree.** Quem fala com o iTree é o seu serviço de
  captura. O app se autentica no seu serviço com credencial própria por aparelho ou operador,
  guardada no Keychain e revogável.
- O processamento pesado (registro entre sessões, segmentação refinada, reconstrução densa ou
  splatting) roda no servidor. O aparelho faz a captura, a anonimização, uma prévia e as medidas
  rápidas.
- O envio deve funcionar com rede ruim: pacote local, envio em segundo plano, retomada e um id de
  sessão idempotente.

## 5. Integração com o iTree (contrato de detecção)

A referência é [deteccao-automatica.md](deteccao-automatica.md). A validação está em
`backend/itree/deteccao/contrato.py`, que manda mais que o documento.

- `sensor`: `video_rua`. Hoje o contrato só aceita `satelite` ou `video_rua`. Um valor próprio
  para LiDAR móvel é uma proposta (seção 10).
- **Um lote por sessão de captura.** O `id` é o id da sessão, e o par `projeto_origem` + `id` é
  único (reenvio devolve 409). `capturado_em` é a data da caminhada.
- **`area_coberta` é obrigatória na prática.** É o corredor que a câmera de fato viu: o buffer do
  trajeto limitado pelo alcance útil, não o bairro. Sem ela não existe sinal de possível remoção;
  com uma área exagerada, árvores existentes viram falsas remoções.
- Uma árvore vista em vários quadros vira **uma** detecção, ou várias com o mesmo
  `id_rastreamento`.
- `medidas.dap` em `cm`, com `incerteza`. É o grande ganho deste app, porque o satélite não mede
  DAP. `altura` e `diametro_copa` em `m`, com `incerteza`.
- `incerteza_m` é obrigatória e honesta. O raio de junção do iTree com árvores existentes é
  `max(2 m, incerteza)`, com teto de 15 m. Uma incerteza subestimada gera árvores duplicadas.
- `confianca` vai de 0 a 1 e deve ser **calibrada** (seção 8). As faixas do selo são baixa < 0,5 ≤
  média < 0,8 ≤ alta.
- `tipo`: `arvore`, `berco_vazio` ou `toco`. Os dois últimos viram pontos de plantio possível no
  iTree. Postes, fiação e outros elementos **não** têm tipo no contrato: vão para a sua base
  (seção 6) e, quando perto de uma árvore, para `interferencias`.
- `fotos`: até 5 por detecção. Cada uma em JPEG, PNG ou WebP, com até 10 MB, `capturada_em` e
  **`anonimizada: true`**, obrigatório: a foto sem ele recusa a detecção inteira.
- Formato: o JSON da API (multipart com as fotos) para envios automáticos. O pacote ZIP serve para
  reenvio manual.
- O iTree **nunca sobrescreve** dado confirmado por pessoa, e uma medida estimada não substitui uma
  medida feita. Não tente contornar isso.
- Leia os `erros` da resposta de cada lote e mostre-os no painel do serviço.

## 6. Base de dados para análise posterior

O iTree guarda o **resumo por árvore**. A captura completa fica na **sua** base, para que a
pesquisa possa refazer medidas, treinar modelos e comparar passagens. Proposta de modelo, que você
pode ajustar justificando:

| Entidade | Conteúdo |
| --- | --- |
| `aparelho` | Modelo, iOS, versão do app, calibração (pseudônimo, sem dado pessoal). |
| `sessao_captura` | Id, bairro, início e fim, trajeto (LineString 4326), corredor coberto (Polygon), condições, versão do app e dos modelos, situação do processamento. |
| `quadro` | Sessão, instante, pose (4×4), intrinsecos, GPS e precisão, caminhos de RGB, profundidade e confiança no armazenamento de objetos, e a marca de anonimizado. |
| `nuvem` | Sessão e o arquivo **COPC/LAZ** georreferenciado (EPSG:31984, UTM 24S, para medir em metros), com densidade e extensão. |
| `objeto_detectado` | Sessão, classe (árvore, berço, toco, poste, fiação, placa...), geometria 3D e 2D, confiança, id de rastreamento, recorte da nuvem do objeto. |
| `medida` | Objeto, grandeza, valor, unidade, incerteza, **método** e versão do algoritmo. |
| `envio_itree` | Sessão, id do lote no iTree, situação, contagens e erros. |

Escolhas de formato:

- nuvem em **COPC** (LAZ otimizado para nuvem), legível por PDAL, QGIS e CloudCompare;
- poses também exportáveis no formato **COLMAP**, para reconstrução densa ou Gaussian splatting
  depois;
- metadados em PostGIS.

Tudo versionado e reprocessável: guarde o bruto, e os produtos são derivados.

## 7. Privacidade (LGPD): não negociável

- **Rostos e placas são borrados no aparelho, antes de qualquer envio**, no RGB e também nas cores
  da nuvem. Colorir a nuvem com RGB ainda não borrado vaza o rosto em 3D.
- Não grave áudio. Remova o EXIF de localização das imagens (a posição vai em campo próprio).
- Janelas e interiores de casas: descarte pontos além da fachada ou reduza a resolução dessas
  regiões. Documente a regra.
- O operador é identificado por pseudônimo. O iTree já descarta nome de pessoa; não mande nenhum.
- Registre no pacote, por quadro, que a anonimização rodou e com qual versão do modelo.
- Política de retenção para o bruto RGB: defina um prazo e registre-o como proposta.

## 8. Validação

- **Medidas.** Num conjunto de 30 a 50 árvores medidas à mão (fita de DAP e hipsômetro), compare o
  DAP e a altura do app: erro médio, desvio e viés por faixa de tamanho. Publique o resultado. É ele
  que dá método aos números.
- **Detecção.** Faça uma amostra estratificada por faixa de confiança com revisão humana: precisão
  por faixa e recall num trecho com referência completa. Meta para o selo fazer sentido: alta
  ≥ 90 %, média ≥ 70 %. Calibre o score no seu projeto; os limiares do iTree só mudam com decisão
  registrada.
- **Posição.** Compare com pontos de referência (marcos, esquinas) e dimensione `incerteza_m` a
  partir do erro observado.
- **Repetibilidade.** A mesma rua em dois dias deve juntar as árvores no iTree, não duplicá-las.

## 9. Plano de trabalho

1. **Prova técnica:** captura de 1 árvore, nuvem exportada em PLY e LAZ, DAP pelo ajuste de
   círculo comparado com a fita.
2. **Sessão completa de um quarteirão:** trajeto, corredor, quadros-chave, anonimização e pacote
   local.
3. **Serviço de captura e base de análise** (seção 6), com o envio do app.
4. **Integração com o iTree local:**
   - banco `itree_ios`;
   - `importar_limites_fortaleza`;
   - token em Administração › Integrações, com escopo no bairro;
   - lote de teste `projeto_origem=teste-ios`, conferido no mapa e depois apagado.
5. **Piloto:** uma rua real de um bairro, validação (seção 8) e um relatório em
   `docs/integracoes/captura-ios-piloto.md` no iTree. Esse relatório é a única coisa que entra no
   repositório do iTree.
6. Ampliar só com a aprovação do usuário.

Se precisar alterar o iTree, siga o `CLAUDE.md` dele: worktree próprio, commit sem push, **nunca
`git stash`** e verificação completa antes de entregar.

## 10. Pontos em aberto: registre e proponha, não decida

- **Novo valor de `sensor`** (ex.: `lidar_movel`) e um campo `metodo` por medida no contrato, para
  o iTree distinguir o DAP medido na nuvem da estimativa por imagem.
- **Ligação entre a árvore do iTree e o objeto da sua base.** A resposta do lote traz contagens,
  não ids. É preciso propor que o iTree devolva o mapeamento entre detecção e árvore, ou um campo
  de referência externa.
- **Tipos além de árvore** (poste, fiação, placa) no iTree: hoje eles não existem. Ficam na sua
  base até haver decisão.
- **Onde fica a base de análise e o armazenamento de objetos.** A hospedagem está adiada (DP-21).
  Comece local, ou com o que o usuário aprovar.
- **Modo sem LiDAR** (só RGB, com fotogrametria no servidor).
- **Quem opera o app:** pesquisadores, coletivos ou voluntários. O modelo de operação comunitária
  ainda não está decidido. Isso afeta login, treinamento e a interface de campo.

## 11. Critério de pronto

- [ ] App capturando uma sessão completa num iPhone com LiDAR, com anonimização no aparelho.
- [ ] Nuvem COPC georreferenciada e base de análise com sessões, quadros, objetos e medidas.
- [ ] DAP e altura validados contra medição manual, com o erro publicado.
- [ ] Lote real no iTree com origem "via vídeo de rua", DAP com incerteza e `area_coberta` fiel.
- [ ] Nenhum token no app, nenhum dado pessoal, nenhum dado de teste misturado.
- [ ] Relatório do piloto aprovado pelo usuário.
