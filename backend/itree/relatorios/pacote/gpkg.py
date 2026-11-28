"""Escritor mínimo de GeoPackage (OGC 12-128r18) em SQLite puro, sem GDAL.

Grava camadas de feições em EPSG:4326 com a geometria em WKB (o que o PostGIS entrega) e as
tabelas obrigatórias (``gpkg_spatial_ref_sys``, ``gpkg_contents``, ``gpkg_geometry_columns``).
O arquivo abre no QGIS, no geopandas (pyogrio) e no ``ogrinfo``. Escrever direto evita um
processo externo e carrega as camadas grandes em fluxo, sem montar tudo na memória.
"""

import sqlite3
import struct
from collections.abc import Iterable
from datetime import UTC, date, datetime

# "GPKG" em ASCII, na `application_id` do SQLite; versão 1.3.
APPLICATION_ID = 0x47504B47
USER_VERSION = 10300
SRID = 4326
TIPOS_SQL = {
    "texto": "TEXT",
    "inteiro": "INTEGER",
    "decimal": "REAL",
    "booleano": "BOOLEAN",
    "data": "DATE",
    "data_hora": "DATETIME",
}
# Cabeçalho da geometria: "GP", versão 0, flags (bit 0 = ordem little-endian; sem envelope).
_CABECALHO = b"GP" + bytes([0, 0b00000001]) + struct.pack("<i", SRID)


def _aspas(nome: str) -> str:
    return '"' + nome.replace('"', '""') + '"'


def _valor_sql(valor, tipo: str):
    if valor is None or valor == "":
        return None
    if tipo == "booleano":
        return 1 if valor else 0
    if tipo == "data_hora" and isinstance(valor, datetime):
        if valor.tzinfo is not None:
            valor = valor.astimezone(UTC).replace(tzinfo=None)
        return valor.isoformat(timespec="milliseconds") + "Z"
    if isinstance(valor, date):
        return valor.isoformat()
    if tipo == "decimal":
        return float(valor)
    return valor


class GeoPackage:
    """Arquivo GeoPackage em construção. Use como gerenciador de contexto."""

    def __init__(self, caminho: str):
        self.caminho = caminho
        self.con = sqlite3.connect(caminho)
        self.con.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        self.con.execute(f"PRAGMA user_version = {USER_VERSION}")
        self.con.executescript(
            """
            CREATE TABLE gpkg_spatial_ref_sys (
              srs_name TEXT NOT NULL, srs_id INTEGER NOT NULL PRIMARY KEY,
              organization TEXT NOT NULL, organization_coordsys_id INTEGER NOT NULL,
              definition TEXT NOT NULL, description TEXT);
            CREATE TABLE gpkg_contents (
              table_name TEXT NOT NULL PRIMARY KEY, data_type TEXT NOT NULL,
              identifier TEXT UNIQUE, description TEXT DEFAULT '',
              last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER,
              CONSTRAINT fk_gc_r_srs_id FOREIGN KEY (srs_id)
                REFERENCES gpkg_spatial_ref_sys(srs_id));
            CREATE TABLE gpkg_geometry_columns (
              table_name TEXT NOT NULL, column_name TEXT NOT NULL,
              geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL,
              z TINYINT NOT NULL, m TINYINT NOT NULL,
              CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name),
              CONSTRAINT fk_gc_tn FOREIGN KEY (table_name) REFERENCES gpkg_contents(table_name),
              CONSTRAINT fk_gc_srs FOREIGN KEY (srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id));
            """
        )
        wgs84 = (
            'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563,'
            'AUTHORITY["EPSG","7030"]],AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich",0,'
            'AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],'
            'AUTHORITY["EPSG","4326"]]'
        )
        self.con.executemany(
            "INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)",
            [
                ("Undefined cartesian SRS", -1, "NONE", -1, "undefined", "cartesian"),
                ("Undefined geographic SRS", 0, "NONE", 0, "undefined", "geographic"),
                ("WGS 84 geodetic", SRID, "EPSG", SRID, wgs84, "WGS 84"),
            ],
        )

    def __enter__(self) -> "GeoPackage":
        return self

    def __exit__(self, *erro) -> None:
        self.con.close()

    def camada(
        self,
        nome: str,
        colunas: list[tuple[str, str]],
        geometria: str,
        linhas: Iterable[dict],
        *,
        descricao: str = "",
        extensao: tuple[float, float, float, float] | None = None,
        lote: int = 2000,
    ) -> int:
        """Cria a tabela ``nome`` e grava as ``linhas`` (dicts com as colunas e ``_wkb``).

        ``colunas`` é [(nome, tipo)] com os tipos do pacote (texto, inteiro, decimal, booleano,
        data, data_hora). ``geometria`` é POINT, POLYGON ou MULTIPOLYGON. Devolve as linhas
        gravadas."""
        definicao = ", ".join(f"{_aspas(c)} {TIPOS_SQL[t]}" for c, t in colunas)
        self.con.execute(
            f"CREATE TABLE {_aspas(nome)} (fid INTEGER PRIMARY KEY AUTOINCREMENT, "
            f"geom {geometria}, {definicao})"
        )
        nomes = ["geom", *(c for c, _ in colunas)]
        sql = (
            f"INSERT INTO {_aspas(nome)} ({', '.join(_aspas(n) for n in nomes)}) "  # noqa: S608
            f"VALUES ({', '.join('?' * len(nomes))})"
        )
        tipos = [t for _, t in colunas]
        total = 0
        pendentes: list[tuple] = []
        for linha in linhas:
            wkb = linha.get("_wkb")
            pendentes.append(
                (
                    _CABECALHO + bytes(wkb) if wkb is not None else None,
                    *(
                        _valor_sql(linha.get(c), t)
                        for (c, _), t in zip(colunas, tipos, strict=True)
                    ),
                )
            )
            if len(pendentes) >= lote:
                self.con.executemany(sql, pendentes)
                total += len(pendentes)
                pendentes = []
        if pendentes:
            self.con.executemany(sql, pendentes)
            total += len(pendentes)
        minx, miny, maxx, maxy = extensao or (None, None, None, None)
        self.con.execute(
            "INSERT INTO gpkg_contents (table_name, data_type, identifier, description, "
            "min_x, min_y, max_x, max_y, srs_id) VALUES (?,?,?,?,?,?,?,?,?)",
            (nome, "features", nome, descricao, minx, miny, maxx, maxy, SRID),
        )
        self.con.execute(
            "INSERT INTO gpkg_geometry_columns VALUES (?,?,?,?,?,?)",
            (nome, "geom", geometria, SRID, 0, 0),
        )
        self.con.commit()
        return total
