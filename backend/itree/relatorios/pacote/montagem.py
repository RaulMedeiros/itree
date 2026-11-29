"""Montagem do pacote de dados para pesquisa: arquivos, hashes, metadados e o ZIP.

``montar`` escreve tudo numa pasta (GeoPackage, um CSV por camada, dicionário, fontes, LEIAME,
CITATION.cff e metadados.json) e devolve o resumo; ``executar`` guarda o ZIP no armazenamento e
atualiza o ``PacotePesquisa``. As camadas são lidas em fluxo, uma única vez, e vão ao mesmo
tempo para o GeoPackage e para o CSV.
"""

import csv
import hashlib
import json
import logging
import subprocess
import zipfile
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from itree.contas.models import Usuario
from itree.core import armazenamento
from itree.indicadores import contagem as cont
from itree.relatorios.models import EstadoPacote, Exportacao, PacotePesquisa
from itree.relatorios.views import _texto_seguro_csv

from . import fontes as fnt
from .camadas import CAMADAS, PADRAO, Camada, Contexto
from .gpkg import GeoPackage
from .recorte import Recorte, resolver

logger = logging.getLogger(__name__)

FORMATO = 1
CAMPOS_DICIONARIO = ["camada", "coluna", "tipo", "unidade", "descricao", "fonte", "metodo"]
CAMPOS_FONTES = [
    "id_fonte",
    "camadas",
    "fonte",
    "url",
    "licenca_ou_termos",
    "data_referencia",
    "data_ingestao",
    "versao",
    "como_citar",
]
AVISO_SINTETICO = (
    "DADOS SINTÉTICOS DE DEMONSTRAÇÃO: neste ambiente as árvores, as ocorrências e as detecções "
    "são geradas para demonstração e NÃO representam a realidade. Não cite nem publique como "
    "dado real."
)
SISTEMA_DE_REFERENCIA = "EPSG:4326 (WGS 84)"


@lru_cache(maxsize=1)
def versao_itree() -> str:
    """Commit do iTree: ``ITREE_COMMIT`` ou ``git rev-parse HEAD``; ``desconhecida`` sem os dois."""
    if settings.ITREE_COMMIT:
        return settings.ITREE_COMMIT
    try:
        saida = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            cwd=settings.BASE_DIR,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return saida.stdout.strip() or "desconhecida"
    except (OSError, subprocess.SubprocessError):
        return "desconhecida"


def sintetico() -> bool:
    return settings.AMBIENTE == "demonstracao"


def ordenar_camadas(ids: list[str]) -> list[str]:
    return [i for i in CAMADAS if i in ids]


# --- Estimativa ---------------------------------------------------------------


def estimar(ctx: Contexto, ids: list[str] | None = None) -> list[dict]:
    """Linhas e tamanho aproximado do ZIP de cada camada, para a tela escolher antes de gerar."""
    saida = []
    for id_ in ids or list(CAMADAS):
        camada = CAMADAS[id_](ctx)
        linhas = camada.contar()
        saida.append(
            {
                "id": id_,
                "titulo": camada.titulo,
                "descricao": camada.descricao,
                "linhas": linhas,
                "bytes_estimados": linhas * camada.bytes_por_linha,
                "padrao": id_ in PADRAO,
                "permitida": ctx.usuario.tem_permissao(camada.permissao),
            }
        )
    return saida


# --- Escrita dos arquivos -----------------------------------------------------


def _iso(valor: datetime) -> str:
    if valor.tzinfo is not None:
        valor = valor.astimezone(UTC)
    return valor.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"


def _celula(valor, tipo: str):
    """Valor de uma célula de CSV: vazio para ausente, ``true``/``false``, datas em ISO 8601."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, datetime):
        return _iso(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, float):
        return repr(valor)
    if isinstance(valor, Decimal):
        return format(valor, "f")
    return _texto_seguro_csv(valor)


def _hash_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _escrever_csv(caminho: Path, campos: list[str], linhas) -> None:
    with caminho.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(campos)
        for linha in linhas:
            escritor.writerow(linha)


def _camada_para_arquivos(camada: Camada, gpkg: GeoPackage, pasta: Path) -> int:
    """Lê a camada uma vez e grava no GeoPackage e no CSV (sem geometria) ao mesmo tempo."""
    colunas = camada.colunas()
    nomes = [c.nome for c in colunas]
    tipos = {c.nome: c.tipo for c in colunas}
    with (pasta / f"{camada.id}.csv").open("w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(nomes)

        def fluxo() -> Iterator[dict]:
            for linha in camada.linhas():
                escritor.writerow([_celula(linha.get(n), tipos[n]) for n in nomes])
                yield linha

        extensao = camada.extensao()
        return gpkg.camada(
            camada.id,
            [(c.nome, c.tipo) for c in colunas],
            camada.geometria,
            fluxo(),
            descricao=camada.descricao,
            extensao=tuple(extensao) if extensao else None,
        )


def _dicionario(camadas: list[Camada], pasta: Path) -> int:
    linhas = []
    for camada in camadas:
        for c in camada.colunas():
            linhas.append([camada.id, c.nome, c.tipo, c.unidade, c.descricao, c.fonte, c.metodo])
        linhas.append(
            [
                camada.id,
                "geom",
                "geometria",
                "",
                f"Geometria {camada.geometria} em {SISTEMA_DE_REFERENCIA}. Só existe na camada do "
                "itree.gpkg; nos CSV, use `longitude` e `latitude`.",
                "",
                "",
            ]
        )
    _escrever_csv(pasta / "dicionario.csv", CAMPOS_DICIONARIO, linhas)
    return len(linhas)


def _fontes_csv(fontes: list[dict], pasta: Path) -> None:
    linhas = []
    for item in fontes:
        f: fnt.Fonte = item["fonte"]
        linhas.append(
            [
                item["id"],
                ";".join(item["camadas"]),
                _texto_seguro_csv(f.fonte),
                f.url,
                _texto_seguro_csv(f.licenca_texto),
                f.data_referencia.isoformat() if f.data_referencia else "",
                f.ingerido_em.date().isoformat() if f.ingerido_em else "",
                f.versao,
                _texto_seguro_csv(f.como_citar()),
            ]
        )
    _escrever_csv(pasta / "fontes.csv", CAMPOS_FONTES, linhas)


def _yaml(texto: str) -> str:
    """Texto entre aspas duplas (JSON é YAML válido)."""
    return json.dumps(texto, ensure_ascii=False)


def _citation_cff(contexto: dict, fontes: list[dict], pasta: Path) -> None:
    titulo = f"iTree: pacote de dados para pesquisa ({contexto['recorte']['descricao']})"
    if contexto["sintetico"]:
        titulo = "[DADOS SINTÉTICOS DE DEMONSTRAÇÃO] " + titulo
    linhas = [
        "cff-version: 1.2.0",
        "message: "
        + _yaml(
            "Se você usar estes dados, cite este pacote e as fontes listadas em references "
            "(detalhes em fontes.csv)." + (" " + AVISO_SINTETICO if contexto["sintetico"] else "")
        ),
        "type: dataset",
        f"title: {_yaml(titulo)}",
        f"version: {_yaml(contexto['versao_itree'])}",
        f"date-released: {contexto['gerado_em'][:10]}",
        "authors:",
        '  - name: "iTree, plataforma de gestão e pesquisa da arborização urbana de Fortaleza"',
        "abstract: "
        + _yaml(
            "Dados da arborização urbana extraídos do iTree: árvores, bairros com indicadores e "
            "áreas verdes, com dicionário, fontes e metadados para reprodução. Contagem: "
            + cont.ROTULOS[contexto["contagem"]]
            + "."
        ),
        "keywords:",
        "  - arborização urbana",
        "  - Fortaleza",
        "  - inventário de árvores",
        "references:",
    ]
    for item in fontes:
        f: fnt.Fonte = item["fonte"]
        linhas += [
            "  - type: data",
            f"    title: {_yaml(f.fonte)}",
            "    authors:",
            f"      - name: {_yaml(f.fonte)}",
        ]
        if f.url:
            linhas.append(f"    url: {_yaml(f.url)}")
        if f.data_referencia:
            linhas.append(f"    year: {f.data_referencia.year}")
        if f.ingerido_em:
            linhas.append(f"    date-accessed: {f.ingerido_em.date().isoformat()}")
        if f.versao:
            linhas.append(f"    version: {_yaml(f.versao)}")
        linhas.append(f"    notes: {_yaml('Licença ou termos: ' + f.licenca_texto)}")
    (pasta / "CITATION.cff").write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _leiame(contexto: dict, camadas: list[Camada], linhas: dict, fontes: list[dict], pasta: Path):
    r = contexto["recorte"]
    texto = [
        "# Pacote de dados para pesquisa do iTree",
        "",
    ]
    if contexto["sintetico"]:
        texto += [f"> **{AVISO_SINTETICO}**", ""]
    texto += [
        f"- **Gerado em:** {contexto['gerado_em']}",
        f"- **Versão do iTree:** {contexto['versao_itree']}",
        f"- **Recorte:** {r['descricao']}",
        f"- **Contagem de árvores:** {cont.ROTULOS[contexto['contagem']]}",
        f"- **Sistema de referência:** {SISTEMA_DE_REFERENCIA}",
        "",
        "## O que há no pacote",
        "",
        "| Arquivo | Conteúdo |",
        "| --- | --- |",
        "| `itree.gpkg` | GeoPackage com uma camada por tabela, em EPSG:4326. |",
    ]
    for c in camadas:
        n = linhas[c.id]
        quantidade = f"{n:,} {'linha' if n == 1 else 'linhas'}".replace(",", ".")
        geometria = (
            "pontos, com `longitude` e `latitude`"
            if c.geometria == "POINT"
            else "`longitude` e `latitude` de um ponto dentro do polígono"
        )
        texto.append(f"| `{c.id}.csv` | {c.titulo}: {quantidade}, sem geometria; {geometria}. |")
    texto += [
        "| `dicionario.csv` | Camada, coluna, tipo, unidade, descrição, fonte e método de cada "
        "coluna. |",
        "| `fontes.csv` | Cada fonte com órgão, licença ou termos, datas e como citar. |",
        "| `CITATION.cff` | Citação deste pacote e as fontes como referências. |",
        "| `metadados.json` | Versão, data, recorte, filtros, linhas por camada e SHA-256 de cada "
        "arquivo. |",
        "",
        "## Como ler",
        "",
        "Os CSV são UTF-8, separados por vírgula, com ponto decimal, datas em ISO 8601 (UTC) e "
        "booleanos `true`/`false`. Célula vazia é dado ausente. Texto que começaria por `=`, "
        "`+`, `-` ou `@` recebe um apóstrofo inicial nos CSV (proteção contra fórmula em "
        "planilha); o GeoPackage guarda o texto original. Exemplos em Python (geopandas) e em R "
        "(sf): `docs/pesquisa.md` do repositório do iTree.",
        "",
        "## O que o pacote NÃO traz",
        "",
        "- Dados pessoais: nomes, e-mails, telefones, autores de ocorrências e nomes de "
        "adotantes. Ocorrências e detecções saem sem texto livre.",
        "- Fotos: só a contagem (`n_fotos`).",
        "- Dados fora do escopo territorial de quem gerou o pacote.",
        "",
        "## Atenção ao interpretar",
        "",
        "- O inventário de árvores é parcial: onde o cadastro ainda não chegou, um valor baixo "
        "indica falta de cadastro, não falta de árvores.",
        "- `arvores_por_mil_habitantes` é um indicador complementar e provisório, não um índice "
        "oficial.",
        "- A árvore detectada automaticamente entra no inventário como não confirmada "
        "(`confirmada = false`) até a revisão humana; a contagem `confirmadas` as deixa de fora.",
        "- Nas camadas de bairros, os indicadores são do bairro inteiro. Veja "
        "`bairro_inteiro_no_recorte`.",
        '- Licença não declarada pela fonte aparece como "Não declarada": confirme os termos '
        "antes de republicar.",
        "",
        "## Como citar",
        "",
        f"iTree. Pacote de dados para pesquisa ({r['descricao']}). Gerado em "
        f"{contexto['gerado_em'][:10]}. Versão {contexto['versao_itree']}. Cite também as fontes "
        "abaixo (arquivo `CITATION.cff`).",
        "",
        "## Fontes",
        "",
    ]
    for item in fontes:
        f: fnt.Fonte = item["fonte"]
        texto.append(
            f"- **{item['id']}** ({', '.join(item['camadas'])}): {f.como_citar()} "
            f"Licença ou termos: {f.licenca_texto}."
        )
    texto += [
        "",
        "## Reprodutibilidade",
        "",
        "O `metadados.json` traz o SHA-256 de cada arquivo (`sha256sum -c` ou `hashlib` "
        "confere) e os parâmetros do pedido. Gerar de novo com os mesmos parâmetros depois de "
        "uma nova importação pode dar números diferentes: confira `versao_itree` e as datas "
        "de ingestão.",
        "",
    ]
    (pasta / "LEIAME.md").write_text("\n".join(texto), encoding="utf-8")


# --- Montagem -----------------------------------------------------------------

Progresso = Callable[[str, int, int, dict], None]


def montar(
    usuario: Usuario,
    recorte: Recorte,
    contagem: str,
    ids_camadas: list[str],
    pasta: Path,
    *,
    progresso: Progresso | None = None,
    agora: datetime | None = None,
) -> dict:
    """Escreve os arquivos do pacote em ``pasta`` e devolve ``{"metadados", "linhas"}``."""
    agora = agora or timezone.now()
    ctx = Contexto(usuario, recorte, contagem)
    camadas = [CAMADAS[i](ctx) for i in ordenar_camadas(ids_camadas)]
    pasta.mkdir(parents=True, exist_ok=True)
    linhas: dict[str, int] = {}
    fontes_por_camada: dict[str, list[fnt.Fonte]] = {}
    total = len(camadas)
    with GeoPackage(str(pasta / "itree.gpkg")) as gpkg:
        for n, camada in enumerate(camadas):
            if progresso:
                progresso(camada.titulo, n, total, linhas)
            linhas[camada.id] = _camada_para_arquivos(camada, gpkg, pasta)
            fontes_por_camada[camada.id] = camada.fontes()
    if progresso:
        progresso("Dicionário, fontes e metadados", total, total, linhas)
    fontes = fnt.reunir(fontes_por_camada)
    contexto = {
        "gerado_em": _iso(agora),
        "versao_itree": versao_itree(),
        "sintetico": sintetico(),
        "recorte": recorte.como_dict(),
        "contagem": contagem,
    }
    _dicionario(camadas, pasta)
    _fontes_csv(fontes, pasta)
    _citation_cff(contexto, fontes, pasta)
    _leiame(contexto, camadas, linhas, fontes, pasta)
    arquivos = sorted(p.name for p in pasta.iterdir())
    metadados = {
        "formato": FORMATO,
        "titulo": "iTree: pacote de dados para pesquisa",
        "gerado_em": contexto["gerado_em"],
        "versao_itree": contexto["versao_itree"],
        "ambiente": settings.AMBIENTE,
        "sintetico": contexto["sintetico"],
        "aviso": AVISO_SINTETICO if contexto["sintetico"] else "",
        "usuario_id": str(usuario.pk),
        "recorte": contexto["recorte"],
        "contagem": contagem,
        "camadas": [c.id for c in camadas],
        "filtros": {
            c.id: " ".join(x for x in (c.descricao, c.observacoes()) if x) for c in camadas
        },
        "sistema_de_referencia": SISTEMA_DE_REFERENCIA,
        "linhas_por_camada": linhas,
        "fontes": [
            {
                "id": i["id"],
                "camadas": i["camadas"],
                "fonte": i["fonte"].fonte,
                "url": i["fonte"].url,
                "licenca_ou_termos": i["fonte"].licenca_texto,
                "data_referencia": i["fonte"].data_referencia.isoformat()
                if i["fonte"].data_referencia
                else None,
                "data_ingestao": i["fonte"].ingerido_em.date().isoformat()
                if i["fonte"].ingerido_em
                else None,
            }
            for i in fontes
        ],
        "arquivos": [
            {
                "nome": nome,
                "bytes": (pasta / nome).stat().st_size,
                "sha256": _hash_arquivo(pasta / nome),
            }
            for nome in arquivos
        ],
    }
    (pasta / "metadados.json").write_text(
        json.dumps(metadados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {"metadados": metadados, "linhas": linhas}


def _zipar(pasta: Path, destino: Path, raiz: str) -> None:
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for arquivo in sorted(pasta.iterdir()):
            z.write(arquivo, f"{raiz}/{arquivo.name}")


def nome_do_arquivo(pacote: PacotePesquisa) -> str:
    return f"itree-pesquisa-{timezone.localdate():%Y%m%d}-{str(pacote.pk)[-8:]}.zip"


def executar(pacote: PacotePesquisa) -> PacotePesquisa:
    """Gera o pacote: monta os arquivos, guarda o ZIP no armazenamento e registra a exportação.

    Chamada na requisição (pacote pequeno) ou na tarefa Celery. Falha deixa o pacote como
    ``falhou``, com uma mensagem curta; o detalhe fica no log."""
    import tempfile

    if pacote.estado in (EstadoPacote.CONCLUIDO, EstadoPacote.EXPIRADO):
        return pacote
    pacote.estado = EstadoPacote.EM_ANDAMENTO
    pacote.iniciado_em = timezone.now()
    pacote.erro = ""
    pacote.camadas_total = len(pacote.camadas)
    pacote.save()

    def progresso(etapa: str, prontas: int, total: int, linhas: dict) -> None:
        pacote.etapa = etapa
        pacote.camadas_prontas = prontas
        pacote.linhas_por_camada = dict(linhas)
        pacote.save(
            update_fields=["etapa", "camadas_prontas", "linhas_por_camada", "atualizado_em"]
        )

    try:
        usuario = pacote.usuario
        recorte = resolver(usuario, pacote.recorte)
        with tempfile.TemporaryDirectory(prefix="itree-pacote-") as tmp:
            nome = nome_do_arquivo(pacote)
            raiz = nome.removesuffix(".zip")
            pasta = Path(tmp) / raiz
            resultado = montar(
                usuario, recorte, pacote.contagem, pacote.camadas, pasta, progresso=progresso
            )
            destino = Path(tmp) / nome
            _zipar(pasta, destino, raiz)
            chave = f"pacotes-pesquisa/{usuario.pk}/{pacote.pk}.zip"
            armazenamento.enviar_arquivo(str(destino), chave, "application/zip")
            pacote.tamanho_bytes = destino.stat().st_size
            pacote.sha256 = _hash_arquivo(destino)
        total = sum(resultado["linhas"].values())
        pacote.chave = chave
        pacote.nome_arquivo = nome
        pacote.linhas_por_camada = resultado["linhas"]
        pacote.camadas_prontas = pacote.camadas_total
        pacote.etapa = "Pronto"
        pacote.estado = EstadoPacote.CONCLUIDO
        pacote.concluido_em = timezone.now()
        pacote.expira_em = pacote.concluido_em + timedelta(
            days=settings.PACOTE_PESQUISA_VALIDADE_DIAS
        )
        pacote.save()
        Exportacao.objects.create(
            usuario=usuario,
            conjunto="pacote_pesquisa",
            formato="zip",
            filtros={
                "pacote_id": str(pacote.pk),
                "recorte": recorte.como_dict(),
                "contagem": pacote.contagem,
                "camadas": pacote.camadas,
                "linhas_por_camada": resultado["linhas"],
            },
            linhas=total,
        )
    except Exception:
        logger.exception("Falha ao gerar o pacote de pesquisa %s", pacote.pk)
        pacote.estado = EstadoPacote.FALHOU
        pacote.erro = "Não foi possível gerar o pacote. Tente de novo; se repetir, avise a equipe."
        pacote.etapa = ""
        pacote.save()
    return pacote
