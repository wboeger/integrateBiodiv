# Portal: envio de planilha de coleção sem IPT, consentimento, mapeamento, aprovação pelo administrador.
# Dados sintéticos (nenhum dado real de coleção).
import io
import json
import re
from pathlib import Path

from openpyxl import load_workbook

from test_web import cliente, csrf, entrar  # noqa: F401 (fixture)

CSV = ("Tombo;Espécie;Família;Data de coleta;Latitude;Longitude;Estado;Coletor\n"
       "MZ 001;Astyanax lacustris;Characidae;12/03/2019;-25.43;-49.27;PR;Silva\n"
       "MZ 002;Hypostomus ancistroides;Loricariidae;05/11/2020;-23.5;-46.6;SP;Souza\n"
       "MZ 003;=HYPERLINK(\"x\");Characidae;01/02/2021;-22.9;-43.2;RJ;Lima\n").encode("utf-8")


def test_envio_mapeamento_aprovacao(cliente, cfg, tmp_path, sessao):
    from portal.planilhas import relatorios_do_usuario
    cfg.dir_planilhas = str(tmp_path / "planilhas")
    cfg.dir_planilhas_recebidas = str(tmp_path / "recebidas")
    entrar(cliente, "cur@museu.br")
    cliente.post("/boas-vindas", data={"aceito": "1", "csrf": csrf(cliente)})
    assert "Enviar planilha" in cliente.get("/planilhas").get_data(as_text=True)
    # macro recusada
    r = cliente.post("/planilhas", data={"arquivo": (io.BytesIO(b"x"), "a.xlsm"), "instituicao": "MZ", "colecao": "Peixes",
                                         "csrf": csrf(cliente)}, content_type="multipart/form-data", follow_redirects=True)
    assert ".xlsx, .xls ou .csv" in r.get_data(as_text=True)
    r = cliente.post("/planilhas", data={"arquivo": (io.BytesIO(CSV), "peixes.csv"), "instituicao": "MZ", "colecao": "Peixes",
                                         "consentimento": "1", "csrf": csrf(cliente)}, content_type="multipart/form-data")
    assert r.status_code == 302
    url = r.headers["Location"]
    eid = int(re.search(r"/planilhas/(\d+)", url).group(1))
    html = cliente.get(url).get_data(as_text=True)
    assert "O que cada linha da planilha representa?" in html
    # primeira pergunta; depois confirma as colunas como estão na tela
    cliente.post(url, data={"representa": "especime", "csrf": csrf(cliente)})
    html = cliente.get(url).get_data(as_text=True)
    assert "Astyanax lacustris" in html                       # exemplos de valores
    campos = dict(re.findall(r'name="(col_\d+)" list="termos" value="([^"]*)"', html))
    assert campos and campos["col_0"] == "catalogNumber"
    campos = {k: (v or "ignorar") for k, v in campos.items()}
    cliente.post(url, data={**campos, "csrf": csrf(cliente)})
    html = cliente.get(url).get_data(as_text=True)
    assert "Enviar para aprovação" in html, html
    rel = cliente.get(f"/planilhas/{eid}/relatorio.xlsx")
    assert rel.status_code == 200 and load_workbook(io.BytesIO(rel.data))
    assert cliente.post(f"/planilhas/{eid}/enviar", data={"csrf": csrf(cliente)}).status_code == 302
    assert "aguardando aprovação" in cliente.get("/planilhas").get_data(as_text=True)
    # antes da aprovação nada vai para dados/planilhas
    assert not Path(cfg.dir_planilhas).exists() or not any(Path(cfg.dir_planilhas).iterdir())
    assert cliente.post(f"/admin/planilha/{eid}", data={"decisao": "aprovar", "csrf": csrf(cliente)}).status_code == 403
    cliente.post("/sair", data={"csrf": csrf(cliente)})
    entrar(cliente, "chefe@x.br")
    cliente.post("/boas-vindas", data={"aceito": "1", "csrf": csrf(cliente)})
    assert "peixes.csv" in cliente.get("/admin").get_data(as_text=True)
    assert cliente.post(f"/admin/planilha/{eid}", data={"decisao": "aprovar", "csrf": csrf(cliente)}).status_code == 302
    d = Path(cfg.dir_planilhas) / "mz-peixes"
    meta = json.loads((d / "metadados.json").read_text())
    assert meta["aprovado"] and meta["consentimento"] and meta["colecao"] == "planilha:mz-peixes"
    assert (d / "registros.parquet").exists()
    # vínculo de curador(a) criado para a coleção-planilha; seção no relatório
    from portal.db import EnvioPlanilha, Vinculo
    sessao.expire_all()
    e = sessao.get(EnvioPlanilha, eid)
    assert e.estado == "aprovado" and e.decidido_por == "chefe@x.br" and e.consentimento_texto
    v = sessao.query(Vinculo).filter_by(tag_ipt="planilha:mz-peixes").one()
    assert v.estado == "aprovado" and v.usuario.email == "cur@museu.br"
    rels = relatorios_do_usuario({"planilha:mz-peixes"}, cfg.dir_planilhas)
    assert rels and rels[0]["n_registros"] == 3 and rels[0]["matriz"]


def test_escape_de_formulas_no_relatorio_xlsx():
    from python.planilhas.saida import celula_segura
    assert celula_segura("=SUM(A1)") == "'=SUM(A1)" and celula_segura("@x") == "'@x" and celula_segura("Astyanax") == "Astyanax"
    assert celula_segura(-3.5) == -3.5


def test_secao_dados_recebidos_por_planilha_no_relatorio():
    from portal.relatorios import relatorio_html
    from python.planilhas.normalizar import LIMITACOES, matriz_aplicabilidade
    p = {"instituicao": "MZ", "colecao": "Peixes", "arquivo": "peixes.csv", "aba": "peixes", "gerado_em": "2026-12-06T10:00",
         "n_linhas_lidas": 3, "n_linhas_aceitas": 3, "n_linhas_rejeitadas": 0, "rejeitadas_por_motivo": {}, "n_registros": 3,
         "coordenadas": {"n_com_valor": 3, "n_lidas": 3}, "consentimento": False,
         "mapeamento": [{"coluna": "Tombo", "termo": "catalogNumber", "metodo": "sinonimo"}], "colunas_ignoradas": ["Obs"],
         "matriz": matriz_aplicabilidade({"catalogNumber", "scientificName"}, False), "limitacoes": LIMITACOES}
    html = relatorio_html([], "Relatório", None, "Ana", planilhas=[p])
    assert "Dados recebidos por planilha" in html and "catalogNumber" in html and "Obs" in html
    assert "Sem autorização para gerar sugestões ao CTFB" in html and LIMITACOES[0][:30] in html
    assert "Dados recebidos por planilha" not in relatorio_html([], "Relatório", None, "Ana")
