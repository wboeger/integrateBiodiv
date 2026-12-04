# arquitetura.md: 10.7 Portal
# Convite único e resumos periódicos. No piloto, EMAIL_MODO=arquivo grava os e-mails em .eml para revisão.
from __future__ import annotations

from datetime import date

from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from sqlalchemy import select

from . import correio, relatorios, servicos
from .config import Config
from .db import Preferencia, Usuario, agora

_env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=False)


def _resumo_convite(s, u: Usuario) -> list[str]:
    linhas = servicos.itens_visiveis(s, u)
    c = servicos.resumo_contagens(linhas)
    if not c["pendentes"]:
        return []
    out = []
    papeis = {servicos.papel_do_item(l.item) for l in linhas}
    if "curador" in papeis:
        n = sum(1 for l in linhas if l.situacao == "pendente" and l.item.tipo_destino == "colecao" and not l.item.so_planilha)
        out.append(f"{n} sugestões para a sua coleção (nomes, coordenadas, publicação)")
    if "coordenador" in papeis:
        n = sum(1 for l in linhas if l.situacao == "pendente" and l.item.tipo_destino == "ctfb")
        out.append(f"{n} sugestões para o CTFB nos seus táxons (espécies e distribuições documentadas pelas coleções)")
    out.append(f"{c['alta']} delas de confiança alta")
    return out


def convidar(cfg: Config, s, enviar: bool = False) -> list[str]:
    """Pré-cadastra a lista do piloto e gera um convite para quem ainda não foi convidado nem entrou.
    Sem enviar=True só lista quem seria convidado (para conferir antes)."""
    r = servicos.rodada_atual(s)
    feitos = []
    for u in servicos.preparar_convidados(s, cfg.dir_sistema):
        if not enviar:
            feitos.append(u.email)
            continue
        texto = _env.get_template("email_convite.txt").render(nome=u.nome, resumo=_resumo_convite(s, u),
                                                               rodada=r.id if r else "", base=cfg.base_url)
        correio.enviar(cfg, s, correio.montar(cfg, u.email, "Convite: sugestões coleções ↔ CTFB (participação opcional)", texto),
                       "convite")
        u.convite_enviado_em = agora()
        s.commit()
        feitos.append(u.email)
    return feitos


def enviar_resumos(cfg: Config, s, hoje: date | None = None) -> list[str]:
    """Só para quem entrou, concordou e escolheu e-mail, quando a periodicidade dele vence. Sem novidade, não envia."""
    hoje = hoje or date.today()
    r = servicos.rodada_atual(s)
    if r is None:
        return []
    feitos = []
    for u in s.scalars(select(Usuario).where(Usuario.consentimento_em.is_not(None))):
        p: Preferencia | None = u.preferencia
        if not servicos.resumo_devido(p, hoje):
            continue
        desde = p.ultimo_envio.date() if p.ultimo_envio else None
        linhas = servicos.itens_visiveis(s, u)
        c = servicos.resumo_contagens(linhas, desde)
        if not linhas or (desde and not (c["novas"] or c["resolvidas"] or c["reabertas"])):
            continue
        anexos = []
        titulo = f"Sugestões coleções ↔ CTFB, rodada {r.id}, para {u.nome or u.email}"
        if p.entrega_relatorio == "email":
            anexos = [(f"sugestoes_{r.id}.xlsx", relatorios.planilha(linhas, titulo),
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                      (f"relatorio_{r.id}.html", relatorios.relatorio_html(linhas, titulo, r, u.nome, desde).encode(), "text/html")]
        texto = _env.get_template("email_resumo.txt").render(nome=u.nome, rodada=r.id, desde=desde.strftime("%d/%m/%Y") if desde else None,
                                                              c=c, base=cfg.base_url, anexos=bool(anexos))
        correio.enviar(cfg, s, correio.montar(cfg, u.email, f"Resumo das sugestões coleções ↔ CTFB ({r.id})", texto, anexos), "resumo")
        p.ultimo_envio = agora()
        s.commit()
        feitos.append(u.email)
    return feitos
