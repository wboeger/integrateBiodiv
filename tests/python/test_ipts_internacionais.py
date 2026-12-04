"""python/descobrir_ipts_internacionais.py: mescla do registro e acréscimo ao CSV (sem rede)."""
import csv
import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("intl", RAIZ / "python" / "descobrir_ipts_internacionais.py")
intl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intl)

CAB = "tipo,nome,repositorio,kingdom,tag,url\n"


def cand(key, tag, url, situacao="incluida", n_br=50):
    return dict(gbif_key=key, nome=f"Coleção {key}", instituicao="Museu X", pais_publicador="US",
                repositorio="x", tag=tag, url=url, kingdom="Animalia", registros_total=1000, especimes_preservados=1000,
                especimes_animalia=1000, especimes_animalia_brasil=n_br, situacao=situacao, motivo="")


def test_tag_e_base_e_repositorio():
    assert intl.tag_e_base("https://ipt.vertnet.org/archive.do?r=ku_fishes") == ("https://ipt.vertnet.org", "ku_fishes")
    assert intl.tag_e_base("http://h.org/ipt/archive.do?r=a") == ("http://h.org/ipt", "a")
    assert intl.repositorio("https://ipt.vertnet.org") == "vertnet"
    assert intl.repositorio("https://ipt.nhm.ac.uk") == "nhm"


def test_mesclar_preserva_primeira_vez_e_veto(tmp_path):
    antigo = [dict(gbif_key="a", primeira_vez="2026-11-01", situacao="excluida", motivo="sem interesse"),
              dict(gbif_key="sumiu", nome="Velha", primeira_vez="2026-10-01", situacao="incluida",
                   especimes_animalia_brasil="5")]
    novos = [cand("a", "ta", "https://h.org/ipt/"), cand("b", "tb", "https://h.org/ipt/")]
    reg = {r["gbif_key"]: r for r in intl.mesclar(novos, antigo, [], "2026-12-03")}
    assert reg["a"]["situacao"] == "excluida" and reg["a"]["primeira_vez"] == "2026-11-01"
    assert reg["b"]["situacao"] == "incluida" and reg["b"]["primeira_vez"] == "2026-12-03"
    assert reg["b"]["novo"] == "sim" and reg["a"]["novo"] == ""
    assert reg["sumiu"]["situacao"] == "nao_encontrada"


def test_mesclar_marca_tag_em_outra_url():
    fontes = [dict(url="https://outro.org/ipt/", tag="TB")]
    reg = intl.mesclar([cand("b", "tb", "https://h.org/ipt/")], [], fontes, "2026-12-03")
    assert reg[0]["situacao"] == "tag_duplicada"


def test_aplicar_acrescenta_sem_duplicar(tmp_path):
    f = tmp_path / "ipt_sources.csv"
    f.write_text(CAB + "ocorrencias,Já,sibbr,Animalia,ja,https://h.org/ipt/\n", encoding="utf-8")
    reg = [cand("1", "ja", "http://h.org/ipt"), cand("2", "nova", "https://h.org/ipt/"),
           cand("3", "grande", "https://h.org/ipt/", situacao="grande_revisar"),
           cand("4", "manual", "https://h.org/ipt/", situacao="incluida_manual")]
    assert [r["tag"] for r in intl.aplicar(reg, f)] == ["nova", "manual"]
    assert intl.aplicar(reg, f) == []  # idempotente
    linhas = list(csv.DictReader(f.open(encoding="utf-8")))
    assert [l["tag"] for l in linhas] == ["ja", "nova", "manual"]
    assert linhas[1]["tipo"] == "ocorrencias" and linhas[1]["kingdom"] == "Animalia"


def test_misto_entra_sem_kingdom(tmp_path):
    f = tmp_path / "ipt_sources.csv"
    f.write_text(CAB, encoding="utf-8")
    c = cand("5", "misto", "https://h.org/ipt/")
    c["kingdom"] = ""
    intl.aplicar([c], f)
    assert list(csv.DictReader(f.open(encoding="utf-8")))[0]["kingdom"] == ""


def test_descobrir_classifica(monkeypatch):
    """GBIF simulado: herbário sai, misto entra sem kingdom, brasileiro e sem IPT saem, gigante vai à revisão."""
    br = {"herb": 3, "anim": 40, "misto": 7, "orgbr": 9, "semipt": 12, "gigante": 500}
    ps = {"herb": 1000, "anim": 100, "misto": 100, "orgbr": 50, "semipt": 30, "gigante": 10**7}
    anim = {"herb": 3, "anim": 100, "misto": 50, "orgbr": 50, "semipt": 30, "gigante": 10**7}

    def facet(campo, **f):
        if campo == "publishingCountry":
            return {"BR": 1, "US": 1}
        if "country" in f:
            return br
        return anim if f.get("kingdomKey") == 1 else ps

    def get(url, **p):
        key = url.rsplit("/", 1)[-1]
        if "/organization/" in url:
            return {"title": key, "country": "BR" if key == "orgbr" else "US"}
        if "/dataset/" in url:
            ep = [] if key == "semipt" else [{"type": "DWC_ARCHIVE", "url": f"https://ipt.x.org/archive.do?r={key}"}]
            return {"title": key, "type": "OCCURRENCE", "endpoints": ep, "publishingOrganizationKey": key}
        return {"count": ps.get(p.get("datasetKey"), 0)}

    monkeypatch.setattr(intl, "facet", facet)
    monkeypatch.setattr(intl, "get", get)
    monkeypatch.setattr(intl.time, "sleep", lambda s: None)
    r = {c["gbif_key"]: c for c in intl.descobrir(1, 0.05, 2_000_000)}
    assert r["herb"]["situacao"] == "fora_criterio"
    assert r["anim"]["situacao"] == "incluida" and r["anim"]["kingdom"] == "Animalia"
    assert r["misto"]["situacao"] == "incluida" and r["misto"]["kingdom"] == ""
    assert r["orgbr"]["situacao"] == "fora_criterio" and r["semipt"]["situacao"] == "fora_criterio"
    assert r["gigante"]["situacao"] == "grande_revisar"
    assert r["anim"]["tag"] == "anim" and r["anim"]["url"] == "https://ipt.x.org/"
