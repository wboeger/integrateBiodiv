"""arquitetura.md: 6.3 Nomes ausentes no CTFB (B1).

Classifica os nomes de espécie de registros do Brasil que não existem no CTFB (nem como
sinônimo): variante de grafia, epíteto existente em outro gênero, gênero fora do CTFB,
malformado ou candidato a omissão da lista (bem formado, gênero conhecido). O CTFB é a
única referência.

Uso: python nomes_ausentes.py <ctfb.duckdb> <registros.parquet> <universo.parquet> [<instituicoes.parquet>] <saida.csv>

"Coleções independentes" = instituições distintas (decisão do Walter, 02/12/2026; R/instituicoes.R).
Sem o arquivo de instituições, cada recurso IPT conta como uma instituição.
"""
import re
import sys
from collections import defaultdict

import duckdb
import pandas as pd
from rapidfuzz import fuzz, process

MIN_SIM = 92          # similaridade mínima (0-100) para chamar de variante de grafia
MIN_COLECOES = 2      # instituições distintas para "candidato a omissão forte"
EPITETO = re.compile(r"^[a-z][a-z-]{2,}$")
GENERO = re.compile(r"^[A-Z][a-z]{2,}$")
ABERTOS = {"sp", "spp", "cf", "aff", "indet", "gr", "nov", "n", "sensu", "complex", "group"}


def main(ctfb_db, registros, universo, saida, instituicoes=None):
    k = duckdb.connect(ctfb_db, read_only=True)
    nomes = k.execute("""SELECT DISTINCT genus, "specificEpithet" FROM taxon
                         WHERE genus IS NOT NULL AND "specificEpithet" IS NOT NULL""").fetchall()
    por_genero = defaultdict(set)
    por_epiteto = defaultdict(set)
    for g, e in nomes:
        por_genero[g].add(e)
        por_epiteto[e].add(g)

    con = duckdb.connect()
    if instituicoes:
        con.execute(f"CREATE TABLE inst AS SELECT colecao, instituicao FROM read_parquet('{instituicoes}')")
    else:
        con.execute("CREATE TABLE inst (colecao VARCHAR, instituicao VARCHAR)")
    df = con.execute(f"""
        SELECT trim(u.genus) AS genero, lower(trim(u."specificEpithet")) AS epiteto,
               count(*) AS n_registros, count(DISTINCT r.colecao) AS n_colecoes,
               count(DISTINCT coalesce(i.instituicao, 'RECURSO:' || r.colecao)) AS n_instituicoes,
               count(DISTINCT (round(r.lon, 2), round(r.lat, 2))) FILTER (WHERE r.tem_coord) AS n_localidades
        FROM read_parquet('{registros}') r JOIN read_parquet('{universo}') u USING ("occurrenceID")
        LEFT JOIN inst i ON i.colecao = r.colecao
        WHERE r.categoria_taxonomica = 'ausente_ctfb'
        GROUP BY 1, 2""").df()

    df = df.astype(object).where(df.notna(), None)
    linhas = []
    for r in df.itertuples(index=False):
        g, e = r.genero, r.epiteto
        cat, sug, sim = None, None, None
        if not g or not e or not GENERO.match(g) or not EPITETO.match(e) or e in ABERTOS:
            cat = "malformado_ou_aberto"
        else:
            cand = por_genero.get(g)
            if cand:
                m = process.extractOne(e, cand, scorer=fuzz.ratio)
                if m and m[1] >= MIN_SIM:
                    cat, sug, sim = "variante_grafia", f"{g} {m[0]}", m[1]
            if cat is None and e in por_epiteto and len(por_epiteto[e]) <= 3:
                cat, sug = "epiteto_em_outro_genero", "; ".join(f"{x} {e}" for x in sorted(por_epiteto[e]))
            if cat is None and not cand:
                m = process.extractOne(g, list(por_genero), scorer=fuzz.ratio)
                if m and m[1] >= MIN_SIM:
                    cat, sug, sim = "genero_variante", m[0], m[1]
                else:
                    cat = "genero_fora_ctfb"
            if cat is None:
                cat = "candidato_omissao_forte" if r.n_instituicoes >= MIN_COLECOES else "candidato_omissao_fraco"
        linhas.append((g, e, r.n_registros, r.n_colecoes, r.n_instituicoes, r.n_localidades, cat, sug, sim))

    out = pd.DataFrame(linhas, columns=["genero", "epiteto", "n_registros", "n_colecoes", "n_instituicoes", "n_localidades",
                                        "categoria", "sugestao_ctfb", "similaridade"])
    out.insert(0, "nome", out["genero"].fillna("") + " " + out["epiteto"].fillna(""))
    out.sort_values(["categoria", "n_instituicoes", "n_registros"], ascending=[True, False, False]).to_csv(saida, index=False)
    print(out.categoria.value_counts().to_string())


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 5:
        main(a[0], a[1], a[2], a[4], instituicoes=a[3])
    else:
        main(*a[:4])
