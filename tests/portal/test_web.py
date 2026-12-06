# Fluxo web do portal: entrada sem senha, consentimento, painel, resposta, preferências, administração.
import re

import pytest

from portal import servicos


@pytest.fixture
def cliente(cfg, sessao):
    from portal.app import criar_app
    app = criar_app(cfg)
    return app.test_client()


def csrf(c):
    with c.session_transaction() as s:
        return s.get("csrf")


def entrar(c, email):
    c.get("/")
    r = c.post("/entrar", data={"email": email, "csrf": csrf(c)})
    assert r.status_code == 200
    link = re.search(r'href="http://teste(/entrar/[^"]+)"', r.get_data(as_text=True)).group(1)
    return c.get(link), link


def test_entrada_por_link_de_uso_unico(cliente, cfg):
    r, link = entrar(cliente, "Ana@X.br")
    assert r.status_code == 302 and r.headers["Location"].endswith("/painel")
    # sem consentimento, vai para as boas-vindas
    assert cliente.get("/painel").headers["Location"].endswith("/boas-vindas")
    r = cliente.post("/boas-vindas", data={"nome": "Ana", "aceito": "1", "csrf": csrf(cliente)})
    assert r.status_code == 302
    # o link não vale duas vezes
    cliente.post("/sair", data={"csrf": csrf(cliente)})
    r = cliente.get(link)
    assert r.headers["Location"].endswith("/")
    # o e-mail de entrada foi para a caixa de saída (modo arquivo)
    from pathlib import Path
    assert list((Path(cfg.dir_caixa_saida) / "login").glob("*.eml"))


def test_post_sem_csrf_e_recusado(cliente):
    assert cliente.post("/entrar", data={"email": "a@b.br"}).status_code == 400


def test_limite_de_links_por_hora(cliente, cfg):
    cliente.get("/")
    for _ in range(cfg.links_por_hora):
        cliente.post("/entrar", data={"email": "x@y.br", "csrf": csrf(cliente)})
    r = cliente.post("/entrar", data={"email": "x@y.br", "csrf": csrf(cliente)})
    assert "entrar agora" not in r.get_data(as_text=True)


def test_painel_cadastro_resposta_e_preferencias(cliente, cfg):
    entrar(cliente, "ana@x.br")
    cliente.post("/boas-vindas", data={"nome": "Ana", "aceito": "1", "csrf": csrf(cliente)})
    assert "ainda não tem coleção" in cliente.get("/painel").get_data(as_text=True)
    r = cliente.post("/cadastro/ipt", data={"url": "https://ipt.sibbr.gov.br/sibbr/resource?r=ufpr_dzup_coleoptera_01",
                                            "csrf": csrf(cliente)})
    assert r.status_code == 302
    html = cliente.get("/painel").get_data(as_text=True)
    assert "COL-01" in html and "Coccinella sanguinea" in html
    r = cliente.post("/responder", data={"chave": "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01", "resposta": "adotada",
                                         "csrf": csrf(cliente)})
    assert r.status_code == 302
    assert "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01" in cliente.get("/painel?situacao=respondida").get_data(as_text=True)
    assert cliente.post("/responder", data={"chave": "CTFB-01|Novogenus bonus", "resposta": "adotada",
                                            "csrf": csrf(cliente)}).status_code == 403
    assert cliente.get("/relatorio.xlsx").status_code == 200
    assert "COL-02" in cliente.get("/relatorio.html").get_data(as_text=True)
    r = cliente.post("/preferencias", data={"notificacao": "email", "periodicidade": "semestral",
                                            "entrega_relatorio": "email", "csrf": csrf(cliente)})
    assert r.status_code == 302
    assert 'value="semestral" checked' in cliente.get("/preferencias").get_data(as_text=True)


def test_admin_aprova_cadastro_pendente(cliente, cfg):
    entrar(cliente, "novo@z.br")
    cliente.post("/boas-vindas", data={"aceito": "1", "csrf": csrf(cliente)})
    cliente.post("/cadastro/taxon", data={"taxon": "Araneae", "csrf": csrf(cliente)})
    assert cliente.get("/admin").status_code == 403
    cliente.post("/sair", data={"csrf": csrf(cliente)})
    entrar(cliente, "chefe@x.br")
    cliente.post("/boas-vindas", data={"aceito": "1", "csrf": csrf(cliente)})
    html = cliente.get("/admin").get_data(as_text=True)
    assert "Araneae" in html
    vid = re.search(r'/admin/vinculo/(\d+)', html).group(1)
    assert cliente.post(f"/admin/vinculo/{vid}", data={"decisao": "aprovar", "csrf": csrf(cliente)}).status_code == 302


def test_excluir_conta_mantem_respostas_anonimas(cliente, cfg, sessao):
    entrar(cliente, "ana@x.br")
    cliente.post("/boas-vindas", data={"aceito": "1", "csrf": csrf(cliente)})
    cliente.post("/cadastro/ipt", data={"url": "https://ipt.sibbr.gov.br/sibbr/resource?r=ufpr_dzup_coleoptera_01", "csrf": csrf(cliente)})
    cliente.post("/responder", data={"chave": "COL-01|ufpr_dzup_coleoptera_01|urn:occ:01", "resposta": "adotada", "csrf": csrf(cliente)})
    r = cliente.post("/conta/excluir", data={"confirmo": "EXCLUIR", "csrf": csrf(cliente)})
    assert r.status_code == 302
    from portal.db import Resposta, Usuario
    sessao.expire_all()
    assert sessao.query(Usuario).filter_by(email="ana@x.br").count() == 0
    assert sessao.query(Resposta).one().usuario_id is None


def test_manual_em_portugues_e_ingles_sem_login(cliente, cfg):
    cfg.dir_manuais = str(__import__("pathlib").Path(__file__).resolve().parents[2] / "docs")
    r = cliente.get("/manual")
    assert r.status_code == 200 and "Manual do portal" in r.get_data(as_text=True) and "<table>" in r.get_data(as_text=True)
    assert "User manual" in cliente.get("/manual/en").get_data(as_text=True)
    assert cliente.get("/manual/fr").status_code == 404
    assert 'href="/manual"' in cliente.get("/").get_data(as_text=True)
    assert 'src="img/portal_vouchers.png"' in cliente.get("/manual").get_data(as_text=True)
    assert cliente.get("/img/portal_vouchers.png").status_code == 200
    assert cliente.get("/manual/img/portal_vouchers.png").status_code == 200
    assert cliente.get("/img/../manual_usuario.md").status_code == 404


def test_painel_do_coordenador_mostra_vouchers(cliente, sessao):
    from portal.db import Usuario, Vinculo
    entrar(cliente, "coord@x.br")
    cliente.post("/boas-vindas", data={"nome": "Coord", "aceito": "1", "csrf": csrf(cliente)})
    u = sessao.query(Usuario).filter_by(email="coord@x.br").one()
    u.vinculos.append(Vinculo(estado="aprovado", metodo="admin", tipo="coordenador", taxon="Coleoptera"))
    sessao.commit()
    html = cliente.get("/painel?codigo=CTFB-01").get_data(as_text=True)
    assert "Voucher(s) para citar no CTFB" in html
    assert '<a href="https://www.gbif.org/occurrence/999" target="_blank" rel="noopener">UFPR DZUP CAT-04</a>' in html
    assert "Série de espécimes: 3 em 2 coleção(ões)" in html and "MZSP Coleoptera: MZSP 5555" in html
