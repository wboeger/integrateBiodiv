# arquitetura.md: Entrada por planilha (coleções sem IPT) -> saídas
# dados/planilhas/<slug>/: registros.parquet (só a versão mais recente, decisão do Walter), mapeamento.json (atual +
# histórico, reaproveitado no próximo envio da mesma coleção), relatorio_mapeamento.json e metadados.json
# (instituição, consentimento, aprovação). O pipeline (R/planilhas.R) só lê as planilhas com aprovado = true.
from __future__ import annotations

import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .normalizar import COLUNAS_BASE, slug

TEXTO_CONSENTIMENTO = "Autorizo que estes dados não publicados gerem sugestões ao CTFB."
NUMERICAS = {"decimalLatitude": pa.float64(), "decimalLongitude": pa.float64(), "year": pa.int64(), "linha_planilha": pa.int64()}


def slug_colecao(instituicao: str, colecao: str) -> str:
    return f"{slug(instituicao)}-{slug(colecao)}"


def celula_segura(v):
    """Texto que o Excel leria como fórmula (= + - @, tabulação, retorno) ganha um apóstrofo na frente."""
    if isinstance(v, str) and v and v[0] in "=+-@\t\r":
        return "'" + v
    return v


def _ler_json(p: Path, padrao=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def historico(dir_base: str | Path, instituicao: str, colecao: str) -> list[dict]:
    """Mapeamentos anteriores da mesma coleção (o atual primeiro), para mapeamento.historico_de()."""
    m = _ler_json(Path(dir_base) / slug_colecao(instituicao, colecao) / "mapeamento.json", {})
    return ([m["atual"]] if m.get("atual") else []) + list(reversed(m.get("historico", [])))


def tabela(registros: list[dict]) -> pa.Table:
    extras = sorted({k for r in registros for k in r} - set(COLUNAS_BASE))
    nomes = COLUNAS_BASE + extras
    cols = {}
    for n in nomes:
        tipo = NUMERICAS.get(n, pa.string())
        vals = [r.get(n) for r in registros]
        if tipo == pa.string():
            vals = [None if v is None else str(v) for v in vals]
        cols[n] = pa.array(vals, type=tipo)
    return pa.table(cols)


def gravar(dir_base: str | Path, registros: list[dict], proposta: dict, relatorio: dict, respostas: dict,
           arquivo: str | Path | None = None, enviado_por: str | None = None, aprovado: bool = False,
           aprovado_por: str | None = None) -> Path:
    inst, col = respostas["instituicao"].strip(), respostas["colecao"].strip()
    d = Path(dir_base) / slug_colecao(inst, col)
    d.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    tmp = d / "registros.parquet.tmp"
    pq.write_table(tabela(registros), tmp)
    tmp.replace(d / "registros.parquet")
    m = _ler_json(d / "mapeamento.json", {}) or {}
    hist = list(m.get("historico", []))
    if m.get("atual"):
        hist.append(m["atual"])
    atual = {"data": agora, "arquivo": Path(arquivo).name if arquivo else relatorio.get("arquivo"), "aba": proposta["aba"],
             "modo": respostas.get("representa"), "respostas": respostas,
             "colunas": [{k: c[k] for k in ("indice", "nome", "termo", "metodo", "score", "situacao")} for c in proposta["colunas"]]}
    (d / "mapeamento.json").write_text(json.dumps({"atual": atual, "historico": hist[-20:]}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    (d / "relatorio_mapeamento.json").write_text(json.dumps({**relatorio, "data": agora}, ensure_ascii=False, indent=1,
                                                            default=str), encoding="utf-8")
    sha = hashlib.sha256(Path(arquivo).read_bytes()).hexdigest() if arquivo and Path(arquivo).exists() else None
    meta = {"slug": d.name, "colecao": f"planilha:{d.name}", "instituicao": inst, "nome_colecao": col,
            "arquivo": atual["arquivo"], "aba": proposta["aba"], "sha256": sha, "data_envio": agora, "enviado_por": enviado_por,
            "consentimento": bool(respostas.get("consentimento")),
            "consentimento_texto": TEXTO_CONSENTIMENTO if respostas.get("consentimento") else None,
            "aprovado": bool(aprovado), "aprovado_por": aprovado_por, "aprovado_em": agora if aprovado else None,
            "n_registros": len(registros)}
    (d / "metadados.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def relatorio_xlsx(rel: dict) -> bytes:
    """Relatório de mapeamento em .xlsx (todo texto passa por celula_segura)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    linhas = [("Arquivo", rel.get("arquivo")), ("Aba", rel.get("aba")), ("Instituição", rel.get("instituicao")),
              ("Coleção", rel.get("colecao")), ("Cada linha é", rel.get("modo")), ("Linhas lidas", rel.get("n_linhas_lidas")),
              ("Linhas aceitas", rel.get("n_linhas_aceitas")), ("Linhas recusadas", rel.get("n_linhas_rejeitadas")),
              ("Registros gerados", rel.get("n_registros")),
              ("Coordenadas lidas", f"{rel['coordenadas']['n_lidas']} de {rel['coordenadas']['n_com_valor']}")]
    for k, v in linhas:
        ws.append([k, celula_segura(v)])
    ws.append([])
    for t in rel.get("limitacoes", []):
        ws.append([celula_segura(t)])
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 60

    def aba(nome, cab, dados):
        w = wb.create_sheet(nome)
        w.append(cab)
        for c in w[1]:
            c.font = Font(bold=True)
        for l in dados:
            w.append([celula_segura(x) for x in l])
        w.freeze_panes = "A2"
    aba("Mapeamento", ["coluna", "termo Darwin Core", "método", "pontuação", "definição"],
        [(m["coluna"], m["termo"], m["metodo"], m["score"], m.get("definicao_pt")) for m in rel.get("mapeamento", [])])
    aba("Aplicabilidade", ["código", "recomendação", "situação", "detalhe"],
        [(m["codigo"], m["rotulo"], m["situacao"], m["detalhe"]) for m in rel.get("matriz", [])])
    aba("Recusadas", ["linha", "motivo"], [(x["linha"], x["motivo"]) for x in rel.get("rejeitadas", [])])
    aba("Coordenadas nao lidas", ["linha", "valor"], [(x["linha"], x["valor"]) for x in rel["coordenadas"]["nao_lidas"]])
    aba("Duplicados", ["catalogNumber", "linhas"], [(x["catalogNumber"], ", ".join(map(str, x["linhas"]))) for x in rel.get("duplicados", [])])
    aba("Datas", ["linha", "coluna", "valor", "aviso"], [(x["linha"], x["coluna"], x["valor"], x["aviso"]) for x in rel.get("datas_avisos", [])])
    aba("Colunas ignoradas", ["coluna"], [(c,) for c in rel.get("colunas_ignoradas", [])])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
