import csv
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

FIXTURES = Path(__file__).parent / "fixtures"

DESTINATARIOS = [
    {"nome": "Ana Curadora", "email": "ana@x.br", "papel": "curador", "colecao": "DZUP – Coleoptera",
     "tag_ipt": "ufpr_dzup_coleoptera_01", "taxa": "", "periodicidade": "a_definir"},
    {"nome": "Ana Curadora", "email": "ana@x.br", "papel": "coordenador_ctfb", "colecao": "CTFB Coccinelloidea",
     "tag_ipt": "", "taxa": "Coccinelloidea", "periodicidade": "trimestral"},
    {"nome": "Téc Cópia", "email": "tec@x.br", "papel": "tecnico_copia", "colecao": "DZUP – Coleoptera",
     "tag_ipt": "ufpr_dzup_coleoptera_01", "taxa": "", "periodicidade": "a_definir"},
    {"nome": "Bia Coleop", "email": "bia@x.br", "papel": "coordenador_ctfb", "colecao": "CTFB Coleoptera",
     "tag_ipt": "", "taxa": "Coleoptera", "periodicidade": "mensal"},
]


@pytest.fixture
def cfg(tmp_path):
    from portal.config import Config
    sis = tmp_path / "sistema"
    sis.mkdir()
    with open(sis / "destinatarios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(DESTINATARIOS[0]))
        w.writeheader()
        w.writerows(DESTINATARIOS)
    return Config(database_url=f"sqlite:///{tmp_path / 'portal.db'}", secret_key="teste", base_url="http://teste",
                  dir_rodadas=str(FIXTURES), dir_destinatarios=str(tmp_path / "dest"), dir_sistema=str(sis),
                  dir_caixa_saida=str(tmp_path / "caixa"), email_modo="arquivo", admin_emails=["chefe@x.br"],
                  mostrar_link_dev=True, verificar_eml=True, testing=True)


@pytest.fixture
def sessao(cfg):
    from portal.db import criar_sessao
    from portal.servicos import importar_rodada
    s = criar_sessao(cfg.database_url)()
    importar_rodada(s, FIXTURES / "2026-12", cfg.dir_destinatarios)
    yield s
    s.close()


@pytest.fixture
def usuario(sessao):
    from portal.db import Preferencia, Usuario, agora

    def _novo(email, nome=None):
        u = Usuario(email=email, nome=nome, consentimento_em=agora())
        u.preferencia = Preferencia()
        sessao.add(u)
        sessao.commit()
        return u
    return _novo
