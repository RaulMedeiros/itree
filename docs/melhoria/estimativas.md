# Estimativa de custo (tokens) e estratégia de execução

Toda iteração do [ciclo](README.md) começa com uma estimativa de tokens e termina
comparando o estimado com o real. O objetivo é planejar o trabalho dentro do
limite de uso do ambiente e melhorar a estimativa a cada rodada.

## Base empírica (iterações 5 a 8, nov/2026)

Consumo medido dos subagentes (campo `subagent_tokens` de cada entrega):

| Tipo de trabalho | Exemplos | Faixa observada |
| --- | --- | --- |
| Lote de implementação com 1 ou 2 itens pequenos | lint e bloqueio do TS 7 (6A); administração (lote F) | 85–110 mil |
| Lote com 3 a 5 itens (backend e/ou web, com testes) | lotes A–E da crítica; ondas 2 e 3 | 140–250 mil |
| Lote com 5 a 7 itens ou com dado real (rede, validação) | 4C, 4D, 5B, 5D, 6B, 6C | 280–370 mil |
| Integração de fonte pública (verificação real e testes) | limites, Censo, áreas verdes | 160–250 mil |
| Revisor da revisão de prontidão (Opus, só leitura) | 7 fatias | 100–190 mil |
| Crítica de 38 a 39 capturas | rodadas 1 a 3 | 190–210 mil |
| Lote de UI com 6 itens de crítica (componentes ou telas) | UI-1, UI-2 | 240–385 mil |
| Funcionalidade de integração (formatos, conectores, segurança de rede) | I-A, I-B | 270–310 mil |
| Pesquisa e verificação de fontes | 1ª e 2ª rodadas | 115 mil a mais |

Custo da integração (meu, fora dos subagentes): de 30 a 60 mil por PR (rebase,
conflitos, verificação completa, PR, CI e merge). Sobe para 60 a 100 mil quando
há conflito semântico entre lotes, por exemplo uma API que muda de formato.

Regra prática (revista em 2026-11-13):

- **Item pequeno** (configuração, teste que falta, ajuste de texto ou de
  acessibilidade num componente): cerca de **25 mil tokens**.
- **Item de funcionalidade** (backend, web e testes, ou dado real da rede):
  cerca de **50 mil tokens**.
- **Item estrutural** (fluxo assíncrono, migração, retomada, mudança de
  formato de API, importador de dado real volumoso ou em formato irregular):
  **150 a 200 mil tokens**, mesmo sendo um item só.
- **Revisor Opus de uma fatia:** 100 a 200 mil tokens.
- Mais **40 mil por PR integrado** e **20% de folga**, que só é gasta quando há
  conflito semântico entre lotes.

## Estratégia de uso do ambiente

- **Limite de 5 horas.** Quatro subagentes em paralelo bateram no limite quatro
  vezes. Use **no máximo 2 subagentes ao mesmo tempo**. Ao bater no limite, não
  recomece: retome o mesmo subagente (o trabalho fica no worktree) quando o
  limite for reiniciado.
- **Modelo por papel.** Implementação usa Sonnet. Revisão de prontidão usa Opus,
  porque a precisão do achado depende disso. Integração, conflitos e decisões
  ficam comigo.
- **Isolamento.** Cada lote tem um worktree e uma branch próprios. O subagente
  faz commit, mas não faz push nem PR. Cada um usa um banco de teste próprio
  (`itree_<lote>`). **Nunca `git stash`**: a stash é compartilhada entre
  worktrees, e um subagente já aplicou a de outro.
- **Capturas como teste de ponta a ponta.** Reserve de 60 a 100 mil por plano
  para gerar e conferir as capturas. Elas já pegaram defeitos que a CI não vê,
  como dados antigos depois de uma migração.
- **Lotes disjuntos.** Agrupe por área de arquivo para reduzir conflitos. Os
  arquivos que mais conflitam são `util/formatos.ts`, `docs/melhoria/backlog.md`,
  `openapi.yaml` e o cliente gerado, e os testes de página. O subagente não edita
  o backlog; eu edito. Arquivos gerados são regenerados no fim do rebase, nunca
  mesclados à mão.
- **Integração em série.** Faça rebase sobre a main, rode a verificação completa
  (a mesma da CI), abra o PR, espere o CI e faça o merge. Só então integre o
  próximo lote. Testes que passam isolados podem quebrar depois de integrar
  outro lote.
- **Capturas.** O banco de testes local e o compose disputam a porta 5432. Gere
  as capturas só quando nenhum subagente estiver testando.
- **O que não paralelizar.** Um lote que muda o formato de uma API usada por
  outro lote vai antes, sozinho.

## Registro: estimado e real

Ao fim de cada plano, preencha uma linha. O "real" soma os `subagent_tokens`
mais a estimativa da integração (40 mil por PR, ou o observado). Se o erro
passar de 25%, anote a causa e ajuste a regra prática acima.

| Data | Plano | Estimado | Real | Erro | Causa e ajuste |
| --- | --- | --- | --- | --- | --- |
| 2026-11-13 | Correções da 2ª revisão de prontidão (R1–R4, refazer o appsec) | 0,9–1,2 mi (centro 1,05 mi) | ≈ 0,8 mi: subagentes 593 mil (R1 119, R2 127, R3 172, appsec 175) + R4 feito por mim ≈ 50 mil + integração de 4 PRs ≈ 160 mil | −24% | Os itens pequenos (configuração e testes) custaram cerca de metade dos 50 mil da regra, e a reserva para corrigir achados do appsec quase não foi usada (1 achado informativo). A regra passou a separar item pequeno, de funcionalidade e estrutural. |
| 2026-11-14 | Integração com bases existentes e interface (I-A, I-B, C3, UI-1, UI-2) | 1,4–1,7 mi (centro 1,55 mi) | ≈ 1,66 mi: subagentes 1,41 mi (C3 207, I-A 273, UI-1 237, I-B 309, UI-2 384) + integração de 5 PRs e capturas ≈ 250 mil | +7% | Dentro da faixa. Por lote: I-A −17%, I-B +24% (retomada depois do limite de uso), UI-1 −42% e UI-2 −6% contra os 410 mil da regra. Um lote de UI de componentes custa menos que um de telas, que adota tudo em muitas páginas. As capturas pegaram dois defeitos fora da CI (semeadura quebrada e erro 500 com lote antigo), e isso entrou na reserva do plano. |
| 2026-11-14 | Imagens no catálogo de espécies (Commons, GBIF como alternativa) | ≈ 350 mil | ≈ 330 mil: subagente 184 mil + integração e capturas ≈ 145 mil (inclui uma largada com o pedido ainda não gravado) | −6% | Dentro da faixa. Antes de lançar o subagente, confira se a preparação (worktree e pedido) deu certo: um `&&` falhou por branch já existente e o subagente começou sem instruções. |
| 2026-11-15 | Fontes, fase 1 e adoção (A iluminação, B URBFOR, E adoção) | ≈ 0,6–0,7 mi | ≈ 0,95 mi: subagentes 744 mil (A 373, B+E 371) + integração de 2 PRs, conflitos e capturas ≈ 200 mil | +40% | Acima da faixa. Dado real grande e irregular custa mais que "item de funcionalidade": a planilha da iluminação (150 mil pontos, UTM, MVT) e as fichas da URBFOR (formato de relatório, não de tabela) levaram cada lote a ~370 mil. Regra ajustada: importador de dado real irregular ou volumoso conta como **item estrutural** (150–200 mil). As capturas falharam por falta de disco (98%): limpe imagens e cache do Docker antes. |
| 2026-11-20 | Visual: ficha do bairro, ilha de calor (UrbVerde), galeria da árvore e satélite | ≈ 0,95 mi | ≈ 0,94 mi: subagentes 791 mil (ficha e ilha de calor 478, galeria e satélite 313) + integração de 2 PRs, capturas e uma regressão (busca do bairro no mapa) ≈ 150 mil | −1% | Dentro da faixa com a regra revista: a ficha do bairro e a fonte nova contaram como estruturais. As capturas pegaram a regressão da busca no mapa, que os testes do lote não cobriam. |
| 2026-11-21 | População, renda e IDH por bairro (IBGE e SDE), indicadores de pessoas por árvore | ≈ 0,7 mi (0,5 + ampliação) | ≈ 0,55 mi: subagente 389 mil + integração, capturas e ajustes (lint, formato brasileiro, captura do mapa) ≈ 160 mil | −21% | Dentro da faixa. Os importadores reaproveitaram o do Censo do entorno, o que barateou o "item estrutural". As capturas pegaram número com ponto decimal e um mapa sem contraste (poucas árvores sintéticas por bairro). |
| 2026-11-21 | Onde plantar e uso no celular | ≈ 0,8 mi | ≈ 0,66 mi: subagentes 513 mil (celular 253, onde plantar 260) + integração de 2 PRs, capturas de desktop e celular e 1 ajuste visual ≈ 150 mil | −18% | Dentro da faixa. Uma página nova com dados já integrados custa menos que um item estrutural cheio. As capturas de celular pegaram o aviso do satélite cobrindo o mapa; os testes de marcação não pegariam. |
| 2026-11-21 | Linha do tempo no mapa e acabamento do celular | ≈ 0,65 mi | ≈ 0,6 mi: subagentes 463 mil (linha do tempo 270, celular 193) + integração de 2 PRs e capturas ≈ 140 mil | −8% | Dentro da faixa. Sem conflito entre os lotes porque o mapa ficou com um só dono no ciclo. |
| 2026-11-22 | Detecção automática; imóveis, uso do solo e regra 3-30-300 | ≈ 1,0 mi | ≈ 1,45 mi: subagentes 1,11 mi (detecção ≈ 640 mil, inclusive um laço de relatório interrompido; imóveis e 3-30-300 ≈ 470 mil; pesquisa das estações ≈ 100 mil) + integração de 2 PRs, conflitos da contagem, capturas e 3 ajustes visuais ≈ 240 mil | +45% | Acima da faixa. Causas: (1) dois lotes estruturais grandes, cada um com app nova, API, tela e dado real volumoso (695 mil edificações e 677 mil lotes colhidos); (2) o limite de 5 h no meio do trabalho e a retomada; (3) um subagente repetiu o relatório final em laço até ser interrompido. Ajuste da regra: **app nova com modelos, API e tela conta como 2 itens estruturais (300–400 mil)**; ao receber o relatório final, encerre o subagente que continuar ativo. |
| 2026-11-23 | Revisão de código (PRs #94 a #124) e documentação | ≈ 0,75 mi | ≈ 0,62 mi: revisor Opus 250 mil + documentação Sonnet 221 mil + correções dos 8 achados, testes de regressão e integração de 2 PRs ≈ 150 mil | −17% | Dentro da faixa. A revisão com exigência de trecho literal e cenário concreto deu 8 achados reais (0 alto), sem ruído; as correções foram feitas na sessão principal. |
| 2026-11-29 | Pacote para pesquisa e monitorar mudanças (data de plantio, ganhos e perdas) | ≈ 0,6 mi | ≈ 1,0 mi: subagentes 866 mil (pacote 443, mudanças 423) + integração de 2 PRs, data de plantio no pacote, novas tentativas na importação de áreas verdes, rótulos do gráfico e capturas ≈ 140 mil | +67% | Acima da faixa. Os dois lotes eram "app nova com modelos, API e tela" (2 itens estruturais cada pela regra revista), mas foram estimados como 1 estrutural + 1 funcionalidade: a regra existia e não foi aplicada na estimativa. Ajuste de processo: ao estimar, classifique cada lote pela regra antes de somar. |
| 2026-12-19 | Mapa de calor das árvores no lugar dos grupos com contagem (servidor, 4 mapas, legenda) | ≈ 110 mil (1 funcionalidade + 1 PR + 20%) | ≈ 0,2 mi, sem subagente: implementação na sessão principal, reconstrução do ambiente (dependências, PostGIS incompatível com o PostgreSQL instalado) e 3 rodadas de ajuste visual do calor renderizado | +80% | Acima da faixa. Causas: (1) o container novo exigiu reinstalar tudo e o PostGIS do apt só carregou depois de atualizar o PostgreSQL; (2) a troca tocou 4 mapas (principal, cortina, bairro, visão geral), não 1; (3) calibrar intensidade e raio do calor pediu renderizar e olhar. Ajuste: mudança de simbologia do mapa conta como funcionalidade **por mapa afetado**, e o primeiro plano num container novo soma 50 mil de ambiente. |
| 2026-12-22 | Árvores mapeadas pela SEFIN (2016 e 2023): importação, camadas, ficha do bairro e calor com os pontos reais | ≈ 456–576 mil (app nova com tela, 2 itens estruturais + 2 PRs + 20%) | ≈ 0,65 mi: subagentes 460 mil (importação 167, mapa e ficha 293) + importação real (~45 min de download), imagens Docker refeitas para o proxy, CVE do Pillow na CI, 2 PRs e capturas ≈ 190 mil | +13% sobre o topo | Dentro de 25%. A regra de app nova acertou o grosso; o excedente veio do ambiente (Docker sem acesso ao Debian nem ao proxy) e de uma CVE sem correção que barrou a CI. Sem ajuste na regra; o acréscimo de ambiente (+50 mil) da linha anterior se confirma. |
