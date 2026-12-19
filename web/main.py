"""Aplicação FastAPI do Portal de Recomendações Coleções <-> CTFB."""

from __future__ import annotations

import csv
import html
import io
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from web.auth import (
    ADMIN_COOKIE,
    ADMIN_MAX_AGE,
    PORTAL_COOKIE,
    SESSION_MAX_AGE,
    create_magic_token,
    list_active_token_counts,
    list_delegated_tokens,
    revoke_delegated_token,
    revoke_tokens_for_dest,
    sign_admin_session,
    sign_portal_session,
    verify_admin_password,
    verify_admin_session,
    verify_api_bearer,
    verify_magic_token,
    verify_magic_token_info,
    verify_portal_session,
    verify_portal_session_info,
)
from web.config import (
    BASE_DIR,
    get_base_url,
    get_data_dir,
    get_mail_from,
    get_resend_api_key,
    is_secure_cookie,
)
from web.db import (
    PERIODICIDADES_ROTULOS,
    PERIODICIDADES_VALIDAS,
    RESPOSTAS_ROTULOS,
    RESPOSTAS_VALIDAS,
    count_respostas_by_dest,
    create_cadastro_ipt,
    delete_resposta,
    export_cadastros_aprovados_csv,
    export_periodicidades_csv,
    export_respostas_csv,
    find_destinatarios_by_email,
    get_active_rodada,
    get_colecao_meta,
    get_conn,
    get_destinatario,
    get_hierarquia_extra,
    get_respostas_map,
    init_db,
    list_cadastros_ipt,
    list_destinatarios,
    list_respostas,
    list_rodadas,
    search_coordenadores_ctfb,
    set_active_rodada,
    update_cadastro_ipt_status,
    update_destinatario_email,
    update_periodicidade,
    upsert_resposta,
)
from web.exports import build_report_context, build_xlsx_bytes
from web.ingest import ingest_round_archive
from web.recs import (
    CONFIANCA_ROTULOS,
    ESTADO_ROTULOS,
    ROTULOS_CODIGO,
    query_dest_recs,
    query_dest_subtaxa,
    query_dest_summary,
    query_dest_taxa_options,
    query_map_points,
    query_single_rec_for_dest,
    query_vouchers_for_chave,
    resolve_dest_taxon,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Recomendações Coleções ↔ CTFB",
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def _fmt_int(value: Any) -> str:
    try:
        return f"{int(value):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


templates.env.filters["fmt_int"] = _fmt_int
templates.env.globals["RESPOSTAS_ROTULOS"] = RESPOSTAS_ROTULOS
templates.env.globals["PERIODICIDADES_ROTULOS"] = PERIODICIDADES_ROTULOS
templates.env.globals["CONFIANCA_ROTULOS"] = CONFIANCA_ROTULOS
templates.env.globals["ESTADO_ROTULOS"] = ESTADO_ROTULOS
templates.env.globals["ROTULOS_CODIGO"] = ROTULOS_CODIGO


def _public_base_url(request: Request) -> str:
    configured = get_base_url()
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


def _send_magic_link_email(to_email: str, nome: str, links: list[tuple[str, str]]) -> bool:
    """Envia e-mail via Resend se RESEND_API_KEY estiver configurada."""
    api_key = get_resend_api_key()
    if not api_key:
        return False
    linhas = "\n".join(f"- {rotulo}: {url}" for rotulo, url in links)
    corpo = (
        f"Prezado(a) {nome},\n\n"
        "Aqui está o seu link pessoal de acesso ao portal de recomendações "
        "Coleções ↔ Catálogo Taxonômico da Fauna do Brasil (CTFB):\n\n"
        f"{linhas}\n\n"
        "As recomendações são sugestões, não exigências. Não é necessário criar senha.\n"
    )
    try:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "from": get_mail_from(),
                "to": [to_email],
                "subject": "Seu link de acesso — Recomendações Coleções ↔ CTFB",
                "text": corpo,
            },
            timeout=10.0,
        )
        return resp.status_code < 300
    except httpx.HTTPError:
        return False


def _build_draft_text(dest: dict[str, Any], magic_url: str, rodada_id: str) -> str:
    res = dest.get("resumo") or {}
    eh_ctfb = dest.get("papel") == "coordenador_ctfb"
    n_total = res.get("n_total", 0)
    n_alta = res.get("n_alta", 0)
    alvo = (
        f"táxons que você coordena no CTFB ({', '.join(dest.get('taxa') or [])})"
        if eh_ctfb
        else f"coleção {dest.get('colecao') or ''}"
    )
    return (
        f"Assunto: Recomendações Coleções ↔ CTFB ({rodada_id}) — {dest['nome']}\n\n"
        f"Prezado(a) {dest['nome']},\n\n"
        f"Está disponível a rodada {rodada_id} das sugestões de alinhamento entre as coleções zoológicas e o CTFB "
        f"para {alvo}.\n\n"
        f"Resumo rápido: {_fmt_int(n_total)} itens em aberto ({_fmt_int(n_alta)} de confiança alta).\n\n"
        f"Acesse diretamente no portal (sem senha):\n{magic_url}\n\n"
        "No portal você pode filtrar os itens, ver pontos georreferenciados no mapa, registrar sua opinião "
        "(adotada, não adotada por opinião taxonômica diferente, já corrigida na base interna ou a verificar), "
        "baixar a planilha (.xlsx) e o relatório completo (.html) e ajustar a frequência dos envios.\n\n"
        "Lembrando que todas as recomendações são sugestões, nunca exigências; não responder também é perfeitamente aceitável.\n\n"
        "Um abraço,\nWalter"
    )


def _send_delegation_email(
    to_email: str,
    dest_nome: str,
    remetente_nome: str,
    subgrupo: str,
    nota: str,
    magic_url: str,
) -> bool:
    """Envia link de encaminhamento via Resend se RESEND_API_KEY estiver configurada."""
    api_key = get_resend_api_key()
    if not api_key or not to_email:
        return False
    bloco_nota = f'\nMensagem de {remetente_nome}: "{nota}"\n' if nota else ""
    corpo = (
        f"Prezado(a) {dest_nome or 'colega'},\n\n"
        f"{remetente_nome} encaminhou para você o subgrupo {subgrupo} no portal de "
        "recomendações Coleções ↔ Catálogo Taxonômico da Fauna do Brasil (CTFB)."
        f"{bloco_nota}\n"
        f"Acesse diretamente (sem senha):\n{magic_url}\n\n"
        "O link exibe apenas as recomendações de "
        f"{subgrupo} e permite registrar seu parecer diretamente no portal.\n"
    )
    try:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "from": get_mail_from(),
                "to": [to_email],
                "subject": f"Recomendações CTFB ({subgrupo}) — encaminhado por {remetente_nome}",
                "text": corpo,
            },
            timeout=10.0,
        )
        return resp.status_code < 300
    except httpx.HTTPError:
        return False


def _require_portal_session(
    request: Request,
) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
    sess = verify_portal_session_info(request.cookies.get(PORTAL_COOKIE))
    if not sess:
        raise HTTPException(status_code=401, detail="Sessão ausente ou expirada.")
    dest_id = sess["dest_id"]
    with get_conn() as conn:
        dest = get_destinatario(conn, dest_id)
    if not dest:
        raise HTTPException(status_code=401, detail="Destinatário não encontrado.")
    delegacao: dict[str, Any] | None = None
    if sess.get("escopo_taxon"):
        delegacao = {
            "escopo_taxon": sess["escopo_taxon"],
            "remetente_nome": dest.get("nome") or "",
            "delegado_por_id": sess.get("delegado_por_id") or dest_id,
            "delegado_nome": sess.get("delegado_nome") or "",
            "delegado_email": sess.get("delegado_email") or "",
            "delegado_nota": sess.get("delegado_nota") or "",
        }
    return dest_id, dest, delegacao


def _require_portal_dest(request: Request) -> tuple[str, dict[str, Any]]:
    dest_id, dest, _deleg = _require_portal_session(request)
    return dest_id, dest


def _resolve_active_scope(
    dest: dict[str, Any],
    delegacao: dict[str, Any] | None,
    requested_taxon: str = "",
) -> tuple[str, bool]:
    if delegacao and delegacao.get("escopo_taxon"):
        return str(delegacao["escopo_taxon"]), True
    return resolve_dest_taxon(dest, requested_taxon), False


def _require_admin(request: Request) -> None:
    if not verify_admin_session(request.cookies.get(ADMIN_COOKIE)):
        raise HTTPException(status_code=401, detail="Acesso administrativo necessário.")


def _active_parquet(rodada: dict[str, Any] | None) -> Path:
    if not rodada:
        return get_data_dir() / "_inexistente.parquet"
    return get_data_dir() / rodada["parquet_relpath"]


# ---------------------------------------------------------------------------
# Saúde e páginas públicas
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, Any]:
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
    return {"status": "ok", "rodada_ativa": rodada["id"] if rodada else None}


@app.get("/", response_class=HTMLResponse)
def index(request: Request, aviso: str = ""):
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        dest_id = verify_portal_session(request.cookies.get(PORTAL_COOKIE))
        dest = get_destinatario(conn, dest_id) if dest_id else None
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "rodada": rodada,
            "dest_logado": dest,
            "aviso": aviso,
            "reenvio_habilitado": bool(get_resend_api_key()),
        },
    )


@app.post("/solicitar-link", response_class=HTMLResponse)
def solicitar_link(request: Request, email: str = Form(...)):
    base_url = _public_base_url(request)
    with get_conn() as conn:
        matches = find_destinatarios_by_email(conn, email)
        if matches and get_resend_api_key():
            links: list[tuple[str, str]] = []
            for d in matches:
                raw = create_magic_token(conn, d["id"], valid_days=7, rotulo="reenvio_email")
                rot = "Curador(a)" if d["papel"] == "curador" else "Coordenador(a) CTFB"
                links.append((f"{rot} ({d.get('colecao') or ', '.join(d.get('taxa') or [])})", f"{base_url}/acesso/{raw}"))
            _send_magic_link_email(email.strip(), matches[0]["nome"], links)
    msg = (
        "Se o e-mail informado estiver cadastrado, enviamos um novo link de acesso. "
        "Caso não receba, responda ao último e-mail da coordenação."
        if get_resend_api_key()
        else "O envio automático de e-mail não está ativado neste servidor. Solicite seu link pessoal respondendo ao e-mail da coordenação."
    )
    return RedirectResponse(url=f"/?aviso={httpx.QueryParams({'m': msg})['m']}", status_code=303)


@app.get("/acesso/{token}")
def acesso_magico(request: Request, token: str):
    with get_conn() as conn:
        info = verify_magic_token_info(conn, token)
    if not info:
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "rodada": None,
                "dest_logado": None,
                "aviso": "Este link de acesso é inválido, expirou ou foi revogado. Solicite um novo link.",
                "reenvio_habilitado": bool(get_resend_api_key()),
            },
            status_code=403,
        )
    resp = RedirectResponse(url="/portal", status_code=303)
    resp.set_cookie(
        key=PORTAL_COOKIE,
        value=sign_portal_session(
            info["dest_id"],
            delegation=info if info.get("escopo_taxon") else None,
        ),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=is_secure_cookie(),
    )
    return resp


@app.post("/sair")
def sair():
    resp = RedirectResponse(url="/", status_code=303)
    resp.delete_cookie(PORTAL_COOKIE)
    return resp


# ---------------------------------------------------------------------------
# Formulário público de cadastro/atualização de coleção (IPT)
# ---------------------------------------------------------------------------

@app.get("/cadastro-ipt", response_class=HTMLResponse)
def cadastro_ipt_form(request: Request, ok: int = 0):
    return templates.TemplateResponse(
        request,
        "cadastro_ipt.html",
        {"enviado": bool(ok), "erro": None, "form": {}},
    )


@app.post("/cadastro-ipt", response_class=HTMLResponse)
def cadastro_ipt_submit(
    request: Request,
    tipo: str = Form("nova_colecao"),
    nome_colecao: str = Form(...),
    instituicao: str = Form(...),
    url_ipt: str = Form(...),
    nome_curador: str = Form(...),
    email_curador: str = Form(...),
    periodicidade: str = Form("mensal"),
    observacoes: str = Form(""),
):
    url_clean = url_ipt.strip()
    if not url_clean.startswith(("http://", "https://")):
        return templates.TemplateResponse(
            request,
            "cadastro_ipt.html",
            {
                "enviado": False,
                "erro": "Informe uma URL completa começando com http:// ou https://.",
                "form": {
                    "tipo": tipo,
                    "nome_colecao": nome_colecao,
                    "instituicao": instituicao,
                    "url_ipt": url_ipt,
                    "nome_curador": nome_curador,
                    "email_curador": email_curador,
                    "periodicidade": periodicidade,
                    "observacoes": observacoes,
                },
            },
            status_code=400,
        )
    with get_conn() as conn:
        create_cadastro_ipt(
            conn,
            tipo=tipo,
            nome_colecao=nome_colecao,
            instituicao=instituicao,
            url_ipt=url_clean,
            nome_curador=nome_curador,
            email_curador=email_curador,
            periodicidade=periodicidade,
            observacoes=observacoes,
        )
    return RedirectResponse(url="/cadastro-ipt?ok=1", status_code=303)


# ---------------------------------------------------------------------------
# Painel do Curador / Coordenador CTFB
# ---------------------------------------------------------------------------

@app.get("/portal", response_class=HTMLResponse)
def portal_home(
    request: Request,
    aba: str = Query("prioritarias"),
    codigo: str = Query(""),
    confianca: str = Query(""),
    estado: str = Query(""),
    uf: str = Query(""),
    busca: str = Query(""),
    taxon: str = Query(""),
    filtro_resposta: str = Query(""),
    page: int = Query(1, ge=1),
):
    sess = verify_portal_session_info(request.cookies.get(PORTAL_COOKIE))
    if not sess:
        return RedirectResponse(url="/", status_code=303)
    dest_id = sess["dest_id"]

    with get_conn() as conn:
        dest = get_destinatario(conn, dest_id)
        if not dest:
            return RedirectResponse(url="/", status_code=303)
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
        respostas_map = get_respostas_map(conn)
        delegacao: dict[str, Any] | None = None
        if sess.get("escopo_taxon"):
            delegacao = {
                "escopo_taxon": sess["escopo_taxon"],
                "remetente_nome": dest.get("nome") or "",
                "delegado_por_id": sess.get("delegado_por_id") or dest_id,
                "delegado_nome": sess.get("delegado_nome") or "",
                "delegado_email": sess.get("delegado_email") or "",
                "delegado_nota": sess.get("delegado_nota") or "",
            }
        encaminhamentos = (
            list_delegated_tokens(conn, dest_id)
            if (dest.get("papel") == "coordenador_ctfb" and not delegacao)
            else []
        )

    parquet_path = _active_parquet(rodada)
    taxon_ativo, is_subtaxon = _resolve_active_scope(dest, delegacao, taxon)
    taxa_info = (
        None
        if delegacao
        else query_dest_taxa_options(parquet_path, dest, hier)
    )
    subtaxa_opcoes = (
        query_dest_subtaxa(parquet_path, dest, hier)
        if (dest.get("papel") == "coordenador_ctfb" and not delegacao)
        else []
    )
    chaves_dest_resp = {
        ch for ch, r in respostas_map.items() if r.get("destinatario_id") == dest_id
    }
    summary = query_dest_summary(
        parquet_path,
        dest,
        hier,
        taxon=taxon_ativo,
        is_subtaxon=is_subtaxon,
        respostas_chaves=chaves_dest_resp,
    )
    max_prio = int((dest.get("resumo") or {}).get("max_prioritarias") or 300)
    resultado = query_dest_recs(
        parquet_path,
        dest,
        hier,
        aba=aba,
        codigo=codigo,
        confianca=confianca,
        estado=estado,
        uf=uf,
        busca=busca,
        taxon=taxon_ativo,
        is_subtaxon=is_subtaxon,
        page=page,
        per_page=50,
        max_prioritarias=max_prio,
        respostas_map=respostas_map,
        filtro_resposta=filtro_resposta,
    )

    rodada_id = rodada["id"] if rodada else ""
    tem_xlsx = bool(rodada_id and parquet_path.exists())
    tem_html = bool(rodada_id and parquet_path.exists())
    n_respondidas = (
        summary.get("n_respondidas", 0)
        if taxon_ativo
        else len(chaves_dest_resp)
    )

    return templates.TemplateResponse(
        request,
        "portal.html",
        {
            "dest": dest,
            "delegacao": delegacao,
            "rodada": rodada,
            "summary": summary,
            "resultado": resultado,
            "taxa_info": taxa_info,
            "subtaxa_opcoes": subtaxa_opcoes,
            "encaminhamentos": encaminhamentos,
            "taxon": taxon_ativo,
            "aba": aba,
            "codigo": codigo,
            "confianca": confianca,
            "estado": estado,
            "uf": uf,
            "busca": busca,
            "filtro_resposta": filtro_resposta,
            "max_prio": max_prio,
            "tem_xlsx": tem_xlsx,
            "tem_html": tem_html,
            "n_respondidas": n_respondidas,
        },
    )


@app.get("/portal/tabela", response_class=HTMLResponse)
def portal_tabela(
    request: Request,
    aba: str = Query("prioritarias"),
    codigo: str = Query(""),
    confianca: str = Query(""),
    estado: str = Query(""),
    uf: str = Query(""),
    busca: str = Query(""),
    taxon: str = Query(""),
    filtro_resposta: str = Query(""),
    page: int = Query(1, ge=1),
):
    dest_id, dest, delegacao = _require_portal_session(request)
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
        respostas_map = get_respostas_map(conn)

    parquet_path = _active_parquet(rodada)
    taxon_ativo, is_subtaxon = _resolve_active_scope(dest, delegacao, taxon)
    max_prio = int((dest.get("resumo") or {}).get("max_prioritarias") or 300)
    resultado = query_dest_recs(
        parquet_path,
        dest,
        hier,
        aba=aba,
        codigo=codigo,
        confianca=confianca,
        estado=estado,
        uf=uf,
        busca=busca,
        taxon=taxon_ativo,
        is_subtaxon=is_subtaxon,
        page=page,
        per_page=50,
        max_prioritarias=max_prio,
        respostas_map=respostas_map,
        filtro_resposta=filtro_resposta,
    )
    return templates.TemplateResponse(
        request,
        "_tabela_recs.html",
        {
            "dest": dest,
            "resultado": resultado,
            "aba": aba,
            "codigo": codigo,
            "confianca": confianca,
            "estado": estado,
            "uf": uf,
            "busca": busca,
            "taxon": taxon_ativo,
            "filtro_resposta": filtro_resposta,
            "max_prio": max_prio,
        },
    )


@app.get("/portal/mapa-dados")
def portal_mapa_dados(
    request: Request,
    codigo: str = Query(""),
    taxon: str = Query(""),
):
    _dest_id, dest, delegacao = _require_portal_session(request)
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
    taxon_ativo, is_subtaxon = _resolve_active_scope(dest, delegacao, taxon)
    pontos = query_map_points(
        _active_parquet(rodada),
        dest,
        hier,
        codigo=codigo,
        limit=500,
        taxon=taxon_ativo,
        is_subtaxon=is_subtaxon,
    )
    return JSONResponse({"pontos": pontos})


@app.get("/portal/colecao/{tag_ipt}", response_class=HTMLResponse)
def portal_colecao_meta(request: Request, tag_ipt: str):
    _require_portal_session(request)
    with get_conn() as conn:
        meta = get_colecao_meta(conn, tag_ipt)
    if not meta:
        meta = {"tag_ipt": tag_ipt.strip(), "titulo": tag_ipt.strip()}
    return templates.TemplateResponse(
        request,
        "_colecao_meta_modal.html",
        {"meta": meta},
    )


@app.get("/portal/vouchers", response_class=HTMLResponse)
def portal_vouchers(
    request: Request,
    chave: str = Query(...),
    colecao: str = Query(""),
):
    _dest_id, dest, delegacao = _require_portal_session(request)
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
        parquet_path = _active_parquet(rodada)
        taxon_ativo, is_subtaxon = _resolve_active_scope(dest, delegacao, "")
        rec = query_single_rec_for_dest(
            parquet_path,
            dest,
            hier,
            chave,
            taxon=taxon_ativo,
            is_subtaxon=is_subtaxon,
        )
        if not rec:
            raise HTTPException(
                status_code=403,
                detail="Item não encontrado no seu conjunto de recomendações.",
            )
        vouchers = query_vouchers_for_chave(parquet_path, chave, colecao=colecao)
        for v in vouchers:
            cm = get_colecao_meta(conn, v.get("colecao") or "")
            v["url_ipt"] = (cm or {}).get("url_ipt") or ""
    return templates.TemplateResponse(
        request,
        "_vouchers_item.html",
        {"rec": rec, "vouchers": vouchers},
    )


@app.get("/portal/buscar-coordenador")
def portal_buscar_coordenador(request: Request, q: str = Query("")):
    _dest_id, dest, delegacao = _require_portal_session(request)
    if delegacao or dest.get("papel") != "coordenador_ctfb":
        raise HTTPException(status_code=403, detail="Recurso restrito a coordenadores CTFB.")
    with get_conn() as conn:
        matches = search_coordenadores_ctfb(conn, q, limit=8)
    return JSONResponse({"coordenadores": matches})


@app.post("/portal/encaminhar", response_class=HTMLResponse)
def portal_encaminhar(
    request: Request,
    subgrupo: str = Form(...),
    email: str = Form(...),
    nome: str = Form(...),
    nota: str = Form(""),
    valid_days: int = Form(60),
):
    dest_id, dest, delegacao = _require_portal_session(request)
    if delegacao or dest.get("papel") != "coordenador_ctfb":
        raise HTTPException(status_code=403, detail="Apenas coordenadores CTFB podem encaminhar subgrupos.")

    sub_clean = subgrupo.strip()
    email_clean = email.strip()
    nome_clean = nome.strip()
    nota_clean = nota.strip()
    days = max(7, min(int(valid_days or 60), 180))

    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
        parquet_path = _active_parquet(rodada)

        erro = ""
        novo_link = ""
        email_enviado = False

        if not sub_clean or not email_clean or "@" not in email_clean:
            erro = "Informe um subgrupo taxonômico e um e-mail válido."
        else:
            # Verifica se o subgrupo realmente pertence ao escopo deste coordenador
            check = query_dest_summary(
                parquet_path,
                dest,
                hier,
                taxon=sub_clean,
                is_subtaxon=True,
            )
            allowed_exact = {t.lower() for t in (dest.get("taxa") or [])}
            if check["total_aberto"] == 0 and sub_clean.lower() not in allowed_exact:
                erro = (
                    f"Nenhum item em aberto encontrado para '{sub_clean}' dentro dos seus grupos "
                    f"({', '.join(dest.get('taxa') or [])})."
                )
            else:
                raw_token = create_magic_token(
                    conn,
                    dest_id,
                    valid_days=days,
                    rotulo=f"encaminhado:{sub_clean}",
                    escopo_taxon=sub_clean,
                    delegado_por_id=dest_id,
                    delegado_nome=nome_clean,
                    delegado_email=email_clean,
                    delegado_nota=nota_clean,
                )
                novo_link = f"{_public_base_url(request)}/acesso/{raw_token}"
                email_enviado = _send_delegation_email(
                    email_clean,
                    nome_clean,
                    dest.get("nome") or "Coordenação CTFB",
                    sub_clean,
                    nota_clean,
                    novo_link,
                )
        encaminhamentos = list_delegated_tokens(conn, dest_id)

    return templates.TemplateResponse(
        request,
        "_encaminhamentos_lista.html",
        {
            "erro": erro,
            "novo_link": novo_link,
            "novo_subgrupo": sub_clean,
            "novo_dest_nome": nome_clean,
            "email_enviado": email_enviado,
            "encaminhamentos": encaminhamentos,
        },
    )


@app.post("/portal/encaminhar/{token_id}/revogar", response_class=HTMLResponse)
def portal_revogar_encaminhamento(request: Request, token_id: int):
    dest_id, dest, delegacao = _require_portal_session(request)
    if delegacao or dest.get("papel") != "coordenador_ctfb":
        raise HTTPException(status_code=403)
    with get_conn() as conn:
        revoke_delegated_token(conn, token_id, dest_id)
        encaminhamentos = list_delegated_tokens(conn, dest_id)
    return templates.TemplateResponse(
        request,
        "_encaminhamentos_lista.html",
        {"encaminhamentos": encaminhamentos},
    )


@app.post("/portal/responder", response_class=HTMLResponse)
def portal_responder(
    request: Request,
    chave: str = Form(...),
    resposta: str = Form(""),
    justificativa: str = Form(""),
):
    dest_id, dest, delegacao = _require_portal_session(request)
    taxon_ativo, is_subtaxon = _resolve_active_scope(dest, delegacao, "")
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
        rec = query_single_rec_for_dest(
            _active_parquet(rodada),
            dest,
            hier,
            chave,
            taxon=taxon_ativo,
            is_subtaxon=is_subtaxon,
        )
        if not rec:
            raise HTTPException(
                status_code=403,
                detail="Item não encontrado no seu conjunto de recomendações.",
            )
        if not resposta:
            delete_resposta(conn, chave)
            salvo = {"resposta": "", "justificativa": "", "status_msg": "Resposta removida"}
        else:
            if resposta not in RESPOSTAS_VALIDAS:
                raise HTTPException(status_code=400, detail="Opção de resposta inválida.")
            fonte_resp = (
                f"portal_web:delegado:{delegacao['delegado_email'] or delegacao['delegado_nome']}"
                if delegacao
                else f"portal_web:{dest_id}"
            )
            upsert_resposta(
                conn,
                chave=chave,
                resposta=resposta,
                justificativa=justificativa,
                evidencia=str(rec.get("evidencia") or ""),
                destinatario_id=dest_id,
                codigo=rec.get("codigo"),
                destino=rec.get("destino"),
                nome_publicado=rec.get("nome_publicado") or rec.get("taxon"),
                nome_ctfb=rec.get("nome_ctfb"),
                fonte=fonte_resp,
            )
            salvo = {
                "resposta": resposta,
                "justificativa": justificativa.strip(),
                "status_msg": "Salvo",
            }
    return templates.TemplateResponse(
        request,
        "_linha_resp.html",
        {"chave": chave, "salvo": salvo},
    )


@app.post("/portal/periodicidade", response_class=HTMLResponse)
def portal_periodicidade(request: Request, periodicidade: str = Form(...)):
    dest_id, _dest, delegacao = _require_portal_session(request)
    if delegacao:
        raise HTTPException(status_code=403, detail="Link encaminhado não altera periodicidade.")
    if periodicidade not in PERIODICIDADES_VALIDAS:
        raise HTTPException(status_code=400, detail="Periodicidade inválida.")
    with get_conn() as conn:
        update_periodicidade(conn, dest_id, periodicidade)
    rotulo = html.escape(PERIODICIDADES_ROTULOS.get(periodicidade, periodicidade))
    return HTMLResponse(
        f'<span class="text-xs font-medium text-emerald-700">Salvo: {rotulo}</span>'
    )


@app.get("/portal/download/{kind}")
def portal_download(request: Request, kind: str, taxon: str = Query("")):
    if kind not in ("xlsx", "html"):
        raise HTTPException(status_code=404)
    dest_id, dest, delegacao = _require_portal_session(request)
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        hier = get_hierarquia_extra(conn)
        respostas_map = get_respostas_map(conn)
    if not rodada:
        raise HTTPException(status_code=404, detail="Nenhuma rodada ativa.")
    parquet_path = _active_parquet(rodada)
    if not parquet_path.exists():
        raise HTTPException(status_code=404, detail="Dados da rodada não encontrados.")

    taxon_ativo, is_subtaxon = _resolve_active_scope(dest, delegacao, taxon)
    max_prio = int((dest.get("resumo") or {}).get("max_prioritarias") or 300)
    if kind == "xlsx":
        data = build_xlsx_bytes(
            parquet_path,
            dest,
            hier,
            respostas_map,
            rodada,
            max_prioritarias=max_prio,
            taxon=taxon_ativo,
            is_subtaxon=is_subtaxon,
        )
        slug_tax = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in taxon_ativo).strip("_")
        sufixo = f"_{slug_tax}" if slug_tax else ""
        fname = f"recomendacoes_{dest_id}{sufixo}_{rodada['id']}.xlsx"
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    ctx = build_report_context(
        parquet_path,
        dest,
        hier,
        respostas_map,
        rodada,
        max_prioritarias=max_prio,
        taxon=taxon_ativo,
        is_subtaxon=is_subtaxon,
    )
    return templates.TemplateResponse(request, "relatorio_imprimivel.html", ctx)


# ---------------------------------------------------------------------------
# Área Administrativa (Walter)
# ---------------------------------------------------------------------------

@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    if verify_admin_session(request.cookies.get(ADMIN_COOKIE)):
        return RedirectResponse(url="/admin", status_code=303)
    return templates.TemplateResponse(request, "admin_login.html", {"erro": None})


@app.post("/admin/login", response_class=HTMLResponse)
def admin_login_submit(request: Request, senha: str = Form(...)):
    if not verify_admin_password(senha):
        return templates.TemplateResponse(
            request,
            "admin_login.html",
            {"erro": "Senha administrativa incorreta."},
            status_code=401,
        )
    resp = RedirectResponse(url="/admin", status_code=303)
    resp.set_cookie(
        key=ADMIN_COOKIE,
        value=sign_admin_session(),
        max_age=ADMIN_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=is_secure_cookie(),
    )
    return resp


@app.post("/admin/sair")
def admin_sair():
    resp = RedirectResponse(url="/admin/login", status_code=303)
    resp.delete_cookie(ADMIN_COOKIE)
    return resp


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, msg: str = "", aba: str = "destinatarios"):
    if not verify_admin_session(request.cookies.get(ADMIN_COOKIE)):
        return RedirectResponse(url="/admin/login", status_code=303)

    with get_conn() as conn:
        rodadas = list_rodadas(conn)
        rodada_ativa = get_active_rodada(conn)
        dests = list_destinatarios(conn)
        token_info = list_active_token_counts(conn)
        resp_counts = count_respostas_by_dest(conn)
        respostas = list_respostas(conn)
        discordancias = list_respostas(conn, only_discordancias=True)
        cadastros = list_cadastros_ipt(conn)

    pendentes_ipt = sum(1 for c in cadastros if c["status"] == "pendente")
    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "aba": aba,
            "msg": msg,
            "rodadas": rodadas,
            "rodada_ativa": rodada_ativa,
            "dests": dests,
            "token_info": token_info,
            "resp_counts": resp_counts,
            "respostas": respostas,
            "discordancias": discordancias,
            "cadastros": cadastros,
            "pendentes_ipt": pendentes_ipt,
            "base_url": _public_base_url(request),
            "generated_link": None,
        },
    )


@app.post("/admin/destinatarios/{dest_id}/link", response_class=HTMLResponse)
def admin_gerar_link(request: Request, dest_id: str, valid_days: int = Form(90)):
    _require_admin(request)
    base_url = _public_base_url(request)
    with get_conn() as conn:
        dest = get_destinatario(conn, dest_id)
        if not dest:
            raise HTTPException(status_code=404, detail="Destinatário não encontrado.")
        rodada = get_active_rodada(conn)
        raw = create_magic_token(
            conn,
            dest_id,
            valid_days=max(1, min(valid_days, 365)),
            rotulo=f"rodada:{rodada['id']}" if rodada else "manual",
        )
    magic_url = f"{base_url}/acesso/{raw}"
    magic_url_esc = html.escape(magic_url, quote=True)
    rascunho_esc = html.escape(_build_draft_text(dest, magic_url, rodada["id"] if rodada else "atual"))
    return HTMLResponse(
        f"""
        <div class="mt-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs space-y-2">
          <div class="flex items-center justify-between gap-2">
            <span class="font-semibold text-emerald-900">Link mágico gerado (válido {valid_days} dias)</span>
            <button type="button" onclick="copiarTexto(this, this.dataset.val)" data-val="{magic_url_esc}"
              class="rounded bg-emerald-700 px-2 py-1 text-white hover:bg-emerald-800">Copiar link</button>
          </div>
          <input type="text" readonly value="{magic_url_esc}" class="w-full rounded border border-emerald-300 bg-white px-2 py-1 font-mono text-[11px]" onclick="this.select()">
          <details>
            <summary class="cursor-pointer font-medium text-emerald-800">Ver texto de rascunho para Gmail</summary>
            <textarea readonly rows="8" class="mt-1 w-full rounded border border-emerald-300 bg-white p-2 font-mono text-[11px]">{rascunho_esc}</textarea>
          </details>
        </div>
        """
    )


@app.post("/admin/destinatarios/{dest_id}/revogar")
def admin_revogar_links(request: Request, dest_id: str):
    _require_admin(request)
    with get_conn() as conn:
        n = revoke_tokens_for_dest(conn, dest_id)
    return RedirectResponse(
        url=f"/admin?aba=destinatarios&msg={n}+link(s)+revogado(s)", status_code=303
    )


@app.post("/admin/destinatarios/{dest_id}/email")
def admin_atualizar_email(request: Request, dest_id: str, email: str = Form("")):
    _require_admin(request)
    with get_conn() as conn:
        update_destinatario_email(conn, dest_id, email)
    return RedirectResponse(url="/admin?aba=destinatarios&msg=E-mail+atualizado", status_code=303)


@app.post("/admin/destinatarios/gerar-todos-csv")
def admin_gerar_todos_links_csv(request: Request, valid_days: int = Form(90)):
    """Gera um link novo para cada destinatário com e-mail e baixa um CSV pronto para rascunhos."""
    _require_admin(request)
    base_url = _public_base_url(request)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["id", "nome", "email", "cc", "papel", "destino", "link_magico", "rascunho_email"])
    with get_conn() as conn:
        rodada = get_active_rodada(conn)
        rodada_id = rodada["id"] if rodada else "atual"
        for d in list_destinatarios(conn):
            raw = create_magic_token(conn, d["id"], valid_days=max(1, min(valid_days, 365)), rotulo=f"lote:{rodada_id}")
            url = f"{base_url}/acesso/{raw}"
            destino = d.get("colecao") or ", ".join(d.get("taxa") or [])
            writer.writerow(
                [
                    d["id"],
                    d["nome"],
                    d.get("email") or "",
                    d.get("cc") or "",
                    d["papel"],
                    destino,
                    url,
                    _build_draft_text(d, url, rodada_id),
                ]
            )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="links_magicos_rodada.csv"'},
    )


@app.post("/admin/cadastros/{cadastro_id}/status")
def admin_status_cadastro(
    request: Request,
    cadastro_id: int,
    status: str = Form(...),
    nota_admin: str = Form(""),
):
    _require_admin(request)
    with get_conn() as conn:
        update_cadastro_ipt_status(conn, cadastro_id, status, nota_admin)
    return RedirectResponse(url="/admin?aba=cadastros&msg=Cadastro+atualizado", status_code=303)


@app.post("/admin/rodadas/upload")
async def admin_upload_rodada(
    request: Request,
    rodada_id: str = Form(...),
    pacote: UploadFile = File(...),
):
    _require_admin(request)
    suffix = ".zip" if (pacote.filename or "").endswith(".zip") else ".tar.gz"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        while chunk := await pacote.read(1024 * 1024):
            tmp.write(chunk)
    try:
        with get_conn() as conn:
            info = ingest_round_archive(conn, rodada_id.strip(), tmp_path, ativar=True)
    finally:
        tmp_path.unlink(missing_ok=True)
    msg = f"Rodada+{info['rodada_id']}+publicada+({info['n_destinatarios']}+destinatários)"
    return RedirectResponse(url=f"/admin?aba=rodadas&msg={msg}", status_code=303)


@app.post("/admin/rodadas/{rodada_id}/ativar")
def admin_ativar_rodada(request: Request, rodada_id: str):
    _require_admin(request)
    with get_conn() as conn:
        set_active_rodada(conn, rodada_id)
    return RedirectResponse(url=f"/admin?aba=rodadas&msg=Rodada+{rodada_id}+ativada", status_code=303)


@app.get("/admin/export/respostas.csv")
def admin_export_respostas(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        data = export_respostas_csv(conn)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="respostas.csv"'},
    )


@app.get("/admin/export/cadastros_aprovados.csv")
def admin_export_cadastros(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        data = export_cadastros_aprovados_csv(conn)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="cadastros_ipt_aprovados.csv"'},
    )


@app.get("/admin/export/periodicidades.csv")
def admin_export_periodicidades(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        data = export_periodicidades_csv(conn)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="periodicidades.csv"'},
    )


# ---------------------------------------------------------------------------
# API de sincronização CLI (scripts/sincronizar_portal.py)
# ---------------------------------------------------------------------------

def _require_bearer(authorization: str | None) -> None:
    if not verify_api_bearer(authorization):
        raise HTTPException(status_code=401, detail="Token Bearer inválido.")


@app.post("/api/sync/rodada/{rodada_id}")
async def api_sync_push_rodada(
    rodada_id: str,
    pacote: UploadFile = File(...),
    authorization: str | None = Header(default=None),
):
    _require_bearer(authorization)
    suffix = ".zip" if (pacote.filename or "").endswith(".zip") else ".tar.gz"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        while chunk := await pacote.read(1024 * 1024):
            tmp.write(chunk)
    try:
        with get_conn() as conn:
            info = ingest_round_archive(conn, rodada_id.strip(), tmp_path, ativar=True)
    finally:
        tmp_path.unlink(missing_ok=True)
    return JSONResponse(info)


@app.get("/api/sync/respostas.csv", response_class=PlainTextResponse)
def api_sync_pull_respostas(authorization: str | None = Header(default=None)):
    _require_bearer(authorization)
    with get_conn() as conn:
        return PlainTextResponse(export_respostas_csv(conn), media_type="text/csv; charset=utf-8")


@app.get("/api/sync/cadastros_aprovados.csv", response_class=PlainTextResponse)
def api_sync_pull_cadastros(authorization: str | None = Header(default=None)):
    _require_bearer(authorization)
    with get_conn() as conn:
        return PlainTextResponse(
            export_cadastros_aprovados_csv(conn), media_type="text/csv; charset=utf-8"
        )


@app.get("/api/sync/periodicidades.csv", response_class=PlainTextResponse)
def api_sync_pull_periodicidades(authorization: str | None = Header(default=None)):
    _require_bearer(authorization)
    with get_conn() as conn:
        return PlainTextResponse(
            export_periodicidades_csv(conn), media_type="text/csv; charset=utf-8"
        )
