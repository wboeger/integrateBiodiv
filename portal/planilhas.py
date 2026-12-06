# arquitetura.md: Entrada por planilha (coleções sem IPT), no portal
# Envio de planilha por curador(a): guarda o arquivo, pede o consentimento, faz as perguntas do mapeamento
# (python/planilhas) e deixa o envio pendente até o administrador aprovar. Na aprovação, grava a tabela Darwin Core em
# dados/planilhas/<slug>/ (lida pelo pipeline) e cria o vínculo de curador(a) com a coleção "planilha:<slug>",
# para que as sugestões dessa coleção apareçam no painel da pessoa.
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from python.planilhas import PlanilhaInvalida, aplicar, gravar, ler_planilha, mapear_arquivo
from python.planilhas.leitura import EXTENSOES, LIMITE_BYTES
from python.planilhas.saida import TEXTO_CONSENTIMENTO, slug_colecao

from .db import EnvioPlanilha, Usuario, Vinculo, agora


def receber(s: Session, u: Usuario, nome_arquivo: str, dados: bytes, instituicao: str, colecao: str,
            consentimento: bool, dir_recebidas: str | Path) -> EnvioPlanilha:
    nome = Path(nome_arquivo or "").name
    ext = Path(nome).suffix.lower()
    if ext not in EXTENSOES:
        raise ValueError("Envie um arquivo .xlsx, .xls ou .csv (sem macros).")
    if not dados:
        raise ValueError("O arquivo está vazio.")
    if len(dados) > LIMITE_BYTES:
        raise ValueError(f"Arquivo grande demais (limite {LIMITE_BYTES // 1_000_000} MB).")
    instituicao, colecao = (instituicao or "").strip()[:200], (colecao or "").strip()[:300]
    if not instituicao or not colecao:
        raise ValueError("Informe a sigla da instituição e o nome da coleção.")
    e = EnvioPlanilha(usuario_id=u.id, arquivo_nome=nome[:300], caminho="", sha256=hashlib.sha256(dados).hexdigest(),
                      tamanho=len(dados), instituicao=instituicao, colecao=colecao, slug=slug_colecao(instituicao, colecao),
                      consentimento=bool(consentimento), consentimento_em=agora() if consentimento else None,
                      consentimento_texto=TEXTO_CONSENTIMENTO if consentimento else None)
    s.add(e)
    s.flush()
    d = Path(dir_recebidas) / str(e.id)
    d.mkdir(parents=True, exist_ok=True)
    arq = d / f"original{ext}"          # nunca o nome enviado (evita caminhos e nomes perigosos)
    arq.write_bytes(dados)
    e.caminho = str(arq)
    try:
        abas, _ = ler_planilha(arq, nome)
    except PlanilhaInvalida as err:
        s.rollback()
        arq.unlink(missing_ok=True)
        raise ValueError(str(err)) from err
    if not abas:
        s.rollback()
        arq.unlink(missing_ok=True)
        raise ValueError("Nenhuma aba com dados foi encontrada.")
    if len(abas) == 1:
        e.aba = abas[0].nome
    s.commit()
    return e


def abas(e: EnvioPlanilha) -> list:
    return ler_planilha(e.caminho, e.arquivo_nome)[0]


def aba_escolhida(e: EnvioPlanilha):
    return next((a for a in abas(e) if a.nome == e.aba), None)


def respostas_completas(e: EnvioPlanilha) -> dict:
    r = e.respostas_dict()
    r.update({"instituicao": e.instituicao, "colecao": e.colecao, "consentimento": bool(e.consentimento)})
    return r


def proposta(e: EnvioPlanilha, dir_planilhas: str) -> dict | None:
    a = aba_escolhida(e)
    return mapear_arquivo(a, respostas_completas(e), dir_planilhas) if a else None


def salvar_formulario(s: Session, e: EnvioPlanilha, form) -> None:
    """Respostas da tela de mapeamento. Campos: representa, col_<i>, hemisferio, pais_uf, utm, cand_<k>/ok_<k>/nome_<k>."""
    r = e.respostas_dict()
    if form.get("representa") in ("especime", "hospedeiro"):
        if r.get("representa") != form["representa"]:
            r["colunas"] = {}          # o modo muda o que as colunas taxonômicas significam
            r.pop("nomes_parasitas", None)
        r["representa"] = form["representa"]
    cols = dict(r.get("colunas") or {})
    for k in form.keys():
        if m := re.fullmatch(r"col_(\d+)", k):
            v = (form.get(k) or "").strip()
            if v:
                cols[m.group(1)] = v
    r["colunas"] = cols
    for campo, chave in (("hemisferio", "hemisferio"), ("utm", "utm")):
        if form.get(campo):
            r[chave] = form.get(campo).strip()[:100]
    if form.get("pais_uf") in ("sim", "nao"):
        r["pais_uf_da_localidade"] = form.get("pais_uf") == "sim"
    cands = {m.group(1): form.get(k) for k in form.keys() if (m := re.fullmatch(r"cand_(\d+)", k))}
    if cands:
        nomes = {}
        for i, c in cands.items():
            corr = (form.get(f"nome_{i}") or "").strip()[:200]
            nomes[c] = (corr or c) if form.get(f"ok_{i}") else None
        r["nomes_parasitas"] = nomes
    e.respostas = json.dumps(r, ensure_ascii=False)
    s.commit()


def enviar_para_aprovacao(s: Session, e: EnvioPlanilha, dir_planilhas: str) -> None:
    p = proposta(e, dir_planilhas)
    if p is None or p["perguntas"]:
        raise ValueError("Ainda há perguntas sem resposta.")
    aplicar(aba_escolhida(e), p, respostas_completas(e), e.arquivo_nome)   # confere que a aplicação funciona
    e.estado, e.enviado_em = "pendente", agora()
    s.commit()


def previa(e: EnvioPlanilha, dir_planilhas: str) -> tuple[list[dict], dict]:
    p = proposta(e, dir_planilhas)
    return aplicar(aba_escolhida(e), p, respostas_completas(e), e.arquivo_nome)


def decidir(s: Session, e: EnvioPlanilha, aprovar: bool, quem: str, dir_planilhas: str) -> EnvioPlanilha:
    if e.estado != "pendente":
        raise ValueError("Este envio não está aguardando aprovação.")
    e.decidido_em, e.decidido_por = agora(), quem
    if not aprovar:
        e.estado = "recusado"
        s.commit()
        return e
    p = proposta(e, dir_planilhas)
    regs, rel = aplicar(aba_escolhida(e), p, respostas_completas(e), e.arquivo_nome)
    enviado_por = e.usuario.email if e.usuario else None
    d = gravar(dir_planilhas, regs, p, rel, respostas_completas(e), arquivo=e.caminho, enviado_por=enviado_por,
               aprovado=True, aprovado_por=quem)
    meta = json.loads((d / "metadados.json").read_text(encoding="utf-8"))
    meta["arquivo"] = e.arquivo_nome
    (d / "metadados.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    e.estado, e.n_registros = "aprovado", len(regs)
    tag = f"planilha:{d.name}"
    if e.usuario and not any(v.tag_ipt == tag and v.tipo == "curador" for v in e.usuario.vinculos):
        e.usuario.vinculos.append(Vinculo(tipo="curador", tag_ipt=tag, colecao=f"{e.instituicao} {e.colecao} (planilha)",
                                          estado="aprovado", metodo="planilha", decidido_em=agora(), decidido_por=quem,
                                          detalhe_verificacao="coleção sem IPT, dados por planilha aprovada"))
    else:
        for v in (e.usuario.vinculos if e.usuario else []):
            if v.tag_ipt == tag:
                v.estado = "aprovado"
    s.commit()
    return e


def meus_envios(s: Session, u: Usuario) -> list[EnvioPlanilha]:
    return list(s.scalars(select(EnvioPlanilha).where(EnvioPlanilha.usuario_id == u.id).order_by(EnvioPlanilha.criado_em.desc())))


def pendentes(s: Session) -> list[EnvioPlanilha]:
    return list(s.scalars(select(EnvioPlanilha).where(EnvioPlanilha.estado == "pendente").order_by(EnvioPlanilha.enviado_em)))


def relatorios_do_usuario(tags: set[str], dir_planilhas: str) -> list[dict]:
    """Relatórios de mapeamento das planilhas aprovadas das coleções da pessoa (seção 'Dados recebidos por planilha')."""
    out = []
    for t in sorted(tags):
        if not t.startswith("planilha:"):
            continue
        d = Path(dir_planilhas) / t.split(":", 1)[1]
        try:
            rel = json.loads((d / "relatorio_mapeamento.json").read_text(encoding="utf-8"))
            meta = json.loads((d / "metadados.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if meta.get("aprovado"):
            out.append({**rel, "arquivo": meta.get("arquivo") or rel.get("arquivo"), "consentimento": meta.get("consentimento"),
                        "gerado_em": meta.get("aprovado_em")})
    return out
