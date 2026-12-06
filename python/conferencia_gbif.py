"""recomendacoes.md: conferência das recomendações no GBIF.

O GBIF nunca decide se um nome ou uma UF está certo (o CTFB é a referência). Ele serve
para (1) atualidade: o registro ainda está publicado? e (2) corroboração: os indicadores
de qualidade do GBIF (issues) ou espécimes de conjuntos independentes apontam na mesma
direção?

Uso: conferencia_gbif.py <recs_para_gbif.parquet> <saida.parquet>
Respostas da API ficam em cache (dados/sistema/cache_gbif/, validade de 25 dias).
"""
import hashlib
import json
import os
import sys
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests
from concurrent.futures import ThreadPoolExecutor
import threading

GBIF = "https://api.gbif.org/v1"
CACHE = Path(os.environ.get("SISTEMA_DIR", "dados/sistema")) / "cache_gbif"
VALIDADE = 25 * 86400
S = requests.Session()
S.headers["User-Agent"] = "colecoes-ctfb-recomendacoes/1.0"

UF_NOME = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower().strip()


def get(caminho, **params):
    chave = hashlib.sha1((caminho + json.dumps(params, sort_keys=True)).encode()).hexdigest()
    arq = CACHE / f"{chave}.json"
    if arq.exists() and time.time() - arq.stat().st_mtime < VALIDADE:
        return json.loads(arq.read_text())
    for tentativa in range(4):
        try:
            r = S.get(f"{GBIF}/{caminho}", params=params, timeout=60)
            if r.status_code == 429:
                time.sleep(10 * (tentativa + 1))
                continue
            r.raise_for_status()
            d = r.json()
            tmp = arq.with_suffix(f".{threading.get_ident()}.tmp")  # escrita atômica (várias threads)
            tmp.write_text(json.dumps(d))
            tmp.replace(arq)
            time.sleep(0.15)
            return d
        except (requests.RequestException, ValueError):
            time.sleep(2 * (tentativa + 1))
    return None


def gid_por_uf():
    """GADM nível 1 do Brasil -> sigla da UF, conferido pelo nome (não depende da ordem do GADM)."""
    por_nome = {norm(v): k for k, v in UF_NOME.items()}
    out = {}
    for i in range(1, 28):
        gid = f"BRA.{i}_1"
        d = get(f"geocode/gadm/{gid}")
        nome = norm((d or {}).get("name", ""))
        if nome in por_nome:
            out[por_nome[nome]] = gid
    if len(out) < 27:
        print(f"aviso: só {len(out)} UFs mapeadas para o GADM", file=sys.stderr)
    return out


def conferir_registro(r):
    """COL-*: o registro ainda está publicado? Que issues o GBIF aponta?"""
    if not r.gbif_key:
        return {}
    d = None
    if r.occurrenceID:
        d = get("occurrence/search", datasetKey=r.gbif_key, occurrenceID=r.occurrenceID, limit=1)
    if (not d or not d.get("results")) and r.catalogNumber:
        d = get("occurrence/search", datasetKey=r.gbif_key, catalogNumber=r.catalogNumber, limit=1)
    if d is None:
        return {}
    res = (d or {}).get("results") or []
    out = {"gbif_consultado": True, "gbif_publicado": bool(res)}
    if res:
        o = res[0]
        out.update(gbif_id=str(o.get("key")), gbif_issues=";".join(o.get("issues", [])),
                   gbif_nome_publicado=o.get("verbatimScientificName") or o.get("scientificName"))
    return out


SEP_VOUCHER = " | "


def _partes(x):
    return (x or "").split(SEP_VOUCHER) if x else []


def conferir_vouchers(r):
    """CTFB-01/02/03: chave GBIF de cada voucher citado (para o link direto ao registro).

    Procura pelo occurrenceID dentro do conjunto de dados da coleção e, se não achar, pelo catalogNumber.
    Devolve as chaves na mesma ordem dos vouchers, separadas por " | " (vazio quando não encontrado)."""
    occ = _partes(getattr(r, "voucher_occurrenceIDs", None))
    if not occ:
        return {}
    cat = _partes(getattr(r, "voucher_catalogos", None))
    dks = _partes(getattr(r, "voucher_gbif_keys", None))
    ids = []
    for j, o in enumerate(occ):
        dk = dks[j] if j < len(dks) else ""
        cn = cat[j] if j < len(cat) else ""
        d = None
        if dk and o:
            d = get("occurrence/search", datasetKey=dk, occurrenceID=o, limit=1)
        if (not d or not d.get("results")) and dk and cn:
            d = get("occurrence/search", datasetKey=dk, catalogNumber=cn, limit=1)
        if (not d or not d.get("results")) and not dk and o:
            d = get("occurrence/search", occurrenceID=o, limit=1)
        res = (d or {}).get("results") or []
        ids.append(str(res[0].get("key")) if res else "")
    return {"gbif_voucher_ids": SEP_VOUCHER.join(ids)}


def outros_conjuntos(taxon, excluir, gid=None, wkt=None):
    """Espécimes preservados do Brasil (ou da UF, ou dentro de uma geometria) em conjuntos fora da evidência da análise.

    wkt: polígono (setor marinho da UF costeira ou bacia hidrográfica), porque o GBIF não indexa bacias e o GADM
    (UF) cobre só a terra. Com wkt, o país não é exigido (registros no mar podem vir sem country)."""
    if not taxon:
        return {}
    p = dict(scientificName=taxon, basisOfRecord="PRESERVED_SPECIMEN", limit=0,
             facet="datasetKey", facetLimit=200)
    if wkt:
        p["geometry"] = wkt
    else:
        p["country"] = "BR"
    if gid and not wkt:
        p["gadmLevel1Gid"] = gid
    d = get("occurrence/search", **p)
    if d is None:
        return {}
    contagens = (d.get("facets") or [{}])[0].get("counts", []) if d.get("facets") else []
    ind = [c for c in contagens if c["name"] not in excluir]
    return {"gbif_consultado": True, "gbif_outros_conjuntos": len(ind),
            "gbif_outros_registros": sum(c["count"] for c in ind)}


def main(entrada, saida):
    CACHE.mkdir(parents=True, exist_ok=True)
    recs = pd.read_parquet(entrada)
    recs = recs.astype(object).where(recs.notna(), None)
    gids = gid_por_uf() if recs["uf"].notna().any() else {}
    def conferir(r):
        excluir = set(filter(None, (r.gbif_keys_evidencia or "").split(";")))
        out = {"chave": r.chave}
        if r.codigo.startswith("COL-"):
            out.update(conferir_registro(r))
            if r.codigo in ("COL-04", "COL-07", "COL-11"):
                out.update(outros_conjuntos(r.taxon, excluir, gids.get(r.uf) if r.codigo in ("COL-07", "COL-11") else None))
        if r.codigo in ("CTFB-01", "CTFB-02", "CTFB-03", "CTFB-08", "CTFB-09", "CTFB-10", "CTFB-11"):
            out.update(conferir_vouchers(r))
        wkt = getattr(r, "gbif_wkt", None) or None
        if r.codigo == "CTFB-01":
            out.update(outros_conjuntos(r.taxon, excluir))
            m = get("species/match", name=r.taxon, kingdom="Animalia")
            if m:
                out["gbif_backbone"] = f'{m.get("matchType")}: {m.get("scientificName", "")}'
        elif r.codigo in ("CTFB-02", "CTFB-03"):
            out.update(outros_conjuntos(r.taxon, excluir, gids.get(r.uf), wkt))
        elif r.codigo in ("CTFB-08", "CTFB-11") and wkt:
            out.update(outros_conjuntos(r.taxon, excluir, wkt=wkt))
        return out

    # ponytail: 6 conexões simultâneas (~6x mais rápido que em série); reduzir se o GBIF devolver 429 com frequência
    linhas = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for i, out in enumerate(ex.map(conferir, recs.itertuples(index=False))):
            linhas.append(out)
            if (i + 1) % 500 == 0:
                print(f"{i + 1}/{len(recs)}", file=sys.stderr, flush=True)
    df = pd.DataFrame(linhas)
    for c in ["gbif_consultado", "gbif_publicado", "gbif_id", "gbif_issues", "gbif_nome_publicado",
              "gbif_outros_conjuntos", "gbif_outros_registros", "gbif_backbone", "gbif_voucher_ids"]:
        if c not in df:
            df[c] = None
    df.to_parquet(saida, index=False)
    print(f"{len(df)} recomendações conferidas; {df.gbif_consultado.notna().sum()} com resposta do GBIF")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
