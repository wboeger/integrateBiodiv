"""Enriquecimento de pacotes de rodada do portal (local -> .tar.gz).

Adiciona três recursos ao pacote da rodada sem alterar a compatibilidade com
rodadas antigas:
  1. colecoes_meta.json — metadados de cada coleção (nome, instituição, local,
     curador, contato, URL do IPT e dataset GBIF) extraídos de ingest_runs,
     destinatarios.csv, conformidade_dwc_colecoes.csv e EML dos IPTs (com cache).
  2. vouchers.parquet — até 15 espécimes-testemunho por recomendação CTFB-*
     com dados mínimos disponíveis no IPT (catalogNumber, typeStatus, município,
     localidade, ano, coletor, determinador, coordenadas).
  3. Colunas `familia`, `genero` e `numeros_catalogo` preenchidas em recs.parquet
     (para filtragem/encaminhamento por família e números de catálogo no .xlsx).
"""

from __future__ import annotations

import concurrent.futures
import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import duckdb

UUID_RE = re.compile(
    r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)


def _find_biodiv_db(repo_dir: Path) -> Path | None:
    cand = repo_dir / "dados" / "biodiversidade.duckdb"
    if cand.exists():
        return cand
    home_dir = Path.home() / "BiodivData"
    if home_dir.is_dir():
        dbs = sorted(home_dir.glob("biodiversidade_*.duckdb"), reverse=True)
        if dbs:
            return dbs[0]
    return None


def _find_ctfb_db(repo_dir: Path) -> Path | None:
    for cand in (
        repo_dir / "dados" / "ctfb" / "ctfb.duckdb",
        repo_dir.parent / "integrateBiodiv-rerun" / "dados" / "ctfb" / "ctfb.duckdb",
    ):
        if cand.exists():
            return cand
    return None


def _archive_to_resource_url(dwca_url: str) -> str:
    if not dwca_url:
        return ""
    return re.sub(r"/archive\.do(\?)", r"/resource\1", dwca_url)


def _archive_to_eml_url(dwca_url: str) -> str:
    if not dwca_url:
        return ""
    return re.sub(r"/archive\.do(\?)", r"/eml.do\1", dwca_url)


def _parse_eml_xml(xml_bytes: bytes) -> dict[str, str]:
    """Extrai título, organização, local e contato/curador de um EML do IPT."""
    out: dict[str, str] = {}
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out

    def _local(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    def _find_text(el: ET.Element, name: str) -> str:
        for ch in el.iter():
            if _local(ch.tag) == name and ch.text and ch.text.strip():
                return " ".join(ch.text.split())
        return ""

    dataset = None
    for el in root.iter():
        if _local(el.tag) == "dataset":
            dataset = el
            break
    if dataset is None:
        return out

    titulo = _find_text(dataset, "title")
    if titulo:
        out["titulo"] = titulo

    # Prioriza <contact>, depois <metadataProvider>, depois <creator>
    parties: list[ET.Element] = []
    for wanted in ("contact", "metadataProvider", "creator"):
        for ch in list(dataset):
            if _local(ch.tag) == wanted:
                parties.append(ch)

    for party in parties:
        given = _find_text(party, "givenName")
        sur = _find_text(party, "surName")
        nome = " ".join(p for p in (given, sur) if p).strip()
        org = _find_text(party, "organizationName")
        email = _find_text(party, "electronicMailAddress")
        city = _find_text(party, "city")
        admin = _find_text(party, "administrativeArea")
        country = _find_text(party, "country")
        local = ", ".join(p for p in (city, admin, country) if p)

        if nome and not out.get("curador"):
            out["curador"] = nome
        if org and not out.get("instituicao"):
            out["instituicao"] = org
        if email and not out.get("email"):
            out["email"] = email
        if local and not out.get("local"):
            out["local"] = local

    return out


def _fetch_eml_one(tag: str, dwca_url: str, timeout: float = 8.0) -> tuple[str, dict[str, str]]:
    eml_url = _archive_to_eml_url(dwca_url)
    if not eml_url or eml_url == dwca_url:
        return tag, {}
    try:
        req = Request(eml_url, headers={"User-Agent": "integrateBiodiv-portal/1.0"})
        with urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        return tag, _parse_eml_xml(data)
    except Exception:
        return tag, {}


def build_colecoes_meta(
    repo_dir: Path,
    recs_pq: Path,
    out_json: Path,
    *,
    buscar_eml: bool = True,
) -> dict[str, dict[str, Any]]:
    """Consolida metadados de todas as coleções referenciadas em recs.parquet."""
    meta: dict[str, dict[str, Any]] = {}

    # 1) Descobre tags de coleções efetivamente citadas no recs.parquet
    tags_no_recs: set[str] = set()
    if recs_pq.exists():
        con = duckdb.connect(":memory:")
        try:
            cols = {r[0] for r in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(recs_pq)]).fetchall()}
            if "destino" in cols and "tipo_destino" in cols:
                for (d,) in con.execute(
                    "SELECT DISTINCT destino FROM read_parquet(?) WHERE tipo_destino = 'colecao' AND destino IS NOT NULL",
                    [str(recs_pq)],
                ).fetchall():
                    if d and d.strip():
                        tags_no_recs.add(d.strip())
            if "colecoes" in cols:
                for (cs,) in con.execute(
                    "SELECT DISTINCT colecoes FROM read_parquet(?) WHERE colecoes IS NOT NULL",
                    [str(recs_pq)],
                ).fetchall():
                    for part in str(cs).split(";"):
                        p = part.strip()
                        if p:
                            tags_no_recs.add(p)
        finally:
            con.close()

    # 2) Carrega ingest_runs do DuckDB local
    biodiv_db = _find_biodiv_db(repo_dir)
    if biodiv_db is not None:
        try:
            con = duckdb.connect(str(biodiv_db), read_only=True)
            rows = con.execute(
                """
                SELECT source,
                       arg_max(dwcaTitle, startedAt) AS titulo,
                       arg_max(dwcaUrl, startedAt) AS url_dwca,
                       arg_max(dwcaPackageId, startedAt) AS pkg_id,
                       arg_max(dwcaPubDate, startedAt) AS pub_date,
                       arg_max(recordsInserted, startedAt) AS n_reg
                FROM ingest_runs
                WHERE source IS NOT NULL AND status = 'success'
                GROUP BY source
                """
            ).fetchall()
            con.close()
            for src, titulo, url_dwca, pkg_id, pub_date, n_reg in rows:
                tag = (src or "").strip()
                if not tag or (tags_no_recs and tag not in tags_no_recs):
                    continue
                entry = meta.setdefault(tag, {"tag_ipt": tag})
                if titulo:
                    entry["titulo"] = str(titulo).strip()
                if url_dwca:
                    entry["url_dwca"] = str(url_dwca).strip()
                    entry["url_ipt"] = _archive_to_resource_url(str(url_dwca).strip())
                if pkg_id:
                    m = UUID_RE.search(str(pkg_id))
                    if m:
                        entry["url_gbif"] = f"https://www.gbif.org/dataset/{m.group(1)}"
                if pub_date:
                    entry["data_publicacao"] = str(pub_date).strip()
                if n_reg is not None:
                    entry["n_registros"] = int(n_reg)
        except Exception:
            pass

    # 3) Complementa com conformidade_dwc_colecoes.csv (URLs)
    conf_csv = repo_dir / "output" / "tabelas" / "conformidade_dwc_colecoes.csv"
    if conf_csv.exists():
        with open(conf_csv, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                tag = (row.get("colecao") or "").strip()
                if not tag or (tags_no_recs and tag not in tags_no_recs):
                    continue
                entry = meta.setdefault(tag, {"tag_ipt": tag})
                url = (row.get("url") or "").strip()
                if url and not entry.get("url_dwca"):
                    entry["url_dwca"] = url
                    entry["url_ipt"] = _archive_to_resource_url(url)

    # 4) Complementa institutionCode / collectionCode / datasetName de universo.parquet
    univ_pq = repo_dir / "dados" / "intermediarios" / "universo.parquet"
    if univ_pq.exists():
        try:
            con = duckdb.connect(":memory:")
            rows = con.execute(
                """
                SELECT colecao,
                       mode(institutionCode) FILTER (WHERE trim(coalesce(institutionCode, '')) != '') AS inst_code,
                       mode(collectionCode) FILTER (WHERE trim(coalesce(collectionCode, '')) != '') AS col_code,
                       mode(datasetName) FILTER (WHERE trim(coalesce(datasetName, '')) != '') AS ds_name
                FROM read_parquet(?)
                GROUP BY colecao
                """,
                [str(univ_pq)],
            ).fetchall()
            con.close()
            for tag, ic, cc, dn in rows:
                t = (tag or "").strip()
                if not t or (tags_no_recs and t not in tags_no_recs):
                    continue
                entry = meta.setdefault(t, {"tag_ipt": t})
                if ic and not entry.get("institutionCode"):
                    entry["institutionCode"] = str(ic).strip()
                if cc and not entry.get("collectionCode"):
                    entry["collectionCode"] = str(cc).strip()
                if dn and not entry.get("titulo"):
                    entry["titulo"] = str(dn).strip()
        except Exception:
            pass

    # 5) Enriquecimento via EML (com cache local em dados/intermediarios/cache_eml_colecoes.json)
    cache_path = repo_dir / "dados" / "intermediarios" / "cache_eml_colecoes.json"
    eml_cache: dict[str, dict[str, str]] = {}
    if cache_path.exists():
        try:
            eml_cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            eml_cache = {}

    if buscar_eml:
        to_fetch = [
            (tag, m["url_dwca"])
            for tag, m in meta.items()
            if m.get("url_dwca") and tag not in eml_cache
        ]
        if to_fetch:
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                futs = [ex.submit(_fetch_eml_one, tag, url) for tag, url in to_fetch]
                for f in concurrent.futures.as_completed(futs):
                    tag, parsed = f.result()
                    if parsed:
                        eml_cache[tag] = parsed
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(
                    json.dumps(eml_cache, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception:
                pass

    for tag, parsed in eml_cache.items():
        if tag in meta and isinstance(parsed, dict):
            for k, v in parsed.items():
                if v and not meta[tag].get(k):
                    meta[tag][k] = v

    # 6) Sobrepõe curador / email / gbif_key de destinatarios.csv (curado manualmente)
    dest_csv = repo_dir / "dados" / "sistema" / "destinatarios.csv"
    if dest_csv.exists():
        with open(dest_csv, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                tag = (row.get("tag_ipt") or "").strip()
                if not tag or (tags_no_recs and tag not in tags_no_recs):
                    continue
                entry = meta.setdefault(tag, {"tag_ipt": tag})
                if (row.get("colecao") or "").strip() and not entry.get("titulo"):
                    entry["titulo"] = row["colecao"].strip()
                if (row.get("papel") or "").strip() == "curador":
                    if (row.get("nome") or "").strip():
                        entry["curador"] = row["nome"].strip()
                    if (row.get("email") or "").strip():
                        entry["email"] = row["email"].strip()
                gkey = (row.get("gbif_key") or "").strip()
                if gkey and not entry.get("url_gbif"):
                    entry["url_gbif"] = f"https://www.gbif.org/dataset/{gkey}"

    out_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def enrich_recs_and_build_vouchers(
    repo_dir: Path,
    recs_pq: Path,
    out_vouchers_pq: Path,
    *,
    max_vouchers_por_item: int = 15,
) -> dict[str, int]:
    """Completa `familia`, `genero` e `numeros_catalogo` em recs.parquet e gera vouchers.parquet."""
    if not recs_pq.exists():
        return {"n_vouchers": 0, "n_chaves_com_catalogo": 0}

    univ_pq = repo_dir / "dados" / "intermediarios" / "universo.parquet"
    reg_pq = repo_dir / "dados" / "intermediarios" / "registros.parquet"
    ctfb_db = _find_ctfb_db(repo_dir)
    biodiv_db = _find_biodiv_db(repo_dir)

    con = duckdb.connect(":memory:")
    try:
        cols = {
            r[0]
            for r in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)", [str(recs_pq)]
            ).fetchall()
        }
        con.execute("CREATE TEMP TABLE recs AS SELECT * FROM read_parquet(?)", [str(recs_pq)])

        # Garante colunas familia, genero, numeros_catalogo
        for c in ("familia", "genero", "numeros_catalogo"):
            if c not in cols:
                con.execute(f'ALTER TABLE recs ADD COLUMN "{c}" VARCHAR')

        # 1) Preenche genero a partir de taxon / nome_ctfb / nome_publicado
        con.execute(
            """
            UPDATE recs
            SET genero = split_part(trim(coalesce(taxon, nome_ctfb, nome_publicado)), ' ', 1)
            WHERE trim(coalesce(genero, '')) = ''
              AND codigo != 'CTFB-05'
              AND trim(coalesce(taxon, nome_ctfb, nome_publicado, '')) != ''
            """
        )

        # 2) Preenche familia via CTFB (se disponível) e depois via universo.parquet por gênero
        if ctfb_db is not None:
            try:
                con.execute(f"ATTACH '{ctfb_db}' AS ctfb_ro (READ_ONLY)")
                con.execute(
                    """
                    CREATE TEMP TABLE gen_fam_ctfb AS
                    SELECT trim(genus) AS genero,
                           mode(family) FILTER (WHERE trim(coalesce(family, '')) != '') AS familia
                    FROM ctfb_ro.taxon
                    WHERE trim(coalesce(genus, '')) != ''
                    GROUP BY 1
                    """
                )
                con.execute(
                    """
                    UPDATE recs
                    SET familia = g.familia
                    FROM gen_fam_ctfb g
                    WHERE trim(coalesce(recs.familia, '')) = ''
                      AND trim(coalesce(recs.genero, '')) = g.genero
                      AND g.familia IS NOT NULL
                    """
                )
                con.execute("DETACH ctfb_ro")
            except Exception:
                pass

        if univ_pq.exists():
            con.execute(
                """
                CREATE TEMP TABLE gen_fam_univ AS
                SELECT trim(genus) AS genero,
                       mode(family) FILTER (WHERE trim(coalesce(family, '')) != '') AS familia
                FROM read_parquet(?)
                WHERE trim(coalesce(genus, '')) != ''
                GROUP BY 1
                """,
                [str(univ_pq)],
            )
            con.execute(
                """
                UPDATE recs
                SET familia = g.familia
                FROM gen_fam_univ g
                WHERE trim(coalesce(recs.familia, '')) = ''
                  AND trim(coalesce(recs.genero, '')) = g.genero
                  AND g.familia IS NOT NULL
                """
            )

        # Para CTFB-05, o próprio campo taxon é a família
        con.execute(
            """
            UPDATE recs
            SET familia = taxon
            WHERE codigo = 'CTFB-05' AND trim(coalesce(familia, '')) = '' AND taxon IS NOT NULL
            """
        )

        # 3) Gera vouchers.parquet para recomendações CTFB-01..04
        n_vouchers = 0
        n_chaves_cat = 0
        if univ_pq.exists() and reg_pq.exists():
            # Base de ocorrências do universo unidas com registros (nome_validado, uf, categoria_taxonomica)
            con.execute(
                """
                CREATE TEMP TABLE occ_base AS
                SELECT r.colecao,
                       r.occurrenceID,
                       r.categoria_taxonomica,
                       r.nome_validado,
                       r.uf,
                       r.lat,
                       r.lon,
                       trim(u.institutionCode) AS institutionCode,
                       trim(u.collectionCode) AS collectionCode,
                       trim(u.scientificName) AS scientificName,
                       trim(u.genus) || ' ' || lower(trim(u.specificEpithet)) AS nome_canonico,
                       trim(u.stateProvince) AS stateProvince,
                       trim(u.municipality) AS municipality,
                       CAST(u.year AS VARCHAR) AS year
                FROM read_parquet(?) r
                JOIN read_parquet(?) u
                  ON r.occurrenceID = u.occurrenceID AND r.colecao = u.colecao
                """,
                [str(reg_pq), str(univ_pq)],
            )

            # Enriquece com catalogNumber, locality, recordedBy, identifiedBy, dateIdentified, eventDate, typeStatus do DuckDB
            if biodiv_db is not None:
                try:
                    con.execute(f"ATTACH '{biodiv_db}' AS bd_ro (READ_ONLY)")
                    occ_cols = {
                        r[0]
                        for r in con.execute("DESCRIBE bd_ro.occurrence").fetchall()
                    }
                    sel_extra = []
                    for cname in (
                        "catalogNumber",
                        "locality",
                        "eventDate",
                        "recordedBy",
                        "identifiedBy",
                        "dateIdentified",
                        "typeStatus",
                    ):
                        if cname in occ_cols:
                            sel_extra.append(f'any_value(o."{cname}") AS "{cname}"')
                        else:
                            sel_extra.append(f'CAST(NULL AS VARCHAR) AS "{cname}"')
                    con.execute(
                        f"""
                        CREATE TEMP TABLE occ_rich AS
                        SELECT ob.*, {", ".join(sel_extra)}
                        FROM occ_base ob
                        LEFT JOIN (
                            SELECT ir.source AS colecao,
                                   o.occurrenceID,
                                   {", ".join(f'o."{c}"' for c in ("catalogNumber", "locality", "eventDate", "recordedBy", "identifiedBy", "dateIdentified", "typeStatus") if c in occ_cols)}
                            FROM bd_ro.occurrence o
                            JOIN bd_ro.ingest_runs ir ON ir.id = o.ingestRunId
                        ) o
                          ON o.colecao = ob.colecao AND o.occurrenceID = ob.occurrenceID
                        GROUP BY ob.colecao, ob.occurrenceID, ob.categoria_taxonomica, ob.nome_validado,
                                 ob.uf, ob.lat, ob.lon, ob.institutionCode, ob.collectionCode,
                                 ob.scientificName, ob.nome_canonico, ob.stateProvince, ob.municipality, ob.year
                        """
                    )
                    con.execute("DETACH bd_ro")
                except Exception:
                    con.execute(
                        """
                        CREATE TEMP TABLE occ_rich AS
                        SELECT *,
                               CAST(NULL AS VARCHAR) AS catalogNumber,
                               CAST(NULL AS VARCHAR) AS locality,
                               CAST(NULL AS VARCHAR) AS eventDate,
                               CAST(NULL AS VARCHAR) AS recordedBy,
                               CAST(NULL AS VARCHAR) AS identifiedBy,
                               CAST(NULL AS VARCHAR) AS dateIdentified,
                               CAST(NULL AS VARCHAR) AS typeStatus
                        FROM occ_base
                        """
                    )
            else:
                con.execute(
                    """
                    CREATE TEMP TABLE occ_rich AS
                    SELECT *,
                           CAST(NULL AS VARCHAR) AS catalogNumber,
                           CAST(NULL AS VARCHAR) AS locality,
                           CAST(NULL AS VARCHAR) AS eventDate,
                           CAST(NULL AS VARCHAR) AS recordedBy,
                           CAST(NULL AS VARCHAR) AS identifiedBy,
                           CAST(NULL AS VARCHAR) AS dateIdentified,
                           CAST(NULL AS VARCHAR) AS typeStatus
                    FROM occ_base
                    """
                )

            # Casa recomendações CTFB-01, CTFB-02, CTFB-03, CTFB-04 com occ_rich
            con.execute(
                f"""
                CREATE TEMP TABLE vouchers_raw AS
                -- CTFB-01: nomes ausentes do CTFB (match por nome_canonico)
                SELECT rc.chave, o.colecao, o.institutionCode, o.collectionCode,
                       o.catalogNumber, o.occurrenceID, o.scientificName, o.typeStatus,
                       o.stateProvince, o.municipality, o.locality, o.uf, o.lat, o.lon,
                       o.year, o.eventDate, o.recordedBy, o.identifiedBy, o.dateIdentified
                FROM recs rc
                JOIN occ_rich o
                  ON rc.codigo = 'CTFB-01'
                 AND o.categoria_taxonomica = 'ausente_ctfb'
                 AND lower(trim(coalesce(rc.taxon, ''))) = lower(trim(coalesce(o.nome_canonico, '')))

                UNION ALL

                -- CTFB-02 e CTFB-03: ampliação/ausência de UF (match por nome_validado + uf)
                SELECT rc.chave, o.colecao, o.institutionCode, o.collectionCode,
                       o.catalogNumber, o.occurrenceID, o.scientificName, o.typeStatus,
                       o.stateProvince, o.municipality, o.locality, o.uf, o.lat, o.lon,
                       o.year, o.eventDate, o.recordedBy, o.identifiedBy, o.dateIdentified
                FROM recs rc
                JOIN occ_rich o
                  ON rc.codigo IN ('CTFB-02', 'CTFB-03')
                 AND lower(trim(coalesce(rc.taxon, ''))) = lower(trim(coalesce(o.nome_validado, '')))
                 AND upper(trim(coalesce(rc.uf, ''))) = upper(trim(coalesce(o.uf, '')))

                UNION ALL

                -- CTFB-04: sinonímia pouco adotada (match por nome_validado em registros sinônimo)
                SELECT rc.chave, o.colecao, o.institutionCode, o.collectionCode,
                       o.catalogNumber, o.occurrenceID, o.scientificName, o.typeStatus,
                       o.stateProvince, o.municipality, o.locality, o.uf, o.lat, o.lon,
                       o.year, o.eventDate, o.recordedBy, o.identifiedBy, o.dateIdentified
                FROM recs rc
                JOIN occ_rich o
                  ON rc.codigo = 'CTFB-04'
                 AND o.categoria_taxonomica = 'sinonimo'
                 AND lower(trim(coalesce(rc.taxon, ''))) = lower(trim(coalesce(o.nome_validado, '')))
                """
            )

            # Prioriza: 1) typeStatus preenchido; 2) diversidade de coleções (round-robin); 3) catalogNumber + localidade
            con.execute(
                f"""
                CREATE TEMP TABLE vouchers_sel AS
                WITH scored AS (
                    SELECT *,
                           CASE WHEN trim(coalesce(typeStatus, '')) != '' THEN 0 ELSE 1 END AS _p_tipo,
                           CASE WHEN trim(coalesce(catalogNumber, '')) != '' THEN 0 ELSE 1 END AS _p_cat,
                           CASE WHEN trim(coalesce(locality, '')) != '' OR trim(coalesce(municipality, '')) != '' THEN 0 ELSE 1 END AS _p_loc,
                           ROW_NUMBER() OVER (
                               PARTITION BY chave, colecao
                               ORDER BY
                                   CASE WHEN trim(coalesce(typeStatus, '')) != '' THEN 0 ELSE 1 END,
                                   CASE WHEN trim(coalesce(catalogNumber, '')) != '' THEN 0 ELSE 1 END,
                                   CASE WHEN trim(coalesce(locality, '')) != '' THEN 0 ELSE 1 END,
                                   occurrenceID
                           ) AS _k_col
                    FROM vouchers_raw
                ),
                ranked AS (
                    SELECT *,
                           ROW_NUMBER() OVER (
                               PARTITION BY chave
                               ORDER BY _p_tipo, _k_col, _p_cat, _p_loc, colecao, occurrenceID
                           ) AS _rn
                    FROM scored
                )
                SELECT chave, colecao, institutionCode, collectionCode, catalogNumber,
                       occurrenceID, scientificName, typeStatus, stateProvince, municipality,
                       locality, uf, lat, lon, year, eventDate, recordedBy, identifiedBy, dateIdentified
                FROM ranked
                WHERE _rn <= {int(max_vouchers_por_item)}
                """
            )

            n_vouchers = int(con.execute("SELECT COUNT(*) FROM vouchers_sel").fetchone()[0])
            if n_vouchers > 0:
                con.execute(
                    "COPY vouchers_sel TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
                    [str(out_vouchers_pq)],
                )

                # Constrói resumo de números de catálogo por chave para recs.parquet e .xlsx
                con.execute(
                    """
                    CREATE TEMP TABLE cat_por_col AS
                    SELECT chave,
                           colecao,
                           string_agg(DISTINCT coalesce(nullif(trim(catalogNumber), ''), trim(occurrenceID)), ', ')
                             AS cats
                    FROM (
                        SELECT chave, colecao, catalogNumber, occurrenceID,
                               ROW_NUMBER() OVER (PARTITION BY chave, colecao ORDER BY occurrenceID) AS _rk
                        FROM vouchers_sel
                        WHERE trim(coalesce(catalogNumber, '')) != ''
                           OR trim(coalesce(occurrenceID, '')) != ''
                    ) t
                    WHERE _rk <= 4
                    GROUP BY chave, colecao
                    """
                )
                con.execute(
                    """
                    CREATE TEMP TABLE cat_resumo AS
                    SELECT chave,
                           string_agg(colecao || ': ' || cats, '; ' ORDER BY colecao) AS numeros_catalogo
                    FROM cat_por_col
                    GROUP BY chave
                    """
                )
                con.execute(
                    """
                    UPDATE recs
                    SET numeros_catalogo = c.numeros_catalogo
                    FROM cat_resumo c
                    WHERE recs.chave = c.chave
                    """
                )
                n_chaves_cat = int(con.execute("SELECT COUNT(*) FROM cat_resumo").fetchone()[0])

        # Para registros de coleção (COL-*), preenche numeros_catalogo com destino: catalogNumber se disponível
        con.execute(
            """
            UPDATE recs
            SET numeros_catalogo = destino || ': ' || trim(catalogNumber)
            WHERE tipo_destino = 'colecao'
              AND trim(coalesce(numeros_catalogo, '')) = ''
              AND trim(coalesce(catalogNumber, '')) != ''
            """
        )

        # Grava recs.parquet enriquecido
        tmp_pq = recs_pq.with_suffix(".enriched.parquet")
        con.execute("COPY recs TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(tmp_pq)])
        tmp_pq.replace(recs_pq)
        return {"n_vouchers": n_vouchers, "n_chaves_com_catalogo": n_chaves_cat}
    finally:
        con.close()
