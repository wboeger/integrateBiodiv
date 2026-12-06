# arquitetura.md: 10.7 Portal
# Relatório e planilha gerados na hora, a partir do que a pessoa vê no painel (já com as respostas dela).
# O relatório completo do pipeline (Quarto), quando existe, também fica disponível para baixar.
from __future__ import annotations

import io
from datetime import date

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation

from python.planilhas.saida import celula_segura

from .servicos import RESPOSTAS, Linha, resumo_contagens

MAX_TEXTO = 300  # como REC_MAX_PRIORITARIAS no pipeline: o texto traz as 300 mais importantes; a planilha traz tudo

COLUNAS = [("chave", "chave"), ("codigo", "código"), ("rotulo", "sugestão"), ("confianca", "confiança"),
           ("situacao", "situação"), ("estado", "estado na rodada"), ("primeira_vez", "primeira vez"),
           ("destino", "coleção (recurso IPT)"), ("catalog_number", "catalogNumber"), ("occurrence_id", "occurrenceID"),
           ("nome_publicado", "nome publicado"), ("nome_ctfb", "nome no CTFB"), ("taxon", "táxon"), ("uf", "UF"),
           ("vouchers_texto", "vouchers (citar no CTFB)"), ("vouchers_links", "vouchers no GBIF"),
           ("serie_texto", "série de espécimes (nome novo)"),
           ("detalhe", "detalhe"), ("link_gbif", "GBIF")]

_env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=select_autoescape(["html"]))


def _valor(l: Linha, campo: str):
    if campo == "situacao":
        return l.situacao
    return getattr(l.item, campo, None)


def planilha(linhas: list[Linha], titulo: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    c = resumo_contagens(linhas)
    for i, t in enumerate([titulo,
                           "Estas são sugestões, não exigências: a sua opinião taxonômica pode ser diferente, e isso é legítimo.",
                           "Você pode responder no painel ou preencher as colunas 'resposta' e 'justificativa' da aba Sugestões",
                           "e enviar esta planilha pelo painel. Não responder também está tudo bem.",
                           "Itens com 'Discordo' deixam de aparecer, a menos que a evidência mude.",
                           "",
                           f"Pendentes: {c['pendentes']}   Respondidas: {c['respondidas']}   Resolvidas: {c['resolvidas']}"], 1):
        ws.cell(row=i, column=1, value=t)
    ws["A1"].font = Font(bold=True, size=13)
    ws.cell(row=9, column=1, value="código").font = Font(bold=True)
    ws.cell(row=9, column=2, value="pendentes").font = Font(bold=True)
    for i, (cod, n) in enumerate(sorted(c["por_codigo"].items()), 10):
        ws.cell(row=i, column=1, value=cod)
        ws.cell(row=i, column=2, value=n)
    ws.column_dimensions["A"].width = 100
    sg = wb.create_sheet("Sugestões")
    cab = [rot for _, rot in COLUNAS] + ["resposta", "justificativa"]
    sg.append(cab)
    for cel in sg[1]:
        cel.font = Font(bold=True)
    for l in linhas:   # textos vindos dos dados passam por celula_segura (= + - @ não viram fórmula)
        sg.append([celula_segura(x) for x in [_valor(l, c) for c, _ in COLUNAS] +
                  [RESPOSTAS.get(l.resposta.resposta) if l.resposta else None, l.resposta.justificativa if l.resposta else None]])
    if linhas:
        col = len(cab) - 1
        letra = sg.cell(row=1, column=col).column_letter
        dv = DataValidation(type="list", formula1='"' + ",".join(RESPOSTAS.values()) + '"', allow_blank=True)
        sg.add_data_validation(dv)
        dv.add(f"{letra}2:{letra}{len(linhas) + 1}")
    sg.freeze_panes = "A2"
    for i, (_, rot) in enumerate(COLUNAS + [("", "resposta"), ("", "justificativa")], 1):
        sg.column_dimensions[sg.cell(row=1, column=i).column_letter].width = 50 if rot in ("detalhe", "chave") or rot.startswith(("vouchers", "série")) else 14
    # CTFB-01: série completa de espécimes de cada nome novo, um espécime por linha
    linhas_serie = [(l.item, e) for l in linhas if l.item.serie for e in l.item.serie["lista"]]
    if linhas_serie:
        ws2 = wb.create_sheet("Serie de especimes")
        cab2 = ["chave", "táxon", "instituição", "coleção (recurso IPT)", "institutionCode", "collectionCode",
                "catalogNumber", "typeStatus", "UF", "occurrenceID"]
        ws2.append(cab2)
        for cel in ws2[1]:
            cel.font = Font(bold=True)
        for it, e in linhas_serie:
            ws2.append([celula_segura(x) for x in [it.chave, it.taxon, e.get("instituicao"), e.get("colecao"), e.get("institutionCode"),
                        e.get("collectionCode"), e.get("catalogNumber"), e.get("typeStatus"), e.get("uf"), e.get("occurrenceID")]])
        ws2.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


ROTULO_PARA_RESPOSTA = {v.lower(): k for k, v in RESPOSTAS.items()} | {k: k for k in RESPOSTAS}


def ler_planilha_respostas(dados: bytes) -> list[tuple[str, str, str | None]]:
    """(chave, resposta, justificativa) das linhas preenchidas da aba Sugestões."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
    if "Sugestões" not in wb.sheetnames:
        raise ValueError("A planilha não tem a aba 'Sugestões'. Use a planilha baixada do painel.")
    linhas = list(wb["Sugestões"].iter_rows(values_only=True))
    if not linhas:
        return []
    cab = [str(x or "").strip().lower() for x in linhas[0]]
    try:
        ic, ir, ij = cab.index("chave"), cab.index("resposta"), cab.index("justificativa")
    except ValueError:
        raise ValueError("A aba 'Sugestões' precisa das colunas chave, resposta e justificativa.")
    out = []
    for l in linhas[1:]:
        r = str(l[ir] or "").strip().lower()
        if not r or not l[ic]:
            continue
        if r not in ROTULO_PARA_RESPOSTA:
            continue
        out.append((str(l[ic]), ROTULO_PARA_RESPOSTA[r], (str(l[ij]).strip() if l[ij] else None)))
    return out


def relatorio_html(linhas: list[Linha], titulo: str, rodada, nome: str | None, desde: date | None = None,
                   planilhas: list[dict] | None = None) -> str:
    """planilhas: relatórios de mapeamento das planilhas aprovadas da pessoa (seção 'Dados recebidos por planilha')."""
    pend = [l for l in linhas if l.situacao == "pendente" and not l.item.so_planilha]
    return _env.get_template("relatorio.html").render(
        titulo=titulo, rodada=rodada, nome=nome, c=resumo_contagens(linhas, desde), pendentes=pend[:MAX_TEXTO],
        n_pendentes=len(pend), max_texto=MAX_TEXTO, respostas=RESPOSTAS, hoje=date.today(), planilhas=planilhas or [])
