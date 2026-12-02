"""python/nomes_ausentes.py: candidato forte exige >= 2 INSTITUIÇÕES (decisão do Walter, 02/12/2026)."""
import importlib.util
from pathlib import Path

import duckdb
import pandas as pd
import pytest

pytest.importorskip("rapidfuzz")
RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("nomes_ausentes", RAIZ / "python" / "nomes_ausentes.py")
na = importlib.util.module_from_spec(spec)
spec.loader.exec_module(na)


@pytest.fixture
def dados(tmp_path):
    ctfb = tmp_path / "ctfb.duckdb"
    k = duckdb.connect(str(ctfb))
    k.execute("CREATE TABLE taxon (genus VARCHAR, \"specificEpithet\" VARCHAR)")
    k.execute("INSERT INTO taxon VALUES ('Bothrops', 'atrox'), ('Anolis', 'punctatus')")
    k.close()
    # "Bothrops novus" em dois recursos do MPEG; "Anolis novus" em MPEG e UFRGS
    reg = pd.DataFrame(dict(occurrenceID=list("abcd"), colecao=["mpeg_oph", "mpeg_lac", "mpeg_lac", "ufrgs"],
                            categoria_taxonomica="ausente_ctfb", tem_coord=True, lon=[-48.0, -49.0, -50.0, -51.0],
                            lat=[-1.0, -2.0, -3.0, -30.0]))
    uni = pd.DataFrame(dict(occurrenceID=list("abcd"), genus=["Bothrops", "Bothrops", "Anolis", "Anolis"],
                            specificEpithet=["novus", "novus", "novus", "novus"]))
    inst = pd.DataFrame(dict(colecao=["mpeg_oph", "mpeg_lac", "ufrgs"], instituicao=["MPEG", "MPEG", "UFRGS"]))
    p = {n: tmp_path / f"{n}.parquet" for n in ("reg", "uni", "inst")}
    reg.to_parquet(p["reg"]); uni.to_parquet(p["uni"]); inst.to_parquet(p["inst"])
    return ctfb, p, tmp_path


def test_mesma_instituicao_conta_uma_vez(dados):
    ctfb, p, tmp = dados
    saida = tmp / "aus.csv"
    na.main(str(ctfb), str(p["reg"]), str(p["uni"]), str(saida), instituicoes=str(p["inst"]))
    d = pd.read_csv(saida).set_index("nome")
    assert d.loc["Bothrops novus", "n_colecoes"] == 2 and d.loc["Bothrops novus", "n_instituicoes"] == 1
    assert d.loc["Bothrops novus", "categoria"] == "candidato_omissao_fraco"
    assert d.loc["Anolis novus", "n_instituicoes"] == 2
    assert d.loc["Anolis novus", "categoria"] == "candidato_omissao_forte"


def test_sem_arquivo_de_instituicoes_cada_recurso_conta(dados):
    ctfb, p, tmp = dados
    saida = tmp / "aus2.csv"
    na.main(str(ctfb), str(p["reg"]), str(p["uni"]), str(saida))
    d = pd.read_csv(saida).set_index("nome")
    assert d.loc["Bothrops novus", "categoria"] == "candidato_omissao_forte"
