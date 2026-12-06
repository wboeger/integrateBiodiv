"""Testes de python/conferencia_gbif.py com a API do GBIF simulada (sem rede)."""
import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("conferencia_gbif", RAIZ / "python" / "conferencia_gbif.py")
cg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cg)


class FakeGBIF:
    """Responde como a API do GBIF para os casos do teste e registra as chamadas."""

    def __init__(self):
        self.chamadas = []

    def __call__(self, caminho, **p):
        self.chamadas.append((caminho, p))
        if caminho.startswith("geocode/gadm/"):
            i = int(caminho.split(".")[1].split("_")[0])
            nomes = sorted(cg.UF_NOME.values())
            return {"name": nomes[i - 1]}
        if caminho == "occurrence/search" and p.get("limit") == 1:
            if p.get("occurrenceID") == "urn:occ:1":
                return {"results": [{"key": 111, "issues": ["ZERO_COORDINATE", "COUNTRY_COORDINATE_MISMATCH"],
                                     "verbatimScientificName": "Coccinella sanguinea"}]}
            if p.get("occurrenceID") == "urn:occ:2":
                return {"results": []}                  # não achou por occurrenceID ...
            if p.get("catalogNumber") == "CAT-2":
                return {"results": [{"key": 222, "issues": []}]}  # ... mas achou pelo catalogNumber
            return {"results": []}
        if caminho == "occurrence/search" and p.get("facet") == "datasetKey":
            return {"count": 30, "facets": [{"field": "DATASET_KEY", "counts": [
                {"name": "k-dzup", "count": 20}, {"name": "k-outro", "count": 7}, {"name": "k-mais", "count": 3}]}]}
        if caminho == "species/match":
            return {"matchType": "EXACT", "scientificName": p["name"] + " Autor, 1900"}
        return None


@pytest.fixture
def fake(monkeypatch, tmp_path):
    f = FakeGBIF()
    monkeypatch.setattr(cg, "get", f)
    monkeypatch.setattr(cg, "CACHE", tmp_path / "cache")
    return f


def test_conferir_registro_e_fallback_catalogo(fake):
    R = pd.Series({"gbif_key": "k-dzup", "occurrenceID": "urn:occ:1", "catalogNumber": "CAT-1"})
    out = cg.conferir_registro(R)
    assert out["gbif_publicado"] is True and out["gbif_id"] == "111"
    assert "ZERO_COORDINATE" in out["gbif_issues"]
    R2 = pd.Series({"gbif_key": "k-dzup", "occurrenceID": "urn:occ:2", "catalogNumber": "CAT-2"})
    assert cg.conferir_registro(R2)["gbif_id"] == "222"
    R3 = pd.Series({"gbif_key": "k-dzup", "occurrenceID": "urn:occ:3", "catalogNumber": None})
    assert cg.conferir_registro(R3) == {"gbif_consultado": True, "gbif_publicado": False}
    assert cg.conferir_registro(pd.Series({"gbif_key": None})) == {}


def test_outros_conjuntos_exclui_a_evidencia(fake):
    out = cg.outros_conjuntos("Calosoma granulatum", {"k-dzup"}, gid="BRA.18_1")
    assert out["gbif_outros_conjuntos"] == 2 and out["gbif_outros_registros"] == 10
    _, p = fake.chamadas[-1]
    assert p["basisOfRecord"] == "PRESERVED_SPECIMEN" and p["country"] == "BR" and p["gadmLevel1Gid"] == "BRA.18_1"


def test_main_grava_todas_as_colunas(fake, tmp_path):
    entrada = tmp_path / "in.parquet"; saida = tmp_path / "out.parquet"
    pd.DataFrame([
        dict(chave="COL-01|d|urn:occ:1", codigo="COL-01", gbif_key="k-dzup", occurrenceID="urn:occ:1", catalogNumber="CAT-1",
             taxon="Cycloneda sanguinea", uf=None, gbif_keys_evidencia="k-dzup"),
        dict(chave="COL-07|d|urn:occ:2", codigo="COL-07", gbif_key="k-dzup", occurrenceID="urn:occ:2", catalogNumber="CAT-2",
             taxon="Calosoma granulatum", uf="PR", gbif_keys_evidencia="k-dzup"),
        dict(chave="CTFB-01|Novogenus bonus", codigo="CTFB-01", gbif_key=None, occurrenceID=None, catalogNumber=None,
             taxon="Novogenus bonus", uf=None, gbif_keys_evidencia="k-dzup;k-outro"),
        dict(chave="CTFB-02|1|SC", codigo="CTFB-02", gbif_key=None, occurrenceID=None, catalogNumber=None,
             taxon="Calosoma granulatum", uf="SC", gbif_keys_evidencia=""),
    ]).to_parquet(entrada)
    cg.main(str(entrada), str(saida))
    df = pd.read_parquet(saida).set_index("chave")
    for c in ["gbif_consultado", "gbif_publicado", "gbif_id", "gbif_issues", "gbif_nome_publicado",
              "gbif_outros_conjuntos", "gbif_outros_registros", "gbif_backbone"]:
        assert c in df.columns
    assert df.loc["COL-01|d|urn:occ:1", "gbif_nome_publicado"] == "Coccinella sanguinea"
    assert df.loc["COL-07|d|urn:occ:2", "gbif_outros_conjuntos"] == 2
    assert df.loc["CTFB-01|Novogenus bonus", "gbif_outros_conjuntos"] == 1      # k-dzup e k-outro são evidência
    assert df.loc["CTFB-01|Novogenus bonus", "gbif_backbone"].startswith("EXACT")
    assert df.loc["CTFB-02|1|SC", "gbif_outros_conjuntos"] == 3
    # a UF foi traduzida para o GID do GADM conferido pelo nome
    gids = [p.get("gadmLevel1Gid") for c, p in fake.chamadas if p.get("facet")]
    assert any(g and g.startswith("BRA.") for g in gids)


def test_vouchers_chave_gbif_na_ordem(fake):
    """CTFB-01/02/03: cada voucher citado ganha a chave do registro no GBIF (vazio se não achou)."""
    R = pd.Series({"voucher_occurrenceIDs": "urn:occ:1 | urn:occ:2 | urn:occ:9",
                   "voucher_catalogos": "CAT-1 | CAT-2 | CAT-9",
                   "voucher_gbif_keys": "k-dzup | k-dzup | k-outro"})
    out = cg.conferir_vouchers(R)
    assert out["gbif_voucher_ids"] == "111 | 222 | "
    assert cg.conferir_vouchers(pd.Series({"voucher_occurrenceIDs": None})) == {}
