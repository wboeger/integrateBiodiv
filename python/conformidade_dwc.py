"""arquitetura.md: 8. Conformidade dos IPTs com o Darwin Core (bloco D).

Para cada coleção do universo do estudo, baixa o Darwin Core Archive, avalia o pacote
(estrutura, termos, metadados EML) e a qualidade formal dos valores (vocabulário controlado,
datas ISO 8601, coordenadas, códigos de país, autoria zoológica) e apaga o arquivo.
Usa as referências das skills de https://github.com/edalcin/biodiversityDataSkills
(vendor/biodiversityDataSkills): lista de termos do Darwin Core e vocabulário recomendado.

Uso: python conformidade_dwc.py <biodiversidade.duckdb> <universo.parquet> <saida_dir> [n_threads]
Saídas: conformidade_dwc_colecoes.csv (uma linha por coleção) e conformidade_dwc_termos.csv
(termos fora do Darwin Core por coleção).
"""
import concurrent.futures as cf
import csv
import os
import re
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import duckdb
import pandas as pd

SKILL = Path(__file__).resolve().parent.parent / "vendor" / "biodiversityDataSkills" / "darwin-core" / "references"
UA = "analise-colecoes-conformidade-dwc"
BOR_VOCAB = ["MaterialEntity", "PreservedSpecimen", "FossilSpecimen", "LivingSpecimen", "MaterialSample",
             "Event", "HumanObservation", "MachineObservation", "Taxon", "Occurrence", "MaterialCitation"]
# Termos mínimos de um registro de espécime (recomendação do BioHousekeeper e do DwC) e termos úteis ao estudo
OBRIGATORIOS = ["occurrenceID", "basisOfRecord", "scientificName"]
RECOMENDADOS = ["eventDate", "countryCode", "decimalLatitude", "decimalLongitude", "catalogNumber",
                "institutionCode", "recordedBy", "kingdom", "genus", "specificEpithet"]
ISO_DATA = r"^\d{4}(-\d{2}(-\d{2}([T ]\d{2}(:\d{2}(:\d{2}(\.\d+)?)?)?(Z|[+-]\d{2}:?\d{2})?)?)?)?(/\d{4}(-\d{2}(-\d{2})?)?(-\d{2})?)?$"
AUTORIA = r"^\(?[^()\d]+?,? ?\d{4}[a-z]?\)?$"          # "Linnaeus, 1758", "(Gmelin, 1791)"; sem número = autor sem ano
DWC_NS = "http://rs.tdwg.org/dwc/terms/"


def termos_dwc():
    d = pd.read_csv(SKILL / "term_versions.csv")
    return set(d["term_localName"].str.lower()) | {"id", "coreid"}


def nome_local(t):
    return t.rstrip("/").split("/")[-1]


def tag(e):
    return e.tag.split("}")[-1]


def baixar(url, destino):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r, open(destino, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)


def texto(e, caminho):
    """Primeiro texto não vazio num caminho de tags (sem namespace)."""
    cur = [e]
    for t in caminho:
        cur = [c for x in cur for c in x if tag(c) == t]
        if not cur:
            return None
    v = "".join(cur[0].itertext()).strip()
    return v or None


def avalia_eml(zf):
    nomes = [n for n in zf.namelist() if n.lower().endswith("eml.xml")]
    r = dict(eml_presente=bool(nomes), eml_titulo=False, eml_resumo=False, eml_criador=False, eml_contato=False,
             eml_data_publicacao=False, eml_licenca=None, eml_cobertura_geografica=False,
             eml_cobertura_taxonomica=False, eml_metodos=False, eml_citacao=False, eml_id_pacote=False)
    if not nomes:
        return r
    try:
        ds = next(c for c in ET.parse(zf.open(nomes[0])).getroot() if tag(c) == "dataset")
    except Exception:
        r["eml_presente"] = False
        return r
    r["eml_titulo"] = texto(ds, ["title"]) is not None
    r["eml_resumo"] = len(texto(ds, ["abstract"]) or "") >= 50
    r["eml_criador"] = any(tag(c) == "creator" for c in ds)
    r["eml_contato"] = any(tag(c) == "contact" for c in ds)
    r["eml_data_publicacao"] = texto(ds, ["pubDate"]) is not None
    lic = (texto(ds, ["intellectualRights"]) or "").lower()
    r["eml_licenca"] = ("cc0" if "cc0" in lic or "zero" in lic else "cc-by-nc" if "noncommercial" in lic or "by-nc" in lic
                        else "cc-by" if "attribution" in lic or "by/4" in lic or "by/" in lic else "outra" if lic else None)
    r["eml_cobertura_geografica"] = any(tag(c) == "coverage" and any(tag(x) == "geographicCoverage" for x in c) for c in ds)
    r["eml_cobertura_taxonomica"] = any(tag(c) == "coverage" and any(tag(x) == "taxonomicCoverage" for x in c) for c in ds)
    r["eml_metodos"] = any(tag(c) == "methods" for c in ds)
    r["eml_citacao"] = any(tag(c) == "additionalMetadata" and "citation" in "".join(c.itertext()).lower() for c in
                           ET.parse(zf.open(nomes[0])).getroot())
    r["eml_id_pacote"] = bool(ET.parse(zf.open(nomes[0])).getroot().get("packageId"))
    return r


def avalia_zip(caminho, validos):
    out = dict(zip_valido=False, meta_presente=False, nucleo_tipo=None, arquivos_ok=False, n_campos=0,
               termos_fora_dwc="", n_termos_fora_dwc=0, extensoes="")
    if not zipfile.is_zipfile(caminho):
        return out, None
    zf = zipfile.ZipFile(caminho)
    out["zip_valido"] = True
    out.update(avalia_eml(zf))
    metas = [n for n in zf.namelist() if n.lower().endswith("meta.xml")]
    if not metas:
        return out, (zf, None)
    try:
        raiz = ET.parse(zf.open(metas[0])).getroot()
    except ET.ParseError:
        return out, (zf, None)
    out["meta_presente"] = True
    nucleo = next((c for c in raiz if tag(c) == "core"), None)
    if nucleo is None:
        return out, (zf, None)
    out["nucleo_tipo"] = nome_local(nucleo.get("rowType", ""))
    arqs = [(x.text or "").strip() for f in nucleo if tag(f) == "files" for x in f if tag(x) == "location"]
    out["arquivos_ok"] = bool(arqs) and all(any(n == a or n.endswith("/" + a) for n in zf.namelist()) for a in arqs)
    campos = [(int(f.get("index", -1)), nome_local(f.get("term", ""))) for f in nucleo if tag(f) == "field"]
    idx = next((int(f.get("index")) for f in nucleo if tag(f) == "id" and f.get("index")), None)
    out["n_campos"] = len(campos)
    fora = sorted({t for _, t in campos if t and t.lower() not in validos})
    out["termos_fora_dwc"], out["n_termos_fora_dwc"] = ";".join(fora), len(fora)
    out["extensoes"] = ";".join(sorted({nome_local(e.get("rowType", "")) for e in raiz if tag(e) == "extension"}))
    esc = lambda s: (s or "").encode().decode("unicode_escape") if s else s
    cfg = dict(
        arquivo=next((n for n in zf.namelist() for a in arqs if n == a or n.endswith("/" + a)), None),
        campos=campos, id_idx=idx,
        delim=esc(nucleo.get("fieldsTerminatedBy", "\\t")) or "\t",
        quote=esc(nucleo.get("fieldsEnclosedBy", "")) or "",
        pula=int(nucleo.get("ignoreHeaderLines", "0") or 0))
    return out, (zf, cfg)


def avalia_valores(zf, cfg, tmpdir):
    """Qualidade formal dos valores do núcleo, em uma consulta DuckDB."""
    caminho = zf.extract(cfg["arquivo"], tmpdir)
    termos = {}
    for i, t in cfg["campos"]:
        if t and i >= 0:
            termos.setdefault(t, i)
    if cfg["id_idx"] is not None:
        termos.setdefault("occurrenceID", cfg["id_idx"])
    n_col = max(list(termos.values()) + [0]) + 1
    cols = {f"c{i}": "VARCHAR" for i in range(n_col)}
    con = duckdb.connect()
    con.execute("SET memory_limit='2GB'")
    q = lambda s: s.replace("'", "''")
    quote = f", quote='{q(cfg['quote'])}'" if cfg["quote"] else ", quote=''"
    delim = q(cfg["delim"]) if cfg["delim"] != "\t" else "\\t"
    con.execute(f"""CREATE VIEW d AS SELECT * FROM read_csv('{q(caminho)}', header=false, skip={cfg['pula']},
        delim='{delim}'{quote}, columns={cols}, null_padding=true, ignore_errors=true, strict_mode=false,
        all_varchar=true, encoding='utf-8')""")
    v = lambda t: f'NULLIF(trim(c{termos[t]}), \'\')' if t in termos else "NULL"
    sql = [f"count(*) AS n_registros"]
    for t in OBRIGATORIOS + RECOMENDADOS:
        sql.append(f"count({v(t)}) AS pres_{t}")
    sql += [
        f"count(DISTINCT {v('occurrenceID')}) AS occid_distintos",
        f"count(*) FILTER (WHERE {v('basisOfRecord')} IN ({','.join(repr(x) for x in BOR_VOCAB)})) AS bor_vocab_exato",
        f"count(*) FILTER (WHERE lower({v('basisOfRecord')}) IN ({','.join(repr(x.lower()) for x in BOR_VOCAB)})) AS bor_vocab_ci",
        f"count(*) FILTER (WHERE regexp_matches({v('countryCode')}, '^[A-Z]{{2}}$')) AS cc_iso2",
        f"count(*) FILTER (WHERE regexp_matches({v('eventDate')}, '{ISO_DATA}')) AS data_iso8601",
        f"count(*) FILTER (WHERE TRY_CAST({v('decimalLatitude')} AS DOUBLE) BETWEEN -90 AND 90) AS lat_valida",
        f"count(*) FILTER (WHERE TRY_CAST({v('decimalLongitude')} AS DOUBLE) BETWEEN -180 AND 180) AS lon_valida",
        f"count(*) FILTER (WHERE {v('decimalLatitude')} LIKE '%,%' OR {v('decimalLongitude')} LIKE '%,%') AS coord_virgula",
        f"count({v('scientificNameAuthorship')}) AS pres_autoria",
        f"count(*) FILTER (WHERE regexp_matches({v('scientificNameAuthorship')}, '{AUTORIA}')) AS autoria_formato_iczn",
        f"count(*) FILTER (WHERE regexp_matches({v('scientificName')}, '^[A-Z][a-z]+( |$)')) AS nome_inicia_genero",
        f"count(*) FILTER (WHERE regexp_matches({v('scientificName')}, '^[A-Z][a-z]+(idae|inae|ini|oidea|idea) [A-Z]')) AS nome_com_prefixo",
    ]
    r = con.execute("SELECT " + ", ".join(sql) + " FROM d").fetchdf().iloc[0].to_dict()
    os.remove(caminho)
    return {k: (int(x) if pd.notna(x) else None) for k, x in r.items()}


def processa(fonte, url, validos):
    base = dict(colecao=fonte, url=url, baixado=False, erro="")
    with tempfile.TemporaryDirectory() as tmp:
        z = os.path.join(tmp, "a.zip")
        try:
            baixar(url, z)
            base["baixado"] = True
            res, extra = avalia_zip(z, validos)
            base.update(res)
            if extra and extra[1]:
                try:
                    base.update(avalia_valores(extra[0], extra[1], tmp))
                except Exception as e:  # arquivo de dados malformado
                    base["erro"] = f"valores: {str(e)[:150]}"
        except Exception as e:
            base["erro"] = f"{type(e).__name__}: {str(e)[:150]}"
    return base


def main(db, universo, saida, n_threads=4):
    Path(saida).mkdir(parents=True, exist_ok=True)
    validos = termos_dwc()
    con = duckdb.connect(db, read_only=True)
    cols = [r[0] for r in con.execute("DESCRIBE ingest_runs").fetchall()]
    fontes = con.execute(f"""
        SELECT source, arg_max("dwcaUrl", "startedAt") AS url FROM ingest_runs
        WHERE "dwcaUrl" IS NOT NULL AND status = 'success' AND source IN
              (SELECT DISTINCT colecao FROM read_parquet('{universo}'))
        GROUP BY source ORDER BY source""").fetchall()
    print(f"{len(fontes)} coleções", flush=True)
    linhas = []
    with cf.ThreadPoolExecutor(int(n_threads)) as ex:
        futs = {ex.submit(processa, s, u, validos): s for s, u in fontes}
        for i, f in enumerate(cf.as_completed(futs), 1):
            linhas.append(f.result())
            if i % 20 == 0:
                print(i, flush=True)
    d = pd.DataFrame(linhas).sort_values("colecao")
    d.to_csv(Path(saida) / "conformidade_dwc_colecoes.csv", index=False)
    t = d[d.get("n_termos_fora_dwc", 0) > 0][["colecao", "termos_fora_dwc"]].assign(
        termo=lambda x: x.termos_fora_dwc.str.split(";")).explode("termo")
    t.groupby("termo").agg(n_colecoes=("colecao", "nunique")).sort_values("n_colecoes", ascending=False).reset_index() \
        .to_csv(Path(saida) / "conformidade_dwc_termos.csv", index=False)
    print(d.baixado.value_counts().to_dict(), d.erro.ne("").sum(), "com erro")


if __name__ == "__main__":
    main(*sys.argv[1:5])
