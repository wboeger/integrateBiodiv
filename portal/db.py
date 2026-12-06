# arquitetura.md: 10.7 Portal
# Modelo de dados do portal. SQLite no experimento local; PostgreSQL num servidor (DATABASE_URL).
# Não há senhas: a entrada é por link de uso único enviado ao e-mail, ou pelo ORCID (LGPD: dados mínimos).
from datetime import datetime, timezone

from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine,
                        event)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def agora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    nome: Mapped[str | None] = mapped_column(String(200))
    orcid: Mapped[str | None] = mapped_column(String(19), unique=True)
    admin: Mapped[bool] = mapped_column(Boolean, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    consentimento_em: Mapped[datetime | None] = mapped_column(DateTime)   # aceitou o aviso de privacidade
    ultimo_acesso: Mapped[datetime | None] = mapped_column(DateTime)
    convite_enviado_em: Mapped[datetime | None] = mapped_column(DateTime)  # o único e-mail não solicitado
    vinculos: Mapped[list["Vinculo"]] = relationship(back_populates="usuario", cascade="all, delete-orphan")
    preferencia: Mapped["Preferencia"] = relationship(back_populates="usuario", uselist=False,
                                                      cascade="all, delete-orphan")


class Vinculo(Base):
    """Curador(a) de um recurso IPT ou coordenador(a) de táxons do CTFB."""
    __tablename__ = "vinculo"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))            # curador | coordenador
    tag_ipt: Mapped[str | None] = mapped_column(String(200))  # curador: recurso IPT (r=...)
    url_ipt: Mapped[str | None] = mapped_column(String(500))
    colecao: Mapped[str | None] = mapped_column(String(300))
    taxon: Mapped[str | None] = mapped_column(String(120))    # coordenador: um táxon de qualquer nível
    estado: Mapped[str] = mapped_column(String(10), default="pendente")  # aprovado | pendente | recusado
    metodo: Mapped[str | None] = mapped_column(String(20))    # eml | lista_piloto | admin
    detalhe_verificacao: Mapped[str | None] = mapped_column(Text)
    fora_das_fontes: Mapped[bool] = mapped_column(Boolean, default=False)  # IPT ainda não lido pela rodada
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime)
    decidido_por: Mapped[str | None] = mapped_column(String(320))
    usuario: Mapped[Usuario] = relationship(back_populates="vinculos")


class Preferencia(Base):
    __tablename__ = "preferencia"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    notificacao: Mapped[str] = mapped_column(String(10), default="painel")      # painel | email
    periodicidade: Mapped[str] = mapped_column(String(12), default="mensal")    # mensal | trimestral | semestral | anual
    entrega_relatorio: Mapped[str] = mapped_column(String(10), default="download")  # download | email
    ultimo_envio: Mapped[datetime | None] = mapped_column(DateTime)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, onupdate=agora)
    usuario: Mapped[Usuario] = relationship(back_populates="preferencia")


class Rodada(Base):
    __tablename__ = "rodada"
    id: Mapped[str] = mapped_column(String(7), primary_key=True)  # AAAA-MM
    data_rodada: Mapped[str | None] = mapped_column(String(10))
    ctfb_versao: Mapped[str | None] = mapped_column(String(40))
    data_snapshot: Mapped[str | None] = mapped_column(String(40))
    n_itens: Mapped[int] = mapped_column(Integer, default=0)
    importada_em: Mapped[datetime] = mapped_column(DateTime, default=agora)


class Item(Base):
    """Uma recomendação de uma rodada (linha de output/portal/AAAA-MM/recomendacoes.csv)."""
    __tablename__ = "item"
    __table_args__ = (UniqueConstraint("rodada", "chave"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rodada: Mapped[str] = mapped_column(ForeignKey("rodada.id"), index=True)
    chave: Mapped[str] = mapped_column(String(500), index=True)
    codigo: Mapped[str] = mapped_column(String(10), index=True)
    rotulo: Mapped[str | None] = mapped_column(String(100))
    tipo_destino: Mapped[str] = mapped_column(String(10), index=True)  # colecao | ctfb
    destino: Mapped[str | None] = mapped_column(String(200), index=True)
    hierarquia: Mapped[str | None] = mapped_column(Text)
    confianca: Mapped[str | None] = mapped_column(String(12))
    estado: Mapped[str | None] = mapped_column(String(30))
    primeira_vez: Mapped[str | None] = mapped_column(String(10))
    resolvida_em: Mapped[str | None] = mapped_column(String(10))
    so_planilha: Mapped[bool] = mapped_column(Boolean, default=False)
    taxon: Mapped[str | None] = mapped_column(String(300))
    nome_publicado: Mapped[str | None] = mapped_column(String(300))
    nome_ctfb: Mapped[str | None] = mapped_column(String(300))
    uf: Mapped[str | None] = mapped_column(String(10))
    catalog_number: Mapped[str | None] = mapped_column(String(200))
    occurrence_id: Mapped[str | None] = mapped_column(String(500))
    detalhe: Mapped[str | None] = mapped_column(Text)
    evidencia: Mapped[str | None] = mapped_column(Text)
    link_gbif: Mapped[str | None] = mapped_column(String(300))
    extra: Mapped[str | None] = mapped_column(Text)  # demais colunas, em JSON

    def extra_dict(self) -> dict:
        import json
        try:
            return json.loads(self.extra) if self.extra else {}
        except ValueError:
            return {}

    @property
    def pede_voucher(self) -> bool:
        """Sugestão de espécie nova (CTFB-01), UF nova (CTFB-02/03), bacia (CTFB-08), hábitat marinho (CTFB-09) ou
        material-tipo (CTFB-10) ou domínio marinho (CTFB-11): o coordenador cita um voucher no CTFB."""
        return self.codigo in ("CTFB-01", "CTFB-02", "CTFB-03", "CTFB-08", "CTFB-09", "CTFB-10", "CTFB-11")

    @property
    def vouchers_lista(self) -> list[tuple[str, str | None]]:
        """[(texto do voucher, link GBIF)] a partir das colunas vouchers / vouchers_gbif (separadas por " | ")."""
        e = self.extra_dict()
        txt = [t.strip() for t in (e.get("vouchers") or "").split(" | ") if t.strip()]
        links = [u.strip() for u in (e.get("vouchers_gbif") or "").split(" | ")]
        return [(t, links[i] if i < len(links) and links[i] else None) for i, t in enumerate(txt)]

    @property
    def serie(self) -> dict | None:
        """CTFB-01 (nome novo) e CTFB-10 (material-tipo): série de espécimes (texto por coleção, totais, tipos e lista)."""
        if self.codigo not in ("CTFB-01", "CTFB-10"):
            return None
        import json
        e = self.extra_dict()
        try:
            lista = json.loads(e["serie_json"]) if e.get("serie_json") else []
        except ValueError:
            lista = []

        def _n(x):
            try:
                return int(float(x))
            except (TypeError, ValueError):
                return 0
        return {"texto": e.get("serie_especimes"), "n": _n(e.get("n_especimes_serie")),
                "n_colecoes": _n(e.get("n_colecoes_serie")), "material_tipo": e.get("material_tipo"), "lista": lista}

    @property
    def serie_texto(self) -> str | None:
        s = self.serie
        return s["texto"] if s else None

    @property
    def vouchers_texto(self) -> str | None:
        return "; ".join(t for t, _ in self.vouchers_lista) or None

    @property
    def vouchers_links(self) -> str | None:
        return "; ".join(u for _, u in self.vouchers_lista if u) or None


class Resposta(Base):
    """Resposta de uma pessoa a uma recomendação. A mais recente por chave vale (como no pipeline)."""
    __tablename__ = "resposta"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chave: Mapped[str] = mapped_column(String(500), index=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), index=True)
    papel: Mapped[str] = mapped_column(String(12))        # curador | coordenador
    resposta: Mapped[str] = mapped_column(String(30))     # adotada | nao_adotada | ja_corrigida_base_interna | a_verificar
    justificativa: Mapped[str | None] = mapped_column(Text)
    evidencia: Mapped[str | None] = mapped_column(Text)   # evidência do item quando respondeu
    rodada: Mapped[str | None] = mapped_column(String(7))
    codigo: Mapped[str | None] = mapped_column(String(10))
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    exportada_em: Mapped[datetime | None] = mapped_column(DateTime)  # já copiada para dados/sistema/respostas.csv


class TokenUsado(Base):
    """Links de entrada já usados (cada link vale uma vez) e controle de quantos foram pedidos."""
    __tablename__ = "token_login"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    nonce: Mapped[str] = mapped_column(String(64), unique=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    usado_em: Mapped[datetime | None] = mapped_column(DateTime)


class RelatorioPipeline(Base):
    """Relatório completo (HTML Quarto e planilha) gerado pelo pipeline para uma pessoa, se houver."""
    __tablename__ = "relatorio_pipeline"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rodada: Mapped[str] = mapped_column(String(7), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    papel: Mapped[str] = mapped_column(String(20))
    arquivo: Mapped[str] = mapped_column(String(1000))
    tipo: Mapped[str] = mapped_column(String(5))  # html | xlsx


class Envio(Base):
    """Registro de cada e-mail gerado (convite, link de entrada, resumo periódico)."""
    __tablename__ = "envio"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # convite | login | resumo | vinculo
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    destino: Mapped[str | None] = mapped_column(String(1000))  # arquivo .eml ou "smtp"


class EnvioPlanilha(Base):
    """Planilha de coleção sem IPT enviada por um(a) curador(a) (arquitetura.md: Entrada por planilha).
    Fica pendente até o administrador aprovar, como o cadastro de IPT. Guarda o consentimento e a aprovação."""
    __tablename__ = "envio_planilha"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), index=True)
    arquivo_nome: Mapped[str] = mapped_column(String(300))
    caminho: Mapped[str] = mapped_column(String(1000))        # arquivo guardado no servidor
    sha256: Mapped[str | None] = mapped_column(String(64))
    tamanho: Mapped[int] = mapped_column(Integer, default=0)
    aba: Mapped[str | None] = mapped_column(String(300))
    instituicao: Mapped[str] = mapped_column(String(200))
    colecao: Mapped[str] = mapped_column(String(300))
    slug: Mapped[str | None] = mapped_column(String(300), index=True)  # dados/planilhas/<slug>/; coleção "planilha:<slug>"
    consentimento: Mapped[bool] = mapped_column(Boolean, default=False)
    consentimento_em: Mapped[datetime | None] = mapped_column(DateTime)
    consentimento_texto: Mapped[str | None] = mapped_column(Text)
    respostas: Mapped[str | None] = mapped_column(Text)        # JSON das respostas do mapeamento
    estado: Mapped[str] = mapped_column(String(12), default="mapeando")  # mapeando | pendente | aprovado | recusado
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    enviado_em: Mapped[datetime | None] = mapped_column(DateTime)
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime)
    decidido_por: Mapped[str | None] = mapped_column(String(320))
    n_registros: Mapped[int | None] = mapped_column(Integer)
    usuario: Mapped[Usuario | None] = relationship()

    def respostas_dict(self) -> dict:
        import json
        try:
            return json.loads(self.respostas) if self.respostas else {}
        except ValueError:
            return {}


def criar_engine(url: str):
    kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    if url.startswith("sqlite:///"):
        from pathlib import Path
        caminho = url.removeprefix("sqlite:///")
        if caminho and caminho != ":memory:":
            Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(url, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _fk(dbapi_con, _):
            dbapi_con.execute("PRAGMA foreign_keys=ON")
    return eng


def criar_sessao(url: str):
    eng = criar_engine(url)
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, expire_on_commit=False)
