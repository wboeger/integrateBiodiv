# arquitetura.md: 10.7 Portal
# Toda a configuração vem de variáveis de ambiente (ou de um arquivo .env), para o mesmo código rodar no
# computador do Walter (experimento) e num servidor (Docker). Nenhum caminho local fica no código.
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def _carregar_env(arq: str = ".env") -> None:
    p = Path(os.environ.get("PORTAL_ENV", arq))
    if not p.exists():
        return
    for linha in p.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _chave_guardada(arq: Path) -> str:
    """Experimento local: gera a chave uma vez e a guarda, para todos os processos (gunicorn) usarem a mesma."""
    arq.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    return arq.read_text().strip()


def _lista(v: str) -> list[str]:
    return [x.strip().lower() for x in v.split(",") if x.strip()]


@dataclass
class Config:
    database_url: str = "sqlite:///dados/portal/portal.db"
    secret_key: str = ""
    base_url: str = "http://localhost:8000"
    dir_rodadas: str = "output/portal"           # saídas de exportar_portal() (R)
    dir_destinatarios: str = "output/destinatarios"  # relatórios completos do pipeline (Quarto), opcionais
    dir_sistema: str = "dados/sistema"           # respostas.csv, destinatarios.csv
    dir_caixa_saida: str = "dados/portal/caixa_saida"  # e-mails em .eml quando EMAIL_MODO=arquivo
    dir_manuais: str = "docs"                     # manual_usuario.md (pt) e user_manual.md (en)
    dir_planilhas: str = "dados/planilhas"        # planilhas aprovadas, já em Darwin Core (lidas pelo pipeline)
    dir_planilhas_recebidas: str = "dados/portal/planilhas"  # arquivos enviados pelos curadores (originais)
    arquivo_chave: str = "dados/portal/chave_secreta"  # SECRET_KEY gerada e guardada quando não é informada
    email_modo: str = "arquivo"                  # arquivo | smtp | console
    email_remetente: str = "Coleções ↔ CTFB <nao-responda@localhost>"
    smtp_host: str = ""
    smtp_porta: int = 587
    smtp_usuario: str = ""
    smtp_senha: str = ""
    smtp_tls: bool = True
    admin_emails: list[str] = field(default_factory=list)
    orcid_client_id: str = ""
    orcid_client_secret: str = ""
    orcid_sandbox: bool = False
    link_validade_min: int = 30
    links_por_hora: int = 5
    mostrar_link_dev: bool = False                # só no experimento local: mostra o link de entrada na tela
    cookie_seguro: bool = False                   # True atrás de HTTPS
    verificar_eml: bool = True                    # consulta o EML do IPT para conferir o vínculo do curador
    testing: bool = False

    @classmethod
    def do_ambiente(cls, **sobrescrever) -> "Config":
        _carregar_env()
        e = os.environ.get
        c = cls(
            database_url=e("DATABASE_URL", cls.database_url),
            secret_key=e("SECRET_KEY", ""),
            base_url=e("BASE_URL", cls.base_url).rstrip("/"),
            dir_rodadas=e("PORTAL_DIR_RODADAS", cls.dir_rodadas),
            dir_destinatarios=e("PORTAL_DIR_DESTINATARIOS", cls.dir_destinatarios),
            dir_sistema=e("SISTEMA_DIR", cls.dir_sistema),
            dir_caixa_saida=e("PORTAL_CAIXA_SAIDA", cls.dir_caixa_saida),
            arquivo_chave=e("PORTAL_ARQUIVO_CHAVE", cls.arquivo_chave),
            dir_manuais=e("PORTAL_DIR_MANUAIS", cls.dir_manuais),
            dir_planilhas=e("PORTAL_DIR_PLANILHAS", cls.dir_planilhas),
            dir_planilhas_recebidas=e("PORTAL_DIR_PLANILHAS_RECEBIDAS", cls.dir_planilhas_recebidas),
            email_modo=e("EMAIL_MODO", cls.email_modo),
            email_remetente=e("EMAIL_REMETENTE", cls.email_remetente),
            smtp_host=e("SMTP_HOST", ""),
            smtp_porta=int(e("SMTP_PORTA", "587")),
            smtp_usuario=e("SMTP_USUARIO", ""),
            smtp_senha=e("SMTP_SENHA", ""),
            smtp_tls=e("SMTP_TLS", "1") not in ("0", "false", "False"),
            admin_emails=_lista(e("ADMIN_EMAILS", "")),
            orcid_client_id=e("ORCID_CLIENT_ID", ""),
            orcid_client_secret=e("ORCID_CLIENT_SECRET", ""),
            orcid_sandbox=e("ORCID_SANDBOX", "0") in ("1", "true", "True"),
            link_validade_min=int(e("PORTAL_LINK_VALIDADE_MIN", "30")),
            links_por_hora=int(e("PORTAL_LINKS_POR_HORA", "5")),
            mostrar_link_dev=e("PORTAL_MOSTRAR_LINK", "0") in ("1", "true", "True"),
            cookie_seguro=e("PORTAL_COOKIE_SEGURO", "0") in ("1", "true", "True"),
            verificar_eml=e("PORTAL_VERIFICAR_EML", "1") not in ("0", "false", "False"),
        )
        for k, v in sobrescrever.items():
            setattr(c, k, v)
        if not c.secret_key:
            if c.base_url.startswith("https://"):
                raise RuntimeError("Defina SECRET_KEY em produção (um valor longo e aleatório).")
            c.secret_key = _chave_guardada(Path(c.arquivo_chave))
        return c

    @property
    def orcid_base(self) -> str:
        return "https://sandbox.orcid.org" if self.orcid_sandbox else "https://orcid.org"
