"""arquitetura.md: 1.1 Descobrir IPTs novos.

Consulta o registro do GBIF (datasets OCCURRENCE com país publicador = BR),
mantém os que têm DwC-A de um IPT e que não estão em ipt_sources.csv, e grava
ipts_candidatos.csv para revisão manual. Nada entra no CSV de fontes sozinho.
Para cada host IPT novo, o inventário (inventory/v2/dataset) lista recursos
que o GBIF não indexa.
"""
import csv
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import requests

GBIF = "https://api.gbif.org/v1"
S = requests.Session()
S.headers["User-Agent"] = "colecoes-zoologia-discovery/1.0"


def get(url, **params):
    for tentativa in range(3):
        try:
            r = S.get(url, params=params, timeout=60)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            time.sleep(2 * (tentativa + 1))
    return None


def fontes_existentes(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    return {(l["url"].rstrip("/").lower(), l["tag"].lower()) for l in linhas}, {l["tag"].lower() for l in linhas}


def tag_e_base(endpoint_url):
    """https://host/ipt/archive.do?r=tag -> (base 'https://host/ipt', 'tag')."""
    p = urlparse(endpoint_url)
    r = parse_qs(p.query).get("r", [""])[0]
    base = f"{p.scheme}://{p.netloc}{p.path.rsplit('/', 1)[0]}"
    return base, r


def kingdoms(dataset_key):
    d = get(f"{GBIF}/occurrence/search", datasetKey=dataset_key, limit=0,
            facet="kingdomKey", facetLimit=10, basisOfRecord="PRESERVED_SPECIMEN")
    if not d:
        return 0, ""
    nomes = {"1": "Animalia", "6": "Plantae", "5": "Fungi", "3": "Bacteria", "2": "Archaea",
             "4": "Chromista", "7": "Protozoa", "8": "Viruses"}
    fac = {nomes.get(f["name"], f["name"]): f["count"]
           for f in (d.get("facets") or [{}])[0].get("counts", [])}
    return d.get("count", 0), ";".join(f"{k}:{v}" for k, v in fac.items())


def descobrir(csv_path, saida):
    urls_tags, tags = fontes_existentes(csv_path)
    candidatos, hosts_novos = {}, set()
    offset = 0
    while True:
        d = get(f"{GBIF}/dataset/search", type="OCCURRENCE", publishingCountry="BR",
                limit=100, offset=offset)
        if not d:
            break
        for ds in d["results"]:
            full = get(f"{GBIF}/dataset/{ds['key']}") or ds
            for ep in full.get("endpoints", []):
                if ep.get("type") != "DWC_ARCHIVE" or "archive.do" not in ep["url"]:
                    continue
                base, tag = tag_e_base(ep["url"])
                if not tag or (base.lower(), tag.lower()) in urls_tags:
                    continue
                # tag já listada, mas com outra URL: IPT migrou (ex.: sibbr/inpa -> colecoes-cientificas)
                relocada = "sim" if tag.lower() in tags else "nao"
                n, kg = kingdoms(ds["key"])
                candidatos[(base, tag)] = dict(
                    nome=ds.get("title", ""), instituicao=ds.get("publishingOrganizationTitle", ""),
                    repositorio=urlparse(base).netloc, tag=tag, url=base + "/",
                    registros_espécimes=n, kingdoms=kg,
                    indicio_zoologico="sim" if "ANIMALIA" in kg.upper() else "nao", origem="gbif",
                    gbif_key=ds["key"], tag_ja_listada_outra_url=relocada)
                hosts_novos.add(base)
        offset += 100
        if d.get("endOfRecords"):
            break
        time.sleep(0.2)

    # Inventário dos IPTs: recursos não indexados no GBIF (best effort).
    for base in sorted(hosts_novos):
        inv = get(f"{base}/inventory/v2/dataset")
        for ds in (inv or {}).get("registeredResources", []) if isinstance(inv, dict) else []:
            tag = ds.get("shortname") or ds.get("name") or ""
            if tag and (base.lower(), tag.lower()) not in urls_tags and (base, tag) not in candidatos:
                candidatos[(base, tag)] = dict(
                    nome=ds.get("title", tag), instituicao="", repositorio=urlparse(base).netloc,
                    tag=tag, url=base + "/", registros_espécimes="", kingdoms="",
                    indicio_zoologico="?", origem="inventario", gbif_key="", tag_ja_listada_outra_url="nao")

    cols = ["nome", "instituicao", "repositorio", "tag", "url", "registros_espécimes",
            "kingdoms", "indicio_zoologico", "origem", "gbif_key", "tag_ja_listada_outra_url"]
    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(sorted(candidatos.values(), key=lambda c: (c["indicio_zoologico"] != "sim", c["nome"])))
    return len(candidatos)


if __name__ == "__main__":
    csv_in, out = sys.argv[1], sys.argv[2]
    print(descobrir(csv_in, out), "candidatos ->", out)
