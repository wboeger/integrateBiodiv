#!/usr/bin/env python3
"""Triagem externa dos nomes ausentes do CTFB via GBIF Backbone (sugestão Eduardo Dalcin [C7]).

Classifica nomes ausentes candidatos (sem substituir o CTFB como referência decisória) em:
  - sinonimo_gbif_de_ctfb: o GBIF reconhece como sinônimo cujo nome aceito existe no CTFB
  - aceito_gbif_fora_ctfb: o GBIF reconhece como espécie aceita (ou sinônimo cujo aceito não está no CTFB)
  - somente_genero_ou_superior_gbif: GBIF resolve apenas em gênero ou táxon superior (matchType=HIGHERRANK)
  - nao_reconhecido_gbif: nenhum match no GBIF Backbone

Uso:
  python triagem_gbif_ausentes.py <ctfb.duckdb> <nomes_ausentes.csv> <saida.csv> [--workers 8]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import duckdb
import pandas as pd

GBIF_MATCH_URL = "https://api.gbif.org/v1/species/match"
GBIF_DATASET_URL = "https://api.gbif.org/v1/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"

TARGET_CATS = (
    "candidato_omissao_forte",
    "candidato_omissao_fraco",
    "epiteto_em_outro_genero",
    "genero_fora_ctfb",
)


def fetch_json(url: str, timeout: float = 15.0) -> dict:
    req = Request(url, headers={"User-Agent": "integrateBiodiv/1.0 (CTFB screening)"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                return {}
            time.sleep(0.5 * (attempt + 1))
    return {}


def match_one(nome: str) -> dict:
    qs = urlencode({"name": nome, "kingdom": "Animalia", "strict": "false"})
    data = fetch_json(f"{GBIF_MATCH_URL}?{qs}")
    return {
        "nome": nome,
        "gbif_matchType": data.get("matchType", "ERROR"),
        "gbif_status": data.get("status", ""),
        "gbif_rank": data.get("rank", ""),
        "gbif_species": data.get("species", ""),
        "gbif_canonicalName": data.get("canonicalName", ""),
        "gbif_usageKey": data.get("usageKey", ""),
        "gbif_confidence": data.get("confidence", ""),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ctfb_db")
    ap.add_argument("nomes_ausentes_csv")
    ap.add_argument("saida_csv")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--cache", default="dados/intermediarios/cache_gbif_ausentes.json")
    args = ap.parse_args()

    # Versão do GBIF Backbone para rastreabilidade metodológica
    backbone_meta = fetch_json(GBIF_DATASET_URL)
    backbone_modified = backbone_meta.get("modified", "")
    backbone_title = backbone_meta.get("title", "GBIF Backbone Taxonomy")

    con = duckdb.connect(args.ctfb_db, read_only=True)
    ctfb_names = {
        (r[0] or "").strip().lower()
        for r in con.execute(
            'SELECT DISTINCT trim(genus) || \' \' || lower(trim("specificEpithet")) '
            'FROM taxon WHERE genus IS NOT NULL AND "specificEpithet" IS NOT NULL'
        ).fetchall()
    }
    con.close()

    df = pd.read_csv(args.nomes_ausentes_csv)
    sub = df[df["categoria"].isin(TARGET_CATS)].copy()
    sub["nome_limpo"] = sub["nome"].fillna("").str.strip()
    unicos = sorted(set(n for n in sub["nome_limpo"] if " " in n))

    cache_path = Path(args.cache)
    cache: dict[str, dict] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    faltam = [n for n in unicos if n not in cache]
    print(f"Triagem GBIF Backbone ({backbone_title}, modified={backbone_modified}): "
          f"{len(unicos)} nomes únicos ({len(faltam)} a consultar)...")

    if faltam:
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for res in ex.map(match_one, faltam):
                cache[res["nome"]] = res
                done += 1
                if done % 500 == 0 or done == len(faltam):
                    print(f"  {done}/{len(faltam)} consultados", flush=True)
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    rows = []
    for r in sub.itertuples(index=False):
        nome = r.nome_limpo
        m = cache.get(nome, {})
        mt = m.get("gbif_matchType", "NONE")
        st = (m.get("gbif_status") or "").upper()
        sp = (m.get("gbif_species") or "").strip()
        sp_low = sp.lower()
        rk = (m.get("gbif_rank") or "").upper()

        if mt in ("NONE", "ERROR") or not mt:
            triagem = "nao_reconhecido_gbif"
        elif mt == "HIGHERRANK" or rk not in ("SPECIES", "SUBSPECIES", "VARIETY", "FORM"):
            triagem = "somente_genero_ou_superior_gbif"
        elif st == "SYNONYM" and sp_low in ctfb_names:
            triagem = "sinonimo_gbif_de_ctfb"
        elif sp_low in ctfb_names:
            triagem = "equivalente_ctfb_via_gbif"
        elif st in ("ACCEPTED", "SYNONYM", "DOUBTFUL"):
            triagem = "aceito_ou_listado_gbif_fora_ctfb"
        else:
            triagem = "nao_reconhecido_gbif"

        rows.append(
            {
                "nome": nome,
                "categoria": r.categoria,
                "n_registros": r.n_registros,
                "n_colecoes": r.n_colecoes,
                "n_instituicoes": r.n_instituicoes,
                "gbif_matchType": mt,
                "gbif_status": st,
                "gbif_rank": rk,
                "gbif_species": sp,
                "gbif_usageKey": m.get("gbif_usageKey", ""),
                "triagem_gbif": triagem,
                "gbif_backbone_modified": backbone_modified,
            }
        )

    out_df = pd.DataFrame(rows)
    out_path = Path(args.saida_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_path, index=False)

    resumo = (
        out_df.groupby(["categoria", "triagem_gbif"], as_index=False)
        .agg(n_nomes=("nome", "count"), n_registros=("n_registros", "sum"))
        .sort_values(["categoria", "n_nomes"], ascending=[True, False])
    )
    resumo_path = out_path.with_name(out_path.stem + "_resumo.csv")
    resumo.to_csv(resumo_path, index=False)
    print(resumo.to_string(index=False))


if __name__ == "__main__":
    main()
