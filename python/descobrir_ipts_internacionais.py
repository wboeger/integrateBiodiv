"""arquitetura.md: 1.3 Descobrir IPTs de coleções zoológicas do exterior com material do Brasil.

Etapa repetível (roda a cada atualização mensal, em scripts/atualizar_dados.sh). Não toca no banco.

Critérios (todos consultados na API do GBIF):
  1. organização publicadora sediada fora do Brasil (organization.country != BR);
  2. dataset do tipo OCCURRENCE publicado por um IPT (endpoint DWC_ARCHIVE com archive.do);
  3. mais de 2 espécimes preservados de Animalia coletados em território brasileiro (--min-br, padrão 3;
     critério obrigatório; decisão do Walter em 03-04/12/2026, limiar "mais de 2" em 07/12/2026).
     Território = `country` = BR interpretado pelo GBIF: país declarado ou, na falta dele, as
     coordenadas, que o GBIF atribui ao país inclusive no mar territorial e na ZEE. A zona exata de cada
     registro (terra / mar territorial / ZEE e plataforma / fora; anfíbios só terra) é decidida depois,
     na etapa 4, como para as coleções brasileiras;
  3b. só coleções (NAO_COLECAO; decisão do Walter 07/12/2026): ficam fora datasets de sequências
     (INSDC, EMBL-EBI), compilações (FishBase, WoRMS, OBIS), datasets de literatura ("First
     records...") e coleções brasileiras republicadas no exterior ("speciesLink: ...");
  4. só animais, com a mesma regra da lista curada: Animalia < --min-animalia (5%) dos espécimes
     preservados → fora (herbários etc.); >= 95% → kingdom = Animalia; entre os dois → misto, kingdom
     vazio (universo.R filtra os registros não animais);
  5. ainda não listado em ipt_sources.csv (mesma URL + tag; tag listada em outra URL é marcada);
  6. no máximo --max-registros registros no total (acima disso o DwC-A inteiro seria baixado
     pelo BiodiversidadeDB: fica como "grande_revisar", não entra sozinho).

Registro persistente: dados/sistema/ipts_internacionais.csv (versionado). Guarda a data em que cada
dataset apareceu pela primeira vez, a última vez que foi visto e a situação. A coluna `situacao`
aceita "excluida" escrita à mão: o dataset nunca entra (veto do Walter), mesmo que volte a cumprir
os critérios. "incluida_manual" força a entrada de um "grande_revisar" (NMNH e MCZ, decisão do Walter
em 07/12/2026).

Com --aplicar, os datasets em situação "incluida"/"incluida_manual" que faltarem em ipt_sources.csv
são acrescentados no formato do BiodiversidadeDB (tipo,nome,repositorio,kingdom,tag,url). O
BiodiversidadeDB reescreve o CSV com só essas 6 colunas, por isso a marca "internacional" fica no
registro, não no CSV (o pipeline junta pela tag).

Uso: python descobrir_ipts_internacionais.py <ipt_sources.csv> <registro.csv> [--aplicar]
       [--tambem outro_ipt_sources.csv ...] [--min-br 3] [--min-animalia 0.05] [--max-registros 2000000]
"""
import argparse
import csv
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

GBIF = "https://api.gbif.org/v1"
S = requests.Session()
S.headers["User-Agent"] = "colecoes-zoologia-discovery/1.0"
FACET_PAGINA = 1000

ANIMALIA_PURO = 0.95
COLS = ["gbif_key", "nome", "instituicao", "pais_publicador", "repositorio", "tag", "url", "kingdom",
        "registros_total", "especimes_preservados", "especimes_animalia", "especimes_animalia_brasil",
        "primeira_vez", "ultima_vez", "novo", "situacao", "motivo"]
SITUACOES_MANUAIS = {"excluida", "incluida_manual"}
# Não são coleções (decisão do Walter 07/12/2026): testado no título do dataset e na organização publicadora.
NAO_COLECAO = re.compile(r"INSDC|\bsequences?\b|FishBase|WoRMS|World Register|^speciesLink|^First records?\b"
                         r"|OBIS Secretariat|EMBL-EBI", re.I)
# Flanders Marine Institute (VLIZ) fica de fora da regra: hospeda também coleções reais (ex.: Senckenberg);
# a compilação do WoRMS que ele publica já sai pelo título.


def nao_colecao(nome, instituicao):
    m = NAO_COLECAO.search(nome or "") or NAO_COLECAO.search(instituicao or "")
    return m.group(0) if m else ""


def get(url, **params):
    for tentativa in range(5):
        try:
            r = S.get(url, params=params, timeout=90)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            time.sleep(3 * (tentativa + 1))
    raise RuntimeError(f"GBIF não respondeu: {url} {params}")


def facet(campo, **filtros):
    """Todas as contagens de um facet (paginado com facetOffset)."""
    out, off = {}, 0
    while True:
        d = get(f"{GBIF}/occurrence/search", limit=0, facet=campo, facetLimit=FACET_PAGINA,
                facetOffset=off, **filtros)
        cont = (d.get("facets") or [{}])[0].get("counts", []) if d else []
        out.update({c["name"]: c["count"] for c in cont})
        if len(cont) < FACET_PAGINA:
            return out
        off += FACET_PAGINA


def tag_e_base(endpoint_url):
    """https://host/ipt/archive.do?r=tag -> ('https://host/ipt', 'tag')."""
    p = urlparse(endpoint_url)
    tag = parse_qs(p.query).get("r", [""])[0]
    return f"{p.scheme}://{p.netloc}{p.path.rsplit('/', 1)[0]}", tag


def repositorio(base):
    """Rótulo curto do host, no estilo da coluna `repositorio` (ex.: ipt.vertnet.org -> vertnet)."""
    host = urlparse(base).netloc.lower().split(":")[0]
    partes = [p for p in host.split(".") if p not in {"ipt", "www", "gbif", "data"}]
    genericos = {"org", "com", "net", "edu", "gov", "ac", "co", "uk", "de", "fr", "nl", "be", "us", "br", "es"}
    util = [p for p in partes if p not in genericos]
    return (util[0] if util else host)[:40]


def norm_url(u):
    return re.sub(r"^https?://", "", u.strip().rstrip("/").lower())


def ler_csv(caminho):
    if not Path(caminho).exists():
        return []
    with open(caminho, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def descobrir(min_br, min_animalia, max_registros):
    filtro_br = dict(country="BR", basisOfRecord="PRESERVED_SPECIMEN", kingdomKey=1)
    paises = [p for p in facet("publishingCountry", **filtro_br) if p != "BR"]
    candidatos = {}
    for pais in paises:
        br = facet("datasetKey", publishingCountry=pais, **filtro_br)
        br = {k: v for k, v in br.items() if v >= min_br}
        if not br:
            continue
        anim = facet("datasetKey", publishingCountry=pais, basisOfRecord="PRESERVED_SPECIMEN", kingdomKey=1)
        ps = facet("datasetKey", publishingCountry=pais, basisOfRecord="PRESERVED_SPECIMEN")
        for key, n_br in br.items():
            candidatos[key] = dict(gbif_key=key, pais_publicador=pais, especimes_animalia_brasil=n_br,
                                   especimes_animalia=anim.get(key, n_br), especimes_preservados=ps.get(key, n_br))
        print(f"  {pais}: {len(br)} datasets com >= {min_br} espécimes do Brasil", file=sys.stderr)

    orgs, saida = {}, []
    for key, c in candidatos.items():
        ds = get(f"{GBIF}/dataset/{key}")
        if not ds or ds.get("deleted"):
            continue
        ep = next((e["url"] for e in ds.get("endpoints", [])
                   if e.get("type") == "DWC_ARCHIVE" and "archive.do" in e.get("url", "")), "")
        org_key = ds.get("publishingOrganizationKey")
        if org_key not in orgs:
            orgs[org_key] = get(f"{GBIF}/organization/{org_key}") or {}
        org = orgs[org_key]
        total = (get(f"{GBIF}/occurrence/search", limit=0, datasetKey=key) or {}).get("count", 0)
        base, tag = tag_e_base(ep) if ep else ("", "")
        c.update(nome=" ".join(ds.get("title", "").split()), instituicao=org.get("title", ""),
                 repositorio=repositorio(base) if base else "", tag=tag, url=base + "/" if base else "",
                 registros_total=total)
        frac = c["especimes_animalia"] / max(c["especimes_preservados"], 1)
        c["kingdom"] = "Animalia" if frac >= ANIMALIA_PURO else ""
        if org.get("country") == "BR":
            c["situacao"], c["motivo"] = "fora_criterio", "organização publicadora brasileira"
        elif ds.get("type") != "OCCURRENCE":
            c["situacao"], c["motivo"] = "fora_criterio", f"tipo {ds.get('type')}"
        elif not ep:
            c["situacao"], c["motivo"] = "fora_criterio", "não publicado por IPT"
        elif nao_colecao(c["nome"], c["instituicao"]):
            c["situacao"], c["motivo"] = "fora_criterio", f"não é coleção ({nao_colecao(c['nome'], c['instituicao'])})"
        elif frac < min_animalia:
            c["situacao"], c["motivo"] = "fora_criterio", f"Animalia = {frac:.0%} dos espécimes preservados"
        elif total > max_registros:
            c["situacao"], c["motivo"] = "grande_revisar", f"{total:,} registros no DwC-A"
        else:
            c["situacao"], c["motivo"] = "incluida", ""
        saida.append(c)
        time.sleep(0.1)
    return saida


def mesclar(novos, registro_antigo, fontes, hoje):
    antigos = {r["gbif_key"]: r for r in registro_antigo}
    urls_tags = {(norm_url(f["url"]), f["tag"].strip().lower()) for f in fontes}
    tags = {f["tag"].strip().lower() for f in fontes}
    vistos, linhas = set(), []
    for c in novos:
        a = antigos.get(c["gbif_key"], {})
        c["primeira_vez"] = a.get("primeira_vez") or hoje
        c["ultima_vez"] = hoje
        c["novo"] = "sim" if c["primeira_vez"] == hoje else ""
        if a.get("situacao") in SITUACOES_MANUAIS:  # decisão manual prevalece
            if a["situacao"] == "excluida" or c["situacao"] in {"incluida", "grande_revisar"}:
                c["situacao"], c["motivo"] = a["situacao"], a.get("motivo", "") or "decisão manual"
        if c["situacao"] in {"incluida", "incluida_manual"} and c["tag"]:
            if (norm_url(c["url"]), c["tag"].lower()) in urls_tags:
                c["motivo"] = "já em ipt_sources.csv"
            elif c["tag"].lower() in tags:
                c["situacao"], c["motivo"] = "tag_duplicada", "tag já listada com outra URL (conferir)"
        vistos.add(c["gbif_key"])
        linhas.append({k: c.get(k, "") for k in COLS})
    for k, a in antigos.items():  # sumiu do GBIF ou deixou de cumprir o critério de nº mínimo
        if k not in vistos:
            linhas.append({**{c: a.get(c, "") for c in COLS}, "situacao": a.get("situacao") if
                           a.get("situacao") in SITUACOES_MANUAIS else "nao_encontrada",
                           "novo": "", "motivo": a.get("motivo") or "não apareceu nesta consulta"})
    return sorted(linhas, key=lambda r: (r["situacao"] != "incluida", -int(r["especimes_animalia_brasil"] or 0)))


def aplicar(registro, fontes_path):
    with open(fontes_path, newline="", encoding="utf-8") as f:
        texto = f.read()
    fontes = list(csv.DictReader(texto.splitlines()))
    ja = {(norm_url(f["url"]), f["tag"].strip().lower()) for f in fontes}
    novas = [r for r in registro if r["situacao"] in {"incluida", "incluida_manual"} and r["tag"]
             and (norm_url(r["url"]), r["tag"].lower()) not in ja]
    if novas:
        with open(fontes_path, "a", newline="", encoding="utf-8") as f:
            if not texto.endswith("\n"):
                f.write("\n")
            w = csv.writer(f, lineterminator="\n")
            for r in novas:
                w.writerow(["ocorrencias", r["nome"], r["repositorio"], r.get("kingdom", "Animalia"), r["tag"], r["url"]])
    return novas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("fontes")
    ap.add_argument("registro")
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--tambem", nargs="*", default=[], help="outros CSVs de fontes que recebem as mesmas linhas")
    ap.add_argument("--min-br", type=int, default=3)
    ap.add_argument("--min-animalia", type=float, default=0.05)
    ap.add_argument("--max-registros", type=int, default=2_000_000)
    a = ap.parse_args(argv)

    hoje = dt.date.today().isoformat()
    novos = descobrir(a.min_br, a.min_animalia, a.max_registros)
    registro = mesclar(novos, ler_csv(a.registro), ler_csv(a.fontes), hoje)
    Path(a.registro).parent.mkdir(parents=True, exist_ok=True)
    with open(a.registro, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(registro)
    acrescentadas = aplicar(registro, a.fontes) if a.aplicar else []
    if a.aplicar:
        for extra in a.tambem:
            if Path(extra).exists():
                aplicar(registro, extra)
    resumo = dict(data=hoje, criterios=dict(min_br=a.min_br, min_animalia=a.min_animalia,
                                            max_registros=a.max_registros),
                  situacoes={s: sum(r["situacao"] == s for r in registro) for s in sorted({r["situacao"] for r in registro})},
                  novos_nesta_rodada=[r["nome"] for r in registro if r["primeira_vez"] == hoje and r["situacao"] == "incluida"],
                  acrescentadas_ao_csv=len(acrescentadas))
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    return a.registro


if __name__ == "__main__":
    main()
