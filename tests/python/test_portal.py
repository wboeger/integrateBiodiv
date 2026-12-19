"""Testes end-to-end do portal web Coleções <-> CTFB."""

from __future__ import annotations

import csv
import io
import json
import tarfile
from pathlib import Path

import duckdb
import openpyxl
import pytest
from fastapi.testclient import TestClient

from web import auth, db
from web.ingest import ingest_round_archive
from web.main import app


def _make_sample_bundle(tmp_path: Path, rodada_id: str = "2026-12") -> Path:
    stage = tmp_path / "bundle_stage"
    stage.mkdir()

    # Cria recs.parquet sintético cobrindo curador e coordenador CTFB (com hierarquia_extra)
    pq_path = stage / "recs.parquet"
    con = duckdb.connect(":memory:")
    con.execute(
        f"""
        COPY (
            SELECT * FROM (VALUES
                ('COL-01|col_a|occ1', 'COL-01', 'col_a', 'colecao', 'occ1', 'CAT-1',
                 'Brycon insignis', 'Brycon opalinus', NULL, 'Actinopterygii', 'Characiformes', 'Bryconidae', 'Brycon',
                 'RJ', -22.9, -43.2, NULL, NULL, NULL, NULL, NULL, NULL,
                 'Nome publicado é sinônimo no CTFB', 'alta', 'brycon opalinus', '2026-12-01', NULL, 'nova', 'conferido no GBIF',
                 '123456', NULL, NULL, NULL, FALSE),
                ('COL-05|col_a|occ2', 'COL-05', 'col_a', 'colecao', 'occ2', 'CAT-2',
                 'Astyanax bimaculatus', 'Astyanax bimaculatus', NULL, 'Actinopterygii', 'Characiformes', 'Characidae', 'Astyanax',
                 'SP', 10.5, 20.5, NULL, NULL, NULL, NULL, NULL, NULL,
                 'Coordenada fora da jurisdição brasileira', 'alta', '', '2026-12-01', NULL, 'nova', 'conferido no GBIF',
                 '654321', 'COUNTRY_COORDINATE_MISMATCH', NULL, NULL, FALSE),
                ('COL-09|col_a|licenca', 'COL-09', 'col_a', 'colecao', NULL, NULL,
                 NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                 NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                 'Darwin Core / EML: critério não atendido: licenca', 'alta', '', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, NULL, NULL, FALSE),
                ('COL-01|col_b|occ9', 'COL-01', 'col_b', 'colecao', 'occ9', 'CAT-9',
                 'Outro taxon', 'Outro valido', NULL, 'Arachnida', 'Araneae', 'Theraphosidae', 'Avicularia',
                 'PA', -1.4, -48.5, NULL, NULL, NULL, NULL, NULL, NULL,
                 'Item de outra coleção', 'alta', 'outro valido', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, NULL, NULL, FALSE),
                ('CTFB-02|Cycloneda|PR', 'CTFB-02', 'ctfb', 'ctfb', NULL, NULL,
                 NULL, NULL, 'Cycloneda sanguinea', 'Insecta', 'Coleoptera', 'Coccinellidae', 'Cycloneda',
                 'PR', NULL, NULL, 12, 3, 2, 4, NULL, 'dzup; mctp',
                 'UF nova para a espécie com >=2 instituições e >=3 localidades', 'alta', '3', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, 5, 10, FALSE),
                ('CTFB-02|Pediculus|RJ', 'CTFB-02', 'ctfb', 'ctfb', NULL, NULL,
                 NULL, NULL, 'Pediculus humanus', 'Insecta', 'Phthiraptera', 'Pediculidae', 'Pediculus',
                 'RJ', NULL, NULL, 8, 2, 2, 3, NULL, 'mzusp; fiocruz',
                 'UF nova para Phthiraptera', 'alta', '2', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, 2, 5, FALSE),
                ('CTFB-02|Pulex|SP', 'CTFB-02', 'ctfb', 'ctfb', NULL, NULL,
                 NULL, NULL, 'Pulex irritans', 'Insecta', 'Siphonaptera', 'Pulicidae', 'Pulex',
                 'SP', NULL, NULL, 6, 2, 2, 3, NULL, 'mzusp; ufpr',
                 'UF nova para Siphonaptera', 'alta', '2', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, 1, 3, FALSE),
                ('CTFB-01|Amblyomma fossum', 'CTFB-01', 'ctfb', 'ctfb', NULL, NULL,
                 NULL, NULL, 'Amblyomma fossum', 'Arachnida', 'Acari', 'Ixodidae', 'Amblyomma',
                 'MG', NULL, NULL, 9, 2, 2, 3, NULL, 'fiocruz_cavaisc; acarosibsp',
                 'Nome ausente do CTFB em Ixodidae', 'alta', '2 3', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, 4, 9, FALSE),
                ('COL-01|col_a|occ3', 'COL-01', 'col_a', 'colecao', 'occ3', 'CAT-3',
                 'Boana faber', 'Boana faber', NULL, 'Amphibia', 'Anura', 'Hylidae', 'Boana',
                 'MG', -19.9, -43.9, NULL, NULL, NULL, NULL, NULL, NULL,
                 'Item de Amphibia na col_a', 'media', 'boana faber', '2026-12-01', NULL, 'nova', NULL,
                 NULL, NULL, NULL, NULL, FALSE)
            ) AS t(
                chave, codigo, destino, tipo_destino, occurrenceID, catalogNumber,
                nome_publicado, nome_ctfb, taxon, classe, ordem, familia, genero,
                uf, lat, lon, n_registros, n_colecoes, n_instituicoes, n_localidades, n_especies, colecoes,
                detalhe, confianca, evidencia, primeira_vez, resolvida_em, estado, atualidade,
                gbif_id, gbif_issues, gbif_outros_conjuntos, gbif_outros_registros, impede_carga
            )
        ) TO '{pq_path}' (FORMAT PARQUET)
        """
    )
    con.close()

    # Cria vouchers.parquet sintético para testar dados do material (#31) e nº catálogo no XLSX
    vq_path = stage / "vouchers.parquet"
    vcon = duckdb.connect(":memory:")
    vcon.execute(
        f"""
        COPY (
            SELECT * FROM (VALUES
                ('CTFB-01|Amblyomma fossum', 'fiocruz_cavaisc', 'FIOCRUZ', 'CAVAISC', 'CAVAISC-89',
                 'occ-cav-89', 'Amblyomma fossum', 'Paratype', 'MG', 'Belo Horizonte', 'Parque Mangabeiras',
                 'MG', -19.95, -43.90, '2021', '2021-05-12', 'M. Valim', 'M. Valim', '2022-01-10'),
                ('CTFB-01|Amblyomma fossum', 'acarosibsp', 'IBSP', 'IBSP', 'IBSP-4501',
                 'occ-ibsp-4501', 'Amblyomma fossum', NULL, 'SP', 'São Paulo', 'Mata Atlântica',
                 'SP', -23.56, -46.72, '2019', '2019-08-03', 'F. Jacinavicius', NULL, NULL)
            ) AS v(
                chave, colecao, institutionCode, collectionCode, catalogNumber,
                occurrenceID, scientificName, typeStatus, stateProvince, municipality, locality,
                uf, lat, lon, year, eventDate, recordedBy, identifiedBy, dateIdentified
            )
        ) TO '{vq_path}' (FORMAT PARQUET)
        """
    )
    vcon.close()

    # Cria colecoes_meta.json para testar ficha clicável de coleções (#30)
    (stage / "colecoes_meta.json").write_text(
        json.dumps(
            {
                "fiocruz_cavaisc": {
                    "tag_ipt": "fiocruz_cavaisc",
                    "titulo": "Coleção de Artrópodes Vetores Ápteros de Importância em Saúde das Comunidades (CAVAISC)",
                    "instituicao": "Fundação Oswaldo Cruz (IOC/Fiocruz)",
                    "institutionCode": "FIOCRUZ",
                    "collectionCode": "CAVAISC",
                    "local": "Rio de Janeiro, RJ, Brasil",
                    "curador": "Gilberto Salles Gazêta",
                    "email": "cavaisc@fiocruz.br",
                    "url_ipt": "https://ipt.sibbr.gov.br/fiocruz/resource?r=fiocruz_cavaisc",
                    "url_gbif": "https://www.gbif.org/dataset/00000000-0000-0000-0000-000000000001",
                    "data_publicacao": "2025-10-01",
                    "n_registros": 4200,
                },
                "acarosibsp": {
                    "tag_ipt": "acarosibsp",
                    "titulo": "Coleção Acarológica do Instituto Butantan (IBSP)",
                    "instituicao": "Instituto Butantan",
                    "local": "São Paulo, SP, Brasil",
                    "curador": "Fernando de Castro Jacinavicius",
                    "email": "ibsp@butantan.gov.br",
                    "url_ipt": "https://ipt.sibbr.gov.br/sibbr/resource?r=acarosibsp",
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    (stage / "hierarquia_extra.csv").write_text(
        "taxon,superior,fonte\nCoccinellidae,Coccinelloidea,Robertson 2015\nCoccinelloidea,Coleoptera,superfamilia\n",
        encoding="utf-8",
    )
    (stage / "destinatarios.csv").write_text(
        "\n".join(
            [
                "nome,email,papel,colecao,tag_ipt,gbif_key,taxa,periodicidade,ultimo_relatorio,fonte_contato,observacao",
                "Maria Curadora,maria@ufrgs.br,curador,Coleção Peixes Teste,col_a,key-a,,a_definir,,EML,",
                "João Coordenador,joao@ufpr.br,coordenador_ctfb,CTFB Coccinelloidea,,,Coccinelloidea,trimestral,,CTFB,",
                'Michel Coordenador,michel@usu.br,coordenador_ctfb,CTFB Parasitos,,,"Acari, Phthiraptera, Siphonaptera",mensal,,CTFB,',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    dest_dir = stage / "destinatarios" / "maria_curadora_curador"
    dest_dir.mkdir(parents=True)
    (dest_dir / "resumo.json").write_text(
        json.dumps(
            {
                "id": "maria_curadora_curador",
                "nome": "Maria Curadora",
                "papel": "curador",
                "ctfb_versao": "1.58",
                "data_snapshot": "2026-12-04",
                "n_total": 2,
                "n_alta": 2,
            }
        ),
        encoding="utf-8",
    )
    # Sem .xlsx nem .html pré-gerados no pacote: o portal deve gerar ambos sob demanda!

    archive = tmp_path / f"rodada_{rodada_id}.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                tf.add(p, arcname=str(p.relative_to(stage)))
    return archive


@pytest.fixture()
def portal_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "portal_data"
    monkeypatch.setenv("PORTAL_DATA_DIR", str(data_dir))
    monkeypatch.setenv("ADMIN_PASSWORD", "segredo-teste")
    monkeypatch.setenv("SECRET_KEY", "chave-teste-fixa-12345")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    db.init_db()
    archive = _make_sample_bundle(tmp_path)
    with db.get_conn() as conn:
        ingest_round_archive(conn, "2026-12", archive, ativar=True)
    return {"data_dir": data_dir, "archive": archive}


def test_health_and_public_pages(portal_env):
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "rodada_ativa": "2026-12"}

    home = client.get("/")
    assert home.status_code == 200
    assert "Coleções Zoológicas" in home.text
    assert "2026-12" in home.text


def test_curator_magic_link_routing_responses_map_and_downloads(portal_env):
    with db.get_conn() as conn:
        raw_token = auth.create_magic_token(conn, "maria_curadora_curador", valid_days=30)

    client = TestClient(app)

    # Token inválido retorna 403
    assert client.get("/acesso/token-invalido-1234567890").status_code == 403

    # Link mágico cria sessão e redireciona ao painel
    r = client.get(f"/acesso/{raw_token}", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/portal"

    # Painel mostra COL-01 e COL-05 da col_a, mas NÃO mostra item da col_b
    panel = client.get("/portal")
    assert panel.status_code == 200
    assert "Maria Curadora" in panel.text
    assert "Brycon insignis" in panel.text
    assert "Astyanax bimaculatus" in panel.text
    assert "Outro taxon" not in panel.text

    # Aba Darwin Core / IPT mostra COL-09
    dwc = client.get("/portal/tabela?aba=dwc_ipt")
    assert dwc.status_code == 200
    assert "COL-09" in dwc.text

    # Mapa devolve pontos georreferenciados da col_a
    mapa = client.get("/portal/mapa-dados")
    assert mapa.status_code == 200
    pts = mapa.json()["pontos"]
    assert len(pts) == 3
    assert {p["codigo"] for p in pts} == {"COL-01", "COL-05"}

    # Filtro por táxon no painel, mapa e download do curador (Actinopterygii vs Amphibia)
    assert "Actinopterygii" in panel.text
    assert "Amphibia" in panel.text
    panel_amph = client.get("/portal?taxon=Amphibia")
    assert panel_amph.status_code == 200
    assert "Boana faber" in panel_amph.text
    assert "Brycon insignis" not in panel_amph.text

    mapa_amph = client.get("/portal/mapa-dados?taxon=Amphibia")
    assert mapa_amph.status_code == 200
    assert len(mapa_amph.json()["pontos"]) == 1
    assert mapa_amph.json()["pontos"][0]["nome_publicado"] == "Boana faber"

    # Responder inline em item próprio funciona
    resp_ok = client.post(
        "/portal/responder",
        data={
            "chave": "COL-01|col_a|occ1",
            "resposta": "nao_adotada",
            "justificativa": "Mantemos Brycon insignis conforme revisão recente.",
        },
    )
    assert resp_ok.status_code == 200
    assert "Salvo" in resp_ok.text

    # Tentar responder item de outra coleção é bloqueado (403)
    resp_forbidden = client.post(
        "/portal/responder",
        data={"chave": "COL-01|col_b|occ9", "resposta": "adotada", "justificativa": ""},
    )
    assert resp_forbidden.status_code == 403

    # Alterar periodicidade
    r_per = client.post("/portal/periodicidade", data={"periodicidade": "semestral"})
    assert r_per.status_code == 200
    assert "Semestral" in r_per.text

    # Downloads .xlsx e relatório HTML/PDF são gerados sob demanda (sem arquivos pré-gerados)
    dl_x = client.get("/portal/download/xlsx")
    assert dl_x.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(dl_x.content), read_only=True)
    assert "Resumo" in wb.sheetnames
    assert any(s.startswith("COL-01") for s in wb.sheetnames)
    col01_sheet = wb[[s for s in wb.sheetnames if s.startswith("COL-01")][0]]
    rows_col01 = list(col01_sheet.iter_rows(values_only=True))
    headers_col01 = list(rows_col01[0])
    assert "resposta" in headers_col01
    # A resposta salva inline no portal já sai refletida na planilha gerada sob demanda!
    idx_resp = headers_col01.index("resposta")
    assert rows_col01[1][idx_resp] == "nao_adotada"
    wb.close()

    dl_h = client.get("/portal/download/html")
    assert dl_h.status_code == 200
    assert "Maria Curadora" in dl_h.text
    assert "Brycon insignis" in dl_h.text
    assert "Imprimir / Salvar PDF" in dl_h.text


def test_ctfb_coordinator_routing_via_hierarquia_extra(portal_env):
    with db.get_conn() as conn:
        raw_token = auth.create_magic_token(conn, "joao_coordenador_ctfb", valid_days=30)

    client = TestClient(app)
    r = client.get(f"/acesso/{raw_token}", follow_redirects=True)
    assert r.status_code == 200
    assert "João Coordenador" in r.text
    # Coccinellidae sobe para Coccinelloidea via hierarquia_extra.csv
    assert "Cycloneda sanguinea" in r.text
    assert "CTFB-02" in r.text
    assert "Brycon insignis" not in r.text


def test_ipt_form_admin_approval_and_sync_api(portal_env):
    client = TestClient(app)

    # URL inválida bloqueada
    bad = client.post(
        "/cadastro-ipt",
        data={
            "tipo": "nova_colecao",
            "nome_colecao": "IBSP Aranhas",
            "instituicao": "Instituto Butantan",
            "url_ipt": "ftp://invalido",
            "nome_curador": "Antonio Brescovit",
            "email_curador": "antonio@butantan.gov.br",
            "periodicidade": "trimestral",
        },
    )
    assert bad.status_code == 400

    # Cadastro válido
    ok = client.post(
        "/cadastro-ipt",
        data={
            "tipo": "nova_colecao",
            "nome_colecao": "IBSP Aranhas",
            "instituicao": "Instituto Butantan",
            "url_ipt": "https://ipt.butantan.gov.br/resource?r=ibsp_aranhas",
            "nome_curador": "Antonio Brescovit",
            "email_curador": "antonio@butantan.gov.br",
            "periodicidade": "trimestral",
            "observacoes": "Em publicação",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303

    # Registra uma discordância para verificar exportação e painel CTFB-07
    with db.get_conn() as conn:
        db.upsert_resposta(
            conn,
            chave="COL-01|col_a|occ1",
            resposta="nao_adotada",
            justificativa="Opinião divergente",
            evidencia="brycon opalinus",
            destinatario_id="maria_curadora_curador",
            codigo="COL-01",
            destino="col_a",
            nome_publicado="Brycon insignis",
            nome_ctfb="Brycon opalinus",
        )
        cads = db.list_cadastros_ipt(conn)
        assert len(cads) == 1
        cad_id = cads[0]["id"]

    # Login admin
    assert client.post("/admin/login", data={"senha": "errada"}).status_code == 401
    login = client.post("/admin/login", data={"senha": "segredo-teste"}, follow_redirects=False)
    assert login.status_code == 303

    # Aprova cadastro IPT pelo painel admin
    ap = client.post(
        f"/admin/cadastros/{cad_id}/status",
        data={"status": "aprovado", "nota_admin": "Validado no EML"},
        follow_redirects=False,
    )
    assert ap.status_code == 303

    # Verifica aba de discordâncias no admin
    adm_resp = client.get("/admin?aba=respostas")
    assert adm_resp.status_code == 200
    assert "Opinião divergente" in adm_resp.text

    # Gera CSV de todos os links mágicos
    csv_links = client.post("/admin/destinatarios/gerar-todos-csv", data={"valid_days": "60"})
    assert csv_links.status_code == 200
    rows_links = list(csv.DictReader(io.StringIO(csv_links.text)))
    assert len(rows_links) == 3
    assert all("/acesso/" in r["link_magico"] for r in rows_links)

    # API de sincronização protegida por Bearer
    assert client.get("/api/sync/respostas.csv").status_code == 401
    headers = {"Authorization": "Bearer segredo-teste"}

    sync_resp = client.get("/api/sync/respostas.csv", headers=headers)
    assert sync_resp.status_code == 200
    parsed = list(csv.DictReader(io.StringIO(sync_resp.text)))
    assert len(parsed) == 1
    assert parsed[0]["chave"] == "COL-01|col_a|occ1"
    assert parsed[0]["resposta"] == "nao_adotada"
    assert parsed[0]["evidencia"] == "brycon opalinus"

    sync_cad = client.get("/api/sync/cadastros_aprovados.csv", headers=headers)
    assert sync_cad.status_code == 200
    parsed_cad = list(csv.DictReader(io.StringIO(sync_cad.text)))
    assert len(parsed_cad) == 1
    assert parsed_cad[0]["nome_colecao"] == "IBSP Aranhas"
    assert parsed_cad[0]["origem"] == "curador"


def test_base_url_ignores_localhost_on_railway(monkeypatch: pytest.MonkeyPatch):
    from web.config import get_base_url

    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "integratebiodiv-production.up.railway.app")
    assert get_base_url() == "https://integratebiodiv-production.up.railway.app"

    monkeypatch.setenv("BASE_URL", "https://portal.ctfb.org.br/")
    assert get_base_url() == "https://portal.ctfb.org.br"


def test_concurrent_init_db_no_lock_error(tmp_path: Path):
    from concurrent.futures import ThreadPoolExecutor

    db_file = tmp_path / "concurrent.sqlite3"
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(db.init_db, db_file) for _ in range(8)]
        for f in futs:
            assert f.result() == db_file


def test_ctfb_coordinator_clickable_taxon_buttons_and_filtering(portal_env):
    with db.get_conn() as conn:
        raw_token = auth.create_magic_token(conn, "michel_coordenador_ctfb", valid_days=30)

    client = TestClient(app)
    r = client.get(f"/acesso/{raw_token}", follow_redirects=True)
    assert r.status_code == 200
    assert "Michel Coordenador" in r.text
    # Botões clicáveis para cada táxon coordenado + Todos
    assert "taxon=Acari" in r.text
    assert "taxon=Phthiraptera" in r.text
    assert "taxon=Siphonaptera" in r.text
    # Sem filtro, ambos os táxons com registros aparecem
    assert "Pediculus humanus" in r.text
    assert "Pulex irritans" in r.text

    # Ao clicar em Phthiraptera, mostra apenas Phthiraptera
    r_pht = client.get("/portal?taxon=Phthiraptera")
    assert r_pht.status_code == 200
    assert "Pediculus humanus" in r_pht.text
    assert "Pulex irritans" not in r_pht.text
    assert "/portal/download/xlsx?taxon=Phthiraptera" in r_pht.text
    assert "/portal/download/html?taxon=Phthiraptera" in r_pht.text

    # HTMX /portal/tabela respeita o táxon clicado
    tab_sip = client.get("/portal/tabela?aba=prioritarias&taxon=Siphonaptera")
    assert tab_sip.status_code == 200
    assert "Pulex irritans" in tab_sip.text
    assert "Pediculus humanus" not in tab_sip.text

    # Download XLSX e HTML filtrados pelo táxon clicado
    dl_x = client.get("/portal/download/xlsx?taxon=Phthiraptera")
    assert dl_x.status_code == 200
    assert "Phthiraptera" in dl_x.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(dl_x.content), read_only=True)
    ws_res = wb["Resumo"]
    assert "Phthiraptera" in str(next(ws_res.iter_rows(values_only=True))[0])
    ctfb02_sheet = wb[[s for s in wb.sheetnames if s.startswith("CTFB-02")][0]]
    rows_ctfb02 = list(ctfb02_sheet.iter_rows(values_only=True))
    assert len(rows_ctfb02) == 2  # cabeçalho + 1 registro (Pediculus humanus)
    assert "Pediculus humanus" in rows_ctfb02[1]
    wb.close()

    dl_h = client.get("/portal/download/html?taxon=Siphonaptera")
    assert dl_h.status_code == 200
    assert "Pulex irritans" in dl_h.text
    assert "Pediculus humanus" not in dl_h.text

    # Táxon fora da coordenação do pesquisador é ignorado (não vaza dados de outros grupos)
    r_other = client.get("/portal?taxon=Coleoptera")
    assert r_other.status_code == 200
    assert "Cycloneda sanguinea" not in r_other.text


def test_collection_meta_vouchers_xlsx_catalogs_and_subgroup_forwarding(portal_env):
    with db.get_conn() as conn:
        raw_token = auth.create_magic_token(conn, "michel_coordenador_ctfb", valid_days=30)

    client = TestClient(app)
    r = client.get(f"/acesso/{raw_token}", follow_redirects=True)
    assert r.status_code == 200
    assert "Amblyomma fossum" in r.text
    assert "fiocruz_cavaisc" in r.text
    assert "Encaminhar subgrupo" in r.text

    # Issue #30: modal de metadados da coleção clicada
    m_col = client.get("/portal/colecao/fiocruz_cavaisc")
    assert m_col.status_code == 200
    assert "Fundação Oswaldo Cruz" in m_col.text
    assert "Gilberto Salles Gazêta" in m_col.text
    assert "cavaisc@fiocruz.br" in m_col.text
    assert "https://ipt.sibbr.gov.br/fiocruz/resource?r=fiocruz_cavaisc" in m_col.text

    # Issue #31: dados mínimos do material (vouchers) ao clicar no nome/botão
    v_resp = client.get("/portal/vouchers?chave=CTFB-01|Amblyomma%20fossum")
    assert v_resp.status_code == 200
    assert "CAVAISC-89" in v_resp.text
    assert "IBSP-4501" in v_resp.text
    assert "Paratype" in v_resp.text
    assert "Belo Horizonte" in v_resp.text
    # Bloqueia acesso a voucher de item fora do escopo do coordenador
    assert client.get("/portal/vouchers?chave=CTFB-02|Cycloneda|PR").status_code == 403

    # Números de catálogo das coleções presentes na planilha XLSX gerada sob demanda
    dl_x = client.get("/portal/download/xlsx?taxon=Acari")
    assert dl_x.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(dl_x.content), read_only=True)
    ctfb01_sheet = wb[[s for s in wb.sheetnames if s.startswith("CTFB-01")][0]]
    rows = list(ctfb01_sheet.iter_rows(values_only=True))
    headers = list(rows[0])
    assert "numeros_catalogo" in headers
    idx_nc = headers.index("numeros_catalogo")
    assert "CAVAISC-89" in rows[1][idx_nc]
    assert "IBSP-4501" in rows[1][idx_nc]
    wb.close()

    # Issue #32: autocompletar coordenador CTFB por e-mail
    ac = client.get("/portal/buscar-coordenador?q=joao@ufpr.br")
    assert ac.status_code == 200
    coords = ac.json()["coordenadores"]
    assert len(coords) == 1
    assert coords[0]["nome"] == "João Coordenador"

    # Issue #32: encaminhar subgrupo Ixodidae gera link mágico restrito
    fwd = client.post(
        "/portal/encaminhar",
        data={
            "subgrupo": "Ixodidae",
            "email": "labruna@usp.br",
            "nome": "Marcelo Labruna",
            "nota": "Dá uma olhada nos Ixodidae e toma providência",
            "valid_days": "60",
        },
    )
    assert fwd.status_code == 200
    assert "Ixodidae" in fwd.text
    assert "/acesso/" in fwd.text

    import re
    m_url = re.search(r"/acesso/([A-Za-z0-9_-]+)", fwd.text)
    assert m_url is not None
    delegated_token = m_url.group(1)

    # Especialista convidado abre o link em cliente isolado e vê SOMENTE Ixodidae
    guest = TestClient(app)
    g_home = guest.get(f"/acesso/{delegated_token}", follow_redirects=True)
    assert g_home.status_code == 200
    assert "Marcelo Labruna" in g_home.text
    assert "Ixodidae" in g_home.text
    assert "Dá uma olhada nos Ixodidae e toma providência" in g_home.text
    assert "Amblyomma fossum" in g_home.text
    assert "Pediculus humanus" not in g_home.text
    assert "Pulex irritans" not in g_home.text

    # Tentativa de escapar para outro táxon via querystring é ignorada
    g_esc = guest.get("/portal?taxon=Siphonaptera")
    assert g_esc.status_code == 200
    assert "Amblyomma fossum" in g_esc.text
    assert "Pulex irritans" not in g_esc.text

    # Convidado pode responder item de Ixodidae, mas NÃO item de Phthiraptera (403)
    g_ok = guest.post(
        "/portal/responder",
        data={"chave": "CTFB-01|Amblyomma fossum", "resposta": "adotada", "justificativa": "Confirmado"},
    )
    assert g_ok.status_code == 200
    assert "Salvo" in g_ok.text
    assert (
        guest.post(
            "/portal/responder",
            data={"chave": "CTFB-02|Pediculus|RJ", "resposta": "adotada", "justificativa": ""},
        ).status_code
        == 403
    )
    # Convidado não pode alterar periodicidade do coordenador principal (403)
    assert guest.post("/portal/periodicidade", data={"periodicidade": "nunca"}).status_code == 403

    # Verifica que a resposta ficou atribuída ao especialista delegado
    with db.get_conn() as conn:
        rmap = db.get_respostas_map(conn)
        assert rmap["CTFB-01|Amblyomma fossum"]["fonte"] == "portal_web:delegado:labruna@usp.br"
        deleg_list = auth.list_delegated_tokens(conn, "michel_coordenador_ctfb")
        assert len(deleg_list) == 1
        tok_id = deleg_list[0]["id"]

    # Coordenador revoga o link encaminhado -> novo acesso falha com 403
    rev = client.post(f"/portal/encaminhar/{tok_id}/revogar")
    assert rev.status_code == 200
    assert TestClient(app).get(f"/acesso/{delegated_token}").status_code == 403
