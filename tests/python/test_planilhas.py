"""Testes do módulo python/planilhas (leitura, mapeamento, coordenadas, modo hospedeiro-parasita, saídas).

Só dados SINTÉTICOS, escritos aqui (nunca a planilha real do LEMPE). A fixture .xls (tests/python/fixtures/) foi
gerada com xlwt a partir dos mesmos valores fictícios.
"""
import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from openpyxl import Workbook, load_workbook

from python.planilhas import PerguntasPendentes, PlanilhaInvalida, aplicar, gravar, ler_planilha, mapear_arquivo, propor
from python.planilhas import coordenadas as co
from python.planilhas import detectores as dt
from python.planilhas.leitura import Aba
from python.planilhas.parasitas import candidatos_celula
from python.planilhas.saida import celula_segura, historico, relatorio_xlsx

FIX = Path(__file__).parent / "fixtures"


def aba(cab, linhas, nome="teste"):
    return Aba(nome=nome, cabecalho=cab, linhas=[list(l) for l in linhas], numeros_linha=list(range(2, len(linhas) + 2)),
               linha_cabecalho=1)


def col(prop, nome):
    return next(c for c in prop["colunas"] if c["nome"] == nome)


def responder_tudo(a, r):
    """Aceita sugestões e ignora colunas sem termo; devolve a proposta final."""
    r = {"aceitar_sugestoes": True, "ignorar_sem_termo": True, "instituicao": "MUSEU X", "colecao": "Peixes", **r}
    return r, propor(a, r)


# --------------------------------------------------------------------------- leitura
def test_csv_utf8_ponto_e_virgula_e_cabecalho_abaixo_do_titulo(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("Coleção de Peixes do Museu X\n\nNº tombo;Gênero;Espécie;Município\n1;Astyanax;lacustris;Curitiba\n"
                 "2;Hoplias;malabaricus;São José\n", encoding="utf-8")
    abas, vazias = ler_planilha(p)
    assert abas[0].cabecalho == ["Nº tombo", "Gênero", "Espécie", "Município"]
    assert abas[0].linha_cabecalho == 3 and abas[0].n_linhas == 2
    assert abas[0].linhas[1][3] == "São José"


def test_csv_latin1_virgula_e_tabulacao(tmp_path):
    p = tmp_path / "b.csv"
    p.write_bytes("tombo,localidade\n7,Paraná açude\n".encode("latin-1"))
    assert ler_planilha(p)[0][0].linhas[0][1] == "Paraná açude"
    p2 = tmp_path / "c.csv"
    p2.write_text("tombo\tlocalidade\n8\tRio X\n", encoding="utf-8")
    assert ler_planilha(p2)[0][0].cabecalho == ["tombo", "localidade"]


def test_xlsx_nao_avalia_formula_e_ignora_aba_vazia(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "dados"
    ws.append(["catalogNumber", "scientificName", "x"])
    ws.append([1, "Astyanax lacustris", "=1+1"])
    wb.create_sheet("vazia").append(["Timestamp"])
    p = tmp_path / "a.xlsx"
    wb.save(p)
    abas, vazias = ler_planilha(p)
    assert vazias == ["vazia"]
    assert abas[0].linhas[0][2] is None   # fórmula sem valor guardado: nada é calculado


def test_recusa_macro_e_formato_errado(tmp_path):
    p = tmp_path / "a.xlsm"
    p.write_bytes(b"x")
    with pytest.raises(PlanilhaInvalida, match="macro"):
        ler_planilha(p)
    wb = Workbook()
    wb.active.append(["a", "b"])
    buf = io.BytesIO()
    wb.save(buf)
    q = tmp_path / "b.xlsx"
    with zipfile.ZipFile(q, "w") as z:
        for i in zipfile.ZipFile(io.BytesIO(buf.getvalue())).infolist():
            z.writestr(i, zipfile.ZipFile(io.BytesIO(buf.getvalue())).read(i))
        z.writestr("xl/vbaProject.bin", b"\0")
    with pytest.raises(PlanilhaInvalida, match="macro"):
        ler_planilha(q)
    r = tmp_path / "c.txt"
    r.write_text("a")
    with pytest.raises(PlanilhaInvalida, match="não aceito"):
        ler_planilha(r)


def test_xls_sintetico():
    abas, _ = ler_planilha(FIX / "planilha_sintetica.xls")
    a = abas[0]
    assert a.cabecalho[0] == "Nº tombo" and a.n_linhas == 3
    assert isinstance(a.linhas[0][3], datetime)
    r, p = responder_tudo(a, {"representa": "especime"})
    assert not p["perguntas"], p["perguntas"]
    regs, rel = aplicar(a, p, r, "planilha_sintetica.xls")
    assert [x["catalogNumber"] for x in regs] == ["101", "102", "103"]
    assert regs[0]["scientificName"] == "Astyanax lacustris" and regs[0]["eventDate"] == "2010-03-15"
    assert regs[0]["stateProvince"] == "Paraná"
    assert regs[0]["decimalLatitude"] == pytest.approx(-25.5) and regs[1]["decimalLongitude"] == pytest.approx(-48.6)
    assert regs[2]["scientificName"] == "Rhamdia" and regs[2]["taxonRank"] == "genus"


# --------------------------------------------------------------------------- coordenadas
@pytest.mark.parametrize("txt,eixo,esperado", [
    ("25o 50' 54\"S", "lat", -25.848333), ("25o 29,27' S", "lat", -25.487833), ("25o 17,955S", "lat", -25.29925),
    ("49o 32,89W", "lon", -49.548167), ("48º 28´ O", "lon", -48.466667), ("S 10°30’", "lat", -10.5),
    ("-25,431", "lat", -25.431), ("10°30'N", "lat", 10.5), ("35°10'15\" L", "lon", 35.170833),
])
def test_parser_de_coordenadas(txt, eixo, esperado):
    assert co.ler_componente(txt, eixo) == pytest.approx(esperado, abs=1e-5)


def test_coordenada_sem_hemisferio_so_com_padrao_e_par_numa_coluna():
    assert co.ler_componente("25º 37'", "lat") is None
    assert co.ler_componente("25º 37'", "lat", "SW") == pytest.approx(-25.616667, abs=1e-5)
    assert co.ler_par("1º 07' 45'' S 47º 00' 2,9'' W") == pytest.approx((-1.129167, -47.000806), abs=1e-5)
    assert co.ler_par("-25.4, -49.2") == (-25.4, -49.2)
    assert co.ler_componente("Rio Passa 7 #2 e #3", "lat") is None
    assert co.ler_componente("95°S", "lat") is None             # fora do intervalo
    assert co.parece_utm("22J 712345 7123456")


# --------------------------------------------------------------------------- datas
def test_datas():
    assert dt.ler_data(40000, aceita_serial=True)[0] == "2009-07-06"
    assert dt.ler_data(40000)[0] is None                        # sem pedir, número não vira data
    iso, ano, aviso = dt.ler_data("23/12/90")
    assert iso == "1990-12-23" and "dois dígitos" in aviso
    assert "ambíguos" in dt.ler_data("05/06/2001")[2]
    assert dt.ler_data("06/1989")[0] == "1989-06"
    assert dt.ler_data("31/02/2001")[0] is None
    assert dt.ordem_datas(["13/01/2000", "02/03/2001"]) == ("dmy", False)


# --------------------------------------------------------------------------- mapeamento
def test_planilha_ja_em_dwc_vira_automatica():
    a = aba(["catalogNumber", "scientificName", "eventDate", "decimalLatitude", "decimalLongitude", "country"],
            [[str(i), "Astyanax lacustris", "2010-01-02", -25.1 - i / 100, -49.2, "Brasil"] for i in range(20)])
    p = propor(a, {"representa": "especime", "instituicao": "X", "colecao": "Y"})
    assert p["e_dwc"]
    assert all(c["situacao"] == "auto" and c["metodo"] == "exato" for c in p["colunas"])
    assert not p["perguntas"]


def test_veto_pelos_valores_e_similaridade_so_sugere():
    a = aba(["Espécie", "Parasite collection (gills)", "Dta coleta", "Timestamp"],
            [["Astyanax lacustris", "Gyrodactylus sp.", "01/02/2003", datetime(2020, 1, 1)],
             ["Hoplias malabaricus", "negativo", "03/04/2005", datetime(2020, 1, 2)],
             ["Rhamdia quelen", "Não triado", "05/06/2007", datetime(2020, 1, 3)]])
    p = propor(a, {"representa": "especime"})
    e = col(p, "Espécie")
    assert e["termo"] == "scientificName" and e["metodo"] == "valor" and e["situacao"] == "sugerido"
    assert col(p, "Parasite collection (gills)")["termo"] != "eventDate"
    d = col(p, "Dta coleta")
    assert d["metodo"] == "similaridade" and d["situacao"] != "auto" and d["score"] <= 0.85
    assert col(p, "Timestamp")["situacao"] == "excluido"
    assert propor(a, {})["perguntas"][0]["id"] == "representa"


def test_cabecalhos_repetidos_sao_perguntados_um_a_um():
    a = aba(["Localidade", "Localidade", "tombo"], [["Rio A", "Bacia B", "1"], ["Rio C", "Bacia D", "2"]])
    p = propor(a, {"representa": "especime"})
    ids = [q["id"] for q in p["perguntas"]]
    assert "coluna:0" in ids and "coluna:1" in ids
    r = {"representa": "especime", "colunas": {"0": "locality", "1": "waterBody"}, "instituicao": "X", "colecao": "Y",
         "aceitar_sugestoes": True}
    p2 = propor(a, r)
    assert col(p2, "Localidade")["termo"] == "locality"
    assert [c["termo"] for c in p2["colunas"]][:2] == ["locality", "waterBody"]


def test_regras_compostas_genero_epiteto_autor_ano_e_preparacao():
    a = aba(["tombo", "Gênero", "Espécie", "Autor", "Ano de publicação", "Álcool", "Formalina"],
            [["1.0", "Astyanax", "lacustris", "Lütken", "1875", True, False],
             ["2.0", "Hoplias", "sp.", "Bloch", "1794", True, True]])
    r, p = responder_tudo(a, {"representa": "especime"})
    assert col(p, "Álcool")["termo"] == "preparations" and col(p, "Álcool")["metodo"] == "regra"
    regs, rel = aplicar(a, p, r)
    assert regs[0]["catalogNumber"] == "1" and regs[0]["scientificName"] == "Astyanax lacustris"
    assert regs[0]["scientificNameAuthorship"] == "Lütken, 1875"
    assert regs[0]["preparations"] == "álcool" and regs[1]["preparations"] == "álcool | formalina"
    assert regs[1]["scientificName"] == "Hoplias" and regs[1]["taxonRank"] == "genus"
    assert regs[0]["occurrenceID"] == "urn:planilha:museu-x:peixes:1"
    assert regs[0]["basisOfRecord"] == "PreservedSpecimen" and regs[0]["kingdom"] == "Animalia"


def test_perguntas_pendentes_impedem_aplicar():
    a = aba(["tombo", "coisa"], [["1", "abc"]])
    p = propor(a, {})
    with pytest.raises(PerguntasPendentes):
        aplicar(a, p, {})


def test_duplicados_e_coordenadas_nao_lidas_vao_ao_relatorio():
    a = aba(["catalogNumber", "scientificName", "Latitude", "Longitude"],
            [["1", "Astyanax lacustris", "25°S", "49°W"], ["1", "Astyanax lacustris", "xx", "yy"],
             ["2", "Hoplias malabaricus", "", ""]])
    r, p = responder_tudo(a, {"representa": "especime"})
    regs, rel = aplicar(a, p, r)
    assert rel["duplicados"] == [{"catalogNumber": "1", "linhas": [2, 3]}]
    assert len({x["occurrenceID"] for x in regs}) == 3
    assert rel["coordenadas"]["n_com_valor"] == 2 and rel["coordenadas"]["n_lidas"] == 1
    assert rel["coordenadas"]["nao_lidas"][0]["linha"] == 3


def test_pais_e_uf_da_localidade_so_com_confirmacao():
    a = aba(["tombo", "Nome científico", "Localidade"],
            [["1", "Astyanax lacustris", "Rio Miranda - MS - Pantanal"], ["2", "Hoplias malabaricus", "Iquitos, Peru"],
             ["3", "Rhamdia quelen", "material para análise"]])
    r, p = responder_tudo(a, {"representa": "especime"})
    assert any(q["id"] == "pais_uf_da_localidade" for q in p["perguntas"])
    r["pais_uf_da_localidade"] = False
    regs, _ = aplicar(a, propor(a, r), r)
    assert "stateProvince" not in regs[0]
    r["pais_uf_da_localidade"] = True
    regs, _ = aplicar(a, propor(a, r), r)
    assert regs[0]["stateProvince"] == "Mato Grosso do Sul" and regs[0]["countryCode"] == "BR"
    assert regs[1]["countryCode"] == "PE" and "stateProvince" not in regs[1]
    assert "stateProvince" not in regs[2]                      # "para" não é Pará


# --------------------------------------------------------------------------- modo hospedeiro-parasita
def test_candidatos_de_parasitos():
    assert candidatos_celula("Gyrodactylus sp.; Polyclithrum\nDZPC 12-1-1") == ["Gyrodactylus", "Polyclithrum"]
    assert candidatos_celula("Anacanthorus penilabiatus, Dactylogyridae") == ["Anacanthorus penilabiatus", "Dactylogyridae"]
    assert candidatos_celula("Negativo") == []
    assert candidatos_celula("Diplectanidae, mas não foram coletados") == []
    assert candidatos_celula(True) == []


def test_modo_hospedeiro_parasito_e_o_especime_e_hospedeiro_so_contexto():
    a = aba(["Nº tombo", "Gênero", "Espécie", "Família", "Parasitos (brânquias)", "Data de coleta"],
            [["1.0", "Astyanax", "lacustris", "Characidae", "Gyrodactylus sp.; Dactylogyridae", "02/03/2010"],
             ["2.0", "Hoplias", "malabaricus", "Erythrinidae", "Negativo", "03/03/2010"],
             ["3.0", "Rhamdia", "sp.", "Heptapteridae", "Gyro 3-1-1", "04/03/2010"],
             ["4.0", "Astyanax", "lacustris", "Characidae", "Não coletado", "05/03/2010"]])
    r = {"representa": "hospedeiro"}
    p = propor(a, r)
    assert col(p, "Gênero")["termo"] == "hospedeiro:genus"
    assert col(p, "Família")["termo"] == "hospedeiro:family"
    assert col(p, "Parasitos (brânquias)")["termo"] == "parasitas"
    r, p = responder_tudo(a, r)
    q = next(x for x in p["perguntas"] if x["id"] == "nomes_parasitas")
    nomes = {c["nome"]: c for c in q["candidatos"]}
    assert {"Gyrodactylus", "Dactylogyridae", "Gyro"} <= set(nomes) and nomes["Gyro"]["possivel_abreviacao"]
    r["nomes_parasitas"] = {"Gyrodactylus": "Gyrodactylus", "Dactylogyridae": "Dactylogyridae", "Gyro": None}
    p = propor(a, r)
    assert not p["perguntas"], p["perguntas"]
    regs, rel = aplicar(a, p, r)
    assert [x["scientificName"] for x in regs] == ["Gyrodactylus", "Dactylogyridae"]
    assert all(x["associatedTaxa"] == "host: Astyanax lacustris" for x in regs)
    assert all("family" not in x or x["family"] is None for x in regs)          # a família era do hospedeiro
    assert regs[0]["occurrenceID"].endswith(":1:1") and regs[1]["occurrenceID"].endswith(":1:2")
    assert regs[1]["taxonRank"] == "family"
    assert rel["n_linhas_aceitas"] == 1 and rel["n_linhas_rejeitadas"] == 3      # Negativo nunca vira ocorrência
    assert not any("Astyanax" in (x["scientificName"] or "") for x in regs)     # o hospedeiro não é ocorrência


# --------------------------------------------------------------------------- saídas e segurança
def test_escape_de_formula_no_xlsx():
    assert celula_segura("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert celula_segura("+1") == "'+1" and celula_segura("-2") == "'-2" and celula_segura("@SUM(A1)") == "'@SUM(A1)"
    assert celula_segura("Rio") == "Rio" and celula_segura(3) == 3
    rel = {"arquivo": "=cmd", "aba": "a", "coordenadas": {"n_lidas": 0, "n_com_valor": 0, "nao_lidas": [{"linha": 2, "valor": "=1+1"}]},
           "mapeamento": [], "matriz": [], "rejeitadas": [{"linha": 3, "motivo": "@x"}], "limitacoes": []}
    wb = load_workbook(io.BytesIO(relatorio_xlsx(rel)))
    assert wb["Resumo"]["B1"].value == "'=cmd"
    assert wb["Coordenadas nao lidas"]["B2"].value == "'=1+1"
    assert wb["Recusadas"]["B2"].value == "'@x"


def test_gravar_saidas_e_reaproveitar_historico(tmp_path):
    a = aba(["tombo", "Taxon X", "Coisa"], [["1", "Astyanax lacustris", "a"], ["2", "Hoplias malabaricus", "b"]])
    r = {"representa": "especime", "instituicao": "MUSEU X", "colecao": "Peixes", "consentimento": True,
         "colunas": {"1": "scientificName", "2": "ignorar"}, "aceitar_sugestoes": True}
    p = propor(a, r)
    regs, rel = aplicar(a, p, r, "envio1.csv")
    d = gravar(tmp_path, regs, p, rel, r)
    assert d.name == "museu-x-peixes"
    t = pq.read_table(d / "registros.parquet")
    assert t.num_rows == 2 and t.schema.field("decimalLatitude").type.id == 12   # float64
    meta = json.loads((d / "metadados.json").read_text())
    assert meta["consentimento"] and not meta["aprovado"] and meta["colecao"] == "planilha:museu-x-peixes"
    m = json.loads((d / "relatorio_mapeamento.json").read_text())
    assert {x["codigo"] for x in m["matriz"]} >= {"COL-01", "CTFB-02"}
    # segundo envio da mesma coleção: a decisão do curador volta como histórico (automática)
    p2 = mapear_arquivo(a, {"instituicao": "MUSEU X", "colecao": "Peixes"}, str(tmp_path))
    c = col(p2, "Taxon X")
    assert c["metodo"] == "historico" and c["situacao"] == "auto" and c["termo"] == "scientificName"
    gravar(tmp_path, regs, p, rel, r)
    assert len(historico(tmp_path, "MUSEU X", "Peixes")) == 2


def test_matriz_sem_consentimento_e_uf_sem_coordenada():
    from python.planilhas import matriz_aplicabilidade
    m = {x["codigo"]: x for x in matriz_aplicabilidade({"scientificName", "stateProvince"}, False)}
    assert m["CTFB-01"]["situacao"] == "nao_feito" and "consentimento" in m["CTFB-01"]["detalhe"]
    m = {x["codigo"]: x for x in matriz_aplicabilidade({"scientificName", "stateProvince"}, True)}
    assert m["CTFB-02"]["situacao"] == "parcial" and m["COL-05"]["situacao"] == "nao_feito"
    assert m["COL-09"]["situacao"] == "feito" and m["COL-10"]["situacao"] == "nao_se_aplica"
