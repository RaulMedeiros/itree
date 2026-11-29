# Dados para pesquisa: o pacote do iTree

Pesquisadores e ONGs baixam os dados do iTree de forma **reprodutível e citável**, para analisar em
Python, R ou QGIS e publicar. O produto é o **pacote para pesquisa**: um ZIP com o GeoPackage, um CSV
por camada, o dicionário de dados, as fontes com licença e "como citar", e os metadados com o hash de
cada arquivo. Tudo exige login ([rumo do produto](decisoes/2026-11-21-rumo-do-produto.md): nada é
público) e vale só dentro do escopo territorial de quem pede.

## Como gerar

- **Na tela:** Análises e relatórios, seção "Pacote para pesquisa". Escolha o recorte (a cidade, bairros
  com busca ou a área desenhada no mapa), a contagem (todas as árvores ou só as confirmadas) e as camadas;
  cada camada mostra a estimativa de linhas e de tamanho. Pacote pequeno sai na hora; o grande vai para a
  fila e o andamento aparece na própria seção. O histórico guarda os seus pacotes, com o download enquanto
  o arquivo não expira (7 dias por padrão, `PACOTE_PESQUISA_VALIDADE_DIAS`).
- **Na ficha do bairro:** "Baixar dados do bairro (pacote para pesquisa)".
- **No mapa:** na seleção por área, "Pacote para pesquisa desta área" leva o polígono à seção.
- **Pela API:** `POST /api/v1/exportacoes/pacote` (recorte, contagem, camadas);
  `POST /api/v1/exportacoes/pacote/estimativa`; `GET /api/v1/exportacoes/pacotes` e
  `GET /api/v1/exportacoes/pacotes/{id}`, que devolve o andamento e, com o pacote pronto, uma URL de
  download assinada e de curta duração (15 minutos por padrão, renovada a cada consulta).

Exige a permissão `relatorios.exportar` (gestor, coordenador e analista ambiental) e, por camada: árvores,
bairros e áreas verdes pedem `inventario.ler`; ocorrências, `ocorrencias.ler`; detecções,
`deteccao.ler`; edificações e iluminação, `mapa.ler`. Cada pacote gerado fica registrado na auditoria
como exportação (`conjunto = pacote_pesquisa`, formato `zip`).

## O que vem no ZIP

| Arquivo | Conteúdo |
| --- | --- |
| `itree.gpkg` | GeoPackage em EPSG:4326 (WGS 84) com as camadas abaixo |
| `<camada>.csv` | Uma tabela por camada, sem geometria; pontos com `longitude` e `latitude`, polígonos com as de um ponto interno |
| `dicionario.csv` | Camada, coluna, tipo, unidade, descrição, fonte e método de **cada** coluna |
| `fontes.csv` | Cada fonte com órgão, endereço, licença ou termos, data de referência, data de ingestão, versão e como citar |
| `CITATION.cff` | Citação do pacote e as fontes como referências (válido no esquema 1.2.0 do CFF) |
| `LEIAME.md` | O que há no pacote, cuidados de interpretação, como citar e como reproduzir |
| `metadados.json` | Versão do iTree (commit), data e hora, id de quem gerou (sem e-mail), recorte, contagem, filtros, linhas por camada e SHA-256 de cada arquivo |

Camadas:

| Camada | O que traz | Observação |
| --- | --- | --- |
| `arvores` | Id, espécie (científico, comum e família), estado da espécie, condição aparente, medidas mais recentes (valor, origem e data de altura, DAP, CAP, copa e bifurcação), origem do registro e da localização, confiança, confirmada, bairro, datas e contagem de fotos | Só árvores válidas (ativas, com localização e origem) |
| `bairros` | Limites e **uma coluna por indicador** do bairro: população, densidade, renda, IDH 2010, Censo do entorno, indicadores imobiliários, árvores (total, confirmadas e na contagem), árvores por 1.000 habitantes, 3-30-300, iluminação, áreas verdes e plantio | Indicador do bairro inteiro; `bairro_inteiro_no_recorte` avisa quando o recorte o corta |
| `areas_verdes` | Praças, parques e unidades de conservação, com a proveniência de cada feição | Camada de contexto |
| `ocorrencias` (opcional) | Tipo, estado, prioridade, risco confirmado, origem, bairro, datas e contagem de fotos | **Sem** autor, responsável, endereço nem texto livre |
| `deteccoes` (opcional) | Observações da detecção automática: projeto, modelo, sensor, confiança, data da captura e incerteza | Sem a carga original |
| `edificacoes` (opcional) | Contornos (Open Buildings v3, polígono) com uso do lote | Pesada: cerca de 700 mil na cidade inteira; só as do recorte, e o pacote vai sempre para a fila |
| `iluminacao` (opcional) | Pontos de iluminação pública (SEINF) com poste e lâmpadas | |

### Contagem: todas ou só as confirmadas

A árvore detectada automaticamente entra no inventário como **não confirmada** (`confirmada = false`) até
a inspeção ou a revisão humana. Com `contagem = confirmadas`, a camada `arvores` e as `deteccoes` levam só
as confirmadas, e o indicador `arvores_por_mil_habitantes` usa a contagem escolhida. As colunas
`arvores_total` e `arvores_confirmadas` do bairro trazem as duas.

### Privacidade

O pacote não leva nome, e-mail, telefone, autor ou responsável por ocorrência, adotante de praça nem
texto livre. Fotos não entram: só a contagem (`n_fotos`). O escopo territorial e a permissão são
conferidos no servidor, no pedido e de novo na geração em segundo plano. Em ambiente de demonstração, o
`LEIAME.md`, o `metadados.json` e o `CITATION.cff` dizem que árvores, ocorrências e detecções são
**sintéticas**.

## Abrir em Python (geopandas)

O exemplo abaixo reproduz o indicador "árvores cadastradas por 1.000 habitantes" a partir das camadas do
pacote e o confere com a coluna que o iTree exporta. Foi **executado de verdade**, contra um pacote gerado
pelo teste `test_exemplo_da_documentacao_reproduz_o_indicador_por_mil_habitantes` do backend (cinco
bairros sintéticos; com `ITREE_PACOTE_EXEMPLO=pacote.zip` o teste grava o ZIP gerado), com geopandas 1.2.0
e pandas 3.1.1.

```python
import geopandas as gpd

gpkg = "itree-pesquisa-20261128-c5b6eae8/itree.gpkg"
arvores, bairros = (gpd.read_file(gpkg, layer=c) for c in ("arvores", "bairros"))
bairros["arvores_pacote"] = bairros["id"].map(arvores["bairro_id"].value_counts()).fillna(0).astype(int)
bairros["por_mil"] = (1000 * bairros["arvores_pacote"] / bairros["populacao_censo"]).round(2)
print(bairros[["nome", "populacao_censo", "arvores_pacote", "por_mil", "arvores_por_mil_habitantes"]].to_string(index=False))
assert (bairros["por_mil"] == bairros["arvores_por_mil_habitantes"]).all()
print("conferido:", len(bairros), "bairros | CRS:", bairros.crs.to_string())
```

Saída:

```text
    nome  populacao_censo  arvores_pacote  por_mil  arvores_por_mil_habitantes
Bairro A           1000.0               3     3.00                        3.00
Bairro B           2000.0               1     0.50                        0.50
Bairro C           5200.0              11     2.12                        2.12
Bairro D            800.0               2     2.50                        2.50
Bairro E          12000.0               9     0.75                        0.75
conferido: 5 bairros | CRS: EPSG:4326
```

O pacote traz a população do Censo no próprio bairro (`populacao_censo`), então a conta se refaz sem
nenhuma outra fonte. Confira também o hash dos arquivos (o pacote é reprodutível: mesma versão do iTree e
mesmas datas de ingestão dão os mesmos números):

```python
import hashlib, json, pathlib

pasta = pathlib.Path("itree-pesquisa-20261128-c5b6eae8")
meta = json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))
ruins = [a["nome"] for a in meta["arquivos"] if hashlib.sha256((pasta / a["nome"]).read_bytes()).hexdigest() != a["sha256"]]
print("versão do iTree:", meta["versao_itree"], "| gerado em:", meta["gerado_em"], "| sintético:", meta["sintetico"])
print("arquivos com hash diferente:", ruins or "nenhum")
```

```text
versão do iTree: ba884257ee5159210ea231fa951628963d9de3c3 | gerado em: 2026-11-28T23:03:24Z | sintético: True
arquivos com hash diferente: nenhum
```

Sem SIG, os CSV bastam. O dicionário diz o tipo e a unidade de cada coluna:

```python
import pandas as pd

pasta = "itree-pesquisa-20261128-c5b6eae8"
dicionario = pd.read_csv(f"{pasta}/dicionario.csv")
print(dicionario[dicionario.camada == "bairros"][["coluna", "tipo", "unidade"]].head(8).to_string(index=False))
arvores = pd.read_csv(f"{pasta}/arvores.csv", parse_dates=["cadastrada_em"])
print(arvores[["codigo", "especie_cientifico", "bairro", "confirmada", "longitude", "latitude"]].head())
```

```text
                   coluna     tipo unidade
                       id    texto     NaN
                   codigo    texto     NaN
                     nome    texto     NaN
                 regional    texto     NaN
                 area_km2  decimal     km²
bairro_inteiro_no_recorte booleano     NaN
            arvores_total  inteiro     NaN
      arvores_confirmadas  inteiro     NaN
       codigo especie_cientifico    bairro  confirmada  longitude  latitude
0  ARV-000001  Licania tomentosa  Bairro A        True -38.555000 -3.755000
1  ARV-000002                NaN  Bairro A       False -38.557000 -3.755000
2  ARV-000003                NaN  Bairro A        True -38.559000 -3.755000
3  ARV-000004                NaN  Bairro B        True -38.535000 -3.755000
4  ARV-000007  Licania tomentosa  Bairro C        True -38.516409 -3.757793
```

## Abrir em R (sf)

O mesmo cálculo com o pacote `sf`. **Este exemplo não foi executado aqui** (o ambiente de verificação não
tem R); ele segue a API do `st_read` e usa os mesmos nomes de camada e de coluna do exemplo em Python.

```r
library(sf)
gpkg <- "itree-pesquisa-20261128-c5b6eae8/itree.gpkg"
arvores <- st_read(gpkg, layer = "arvores", quiet = TRUE)
bairros <- st_read(gpkg, layer = "bairros", quiet = TRUE)
bairros$arvores_pacote <- as.integer(table(factor(arvores$bairro_id, levels = bairros$id)))
bairros$por_mil <- round(1000 * bairros$arvores_pacote / bairros$populacao_censo, 2)
print(st_drop_geometry(bairros)[, c("nome", "populacao_censo", "arvores_pacote", "por_mil", "arvores_por_mil_habitantes")])
stopifnot(all(bairros$por_mil == bairros$arvores_por_mil_habitantes, na.rm = TRUE))
```

## Abrir no QGIS

Camada, Adicionar camada, Adicionar camada vetorial, e escolha `itree.gpkg`. As camadas (`arvores`,
`bairros`, `areas_verdes` e as opcionais) aparecem na lista, todas em EPSG:4326. O `dicionario.csv`
explica cada coluna da tabela de atributos.

## Como citar

1. Cite o **pacote**: o `CITATION.cff` traz o título, a data e a versão (o commit do iTree). Ferramentas
   como o `cffconvert` e o Zenodo leem o arquivo.
2. Cite **cada fonte** usada nas análises: o `fontes.csv` traz a citação pronta na coluna
   `como_citar`. A licença que o iTree guarda é repetida sem alteração. Onde a fonte não declarou
   licença, o pacote diz "Não declarada" (nunca presume uma); confirme os termos antes de republicar.
3. Dados de um ambiente de demonstração são sintéticos: **não** os cite nem publique como reais.

## Limites conhecidos

- O inventário é parcial. Onde o cadastro ainda não chegou, `arvores_por_mil_habitantes` baixo indica
  falta de cadastro, não falta de árvores; o indicador é complementar e provisório, não um índice oficial.
- O GeoPackage é escrito pelo iTree em SQLite puro (sem GDAL), com as tabelas obrigatórias do padrão e sem
  índice espacial: abre no QGIS, no geopandas e no `ogrinfo`; quem precisar de índice espacial o cria no
  programa que abrir o arquivo.
- O texto que começaria por `=`, `+`, `-` ou `@` recebe um apóstrofo inicial nos CSV (proteção contra fórmula
  em planilha); o GeoPackage guarda o original.
- A estimativa de tamanho na tela é aproximada; o tamanho real aparece no histórico.
- Os pacotes expiram e são apagados do armazenamento (tarefa diária); gere de novo se precisar.
