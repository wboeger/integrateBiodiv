# arquitetura.md: 10.7 Portal
# Regras do portal, sem dependência da interface web: quem vê o quê, respostas, importação da rodada,
# exportação das respostas para o pipeline, verificação de vínculo, convites e resumos periódicos.
from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .db import Envio, Item, Preferencia, RelatorioPipeline, Resposta, Rodada, Usuario, Vinculo, agora

# Vocabulário do pipeline (dados/sistema/respostas.csv) e rótulos mostrados às pessoas
RESPOSTAS = {
    "adotada": "Aceito",
    "nao_adotada": "Discordo",
    "ja_corrigida_base_interna": "Já corrigido",
    "a_verificar": "Vou verificar",
}
ENCERRAM = {"adotada", "nao_adotada", "ja_corrigida_base_interna"}  # saem das pendências
ABERTOS = {"nova", "persistente", "reaberta"}
MESES = {"mensal": 1, "trimestral": 3, "semestral": 6, "anual": 12}
CONFIANCA_ORDEM = {"alta": 0, "media": 1, "baixa": 2, "informativa": 3}
COLUNAS_ITEM = {"chave", "codigo", "rotulo", "tipo_destino", "destino", "hierarquia", "confianca", "estado",
                "primeira_vez", "resolvida_em", "so_planilha", "taxon", "nome_publicado", "nome_ctfb", "uf",
                "catalogNumber", "occurrenceID", "detalhe", "evidencia", "link_gbif"}


def normaliza_email(e: str) -> str:
    return (e or "").strip().lower()


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------------------
# Rodadas
# ---------------------------------------------------------------------------

def rodada_atual(s: Session) -> Rodada | None:
    return s.scalars(select(Rodada).order_by(Rodada.id.desc()).limit(1)).first()


def _v(x):
    return None if x is None or x == "" or x == "NA" else x


def importar_rodada(s: Session, pasta: str | Path, dir_destinatarios: str | Path | None = None) -> Rodada:
    """Lê output/portal/AAAA-MM/ (exportar_portal() no R) e substitui os itens daquela rodada."""
    pasta = Path(pasta)
    meta = json.loads((pasta / "rodada.json").read_text(encoding="utf-8"))
    rid = meta["rodada"]
    r = s.get(Rodada, rid) or Rodada(id=rid)
    r.data_rodada = _v(meta.get("data_rodada"))
    r.ctfb_versao = _v(meta.get("ctfb_versao"))
    r.data_snapshot = _v(meta.get("data_snapshot"))
    r.importada_em = agora()
    s.add(r)
    s.flush()
    s.query(Item).filter(Item.rodada == rid).delete()
    n = 0
    with open(pasta / "recomendacoes.csv", newline="", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            extra = {k: v for k, v in linha.items() if k not in COLUNAS_ITEM and _v(v) is not None}
            s.add(Item(
                rodada=rid, chave=linha["chave"], codigo=linha["codigo"], rotulo=_v(linha.get("rotulo")),
                tipo_destino=linha["tipo_destino"], destino=_v(linha.get("destino")),
                hierarquia=_v(linha.get("hierarquia")), confianca=_v(linha.get("confianca")),
                estado=_v(linha.get("estado")), primeira_vez=_v(linha.get("primeira_vez")),
                resolvida_em=_v(linha.get("resolvida_em")),
                so_planilha=str(linha.get("so_planilha", "")).upper() == "TRUE",
                taxon=_v(linha.get("taxon")), nome_publicado=_v(linha.get("nome_publicado")),
                nome_ctfb=_v(linha.get("nome_ctfb")), uf=_v(linha.get("uf")),
                catalog_number=_v(linha.get("catalogNumber")), occurrence_id=_v(linha.get("occurrenceID")),
                detalhe=_v(linha.get("detalhe")), evidencia=_v(linha.get("evidencia")),
                link_gbif=_v(linha.get("link_gbif")), extra=json.dumps(extra, ensure_ascii=False) if extra else None))
            n += 1
    r.n_itens = n
    # relatórios completos do pipeline (Quarto), quando existirem, ficam disponíveis para baixar
    if dir_destinatarios:
        man = Path(dir_destinatarios) / rid / "destinatarios_da_rodada.csv"
        s.query(RelatorioPipeline).filter(RelatorioPipeline.rodada == rid).delete()
        if man.exists():
            with open(man, newline="", encoding="utf-8") as f:
                for m in csv.DictReader(f):
                    if not _v(m.get("email")):
                        continue
                    p = Path(m.get("pasta") or "")
                    if not p.is_absolute():
                        p = Path(dir_destinatarios) / rid / m["id"]
                    papel = "curador" if m.get("papel") == "curador" else "coordenador"
                    for arq, tipo in ((p / f"relatorio_{m['id']}.html", "html"), (p / f"recomendacoes_{m['id']}.xlsx", "xlsx")):
                        if arq.exists():
                            s.add(RelatorioPipeline(rodada=rid, email=normaliza_email(m["email"]), papel=papel,
                                                    arquivo=str(arq), tipo=tipo))
    s.commit()
    return r


# ---------------------------------------------------------------------------
# Quem vê o quê
# ---------------------------------------------------------------------------

@dataclass
class Escopo:
    tags: set[str]
    taxa: set[str]

    @property
    def vazio(self) -> bool:
        return not self.tags and not self.taxa


def escopo(u: Usuario) -> Escopo:
    ap = [v for v in u.vinculos if v.estado == "aprovado"]
    return Escopo(tags={v.tag_ipt for v in ap if v.tipo == "curador" and v.tag_ipt},
                  taxa={v.taxon for v in ap if v.tipo == "coordenador" and v.taxon})


def _filtro_escopo(e: Escopo):
    conds = []
    if e.tags:
        conds.append((Item.tipo_destino == "colecao") & Item.destino.in_(sorted(e.tags)))
    for t in sorted(e.taxa):  # mesma regra de casa_taxa() no R: o táxon aparece na hierarquia do item
        conds.append((Item.tipo_destino == "ctfb") & Item.hierarquia.contains(f";{t};"))
    return or_(*conds)


def papel_do_item(it: Item) -> str:
    return "curador" if it.tipo_destino == "colecao" else "coordenador"


def ultimas_respostas(s: Session, chaves: list[str]) -> dict[str, Resposta]:
    out: dict[str, Resposta] = {}
    for i in range(0, len(chaves), 500):
        lote = chaves[i:i + 500]
        for r in s.scalars(select(Resposta).where(Resposta.chave.in_(lote)).order_by(Resposta.criado_em, Resposta.id)):
            out[r.chave] = r  # a mais recente vence
    return out


def situacao(it: Item, resp: Resposta | None) -> str:
    """pendente | respondida | resolvida, do ponto de vista de quem vê o item."""
    if it.estado == "resolvida":
        return "resolvida"
    if it.estado in ("nao_adotada", "ja_corrigida_base_interna"):
        return "respondida"
    if resp and resp.resposta in ENCERRAM:
        # "discordo" deixa de aparecer, a menos que a evidência tenha mudado desde a resposta (como no pipeline)
        if resp.resposta == "nao_adotada" and (resp.evidencia or "") != (it.evidencia or "") and it.estado == "reaberta":
            return "pendente"
        return "respondida"
    return "pendente"


@dataclass
class Linha:
    item: Item
    resposta: Resposta | None
    situacao: str
    nova_desde: bool = False


def itens_visiveis(s: Session, u: Usuario, rodada: str | None = None) -> list[Linha]:
    e = escopo(u)
    r = rodada or (rodada_atual(s).id if rodada_atual(s) else None)
    if e.vazio or not r:
        return []
    itens = list(s.scalars(select(Item).where(Item.rodada == r, _filtro_escopo(e))))
    resp = ultimas_respostas(s, [i.chave for i in itens])
    linhas = [Linha(i, resp.get(i.chave), situacao(i, resp.get(i.chave))) for i in itens]
    linhas.sort(key=lambda l: ({"pendente": 0, "respondida": 1, "resolvida": 2}[l.situacao],
                               CONFIANCA_ORDEM.get(l.item.confianca or "", 9), l.item.codigo, l.item.chave))
    return linhas


def pode_ver(s: Session, u: Usuario, chave: str) -> Item | None:
    e = escopo(u)
    r = rodada_atual(s)
    if e.vazio or not r:
        return None
    return s.scalars(select(Item).where(Item.rodada == r.id, Item.chave == chave, _filtro_escopo(e))).first()


def responder(s: Session, u: Usuario, chave: str, resposta: str, justificativa: str | None) -> Resposta:
    if resposta not in RESPOSTAS:
        raise ValueError("Resposta desconhecida.")
    justificativa = (justificativa or "").strip() or None
    if resposta == "nao_adotada" and not justificativa:
        raise ValueError("Para discordar, escreva uma justificativa curta: ela ajuda o CTFB e evita reenviar o item.")
    it = pode_ver(s, u, chave)
    if it is None:
        raise PermissionError("Esta sugestão não está entre as suas.")
    r = Resposta(chave=chave, usuario_id=u.id, papel=papel_do_item(it), resposta=resposta,
                 justificativa=justificativa, evidencia=it.evidencia, rodada=it.rodada, codigo=it.codigo)
    s.add(r)
    s.commit()
    return r


def resumo_contagens(linhas: list[Linha], desde: date | None = None) -> dict:
    c = Counter(l.situacao for l in linhas)
    pend = [l for l in linhas if l.situacao == "pendente" and not l.item.so_planilha]
    novas = [l for l in pend if desde is None or (l.item.primeira_vez and l.item.primeira_vez > desde.isoformat())]
    resolvidas = [l for l in linhas if l.situacao == "resolvida" and
                  (desde is None or (l.item.resolvida_em and l.item.resolvida_em > desde.isoformat()))]
    return {"pendentes": c["pendente"], "respondidas": c["respondida"], "resolvidas": len(resolvidas),
            "novas": len(novas), "alta": sum(1 for l in pend if l.item.confianca == "alta"),
            "reabertas": sum(1 for l in pend if l.item.estado == "reaberta"),
            "por_codigo": Counter(l.item.codigo for l in pend)}


# ---------------------------------------------------------------------------
# Respostas -> pipeline
# ---------------------------------------------------------------------------

CAMPOS_RESPOSTAS = ["chave", "resposta", "justificativa", "data_resposta", "evidencia", "fonte"]


def exportar_respostas(s: Session, arq: str | Path) -> int:
    """Acrescenta a dados/sistema/respostas.csv as respostas novas do portal (sem dados pessoais).
    O pipeline (aplicar_respostas no R) passa a tratá-las como as respostas das planilhas devolvidas."""
    arq = Path(arq)
    novas = list(s.scalars(select(Resposta).where(Resposta.exportada_em.is_(None)).order_by(Resposta.criado_em)))
    if not novas:
        return 0
    existe = arq.exists() and arq.stat().st_size > 0
    arq.parent.mkdir(parents=True, exist_ok=True)
    with open(arq, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_RESPOSTAS)
        if not existe:
            w.writeheader()
        for r in novas:
            w.writerow({"chave": r.chave, "resposta": r.resposta, "justificativa": r.justificativa or "",
                        "data_resposta": r.criado_em.strftime("%Y-%m-%d"), "evidencia": r.evidencia or "",
                        "fonte": f"portal:{r.papel}"})
            r.exportada_em = agora()
    s.commit()
    return len(novas)


def estatisticas(s: Session) -> list[dict]:
    """Taxa de resposta e de aceitação por código e papel (resultado empírico para o artigo).
    Usa a resposta mais recente de cada item; itens vistos = itens da rodada atual no escopo de alguém."""
    r = rodada_atual(s)
    if not r:
        return []
    usuarios = list(s.scalars(select(Usuario).where(Usuario.consentimento_em.is_not(None))))
    vistos: dict[str, Item] = {}
    for u in usuarios:
        e = escopo(u)
        if e.vazio:
            continue
        for it in s.scalars(select(Item).where(Item.rodada == r.id, _filtro_escopo(e))):
            vistos[it.chave] = it
    resp = ultimas_respostas(s, list(vistos))
    tab: dict[tuple, Counter] = defaultdict(Counter)
    for k, it in vistos.items():
        g = (it.codigo, papel_do_item(it))
        tab[g]["vistos"] += 1
        if k in resp:
            tab[g]["respondidos"] += 1
            tab[g][resp[k].resposta] += 1
    out = []
    for (cod, papel), c in sorted(tab.items()):
        decididos = c["adotada"] + c["nao_adotada"] + c["ja_corrigida_base_interna"]
        out.append({"codigo": cod, "papel": papel, "itens_vistos": c["vistos"], "respondidos": c["respondidos"],
                    "aceito": c["adotada"], "discordo": c["nao_adotada"], "ja_corrigido": c["ja_corrigida_base_interna"],
                    "vou_verificar": c["a_verificar"],
                    "taxa_resposta": round(c["respondidos"] / c["vistos"], 3) if c["vistos"] else None,
                    "taxa_aceitacao": round((c["adotada"] + c["ja_corrigida_base_interna"]) / decididos, 3) if decididos else None})
    return out


# ---------------------------------------------------------------------------
# Vínculos e verificação
# ---------------------------------------------------------------------------

def ler_destinatarios(dir_sistema: str | Path) -> list[dict]:
    arq = Path(dir_sistema) / "destinatarios.csv"
    if not arq.exists():
        return []
    with open(arq, newline="", encoding="utf-8") as f:
        return [d for d in csv.DictReader(f) if normaliza_email(d.get("email", ""))]


def taxa_de(texto: str | None) -> list[str]:
    return [t.strip() for t in re.split(r"[,;]", texto or "") if t.strip()]


def interpretar_url_ipt(url: str) -> tuple[str, str]:
    """(base do IPT, recurso r=...) a partir de um endereço de recurso do IPT."""
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https") or not u.netloc:
        raise ValueError("Informe o endereço completo do recurso no IPT (começa com https://).")
    tag = (parse_qs(u.query).get("r") or [""])[0].strip()
    if not tag:
        raise ValueError("O endereço precisa indicar o recurso (…/resource?r=nome_do_recurso).")
    caminho = re.sub(r"/(resource|eml|archive|resource\.do|eml\.do|archive\.do)$", "", u.path.rstrip("/"))
    return f"{u.scheme}://{u.netloc}{caminho}", tag


def emails_do_eml(xml_texto: str) -> set[str]:
    raiz = ET.fromstring(xml_texto)
    out = set()
    for el in raiz.iter():
        if el.tag.split("}")[-1] == "electronicMailAddress" and el.text:
            out.add(normaliza_email(el.text))
    return out


def buscar_eml(base: str, tag: str, timeout: int = 15) -> str:
    import requests
    r = requests.get(f"{base}/eml.do", params={"r": tag}, timeout=timeout,
                     headers={"User-Agent": "portal-colecoes-ctfb/0.1"})
    r.raise_for_status()
    return r.text


def _mascara(e: str) -> str:
    u, _, d = e.partition("@")
    return (u[:2] + "…@" + d) if d else "…"


def cadastrar_ipt(s: Session, u: Usuario, url: str, colecao: str | None, dir_sistema: str,
                  verificar_eml: bool = True, buscar=buscar_eml) -> Vinculo:
    base, tag = interpretar_url_ipt(url)
    if any(v.tipo == "curador" and v.tag_ipt == tag and v.estado != "recusado" for v in u.vinculos):
        raise ValueError("Este recurso já está no seu cadastro.")
    v = Vinculo(usuario=u, tipo="curador", tag_ipt=tag, url_ipt=url.strip(), colecao=(colecao or "").strip() or None)
    s.add(v)
    email = normaliza_email(u.email)
    piloto = [d for d in ler_destinatarios(dir_sistema)
              if d.get("papel") == "curador" and normaliza_email(d["email"]) == email and d.get("tag_ipt") == tag]
    if piloto:
        v.estado, v.metodo = "aprovado", "lista_piloto"
        v.colecao = v.colecao or piloto[0].get("colecao")
        v.detalhe_verificacao = "E-mail igual ao da lista de curadores do piloto (destinatarios.csv)."
    elif verificar_eml:
        try:
            emails = emails_do_eml(buscar(base, tag))
            if email in emails:
                v.estado, v.metodo = "aprovado", "eml"
                v.detalhe_verificacao = "E-mail igual a um contato dos metadados (EML) do recurso."
            else:
                v.detalhe_verificacao = ("E-mail diferente dos contatos do EML (" +
                                         (", ".join(sorted(_mascara(e) for e in emails)) or "nenhum e-mail") +
                                         "). Aguarda aprovação.")
        except Exception as exc:  # IPT fora do ar, endereço errado, XML inválido
            v.detalhe_verificacao = f"Não foi possível ler o EML do recurso ({type(exc).__name__}). Aguarda aprovação."
    else:
        v.detalhe_verificacao = "Verificação pelo EML desligada. Aguarda aprovação."
    r = rodada_atual(s)
    if r is not None:
        v.fora_das_fontes = s.scalars(select(Item.id).where(Item.rodada == r.id, Item.destino == tag).limit(1)).first() is None
    if v.estado == "aprovado":
        v.decidido_em = agora()
    s.add(v)
    s.commit()
    return v


def cadastrar_taxon(s: Session, u: Usuario, taxon: str, dir_sistema: str) -> Vinculo:
    taxon = (taxon or "").strip()
    if not re.fullmatch(r"[A-Z][a-zA-Z\-]+", taxon):
        raise ValueError("Informe um táxon por vez, com inicial maiúscula (ex.: Coleoptera, Coccinelloidea, Siluriformes).")
    if any(v.tipo == "coordenador" and v.taxon == taxon and v.estado != "recusado" for v in u.vinculos):
        raise ValueError("Este táxon já está no seu cadastro.")
    v = Vinculo(usuario=u, tipo="coordenador", taxon=taxon)
    s.add(v)
    email = normaliza_email(u.email)
    if any(d.get("papel") == "coordenador_ctfb" and normaliza_email(d["email"]) == email and taxon in taxa_de(d.get("taxa"))
           for d in ler_destinatarios(dir_sistema)):
        v.estado, v.metodo, v.decidido_em = "aprovado", "lista_piloto", agora()
        v.detalhe_verificacao = "Táxon e e-mail iguais aos da lista de coordenadores do CTFB (destinatarios.csv)."
    else:
        v.detalhe_verificacao = "Aguarda confirmação pela coordenação geral do CTFB."
    s.add(v)
    s.commit()
    return v


def decidir_vinculo(s: Session, vid: int, aprovar: bool, quem: str) -> Vinculo:
    v = s.get(Vinculo, vid)
    if v is None:
        raise ValueError("Cadastro não encontrado.")
    v.estado = "aprovado" if aprovar else "recusado"
    v.metodo = v.metodo or "admin"
    v.decidido_em, v.decidido_por = agora(), quem
    s.commit()
    return v


def exportar_fontes_novas(s: Session, arq: str | Path) -> int:
    """IPTs aprovados no portal que a rodada ainda não lê: candidatos para ipt_sources.csv (decisão 4:
    o Walter confere antes de entrar)."""
    vs = list(s.scalars(select(Vinculo).where(Vinculo.tipo == "curador", Vinculo.estado == "aprovado",
                                              Vinculo.fora_das_fontes.is_(True))))
    arq = Path(arq)
    arq.parent.mkdir(parents=True, exist_ok=True)
    with open(arq, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tag_ipt", "url_ipt", "colecao", "metodo_verificacao", "cadastrado_em", "origem"])
        for v in vs:
            w.writerow([v.tag_ipt, v.url_ipt, v.colecao or "", v.metodo or "", v.criado_em.date().isoformat(), "curador_portal"])
    return len(vs)


# ---------------------------------------------------------------------------
# Convites (o único e-mail não solicitado) e resumos periódicos (só para quem escolheu e-mail)
# ---------------------------------------------------------------------------

def preparar_convidados(s: Session, dir_sistema: str) -> list[Usuario]:
    """Pré-cadastra as pessoas da lista do piloto (contatos públicos do EML e da lista do CTFB), com os vínculos
    já aprovados, e devolve as que ainda não receberam convite nem entraram. Entrar continua exigindo o link
    enviado ao próprio e-mail, que é a prova de identidade."""
    por_email: dict[str, list[dict]] = defaultdict(list)
    for d in ler_destinatarios(dir_sistema):
        if d.get("papel") in ("curador", "coordenador_ctfb"):
            por_email[normaliza_email(d["email"])].append(d)
    pendentes = []
    for email, linhas in por_email.items():
        u = s.scalars(select(Usuario).where(Usuario.email == email)).first()
        if u is None:
            u = Usuario(email=email, nome=linhas[0].get("nome"))
            s.add(u)
            s.flush()
        for d in linhas:
            if d["papel"] == "curador" and d.get("tag_ipt"):
                if not any(v.tipo == "curador" and v.tag_ipt == d["tag_ipt"] for v in u.vinculos):
                    u.vinculos.append(Vinculo(tipo="curador", tag_ipt=d["tag_ipt"], colecao=d.get("colecao"),
                                              estado="aprovado", metodo="lista_piloto", decidido_em=agora(),
                                              detalhe_verificacao="Lista de curadores do piloto (EML do recurso)."))
            elif d["papel"] == "coordenador_ctfb":
                for t in taxa_de(d.get("taxa")):
                    if not any(v.tipo == "coordenador" and v.taxon == t for v in u.vinculos):
                        u.vinculos.append(Vinculo(tipo="coordenador", taxon=t, estado="aprovado", metodo="lista_piloto",
                                                  decidido_em=agora(),
                                                  detalhe_verificacao="Lista de coordenadores do CTFB."))
        if u.convite_enviado_em is None and u.consentimento_em is None:
            pendentes.append(u)
    s.commit()
    return pendentes


def meses_entre(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def resumo_devido(p: Preferencia | None, hoje: date) -> bool:
    if p is None or p.notificacao != "email":
        return False
    if p.ultimo_envio is None:
        return True
    return meses_entre(p.ultimo_envio.date(), hoje) >= MESES.get(p.periodicidade, 1)
