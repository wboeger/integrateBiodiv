# arquitetura.md: 10.7 Portal
# Aplicação web (Flask). Rodar localmente: `python -m portal servir`; num servidor: gunicorn "portal.app:criar_app()".
from __future__ import annotations

import secrets
from datetime import timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlencode

from flask import (Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func, select

from . import correio, planilhas, relatorios, servicos
from .config import Config
from .db import (Envio, EnvioPlanilha, Preferencia, RelatorioPipeline, Resposta, Rodada, TokenUsado, Usuario, Vinculo,
                 agora, criar_sessao)
from .servicos import RESPOSTAS, normaliza_email

POR_PAGINA = 100


def criar_app(cfg: Config | None = None) -> Flask:
    cfg = cfg or Config.do_ambiente()
    app = Flask(__name__)
    app.config.update(SECRET_KEY=cfg.secret_key, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=cfg.cookie_seguro, PERMANENT_SESSION_LIFETIME=timedelta(days=30),
                      MAX_CONTENT_LENGTH=21 * 1024 * 1024, TESTING=cfg.testing)
    Sessao = criar_sessao(cfg.database_url)
    assinador = URLSafeTimedSerializer(cfg.secret_key, salt="entrar")
    app.extensions["portal"] = {"cfg": cfg, "Sessao": Sessao}

    # ------------------------------------------------------------------ infraestrutura
    @app.before_request
    def _abrir():
        g.s = Sessao()
        g.u = g.s.get(Usuario, session["uid"]) if session.get("uid") else None
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
            abort(400, "Formulário expirado. Volte e tente de novo.")

    @app.teardown_request
    def _fechar(_exc):
        s = g.pop("s", None)
        if s is not None:
            s.close()

    @app.context_processor
    def _ctx():
        r = servicos.rodada_atual(g.s) if hasattr(g, "s") else None
        return {"u": getattr(g, "u", None), "csrf": session.get("csrf"), "rodada": r, "RESPOSTAS": RESPOSTAS,
                "orcid_ativo": bool(cfg.orcid_client_id)}

    @app.after_request
    def _cabecalhos(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    def exige_login(f):
        @wraps(f)
        def w(*a, **k):
            if g.u is None:
                return redirect(url_for("inicio"))
            if g.u.consentimento_em is None and request.endpoint not in ("boas_vindas", "sair"):
                return redirect(url_for("boas_vindas"))
            return f(*a, **k)
        return w

    def exige_admin(f):
        @wraps(f)
        @exige_login
        def w(*a, **k):
            if not g.u.admin:
                abort(403)
            return f(*a, **k)
        return w

    def entrar_como(u: Usuario):
        session.clear()
        session["uid"] = u.id
        session["csrf"] = secrets.token_urlsafe(24)
        session.permanent = True
        u.ultimo_acesso = agora()
        if normaliza_email(u.email) in cfg.admin_emails:
            u.admin = True
        g.s.commit()

    # ------------------------------------------------------------------ entrada sem senha
    @app.get("/")
    def inicio():
        if g.u is not None:
            return redirect(url_for("painel"))
        return render_template("inicio.html")

    @app.post("/entrar")
    def pedir_link():
        email = normaliza_email(request.form.get("email", ""))
        link = None
        if servicos.EMAIL_RE.match(email):
            uma_hora = agora() - timedelta(hours=1)
            n = g.s.scalar(select(func.count()).select_from(TokenUsado)
                           .where(TokenUsado.email == email, TokenUsado.criado_em > uma_hora))
            if n < cfg.links_por_hora:
                nonce = secrets.token_urlsafe(24)
                g.s.add(TokenUsado(email=email, nonce=nonce))
                g.s.commit()
                token = assinador.dumps({"e": email, "n": nonce})
                link = f"{cfg.base_url}{url_for('usar_link', token=token)}"
                texto = render_template("email_login.txt", link=link, minutos=cfg.link_validade_min)
                correio.enviar(cfg, g.s, correio.montar(cfg, email, "Seu link de entrada (Coleções ↔ CTFB)", texto), "login")
        # mesma resposta exista ou não a conta (não revela quem está cadastrado)
        return render_template("verifique_email.html", email=email, link_dev=link if cfg.mostrar_link_dev else None)

    @app.get("/entrar/<token>")
    def usar_link(token):
        try:
            d = assinador.loads(token, max_age=cfg.link_validade_min * 60)
        except SignatureExpired:
            flash("Este link expirou. Peça outro.", "erro")
            return redirect(url_for("inicio"))
        except BadSignature:
            abort(400, "Link inválido.")
        t = g.s.scalars(select(TokenUsado).where(TokenUsado.nonce == d["n"])).first()
        if t is None or t.usado_em is not None or t.email != d["e"]:
            flash("Este link já foi usado. Peça outro.", "erro")
            return redirect(url_for("inicio"))
        t.usado_em = agora()
        u = g.s.scalars(select(Usuario).where(Usuario.email == d["e"])).first()
        if u is None:
            u = Usuario(email=d["e"])
            g.s.add(u)
        g.s.commit()
        if session.get("orcid_pendente") and not u.orcid:
            u.orcid = session.pop("orcid_pendente")
        entrar_como(u)
        return redirect(url_for("painel"))

    # ORCID (opcional: ativa com ORCID_CLIENT_ID e ORCID_CLIENT_SECRET). O ORCID não costuma informar o e-mail,
    # então na primeira vez a pessoa confirma o e-mail pelo link, e o iD fica ligado à conta.
    @app.get("/orcid/entrar")
    def orcid_entrar():
        if not cfg.orcid_client_id:
            abort(404)
        session["orcid_estado"] = secrets.token_urlsafe(16)
        q = urlencode({"client_id": cfg.orcid_client_id, "response_type": "code", "scope": "/authenticate",
                       "redirect_uri": f"{cfg.base_url}{url_for('orcid_retorno')}", "state": session["orcid_estado"]})
        return redirect(f"{cfg.orcid_base}/oauth/authorize?{q}")

    @app.get("/orcid/retorno")
    def orcid_retorno():
        import requests
        if not cfg.orcid_client_id or request.args.get("state") != session.pop("orcid_estado", None):
            abort(400)
        r = requests.post(f"{cfg.orcid_base}/oauth/token", headers={"Accept": "application/json"}, timeout=20, data={
            "client_id": cfg.orcid_client_id, "client_secret": cfg.orcid_client_secret, "grant_type": "authorization_code",
            "code": request.args.get("code", ""), "redirect_uri": f"{cfg.base_url}{url_for('orcid_retorno')}"})
        if r.status_code != 200:
            flash("Não foi possível entrar com o ORCID. Use o link por e-mail.", "erro")
            return redirect(url_for("inicio"))
        orcid = r.json().get("orcid")
        u = g.s.scalars(select(Usuario).where(Usuario.orcid == orcid)).first()
        if u is not None:
            entrar_como(u)
            return redirect(url_for("painel"))
        session["orcid_pendente"] = orcid
        flash("ORCID reconhecido. Na primeira vez, confirme o seu e-mail institucional para ligar o iD à conta.", "info")
        return redirect(url_for("inicio"))

    @app.post("/sair")
    def sair():
        session.clear()
        return redirect(url_for("inicio"))

    @app.route("/boas-vindas", methods=["GET", "POST"])
    def boas_vindas():
        if g.u is None:
            return redirect(url_for("inicio"))
        if request.method == "POST":
            if not request.form.get("aceito"):
                flash("Para usar o portal, é preciso concordar com o aviso de privacidade.", "erro")
            else:
                g.u.nome = (request.form.get("nome") or g.u.nome or "").strip()[:200] or None
                g.u.consentimento_em = agora()
                if g.u.preferencia is None:
                    g.u.preferencia = Preferencia()
                g.s.commit()
                return redirect(url_for("cadastro") if not g.u.vinculos else url_for("painel"))
        return render_template("boas_vindas.html")

    MANUAIS = {"pt": ("manual_usuario.md", "Manual do portal"), "en": ("user_manual.md", "User manual")}

    @app.get("/manual")
    @app.get("/manual/<lingua>")
    def manual(lingua="pt"):
        import markdown
        from markupsafe import Markup
        if lingua not in MANUAIS:
            abort(404)
        arq = Path(cfg.dir_manuais) / MANUAIS[lingua][0]
        if not arq.exists():
            abort(404)
        html = markdown.markdown(arq.read_text(encoding="utf-8"), extensions=["tables"])
        return render_template("manual.html", corpo=Markup(html), lingua=lingua, titulo=MANUAIS[lingua][1])

    # figuras do manual (docs/img/): o Markdown usa "img/..." relativo; vale em /manual e em /manual/en
    @app.get("/img/<path:nome>")
    @app.get("/manual/img/<path:nome>")
    def manual_img(nome):
        from flask import send_from_directory
        return send_from_directory(Path(cfg.dir_manuais) / "img", nome)

    @app.get("/privacidade")
    def privacidade():
        return render_template("privacidade.html")

    # ------------------------------------------------------------------ painel
    @app.get("/painel")
    @exige_login
    def painel():
        linhas = servicos.itens_visiveis(g.s, g.u)
        c = servicos.resumo_contagens(linhas)
        sit = request.args.get("situacao", "pendente")
        cod = request.args.get("codigo", "")
        busca = (request.args.get("q") or "").strip().lower()
        sel = [l for l in linhas if (sit == "todas" or l.situacao == sit) and (not cod or l.item.codigo == cod)]
        if busca:
            sel = [l for l in sel if busca in " ".join(filter(None, [l.item.nome_publicado, l.item.nome_ctfb, l.item.taxon,
                                                                   l.item.catalog_number, l.item.detalhe])).lower()]
        pag = max(1, request.args.get("p", 1, type=int))
        total = len(sel)
        sel = sel[(pag - 1) * POR_PAGINA: pag * POR_PAGINA]
        codigos = sorted({l.item.codigo: l.item.rotulo for l in linhas}.items())
        relat = []
        r = servicos.rodada_atual(g.s)
        if r:
            relat = list(g.s.scalars(select(RelatorioPipeline).where(RelatorioPipeline.rodada == r.id,
                                                                     RelatorioPipeline.email == normaliza_email(g.u.email))))
        pendentes_cadastro = [v for v in g.u.vinculos if v.estado == "pendente"]
        return render_template("painel.html", linhas=sel, c=c, sit=sit, cod=cod, q=busca, pag=pag, total=total,
                               por_pagina=POR_PAGINA, codigos=codigos, relat=relat, escopo=servicos.escopo(g.u),
                               pendentes_cadastro=pendentes_cadastro)

    @app.post("/responder")
    @exige_login
    def responder():
        try:
            servicos.responder(g.s, g.u, request.form.get("chave", ""), request.form.get("resposta", ""),
                               request.form.get("justificativa"))
            flash("Resposta registrada. Obrigado!", "ok")
        except PermissionError as e:
            abort(403, str(e))
        except ValueError as e:
            flash(str(e), "erro")
        return redirect(request.form.get("voltar") or url_for("painel"))

    @app.post("/respostas/planilha")
    @exige_login
    def enviar_planilha():
        f = request.files.get("planilha")
        if not f:
            flash("Escolha a planilha preenchida.", "erro")
            return redirect(url_for("painel"))
        try:
            itens = relatorios.ler_planilha_respostas(f.read())
        except Exception as e:
            flash(f"Não consegui ler a planilha: {e}", "erro")
            return redirect(url_for("painel"))
        ok, erros = 0, 0
        for chave, resp, just in itens:
            try:
                servicos.responder(g.s, g.u, chave, resp, just)
                ok += 1
            except (ValueError, PermissionError):
                g.s.rollback()
                erros += 1
        flash(f"{ok} respostas registradas" + (f"; {erros} ignoradas (sem justificativa para 'Discordo' ou fora das suas sugestões)." if erros else "."), "ok")
        return redirect(url_for("painel"))

    # ------------------------------------------------------------------ relatórios
    def _titulo():
        r = servicos.rodada_atual(g.s)
        return f"Sugestões coleções ↔ CTFB, rodada {r.id if r else '—'}, para {g.u.nome or g.u.email}"

    @app.get("/relatorio.xlsx")
    @exige_login
    def baixar_planilha():
        import io
        dados = relatorios.planilha(servicos.itens_visiveis(g.s, g.u), _titulo())
        r = servicos.rodada_atual(g.s)
        return send_file(io.BytesIO(dados), as_attachment=True, download_name=f"sugestoes_{r.id if r else 'sem_rodada'}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @app.get("/relatorio.html")
    @exige_login
    def baixar_relatorio():
        import io
        html = relatorios.relatorio_html(servicos.itens_visiveis(g.s, g.u), _titulo(), servicos.rodada_atual(g.s),
                                         g.u.nome, planilhas=planilhas.relatorios_do_usuario(servicos.escopo(g.u).tags,
                                                                                             cfg.dir_planilhas))
        r = servicos.rodada_atual(g.s)
        return send_file(io.BytesIO(html.encode()), as_attachment=True,
                         download_name=f"relatorio_{r.id if r else 'sem_rodada'}.html", mimetype="text/html")

    @app.get("/relatorio/completo/<int:rid>")
    @exige_login
    def relatorio_completo(rid):
        rp = g.s.get(RelatorioPipeline, rid)
        if rp is None or rp.email != normaliza_email(g.u.email) or not Path(rp.arquivo).exists():
            abort(404)
        return send_file(Path(rp.arquivo).resolve(), as_attachment=True)

    # ------------------------------------------------------------------ cadastro (IPTs e táxons)
    @app.get("/cadastro")
    @exige_login
    def cadastro():
        return render_template("cadastro.html", vinculos=sorted(g.u.vinculos, key=lambda v: (v.tipo, v.criado_em)))

    @app.post("/cadastro/ipt")
    @exige_login
    def cadastro_ipt():
        try:
            v = servicos.cadastrar_ipt(g.s, g.u, request.form.get("url", ""), request.form.get("colecao"),
                                       cfg.dir_sistema, cfg.verificar_eml)
            flash(("Recurso confirmado. " if v.estado == "aprovado" else "Recurso cadastrado; aguarda confirmação. ")
                  + (v.detalhe_verificacao or ""), "ok" if v.estado == "aprovado" else "info")
            if v.estado == "pendente":
                _avisar_admin(f"Novo IPT aguardando aprovação: {v.tag_ipt} ({g.u.email})")
        except ValueError as e:
            flash(str(e), "erro")
        return redirect(url_for("cadastro"))

    @app.post("/cadastro/taxon")
    @exige_login
    def cadastro_taxon():
        try:
            v = servicos.cadastrar_taxon(g.s, g.u, request.form.get("taxon", ""), cfg.dir_sistema)
            flash(("Táxon confirmado. " if v.estado == "aprovado" else "Táxon cadastrado; aguarda confirmação. ")
                  + (v.detalhe_verificacao or ""), "ok" if v.estado == "aprovado" else "info")
            if v.estado == "pendente":
                _avisar_admin(f"Novo táxon aguardando aprovação: {v.taxon} ({g.u.email})")
        except ValueError as e:
            flash(str(e), "erro")
        return redirect(url_for("cadastro"))

    @app.post("/cadastro/<int:vid>/remover")
    @exige_login
    def cadastro_remover(vid):
        v = g.s.get(Vinculo, vid)
        if v is None or v.usuario_id != g.u.id:
            abort(404)
        g.s.delete(v)
        g.s.commit()
        flash("Removido do seu cadastro.", "ok")
        return redirect(url_for("cadastro"))

    # ------------------------------------------------------------------ planilhas (coleções sem IPT)
    def _envio(eid):
        e = g.s.get(EnvioPlanilha, eid)
        if e is None or (e.usuario_id != g.u.id and not g.u.admin):
            abort(404)
        return e

    @app.get("/planilhas")
    @exige_login
    def planilhas_lista():
        from python.planilhas.saida import TEXTO_CONSENTIMENTO
        return render_template("planilhas.html", envios=planilhas.meus_envios(g.s, g.u), texto_consentimento=TEXTO_CONSENTIMENTO)

    @app.post("/planilhas")
    @exige_login
    def planilhas_enviar():
        f = request.files.get("arquivo")
        try:
            e = planilhas.receber(g.s, g.u, f.filename if f else "", f.read() if f else b"", request.form.get("instituicao"),
                                  request.form.get("colecao"), bool(request.form.get("consentimento")),
                                  cfg.dir_planilhas_recebidas)
        except ValueError as err:
            flash(str(err), "erro")
            return redirect(url_for("planilhas_lista"))
        flash("Planilha recebida. Responda às perguntas abaixo para mapear as colunas.", "ok")
        return redirect(url_for("planilha_mapear", eid=e.id))

    @app.route("/planilhas/<int:eid>", methods=["GET", "POST"])
    @exige_login
    def planilha_mapear(eid):
        from python.planilhas.mapeamento import MODOS
        from python.planilhas.vocabulario import termos
        e = _envio(eid)
        lista_abas = [a.nome for a in planilhas.abas(e)]
        if request.method == "POST":
            if e.estado != "mapeando" or e.usuario_id != g.u.id:
                abort(400, "Este envio não pode mais ser alterado.")
            if request.form.get("aba") in lista_abas and request.form.get("aba") != e.aba:
                e.aba, e.respostas = request.form["aba"], None
                g.s.commit()
            else:
                planilhas.salvar_formulario(g.s, e, request.form)
            return redirect(url_for("planilha_mapear", eid=eid))
        p = planilhas.proposta(e, cfg.dir_planilhas) if e.aba else None
        return render_template("planilha_mapear.html", e=e, abas=lista_abas, p=p, modos=MODOS, termos=sorted(termos()),
                               r=e.respostas_dict())

    @app.post("/planilhas/<int:eid>/enviar")
    @exige_login
    def planilha_enviar_aprovacao(eid):
        e = _envio(eid)
        if e.usuario_id != g.u.id or e.estado != "mapeando":
            abort(400)
        try:
            planilhas.enviar_para_aprovacao(g.s, e, cfg.dir_planilhas)
        except ValueError as err:
            flash(str(err), "erro")
            return redirect(url_for("planilha_mapear", eid=eid))
        _avisar_admin(f"Nova planilha aguardando aprovação: {e.instituicao} {e.colecao} ({e.arquivo_nome}; {g.u.email})")
        flash("Planilha enviada para aprovação. Você receberá um aviso quando for conferida.", "ok")
        return redirect(url_for("planilhas_lista"))

    @app.get("/planilhas/<int:eid>/relatorio.xlsx")
    @exige_login
    def planilha_relatorio(eid):
        import io
        from python.planilhas.saida import relatorio_xlsx
        e = _envio(eid)
        try:
            _, rel = planilhas.previa(e, cfg.dir_planilhas)
        except ValueError as err:
            flash(str(err), "erro")
            return redirect(url_for("planilha_mapear", eid=eid))
        return send_file(io.BytesIO(relatorio_xlsx(rel)), as_attachment=True, download_name=f"mapeamento_{e.id}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @app.post("/admin/planilha/<int:eid>")
    @exige_admin
    def admin_planilha(eid):
        e = g.s.get(EnvioPlanilha, eid)
        if e is None:
            abort(404)
        try:
            planilhas.decidir(g.s, e, request.form.get("decisao") == "aprovar", g.u.email, cfg.dir_planilhas)
        except ValueError as err:
            flash(str(err), "erro")
            return redirect(url_for("admin"))
        if e.usuario:
            texto = (f"Sua planilha {e.arquivo_nome} ({e.instituicao} {e.colecao}) foi "
                     f"{'aprovada' if e.estado == 'aprovado' else 'recusada'} no portal Coleções ↔ CTFB.\n\n{cfg.base_url}{url_for('planilhas_lista')}")
            correio.enviar(cfg, g.s, correio.montar(cfg, e.usuario.email, "Sua planilha no portal Coleções ↔ CTFB", texto), "vinculo")
        flash(f"Planilha {'aprovada' if e.estado == 'aprovado' else 'recusada'}.", "ok")
        return redirect(url_for("admin"))

    def _avisar_admin(texto):
        for e in cfg.admin_emails:
            correio.enviar(cfg, g.s, correio.montar(cfg, e, "[Portal] cadastro aguardando aprovação",
                                                    texto + f"\n\n{cfg.base_url}{url_for('admin')}"), "admin")

    # ------------------------------------------------------------------ preferências e conta
    @app.route("/preferencias", methods=["GET", "POST"])
    @exige_login
    def preferencias():
        p = g.u.preferencia or Preferencia(usuario_id=g.u.id)
        if request.method == "POST":
            n, per, ent = request.form.get("notificacao"), request.form.get("periodicidade"), request.form.get("entrega_relatorio")
            if n in ("painel", "email") and per in servicos.MESES and ent in ("download", "email"):
                p.notificacao, p.periodicidade, p.entrega_relatorio = n, per, ent
                g.u.preferencia = p
                g.s.commit()
                flash("Preferências salvas. Você pode mudar quando quiser.", "ok")
            else:
                flash("Escolha uma opção em cada pergunta.", "erro")
            return redirect(url_for("preferencias"))
        return render_template("preferencias.html", p=p)

    @app.post("/conta/excluir")
    @exige_login
    def excluir_conta():
        if request.form.get("confirmo") != "EXCLUIR":
            flash("Digite EXCLUIR para confirmar.", "erro")
            return redirect(url_for("preferencias"))
        # as respostas ficam (sem ligação com a pessoa), porque já alimentam o pipeline e o CTFB
        for r in g.s.scalars(select(Resposta).where(Resposta.usuario_id == g.u.id)):
            r.usuario_id = None
        for e in g.s.scalars(select(EnvioPlanilha).where(EnvioPlanilha.usuario_id == g.u.id)):
            e.usuario_id = None      # o envio (e a aprovação) fica registrado, sem a pessoa
        g.s.query(TokenUsado).filter(TokenUsado.email == g.u.email).delete()
        g.s.query(Envio).filter(Envio.email == g.u.email).delete()
        g.s.delete(g.u)
        g.s.commit()
        session.clear()
        flash("Conta excluída. Não enviaremos mais nada.", "ok")
        return redirect(url_for("inicio"))

    # ------------------------------------------------------------------ administração (coordenação geral)
    @app.get("/admin")
    @exige_admin
    def admin():
        pend = list(g.s.scalars(select(Vinculo).where(Vinculo.estado == "pendente").order_by(Vinculo.criado_em)))
        usuarios = list(g.s.scalars(select(Usuario).order_by(Usuario.criado_em)))
        rodadas = list(g.s.scalars(select(Rodada).order_by(Rodada.id.desc())))
        return render_template("admin.html", pend=pend, usuarios=usuarios, rodadas=rodadas,
                               est=servicos.estatisticas(g.s), pend_planilhas=planilhas.pendentes(g.s))

    @app.post("/admin/vinculo/<int:vid>")
    @exige_admin
    def admin_decidir(vid):
        v = servicos.decidir_vinculo(g.s, vid, request.form.get("decisao") == "aprovar", g.u.email)
        texto = render_template("email_vinculo.txt", v=v, base=cfg.base_url)
        correio.enviar(cfg, g.s, correio.montar(cfg, v.usuario.email, "Seu cadastro no portal Coleções ↔ CTFB", texto), "vinculo")
        flash(f"Cadastro {'aprovado' if v.estado == 'aprovado' else 'recusado'}.", "ok")
        return redirect(url_for("admin"))

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def _erro(e):
        return render_template("erro.html", e=e), e.code

    @app.get("/saude")
    def saude():
        return {"ok": True}

    return app
