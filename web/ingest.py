"""Importação de pacotes de rodada (arquivos locais ou .zip/.tar.gz)."""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import sqlite3
import tarfile
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

from web.config import get_data_dir, get_rounds_dir
from web.db import (
    RESPOSTAS_VALIDAS,
    replace_diretorio_coordenadores,
    replace_hierarquia_extra,
    upsert_colecoes_meta,
    upsert_destinatario,
    upsert_resposta,
    upsert_rodada,
)


def slug(text: str) -> str:
    """Espelha slug() de R/recomendacoes.R."""
    norm = unicodedata.normalize("NFKD", text or "")
    ascii_str = norm.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_str).strip("_")


def split_taxa(raw: str | None) -> list[str]:
    if not raw:
        return []
    parts = [p.strip() for p in re.split(r"[,;]", raw) if p.strip()]
    seen: list[str] = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return seen


def parse_destinatarios_csv(csv_text: str) -> dict[str, dict[str, Any]]:
    """Agrupa destinatarios.csv em pessoas-papel (<slug>_curador / <slug>_ctfb),
    espelhando pessoas_papel() de R/recomendacoes.R."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows = list(reader)

    # Mapeia técnicos em cópia por tag_ipt
    copias_por_tag: dict[str, list[str]] = {}
    for row in rows:
        if (row.get("papel") or "").strip() == "tecnico_copia":
            email = (row.get("email") or "").strip()
            tag = (row.get("tag_ipt") or "").strip()
            if email and tag:
                copias_por_tag.setdefault(tag, [])
                if email not in copias_por_tag[tag]:
                    copias_por_tag[tag].append(email)

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        papel = (row.get("papel") or "").strip()
        nome = (row.get("nome") or "").strip()
        tag = (row.get("tag_ipt") or "").strip()
        taxa = split_taxa(row.get("taxa"))
        if not nome:
            continue
        if papel == "curador" and not tag:
            continue
        if papel == "coordenador_ctfb" and not taxa:
            continue
        if papel not in ("curador", "coordenador_ctfb"):
            continue

        suffix = "curador" if papel == "curador" else "ctfb"
        dest_id = f"{slug(nome)}_{suffix}"
        entry = grouped.setdefault(
            dest_id,
            {
                "id": dest_id,
                "nome": nome,
                "email": None,
                "cc": [],
                "papel": papel,
                "colecoes": [],
                "tags_ipt": [],
                "taxa": [],
                "periodicidade": "a_definir",
                "ultimo_relatorio": None,
            },
        )
        email = (row.get("email") or "").strip()
        if email and not entry["email"]:
            entry["email"] = email
        col = (row.get("colecao") or "").strip()
        if col and col not in entry["colecoes"]:
            entry["colecoes"].append(col)
        if tag and tag not in entry["tags_ipt"]:
            entry["tags_ipt"].append(tag)
            for cc_email in copias_por_tag.get(tag, []):
                if cc_email not in entry["cc"]:
                    entry["cc"].append(cc_email)
        for t in taxa:
            if t not in entry["taxa"]:
                entry["taxa"].append(t)
        per = (row.get("periodicidade") or "").strip()
        if per and entry["periodicidade"] == "a_definir":
            entry["periodicidade"] = per
        ult = (row.get("ultimo_relatorio") or "").strip()
        if ult and not entry["ultimo_relatorio"]:
            entry["ultimo_relatorio"] = ult

    return grouped


def parse_hierarquia_extra_csv(csv_text: str) -> list[tuple[str, str, str]]:
    reader = csv.DictReader(io.StringIO(csv_text))
    out: list[tuple[str, str, str]] = []
    for row in reader:
        tax = (row.get("taxon") or "").strip()
        sup = (row.get("superior") or "").strip()
        fonte = (row.get("fonte") or "").strip()
        if tax and sup:
            out.append((tax, sup, fonte))
    return out


def safe_extract_archive(archive_path: Path, target_dir: Path) -> None:
    """Extrai .zip ou .tar.gz validando contra path traversal."""
    target_dir.mkdir(parents=True, exist_ok=True)
    root = target_dir.resolve()

    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                dest = (root / member.filename).resolve()
                dest.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    elif tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, "r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                dest = (root / member.name).resolve()
                dest.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is not None:
                    with src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)
    else:
        raise ValueError("Formato de pacote não suportado (use .zip ou .tar.gz).")


def ingest_round_directory(
    conn: sqlite3.Connection,
    rodada_id: str,
    round_dir: Path,
    ativar: bool = True,
) -> dict[str, Any]:
    """Registra uma pasta já extraída em PORTAL_DATA_DIR/rodadas/<rodada_id>."""
    if not re.fullmatch(r"[0-9A-Za-z._-]+", rodada_id):
        raise ValueError("Identificador de rodada inválido (use ex.: 2026-12).")

    parquet_candidates = sorted(round_dir.glob("*.parquet"))
    if not parquet_candidates:
        raise ValueError("O pacote da rodada precisa conter um arquivo .parquet de recomendações.")
    parquet_file = round_dir / "recs.parquet"
    if not parquet_file.exists():
        parquet_file = parquet_candidates[0]

    rel_parquet = str(parquet_file.resolve().relative_to(get_data_dir().resolve()))

    # Lê resumos individuais se houver pasta destinatarios/
    dest_dir = round_dir / "destinatarios"
    resumos_por_id: dict[str, dict[str, Any]] = {}
    ctfb_versao: str | None = None
    data_snapshot: str | None = None
    if dest_dir.is_dir():
        for sub in sorted(dest_dir.iterdir()):
            if not sub.is_dir():
                continue
            resumo_file = sub / "resumo.json"
            if resumo_file.exists():
                try:
                    data = json.loads(resumo_file.read_text(encoding="utf-8"))
                    resumos_por_id[sub.name] = data
                    if not ctfb_versao and data.get("ctfb_versao"):
                        ctfb_versao = str(data["ctfb_versao"])
                    if not data_snapshot and data.get("data_snapshot"):
                        data_snapshot = str(data["data_snapshot"])
                except json.JSONDecodeError:
                    pass

    # Carrega hierarquia_extra.csv se presente
    hier_file = round_dir / "hierarquia_extra.csv"
    n_hier = 0
    if hier_file.exists():
        hier_rows = parse_hierarquia_extra_csv(hier_file.read_text(encoding="utf-8"))
        if hier_rows:
            replace_hierarquia_extra(conn, hier_rows)
            n_hier = len(hier_rows)

    # Carrega destinatarios.csv (e/ou resumos individuais)
    dest_csv = round_dir / "destinatarios.csv"
    grouped: dict[str, dict[str, Any]] = {}
    if dest_csv.exists():
        grouped = parse_destinatarios_csv(dest_csv.read_text(encoding="utf-8"))

    # Acrescenta eventuais destinatários presentes apenas em resumo.json
    for did, res in resumos_por_id.items():
        if did not in grouped:
            grouped[did] = {
                "id": did,
                "nome": res.get("nome") or did,
                "email": res.get("email"),
                "cc": res.get("cc") or [],
                "papel": res.get("papel") or ("coordenador_ctfb" if did.endswith("_ctfb") else "curador"),
                "colecoes": [res["colecao"]] if res.get("colecao") else [],
                "tags_ipt": res.get("tags_ipt") or [],
                "taxa": res.get("taxa") or [],
                "periodicidade": "a_definir",
                "ultimo_relatorio": None,
            }

    for did, info in grouped.items():
        res = resumos_por_id.get(did)
        upsert_destinatario(
            conn,
            dest_id=did,
            nome=info["nome"],
            papel=info["papel"],
            email=info["email"],
            cc="; ".join(info["cc"]) if info["cc"] else None,
            colecao="; ".join(info["colecoes"]) if info["colecoes"] else None,
            tags_ipt=info["tags_ipt"],
            taxa=info["taxa"],
            periodicidade=info["periodicidade"],
            ultimo_relatorio=info["ultimo_relatorio"],
            resumo=res,
            rodada_atual=rodada_id,
            preserve_periodicidade=True,
        )

    # Carrega metadados de coleções (colecoes_meta.json + fallback de destinatarios.csv)
    meta_map: dict[str, dict[str, Any]] = {}
    if dest_csv.exists():
        for row in csv.DictReader(io.StringIO(dest_csv.read_text(encoding="utf-8"))):
            tag = (row.get("tag_ipt") or "").strip()
            if not tag:
                continue
            cur_meta = meta_map.setdefault(tag, {"tag_ipt": tag})
            if not cur_meta.get("titulo") and (row.get("colecao") or "").strip():
                cur_meta["titulo"] = row["colecao"].strip()
            if (row.get("papel") or "").strip() == "curador":
                if not cur_meta.get("curador") and (row.get("nome") or "").strip():
                    cur_meta["curador"] = row["nome"].strip()
                if not cur_meta.get("email") and (row.get("email") or "").strip():
                    cur_meta["email"] = row["email"].strip()
            gkey = (row.get("gbif_key") or "").strip()
            if gkey and not cur_meta.get("url_gbif"):
                cur_meta["url_gbif"] = f"https://www.gbif.org/dataset/{gkey}"

    meta_file = round_dir / "colecoes_meta.json"
    if meta_file.exists():
        try:
            raw_meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(raw_meta, dict):
                for tag, m in raw_meta.items():
                    if isinstance(m, dict):
                        merged = dict(meta_map.get(tag, {}))
                        for k, v in m.items():
                            if v not in (None, ""):
                                merged[k] = v
                        meta_map[tag] = merged
        except json.JSONDecodeError:
            pass
    n_colecoes_meta = upsert_colecoes_meta(conn, meta_map) if meta_map else 0

    # Carrega diretório opcional de coordenadores CTFB (coordenadores_ctfb.csv)
    dir_csv = round_dir / "coordenadores_ctfb.csv"
    n_dir_coord = 0
    if dir_csv.exists():
        dir_rows: list[tuple[str, str, str, str]] = []
        for row in csv.DictReader(io.StringIO(dir_csv.read_text(encoding="utf-8"))):
            dir_rows.append(
                (
                    row.get("email") or "",
                    row.get("nome") or "",
                    row.get("taxa") or row.get("grupo") or "",
                    row.get("instituicao") or "",
                )
            )
        if dir_rows:
            n_dir_coord = replace_diretorio_coordenadores(conn, dir_rows)

    # Importa respostas.csv de base apenas para chaves ainda sem resposta no portal
    resp_csv = round_dir / "respostas.csv"
    n_resp_imp = 0
    if resp_csv.exists():
        existing = {
            r["chave"]
            for r in conn.execute("SELECT chave FROM respostas").fetchall()
        }
        reader = csv.DictReader(io.StringIO(resp_csv.read_text(encoding="utf-8")))
        for row in reader:
            chave = (row.get("chave") or "").strip()
            resp_val = (row.get("resposta") or "").strip()
            if not chave or resp_val not in RESPOSTAS_VALIDAS or chave in existing:
                continue
            upsert_resposta(
                conn,
                chave=chave,
                resposta=resp_val,
                justificativa=row.get("justificativa") or "",
                evidencia=row.get("evidencia") or "",
                fonte=row.get("fonte") or "importacao_rodada",
                data_resposta=(row.get("data_resposta") or "").strip() or None,
            )
            n_resp_imp += 1

    upsert_rodada(
        conn,
        rodada_id=rodada_id,
        parquet_relpath=rel_parquet,
        ctfb_versao=ctfb_versao,
        data_snapshot=data_snapshot,
        ativar=ativar,
    )

    return {
        "rodada_id": rodada_id,
        "ctfb_versao": ctfb_versao,
        "data_snapshot": data_snapshot,
        "n_destinatarios": len(grouped),
        "n_resumos": len(resumos_por_id),
        "n_hierarquia": n_hier,
        "n_colecoes_meta": n_colecoes_meta,
        "n_dir_coordenadores": n_dir_coord,
        "n_respostas_importadas": n_resp_imp,
    }


def ingest_round_archive(
    conn: sqlite3.Connection,
    rodada_id: str,
    archive_path: Path,
    ativar: bool = True,
) -> dict[str, Any]:
    target = get_rounds_dir() / rodada_id
    if target.exists():
        shutil.rmtree(target)
    safe_extract_archive(archive_path, target)
    return ingest_round_directory(conn, rodada_id, target, ativar=ativar)
