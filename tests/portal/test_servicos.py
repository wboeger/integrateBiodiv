# Regras do portal (arquitetura.md, etapa 10.7): escopo, respostas, verificação, convites e resumos. Sem rede.
import csv
from datetime import date, datetime

import pytest

from portal import envios, relatorios, servicos
from portal.db import Item, Vinculo


def aprovar(s, u, **kw):
    u.vinculos.append(Vinculo(estado="aprovado", metodo="admin", **kw))
    s.commit()


def test_importa_a_rodada_inteira(sessao):
    r = servicos.rodada_atual(sessao)
    assert r.id == "2026-12" and r.n_itens == 16
    assert sessao.query(Item).count() == 16


def test_curador_ve_so_a_propria_colecao_e_coordenador_so_os_seus_taxons(sessao, usuario):
    cur = usuario("cur@x.br")
    aprovar(sessao, cur, tipo="curador", tag_ipt="mctp-aranhas")
    ls = servicos.itens_visiveis(sessao, cur)
    assert ls and all(l.item.tipo_destino == "colecao" and l.item.destino == "mctp-aranhas" for l in ls)
    coord = usuario("coord@x.br")
    aprovar(sessao, coord, tipo="coordenador", taxon="Coccinelloidea")
    lc = servicos.itens_visiveis(sessao, coord)
    assert lc and all(l.item.tipo_destino == "ctfb" and ";Coccinelloidea;" in l.item.hierarquia for l in lc)
    # vínculo pendente não dá acesso
    nada = usuario("nada@x.br")
    nada.vinculos.append(Vinculo(tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01", estado="pendente"))
    sessao.commit()
    assert servicos.itens_visiveis(sessao, nada) == []


def test_discordo_exige_justificativa_e_sai_das_pendencias(sessao, usuario, tmp_path):
    u = usuario("cur@x.br")
    aprovar(sessao, u, tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01")
    chave = "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01"
    with pytest.raises(ValueError):
        servicos.responder(sessao, u, chave, "nao_adotada", "  ")
    servicos.responder(sessao, u, chave, "nao_adotada", "Sigo a revisão de Fulano (2024)")
    l = {x.item.chave: x for x in servicos.itens_visiveis(sessao, u)}[chave]
    assert l.situacao == "respondida"
    # volta ao pipeline sem dados pessoais, no vocabulário de respostas.csv
    arq = tmp_path / "respostas.csv"
    arq.write_text("chave,resposta,justificativa,data_resposta,evidencia,fonte\n", encoding="utf-8")
    assert servicos.exportar_respostas(sessao, arq) == 1
    linhas = list(csv.DictReader(open(arq, encoding="utf-8")))
    assert linhas[0]["resposta"] == "nao_adotada" and linhas[0]["fonte"] == "portal:curador"
    assert linhas[0]["evidencia"] == "Cycloneda sanguinea"
    assert "cur@x.br" not in arq.read_text(encoding="utf-8")
    assert servicos.exportar_respostas(sessao, arq) == 0


def test_nao_responde_item_fora_do_escopo(sessao, usuario):
    u = usuario("cur@x.br")
    aprovar(sessao, u, tipo="curador", tag_ipt="mctp-aranhas")
    with pytest.raises(PermissionError):
        servicos.responder(sessao, u, "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01", "adotada", None)


def test_discordancia_volta_quando_a_evidencia_muda(sessao, usuario):
    u = usuario("cur@x.br")
    aprovar(sessao, u, tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01")
    chave = "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01"
    r = servicos.responder(sessao, u, chave, "nao_adotada", "outra opinião")
    it = sessao.query(Item).filter_by(chave=chave).one()
    assert servicos.situacao(it, r) == "respondida"
    it.estado, it.evidencia = "reaberta", "Outro nome válido"
    assert servicos.situacao(it, r) == "pendente"


def test_verificacao_do_curador_pelo_eml(sessao, usuario, cfg):
    eml = """<eml:eml xmlns:eml="eml://ecoinformatics.org/eml-2.1.1"><dataset><contact>
             <electronicMailAddress>Cur@X.br</electronicMailAddress></contact></dataset></eml:eml>"""
    u = usuario("cur@x.br")
    v = servicos.cadastrar_ipt(sessao, u, "https://ipt.exemplo.br/ipt/resource?r=mctp-aranhas", None, cfg.dir_sistema,
                               buscar=lambda b, t: eml)
    assert v.estado == "aprovado" and v.metodo == "eml" and not v.fora_das_fontes
    outro = usuario("intruso@y.br")
    v2 = servicos.cadastrar_ipt(sessao, outro, "https://ipt.exemplo.br/ipt/resource?r=mctp-aranhas", None, cfg.dir_sistema,
                                buscar=lambda b, t: eml)
    assert v2.estado == "pendente" and "cu…@x.br" in v2.detalhe_verificacao
    # IPT fora do ar: fica pendente, não quebra
    v3 = servicos.cadastrar_ipt(sessao, outro, "https://ipt.exemplo.br/ipt/resource?r=colecao_nova", None, cfg.dir_sistema,
                                buscar=lambda b, t: (_ for _ in ()).throw(TimeoutError()))
    assert v3.estado == "pendente" and v3.fora_das_fontes
    with pytest.raises(ValueError):
        servicos.cadastrar_ipt(sessao, outro, "ipt.exemplo.br/sem-recurso", None, cfg.dir_sistema)


def test_interpreta_enderecos_do_ipt():
    assert servicos.interpretar_url_ipt("https://ipt.sibbr.gov.br/sibbr/resource?r=abc") == ("https://ipt.sibbr.gov.br/sibbr", "abc")
    assert servicos.interpretar_url_ipt("http://x.org/ipt/eml.do?r=t1&v=2") == ("http://x.org/ipt", "t1")


def test_lista_do_piloto_aprova_na_hora(sessao, usuario, cfg):
    ana = usuario("ana@x.br")
    v = servicos.cadastrar_ipt(sessao, ana, "https://ipt.sibbr.gov.br/sibbr/resource?r=ufpr_dzup_coleoptera_01", None,
                               cfg.dir_sistema, buscar=lambda b, t: "<x/>")
    assert v.estado == "aprovado" and v.metodo == "lista_piloto"
    assert servicos.cadastrar_taxon(sessao, ana, "Coccinelloidea", cfg.dir_sistema).estado == "aprovado"
    assert servicos.cadastrar_taxon(sessao, ana, "Araneae", cfg.dir_sistema).estado == "pendente"
    with pytest.raises(ValueError):
        servicos.cadastrar_taxon(sessao, ana, "coleoptera; araneae", cfg.dir_sistema)


def test_convite_unico(sessao, cfg):
    assert set(envios.convidar(cfg, sessao)) == {"ana@x.br", "bia@x.br"}  # técnico em cópia não é convidado
    feitos = envios.convidar(cfg, sessao, enviar=True)
    assert len(feitos) == 2
    from pathlib import Path
    emls = list((Path(cfg.dir_caixa_saida) / "convite").glob("*.eml"))
    assert len(emls) == 2
    texto = "".join(e.read_text(encoding="utf-8", errors="ignore") for e in emls)
    assert "único e-mail" in texto or "=C3=BAnico" in texto or "nico e-mail" in texto
    assert envios.convidar(cfg, sessao, enviar=True) == []  # nunca de novo


def test_resumos_so_para_quem_escolheu_email(sessao, usuario, cfg):
    a = usuario("painel@x.br")
    aprovar(sessao, a, tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01")
    b = usuario("email@x.br")
    aprovar(sessao, b, tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01")
    b.preferencia.notificacao, b.preferencia.entrega_relatorio, b.preferencia.periodicidade = "email", "email", "trimestral"
    sessao.commit()
    assert envios.enviar_resumos(cfg, sessao, date(2026, 12, 6)) == ["email@x.br"]
    # trimestral: não manda de novo no mês seguinte
    assert envios.enviar_resumos(cfg, sessao, date(2027, 1, 6)) == []
    from pathlib import Path
    eml = next((Path(cfg.dir_caixa_saida) / "resumo").glob("*.eml")).read_bytes()
    assert b"sugestoes_2026-12.xlsx" in eml and b"relatorio_2026-12.html" in eml


def test_resumo_devido():
    from portal.db import Preferencia
    p = Preferencia(notificacao="email", periodicidade="semestral", ultimo_envio=datetime(2026, 6, 10))
    assert not servicos.resumo_devido(p, date(2026, 11, 30)) and servicos.resumo_devido(p, date(2026, 12, 1))
    assert not servicos.resumo_devido(Preferencia(notificacao="painel"), date(2026, 12, 1))


def test_planilha_ida_e_volta(sessao, usuario):
    u = usuario("cur@x.br")
    aprovar(sessao, u, tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01")
    ls = servicos.itens_visiveis(sessao, u)
    dados = relatorios.planilha(ls, "teste")
    from io import BytesIO
    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(dados))
    sg = wb["Sugestões"]
    cab = [c.value for c in sg[1]]
    sg.cell(row=2, column=cab.index("resposta") + 1, value="Aceito")
    sg.cell(row=3, column=cab.index("resposta") + 1, value="Discordo")
    out = BytesIO()
    wb.save(out)
    lidas = relatorios.ler_planilha_respostas(out.getvalue())
    assert [r for _, r, _ in lidas] == ["adotada", "nao_adotada"]
    html = relatorios.relatorio_html(ls, "teste", servicos.rodada_atual(sessao), "Cur")
    assert "sugestões, não exigências" in html and "COL-01" in html


def test_estatisticas_para_o_artigo(sessao, usuario):
    u = usuario("cur@x.br")
    aprovar(sessao, u, tipo="curador", tag_ipt="ufpr_dzup_coleoptera_01")
    servicos.responder(sessao, u, "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01", "adotada", None)
    servicos.responder(sessao, u, "COL-03|ufpr_dzup_coleoptera_01|urn:occ:03", "nao_adotada", "grafia original")
    est = {e["codigo"]: e for e in servicos.estatisticas(sessao)}
    assert est["COL-01"]["taxa_aceitacao"] == 1.0 and est["COL-03"]["taxa_aceitacao"] == 0.0
    assert est["COL-02"]["respondidos"] == 0


def test_coordenador_ve_vouchers_no_painel_relatorio_e_planilha(sessao, usuario):
    """CTFB-01/02/03: vouchers (número de catálogo + link GBIF) para o coordenador citar no CTFB."""
    from io import BytesIO
    from openpyxl import load_workbook
    coord = usuario("coord@x.br")
    aprovar(sessao, coord, tipo="coordenador", taxon="Coleoptera")
    ls = servicos.itens_visiveis(sessao, coord)
    c1 = next(l.item for l in ls if l.item.chave == "CTFB-01|Novogenus bonus")
    assert c1.pede_voucher
    assert c1.vouchers_lista == [("MZSP 5555", "https://www.gbif.org/occurrence/search?catalog_number=MZSP%205555"),
                                 ("UFPR DZUP CAT-04", "https://www.gbif.org/occurrence/999")]
    c3 = next(l.item for l in ls if l.item.chave == "CTFB-03|2|RS")
    assert c3.pede_voucher and c3.vouchers_lista == []
    html = relatorios.relatorio_html(ls, "teste", servicos.rodada_atual(sessao), "Coord")
    assert "Vouchers para citar no CTFB" in html
    assert '<a href="https://www.gbif.org/occurrence/999">UFPR DZUP CAT-04</a>' in html
    assert "nenhum voucher publicado" in html                      # CTFB-03 sem voucher fica visível
    wb = load_workbook(BytesIO(relatorios.planilha(ls, "teste")))
    sg = wb["Sugestões"]
    cab = [c.value for c in sg[1]]
    iv = cab.index("vouchers (citar no CTFB)")
    vals = [r[iv] for r in sg.iter_rows(min_row=2, values_only=True)]
    assert "MZSP 5555; UFPR DZUP CAT-04" in vals
    assert c1.serie["n"] == 3 and c1.serie["material_tipo"] == "UFPR DZUP CAT-20 (Paratype)"
    assert c3.serie is None
    assert "Série de espécimes: 3 em 2 coleção(ões), com material-tipo" in html
    se = list(wb["Serie de especimes"].iter_rows(values_only=True))
    assert len(se) == 4 and ("CAT-20" in se[1]) and ("Paratype" in se[1])
