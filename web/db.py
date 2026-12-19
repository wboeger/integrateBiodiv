"""Camada SQLite (modo WAL) para estado operacional do portal.

Guarda apenas dados mutáveis (rodadas, destinatários, tokens de acesso,
respostas inline e cadastros de IPT). As centenas de milhares de recomendações
permanecem em Parquet e são consultadas via DuckDB em web/recs.py.
"""

from __future__ import annotations

import csv
import fcntl
import io
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from web.config import get_data_dir, get_db_path

RESPOSTAS_VALIDAS = (
    "adotada",
    "nao_adotada",
    "ja_corrigida_base_interna",
    "a_verificar",
)

RESPOSTAS_ROTULOS = {
    "adotada": "Adotada",
    "nao_adotada": "Não adotada (opinião taxonômica diferente)",
    "ja_corrigida_base_interna": "Já corrigida na base interna",
    "a_verificar": "A verificar",
}

PERIODICIDADES_VALIDAS = (
    "a_definir",
    "mensal",
    "trimestral",
    "semestral",
    "anual",
    "nunca",
)

PERIODICIDADES_ROTULOS = {
    "a_definir": "A definir (padrão mensal)",
    "mensal": "Mensal",
    "trimestral": "Trimestral",
    "semestral": "Semestral",
    "anual": "Anual",
    "nunca": "Pausado (não receber)",
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS rodadas (
    id TEXT PRIMARY KEY,
    ctfb_versao TEXT,
    data_snapshot TEXT,
    publicada_em TEXT NOT NULL,
    parquet_relpath TEXT NOT NULL,
    ativa INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS destinatarios (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    email TEXT,
    cc TEXT,
    papel TEXT NOT NULL,
    colecao TEXT,
    tags_ipt_json TEXT NOT NULL DEFAULT '[]',
    taxa_json TEXT NOT NULL DEFAULT '[]',
    periodicidade TEXT NOT NULL DEFAULT 'a_definir',
    ultimo_relatorio TEXT,
    resumo_json TEXT,
    rodada_atual TEXT,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens_acesso (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    destinatario_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    criado_em TEXT NOT NULL,
    expira_em TEXT NOT NULL,
    revogado INTEGER NOT NULL DEFAULT 0,
    ultimo_uso_em TEXT,
    rotulo TEXT,
    FOREIGN KEY (destinatario_id) REFERENCES destinatarios(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tokens_dest ON tokens_acesso(destinatario_id);

CREATE TABLE IF NOT EXISTS respostas (
    chave TEXT PRIMARY KEY,
    destinatario_id TEXT,
    codigo TEXT,
    destino TEXT,
    nome_publicado TEXT,
    nome_ctfb TEXT,
    resposta TEXT NOT NULL,
    justificativa TEXT NOT NULL DEFAULT '',
    data_resposta TEXT NOT NULL,
    evidencia TEXT NOT NULL DEFAULT '',
    fonte TEXT NOT NULL DEFAULT 'portal_web',
    atualizado_em TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_respostas_dest ON respostas(destinatario_id);
CREATE INDEX IF NOT EXISTS idx_respostas_tipo ON respostas(resposta);

CREATE TABLE IF NOT EXISTS cadastros_ipt (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL DEFAULT 'nova_colecao',
    nome_colecao TEXT NOT NULL,
    instituicao TEXT NOT NULL,
    url_ipt TEXT NOT NULL,
    nome_curador TEXT NOT NULL,
    email_curador TEXT NOT NULL,
    periodicidade TEXT NOT NULL DEFAULT 'mensal',
    observacoes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pendente',
    nota_admin TEXT NOT NULL DEFAULT '',
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hierarquia_extra (
    taxon TEXT NOT NULL,
    superior TEXT NOT NULL,
    fonte TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (taxon, superior)
);

CREATE TABLE IF NOT EXISTS colecoes_meta (
    tag_ipt TEXT PRIMARY KEY,
    meta_json TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diretorio_coordenadores (
    email TEXT NOT NULL,
    nome TEXT NOT NULL,
    taxa TEXT NOT NULL DEFAULT '',
    instituicao TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (email, nome)
);
"""

TOKEN_EXTRA_COLS = (
    ("escopo_taxon", "TEXT"),
    ("delegado_por_id", "TEXT"),
    ("delegado_nome", "TEXT"),
    ("delegado_email", "TEXT"),
    ("delegado_nota", "TEXT"),
)


def _migrate_tokens_table(conn: sqlite3.Connection) -> None:
    existing = {
        r[1] for r in conn.execute("PRAGMA table_info(tokens_acesso)").fetchall()
    }
    for col, col_type in TOKEN_EXTRA_COLS:
        if col not in existing:
            conn.execute(f"ALTER TABLE tokens_acesso ADD COLUMN {col} {col_type}")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def init_db(db_path: Path | None = None) -> Path:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".init.lock")
    with open(lock_path, "a+") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            for attempt in range(5):
                try:
                    with sqlite3.connect(path, timeout=30.0) as conn:
                        conn.execute("PRAGMA busy_timeout=30000;")
                        conn.execute("PRAGMA journal_mode=WAL;")
                        conn.execute("PRAGMA foreign_keys=ON;")
                        conn.executescript(SCHEMA_SQL)
                        _migrate_tokens_table(conn)
                        conn.commit()
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" in str(exc).lower() and attempt < 4:
                        time.sleep(0.2 * (attempt + 1))
                        continue
                    raise
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    return path


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    if not path.exists():
        init_db(path)
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Rodadas
# ---------------------------------------------------------------------------

def upsert_rodada(
    conn: sqlite3.Connection,
    rodada_id: str,
    parquet_relpath: str,
    ctfb_versao: str | None = None,
    data_snapshot: str | None = None,
    ativar: bool = True,
) -> None:
    if ativar:
        conn.execute("UPDATE rodadas SET ativa = 0")
    conn.execute(
        """
        INSERT INTO rodadas (id, ctfb_versao, data_snapshot, publicada_em, parquet_relpath, ativa)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            ctfb_versao = COALESCE(excluded.ctfb_versao, rodadas.ctfb_versao),
            data_snapshot = COALESCE(excluded.data_snapshot, rodadas.data_snapshot),
            publicada_em = excluded.publicada_em,
            parquet_relpath = excluded.parquet_relpath,
            ativa = CASE WHEN ? = 1 THEN 1 ELSE rodadas.ativa END
        """,
        (
            rodada_id,
            ctfb_versao,
            data_snapshot,
            now_iso(),
            parquet_relpath,
            1 if ativar else 0,
            1 if ativar else 0,
        ),
    )


def get_active_rodada(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM rodadas ORDER BY ativa DESC, id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def list_rodadas(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM rodadas ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def set_active_rodada(conn: sqlite3.Connection, rodada_id: str) -> bool:
    exists = conn.execute("SELECT 1 FROM rodadas WHERE id = ?", (rodada_id,)).fetchone()
    if not exists:
        return False
    conn.execute("UPDATE rodadas SET ativa = 0")
    conn.execute("UPDATE rodadas SET ativa = 1 WHERE id = ?", (rodada_id,))
    return True


# ---------------------------------------------------------------------------
# Destinatários
# ---------------------------------------------------------------------------

def _hydrate_dest(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    d["tags_ipt"] = json.loads(d.get("tags_ipt_json") or "[]")
    d["taxa"] = json.loads(d.get("taxa_json") or "[]")
    d["resumo"] = json.loads(d["resumo_json"]) if d.get("resumo_json") else {}
    return d


def upsert_destinatario(
    conn: sqlite3.Connection,
    dest_id: str,
    nome: str,
    papel: str,
    email: str | None = None,
    cc: str | None = None,
    colecao: str | None = None,
    tags_ipt: list[str] | None = None,
    taxa: list[str] | None = None,
    periodicidade: str | None = None,
    ultimo_relatorio: str | None = None,
    resumo: dict[str, Any] | None = None,
    rodada_atual: str | None = None,
    preserve_periodicidade: bool = True,
) -> None:
    existing = conn.execute(
        "SELECT periodicidade FROM destinatarios WHERE id = ?", (dest_id,)
    ).fetchone()
    per_final = periodicidade or "a_definir"
    if (
        preserve_periodicidade
        and existing
        and existing["periodicidade"]
        and existing["periodicidade"] != "a_definir"
        and per_final == "a_definir"
    ):
        per_final = existing["periodicidade"]

    conn.execute(
        """
        INSERT INTO destinatarios (
            id, nome, email, cc, papel, colecao, tags_ipt_json, taxa_json,
            periodicidade, ultimo_relatorio, resumo_json, rodada_atual, atualizado_em
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            nome = excluded.nome,
            email = COALESCE(excluded.email, destinatarios.email),
            cc = COALESCE(excluded.cc, destinatarios.cc),
            papel = excluded.papel,
            colecao = COALESCE(excluded.colecao, destinatarios.colecao),
            tags_ipt_json = excluded.tags_ipt_json,
            taxa_json = excluded.taxa_json,
            periodicidade = excluded.periodicidade,
            ultimo_relatorio = COALESCE(excluded.ultimo_relatorio, destinatarios.ultimo_relatorio),
            resumo_json = COALESCE(excluded.resumo_json, destinatarios.resumo_json),
            rodada_atual = COALESCE(excluded.rodada_atual, destinatarios.rodada_atual),
            atualizado_em = excluded.atualizado_em
        """,
        (
            dest_id,
            nome,
            email or None,
            cc or None,
            papel,
            colecao or None,
            json.dumps(tags_ipt or [], ensure_ascii=False),
            json.dumps(taxa or [], ensure_ascii=False),
            per_final,
            ultimo_relatorio or None,
            json.dumps(resumo, ensure_ascii=False) if resumo is not None else None,
            rodada_atual,
            now_iso(),
        ),
    )


def get_destinatario(conn: sqlite3.Connection, dest_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM destinatarios WHERE id = ?", (dest_id,)).fetchone()
    return _hydrate_dest(row)


def list_destinatarios(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM destinatarios ORDER BY papel DESC, nome ASC"
    ).fetchall()
    return [_hydrate_dest(r) for r in rows if r is not None]


def find_destinatarios_by_email(
    conn: sqlite3.Connection, email: str
) -> list[dict[str, Any]]:
    norm = email.strip().lower()
    if not norm:
        return []
    rows = conn.execute(
        "SELECT * FROM destinatarios WHERE lower(trim(email)) = ? ORDER BY papel DESC",
        (norm,),
    ).fetchall()
    return [_hydrate_dest(r) for r in rows if r is not None]


def update_periodicidade(
    conn: sqlite3.Connection, dest_id: str, periodicidade: str
) -> None:
    if periodicidade not in PERIODICIDADES_VALIDAS:
        raise ValueError(f"Periodicidade inválida: {periodicidade}")
    conn.execute(
        "UPDATE destinatarios SET periodicidade = ?, atualizado_em = ? WHERE id = ?",
        (periodicidade, now_iso(), dest_id),
    )


def update_destinatario_email(
    conn: sqlite3.Connection, dest_id: str, email: str | None
) -> None:
    conn.execute(
        "UPDATE destinatarios SET email = ?, atualizado_em = ? WHERE id = ?",
        ((email or "").strip() or None, now_iso(), dest_id),
    )


# ---------------------------------------------------------------------------
# Hierarquia extra
# ---------------------------------------------------------------------------

def replace_hierarquia_extra(
    conn: sqlite3.Connection, rows: list[tuple[str, str, str]]
) -> None:
    conn.execute("DELETE FROM hierarquia_extra")
    conn.executemany(
        "INSERT OR REPLACE INTO hierarquia_extra (taxon, superior, fonte) VALUES (?, ?, ?)",
        rows,
    )


def get_hierarquia_extra(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    rows = conn.execute("SELECT taxon, superior FROM hierarquia_extra").fetchall()
    return [(r["taxon"], r["superior"]) for r in rows]


# ---------------------------------------------------------------------------
# Respostas inline (esquema compatível com dados/sistema/respostas.csv)
# ---------------------------------------------------------------------------

def upsert_resposta(
    conn: sqlite3.Connection,
    chave: str,
    resposta: str,
    justificativa: str = "",
    evidencia: str = "",
    destinatario_id: str | None = None,
    codigo: str | None = None,
    destino: str | None = None,
    nome_publicado: str | None = None,
    nome_ctfb: str | None = None,
    fonte: str = "portal_web",
    data_resposta: str | None = None,
) -> None:
    if resposta not in RESPOSTAS_VALIDAS:
        raise ValueError(f"Resposta fora do vocabulário: {resposta}")
    conn.execute(
        """
        INSERT INTO respostas (
            chave, destinatario_id, codigo, destino, nome_publicado, nome_ctfb,
            resposta, justificativa, data_resposta, evidencia, fonte, atualizado_em
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(chave) DO UPDATE SET
            destinatario_id = COALESCE(excluded.destinatario_id, respostas.destinatario_id),
            codigo = COALESCE(excluded.codigo, respostas.codigo),
            destino = COALESCE(excluded.destino, respostas.destino),
            nome_publicado = COALESCE(excluded.nome_publicado, respostas.nome_publicado),
            nome_ctfb = COALESCE(excluded.nome_ctfb, respostas.nome_ctfb),
            resposta = excluded.resposta,
            justificativa = excluded.justificativa,
            data_resposta = excluded.data_resposta,
            evidencia = CASE WHEN excluded.evidencia != '' THEN excluded.evidencia ELSE respostas.evidencia END,
            fonte = excluded.fonte,
            atualizado_em = excluded.atualizado_em
        """,
        (
            chave,
            destinatario_id,
            codigo,
            destino,
            nome_publicado,
            nome_ctfb,
            resposta,
            (justificativa or "").strip(),
            data_resposta or today_iso(),
            evidencia or "",
            fonte,
            now_iso(),
        ),
    )


def delete_resposta(conn: sqlite3.Connection, chave: str) -> None:
    conn.execute("DELETE FROM respostas WHERE chave = ?", (chave,))


def get_respostas_map(
    conn: sqlite3.Connection, chaves: list[str] | None = None
) -> dict[str, dict[str, Any]]:
    if chaves is not None:
        if not chaves:
            return {}
        placeholders = ",".join("?" for _ in chaves)
        rows = conn.execute(
            f"SELECT * FROM respostas WHERE chave IN ({placeholders})", chaves
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM respostas").fetchall()
    return {r["chave"]: dict(r) for r in rows}


def list_respostas(
    conn: sqlite3.Connection, only_discordancias: bool = False
) -> list[dict[str, Any]]:
    if only_discordancias:
        rows = conn.execute(
            """
            SELECT r.*, d.nome AS destinatario_nome
            FROM respostas r
            LEFT JOIN destinatarios d ON d.id = r.destinatario_id
            WHERE r.resposta = 'nao_adotada'
              AND (r.codigo IN ('COL-01', 'COL-02', 'COL-03', 'COL-04') OR r.chave LIKE 'COL-0%')
            ORDER BY r.atualizado_em DESC
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT r.*, d.nome AS destinatario_nome
            FROM respostas r
            LEFT JOIN destinatarios d ON d.id = r.destinatario_id
            ORDER BY r.atualizado_em DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def export_respostas_csv(conn: sqlite3.Connection) -> str:
    """Exporta no formato exato de dados/sistema/respostas.csv."""
    rows = conn.execute(
        """
        SELECT chave, resposta, justificativa, data_resposta, evidencia, fonte
        FROM respostas
        ORDER BY data_resposta ASC, chave ASC
        """
    ).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        ["chave", "resposta", "justificativa", "data_resposta", "evidencia", "fonte"]
    )
    for r in rows:
        writer.writerow(
            [
                r["chave"],
                r["resposta"],
                r["justificativa"] or "",
                r["data_resposta"],
                r["evidencia"] or "",
                r["fonte"] or "portal_web",
            ]
        )
    return buf.getvalue()


def count_respostas_by_dest(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT destinatario_id, COUNT(*) AS n FROM respostas WHERE destinatario_id IS NOT NULL GROUP BY 1"
    ).fetchall()
    return {r["destinatario_id"]: r["n"] for r in rows}


# ---------------------------------------------------------------------------
# Cadastros de coleção / IPT
# ---------------------------------------------------------------------------

def create_cadastro_ipt(
    conn: sqlite3.Connection,
    tipo: str,
    nome_colecao: str,
    instituicao: str,
    url_ipt: str,
    nome_curador: str,
    email_curador: str,
    periodicidade: str = "mensal",
    observacoes: str = "",
) -> int:
    if periodicidade not in PERIODICIDADES_VALIDAS:
        periodicidade = "mensal"
    ts = now_iso()
    cur = conn.execute(
        """
        INSERT INTO cadastros_ipt (
            tipo, nome_colecao, instituicao, url_ipt, nome_curador, email_curador,
            periodicidade, observacoes, status, nota_admin, criado_em, atualizado_em
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pendente', '', ?, ?)
        """,
        (
            tipo,
            nome_colecao.strip(),
            instituicao.strip(),
            url_ipt.strip(),
            nome_curador.strip(),
            email_curador.strip(),
            periodicidade,
            observacoes.strip(),
            ts,
            ts,
        ),
    )
    return int(cur.lastrowid)


def list_cadastros_ipt(
    conn: sqlite3.Connection, status: str | None = None
) -> list[dict[str, Any]]:
    if status:
        rows = conn.execute(
            "SELECT * FROM cadastros_ipt WHERE status = ? ORDER BY criado_em DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM cadastros_ipt ORDER BY CASE status WHEN 'pendente' THEN 0 ELSE 1 END, criado_em DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def update_cadastro_ipt_status(
    conn: sqlite3.Connection, cadastro_id: int, status: str, nota_admin: str = ""
) -> None:
    if status not in ("pendente", "aprovado", "rejeitado"):
        raise ValueError(f"Status inválido: {status}")
    conn.execute(
        "UPDATE cadastros_ipt SET status = ?, nota_admin = ?, atualizado_em = ? WHERE id = ?",
        (status, nota_admin.strip(), now_iso(), cadastro_id),
    )


def export_cadastros_aprovados_csv(conn: sqlite3.Connection) -> str:
    rows = conn.execute(
        "SELECT * FROM cadastros_ipt WHERE status = 'aprovado' ORDER BY criado_em ASC"
    ).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "tipo",
            "nome_colecao",
            "instituicao",
            "url_ipt",
            "nome_curador",
            "email_curador",
            "periodicidade",
            "observacoes",
            "origem",
            "criado_em",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["tipo"],
                r["nome_colecao"],
                r["instituicao"],
                r["url_ipt"],
                r["nome_curador"],
                r["email_curador"],
                r["periodicidade"],
                r["observacoes"],
                "curador",
                r["criado_em"],
            ]
        )
    return buf.getvalue()


def export_periodicidades_csv(conn: sqlite3.Connection) -> str:
    rows = conn.execute(
        "SELECT id, nome, email, papel, periodicidade, atualizado_em FROM destinatarios ORDER BY id"
    ).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["id", "nome", "email", "papel", "periodicidade", "atualizado_em"])
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["nome"],
                r["email"] or "",
                r["papel"],
                r["periodicidade"],
                r["atualizado_em"],
            ]
        )
    return buf.getvalue()


def get_round_artifact_path(rodada_id: str, dest_id: str, kind: str) -> Path | None:
    """Retorna o caminho seguro de um .xlsx ou .html da pasta da rodada."""
    if "/" in rodada_id or "\\" in rodada_id or ".." in rodada_id:
        return None
    if "/" in dest_id or "\\" in dest_id or ".." in dest_id:
        return None
    base = (get_data_dir() / "rodadas" / rodada_id / "destinatarios" / dest_id).resolve()
    root = (get_data_dir() / "rodadas").resolve()
    try:
        base.relative_to(root)
    except ValueError:
        return None
    if not base.is_dir():
        return None
    suffix = ".xlsx" if kind == "xlsx" else ".html"
    matches = sorted(base.glob(f"*{suffix}"))
    return matches[0] if matches else None


# ---------------------------------------------------------------------------
# Metadados de coleções (EML / IPT / GBIF) e diretório de coordenadores CTFB
# ---------------------------------------------------------------------------

def upsert_colecoes_meta(
    conn: sqlite3.Connection,
    meta_by_tag: dict[str, dict[str, Any]],
) -> int:
    ts = now_iso()
    count = 0
    for raw_tag, meta in meta_by_tag.items():
        tag = (raw_tag or "").strip()
        if not tag or not isinstance(meta, dict):
            continue
        clean = dict(meta)
        clean["tag_ipt"] = tag
        conn.execute(
            """
            INSERT INTO colecoes_meta (tag_ipt, meta_json, atualizado_em)
            VALUES (?, ?, ?)
            ON CONFLICT(tag_ipt) DO UPDATE SET
                meta_json = excluded.meta_json,
                atualizado_em = excluded.atualizado_em
            """,
            (tag, json.dumps(clean, ensure_ascii=False), ts),
        )
        count += 1
    return count


def get_colecao_meta(conn: sqlite3.Connection, tag_ipt: str) -> dict[str, Any] | None:
    tag = (tag_ipt or "").strip()
    if not tag:
        return None
    row = conn.execute(
        "SELECT meta_json FROM colecoes_meta WHERE tag_ipt = ? OR lower(tag_ipt) = lower(?) LIMIT 1",
        (tag, tag),
    ).fetchone()
    if row:
        try:
            return json.loads(row["meta_json"])
        except json.JSONDecodeError:
            pass
    # Fallback: tenta encontrar curador com essa tag_ipt em destinatarios
    for drow in conn.execute("SELECT * FROM destinatarios WHERE papel = 'curador'").fetchall():
        d = _hydrate_dest(drow)
        if d and tag in (d.get("tags_ipt") or []):
            return {
                "tag_ipt": tag,
                "titulo": d.get("colecao") or tag,
                "curador": d.get("nome") or "",
                "email": d.get("email") or "",
            }
    return None


def replace_diretorio_coordenadores(
    conn: sqlite3.Connection,
    rows: list[tuple[str, str, str, str]],
) -> int:
    conn.execute("DELETE FROM diretorio_coordenadores")
    count = 0
    for email, nome, taxa, inst in rows:
        em = (email or "").strip().lower()
        nm = (nome or "").strip()
        if not em or not nm:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO diretorio_coordenadores (email, nome, taxa, instituicao)
            VALUES (?, ?, ?, ?)
            """,
            (em, nm, (taxa or "").strip(), (inst or "").strip()),
        )
        count += 1
    return count


def search_coordenadores_ctfb(
    conn: sqlite3.Connection,
    query: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Busca coordenadores CTFB por e-mail ou nome (em destinatarios + diretorio_coordenadores)."""
    q = (query or "").strip().lower()
    if len(q) < 2:
        return []
    like = f"%{q}%"
    by_email: dict[str, dict[str, Any]] = {}

    for r in conn.execute(
        """
        SELECT nome, email, taxa_json, colecao
        FROM destinatarios
        WHERE papel = 'coordenador_ctfb'
          AND (lower(coalesce(email, '')) LIKE ? OR lower(nome) LIKE ? OR lower(coalesce(taxa_json, '')) LIKE ?)
        ORDER BY nome
        LIMIT ?
        """,
        (like, like, like, limit),
    ).fetchall():
        em = (r["email"] or "").strip()
        key = em.lower() or r["nome"].lower()
        taxa_list = json.loads(r["taxa_json"] or "[]")
        by_email[key] = {
            "nome": r["nome"],
            "email": em,
            "taxa": ", ".join(taxa_list),
            "instituicao": "",
            "origem": "CTFB",
        }

    for r in conn.execute(
        """
        SELECT email, nome, taxa, instituicao
        FROM diretorio_coordenadores
        WHERE lower(email) LIKE ? OR lower(nome) LIKE ? OR lower(taxa) LIKE ?
        ORDER BY nome
        LIMIT ?
        """,
        (like, like, like, limit),
    ).fetchall():
        em = (r["email"] or "").strip()
        key = em.lower()
        if key not in by_email:
            by_email[key] = {
                "nome": r["nome"],
                "email": em,
                "taxa": r["taxa"] or "",
                "instituicao": r["instituicao"] or "",
                "origem": "CTFB",
            }
        else:
            if not by_email[key]["taxa"] and r["taxa"]:
                by_email[key]["taxa"] = r["taxa"]
            if not by_email[key]["instituicao"] and r["instituicao"]:
                by_email[key]["instituicao"] = r["instituicao"]

    return list(by_email.values())[:limit]
