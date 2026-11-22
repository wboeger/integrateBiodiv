"""arquitetura.md: 3. Validação taxonômica.

Aplica a lógica do ctfb_validator (Matcher/validate_all) a todos os nomes do
universo de uma vez, usando a tabela `taxon` (CTFB) do MESMO snapshot DuckDB
(sem baixar o CTFB de novo). Saída: Parquet com uma linha por occurrenceID.

Uso: python validacao_taxonomica.py <biodiversidade.duckdb> <universo.parquet> <saida.parquet>
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor" / "validator"))

import duckdb  # noqa: E402
from ctfb_validator.dwca import CollectionName, CtfbIndex, CtfbTaxon  # noqa: E402
from ctfb_validator.match import (  # noqa: E402
    ACCEPTED, Matcher, classify_status,
)
from ctfb_validator.names import (  # noqa: E402
    canonicalize, is_species_or_subspecies, normalize_authorship,
)


def indexar_ctfb(con):
    """Mesmo CtfbIndex de build_ctfb_index, mas a partir da tabela taxon."""
    idx = CtfbIndex()
    q = """SELECT "taxonID","scientificName","scientificNameAuthorship","taxonomicStatus",
                   "acceptedNameUsageID","taxonRank","kingdom","genus","specificEpithet",
                   "infraspecificEpithet" FROM taxon WHERE kingdom = 'Animalia'"""
    for tid, sn, au, st, aid, rk, kg, g, sp, inf in con.execute(q).fetchall():
        if not is_species_or_subspecies(rk):
            continue
        can = canonicalize(scientific_name=sn, genus=g, specific_epithet=sp,
                           infraspecific_epithet=inf, rank=rk)
        if can is None:
            continue
        au = (au or "").strip()
        t = CtfbTaxon(taxon_id=tid or f"_anon_{len(idx.by_id)}", scientific_name=sn or "",
                      authorship=au, auth_key=normalize_authorship(au), status_raw=st or "",
                      accepted_name="", accepted_id=aid or "", rank=rk or "",
                      kingdom=kg or "", canonical=can)
        idx.by_id[t.taxon_id] = t
        idx.by_key[can.key].append(t.taxon_id)
    return idx


# Epítetos que não são nomes de espécie (identificação em aberto).
EPITETOS_ABERTOS = {"sp", "spp", "cf", "aff", "indet", "indeterminado", "nsp", "gen", "morfoespecie",
                    "undetermined", "unidentified", "sp1", "sp2", "sp3"}


def nome_especifico(can):
    """False se o 2º token do nome canônico não é um epíteto de espécie."""
    partes = can.canonical.split()
    return len(partes) >= 2 and partes[1] not in EPITETOS_ABERTOS and not any(c.isdigit() for c in partes[1])


def categoria(label, valid):
    if valid:
        return "valido"
    for prefixo, cat in [("Sinon", "sinonimo"), ("Grafia", "variante_ortografica"),
                         ("Nome duvidoso", "duvidoso"), ("Nome mal", "mal_aplicado"),
                         ("Homon", "homonimo_ambiguo"), ("Diverg", "homonimo_ambiguo"),
                         ("Ausente", "ausente_ctfb")]:
        if label.startswith(prefixo):
            return cat
    return "outro_status"


def taxon_aceito(idx, nome_ctfb):
    """(chave canônica, taxonID) do nome aceito, para os passos geográficos."""
    can = canonicalize(scientific_name=nome_ctfb) if nome_ctfb else None
    if can is None:
        return None, None
    ents = idx.lookup(can.key)
    pref = next((e for e in ents if classify_status(e.status_raw) == ACCEPTED),
                ents[0] if ents else None)
    return can.canonical, (pref.taxon_id if pref else None)


def rodar(db, universo, saida):
    con = duckdb.connect(str(db), read_only=True)
    idx = indexar_ctfb(con)
    print(f"CTFB indexado: {len(idx.by_id)} táxons")
    nomes = con.execute(f"""SELECT DISTINCT "scientificName","scientificNameAuthorship","genus",
        "specificEpithet","infraspecificEpithet","taxonRank" FROM read_parquet('{universo}')""").fetchall()
    matcher = Matcher(idx)
    res = {}
    for sn, au, g, sp, inf, rk in nomes:
        chave = (sn, au, g, sp, inf, rk)
        can = (canonicalize(scientific_name=sn, genus=g, specific_epithet=sp,
                            infraspecific_epithet=inf, rank=rk)
               if is_species_or_subspecies(rk) else None)
        if can is None or not nome_especifico(can):
            res[chave] = ("so_genero_ou_acima", "", None, None)
            continue
        au = (au or "").strip()
        r = matcher.match(CollectionName(raw_name=sn or can.canonical, authorship=au,
                                         auth_key=normalize_authorship(au), canonical=can))
        cat = categoria(r.status_label, r.valid)
        if cat in ("valido", "sinonimo", "variante_ortografica", "mal_aplicado") and r.name_ctfb:
            nome, tid = taxon_aceito(idx, r.name_ctfb)
        else:
            nome, tid = None, None
        res[chave] = (cat, r.status_label, nome or can.canonical, tid)
    print(f"{len(res)} nomes distintos validados")

    import pandas as pd
    tab = pd.DataFrame(
        [(*k, *v) for k, v in res.items()],
        columns=["scientificName", "scientificNameAuthorship", "genus", "specificEpithet",
                 "infraspecificEpithet", "taxonRank", "categoria_taxonomica", "rotulo_validator",
                 "nome_validado", "taxonID_ctfb"])
    con.register("tab_nomes", tab)
    con.execute(f"""COPY (
        SELECT u."occurrenceID", t.categoria_taxonomica, t.rotulo_validator, t.nome_validado, t."taxonID_ctfb"
        FROM read_parquet('{universo}') u
        JOIN tab_nomes t ON u."scientificName" IS NOT DISTINCT FROM t."scientificName"
          AND u."scientificNameAuthorship" IS NOT DISTINCT FROM t."scientificNameAuthorship"
          AND u."genus" IS NOT DISTINCT FROM t."genus"
          AND u."specificEpithet" IS NOT DISTINCT FROM t."specificEpithet"
          AND u."infraspecificEpithet" IS NOT DISTINCT FROM t."infraspecificEpithet"
          AND u."taxonRank" IS NOT DISTINCT FROM t."taxonRank"
    ) TO '{saida}' (FORMAT PARQUET)""")
    return saida


if __name__ == "__main__":
    print(rodar(*sys.argv[1:4]))
