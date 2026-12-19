#!/usr/bin/env python3
"""Sincroniza rodadas locais (R/targets) com o portal web (local ou Railway).

Subcomandos:
  pack <AAAA-MM>        Gera pacote .tar.gz com recs.parquet, metadados e relatórios.
  load-local <AAAA-MM>  Carrega a rodada direto no diretório local (.portal_data/).
  push <AAAA-MM>        Empacota e envia a rodada para o portal remoto (Railway).
  pull                  Baixa respostas.csv (mescla em dados/sistema/respostas.csv),
                        cadastros aprovados e periodicidades do portal remoto.

Variáveis de ambiente opcionais para push/pull:
  PORTAL_URL    URL base do portal (ex.: https://meu-portal.up.railway.app)
  PORTAL_TOKEN  Token Bearer administrativo (ADMIN_API_TOKEN ou ADMIN_PASSWORD)
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR))


def _ensure_parquet(rodada_id: str, work_dir: Path) -> Path:
    """Obtém recs.parquet atualizado a partir de recs_AAAA-MM.rds ou .parquet."""
    hist_dir = REPO_DIR / "dados" / "sistema" / "historico"
    rds_path = hist_dir / f"recs_{rodada_id}.rds"
    pq_path = hist_dir / f"recs_{rodada_id}.parquet"
    out_pq = work_dir / "recs.parquet"

    use_rds = rds_path.exists() and (
        not pq_path.exists() or rds_path.stat().st_mtime > pq_path.stat().st_mtime
    )
    if use_rds:
        rscript = shutil.which("Rscript")
        if rscript:
            print(f"Convertendo {rds_path.name} -> recs.parquet via Rscript...")
            cmd = [
                rscript,
                "-e",
                (
                    "args <- commandArgs(TRUE); "
                    "d <- readRDS(args[1]); "
                    "arrow::write_parquet(d, args[2])"
                ),
                str(rds_path),
                str(out_pq),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0 and out_pq.exists():
                return out_pq
            print(
                f"Aviso: falha ao converter .rds ({res.stderr.strip()}); "
                "usando .parquet existente se disponível.",
                file=sys.stderr,
            )

    if pq_path.exists():
        shutil.copy2(pq_path, out_pq)
        return out_pq

    raise FileNotFoundError(
        f"Nenhum arquivo recs_{rodada_id}.rds ou recs_{rodada_id}.parquet encontrado em {hist_dir}"
    )


def build_round_archive(
    rodada_id: str,
    out_archive: Path,
    incluir_artefatos: bool = False,
    enriquecer: bool = True,
    buscar_eml: bool = True,
) -> Path:
    """Empacota a rodada de forma enxuta (~30 MB mesmo para 1.000+ destinatários).

    Por padrão inclui recs.parquet enriquecido (familia, genero, numeros_catalogo),
    vouchers.parquet, colecoes_meta.json, CSVs de sistema e os resumo.json (~1 KB cada),
    já que o portal gera .xlsx e relatório HTML/PDF sob demanda. Passe
    incluir_artefatos=True apenas se quiser anexar .xlsx e .html pré-gerados.
    """
    sis_dir = REPO_DIR / "dados" / "sistema"
    dest_out_dir = REPO_DIR / "output" / "destinatarios" / rodada_id
    allowed_suffixes = (".json", ".xlsx", ".html") if incluir_artefatos else (".json",)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        out_pq = _ensure_parquet(rodada_id, stage)

        if enriquecer:
            try:
                from web.enriquecer_rodada import (
                    build_colecoes_meta,
                    enrich_recs_and_build_vouchers,
                )

                print("Enriquecendo recs.parquet (família, números de catálogo) e extraindo vouchers...")
                vinfo = enrich_recs_and_build_vouchers(
                    REPO_DIR, out_pq, stage / "vouchers.parquet"
                )
                print(
                    f"  vouchers.parquet: {vinfo['n_vouchers']:,} espécimes "
                    f"({vinfo['n_chaves_com_catalogo']:,} itens CTFB com nº de catálogo)."
                )
                print("Montando metadados das coleções (colecoes_meta.json)...")
                meta = build_colecoes_meta(
                    REPO_DIR, out_pq, stage / "colecoes_meta.json", buscar_eml=buscar_eml
                )
                print(f"  colecoes_meta.json: {len(meta)} coleções documentadas.")
            except Exception as exc:
                print(f"Aviso: enriquecimento opcional falhou ({exc}); seguindo com pacote base.", file=sys.stderr)

        for fname in (
            "destinatarios.csv",
            "hierarquia_extra.csv",
            "respostas.csv",
            "coordenadores_ctfb.csv",
        ):
            src = sis_dir / fname
            if src.exists():
                shutil.copy2(src, stage / fname)

        if dest_out_dir.is_dir():
            dest_stage = stage / "destinatarios"
            dest_stage.mkdir()
            for sub in sorted(dest_out_dir.iterdir()):
                if not sub.is_dir() or sub.name.startswith("_"):
                    continue
                target_sub = dest_stage / sub.name
                target_sub.mkdir()
                for item in sub.iterdir():
                    if item.is_file() and item.suffix in allowed_suffixes:
                        shutil.copy2(item, target_sub / item.name)

        out_archive.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(out_archive, "w:gz") as tf:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    tf.add(p, arcname=str(p.relative_to(stage)))
    return out_archive


def cmd_pack(args: argparse.Namespace) -> None:
    out = Path(args.output or (REPO_DIR / "output" / f"portal_rodada_{args.rodada}.tar.gz"))
    build_round_archive(args.rodada, out, incluir_artefatos=args.incluir_artefatos)
    size_mb = out.stat().st_size / (1024 * 1024)
    print(f"Pacote gerado: {out} ({size_mb:.1f} MB)")


def cmd_load_local(args: argparse.Namespace) -> None:
    from web.db import get_conn, init_db
    from web.ingest import ingest_round_archive

    init_db()
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / f"rodada_{args.rodada}.tar.gz"
        build_round_archive(args.rodada, archive, incluir_artefatos=args.incluir_artefatos)
        with get_conn() as conn:
            info = ingest_round_archive(conn, args.rodada, archive, ativar=True)
    print(
        f"Rodada {info['rodada_id']} carregada localmente: "
        f"{info['n_destinatarios']} destinatários, {info['n_resumos']} resumos, "
        f"CTFB {info['ctfb_versao'] or '—'}."
    )


def _resolve_remote(args: argparse.Namespace) -> tuple[str, str]:
    url = (args.url or os.environ.get("PORTAL_URL", "")).rstrip("/")
    token = (args.token or os.environ.get("PORTAL_TOKEN", "")).strip()
    if not url or not token:
        raise SystemExit(
            "Informe --url e --token (ou defina PORTAL_URL e PORTAL_TOKEN no ambiente)."
        )
    return url, token


def cmd_push(args: argparse.Namespace) -> None:
    import httpx

    url, token = _resolve_remote(args)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / f"rodada_{args.rodada}.tar.gz"
        build_round_archive(args.rodada, archive, incluir_artefatos=args.incluir_artefatos)
        size_mb = archive.stat().st_size / (1024 * 1024)
        print(f"Enviando {archive.name} ({size_mb:.1f} MB) para {url}...")
        with open(archive, "rb") as fh:
            resp = httpx.post(
                f"{url}/api/sync/rodada/{args.rodada}",
                headers={"Authorization": f"Bearer {token}"},
                files={"pacote": (archive.name, fh, "application/gzip")},
                timeout=300.0,
            )
    if resp.status_code >= 300:
        raise SystemExit(f"Erro {resp.status_code}: {resp.text}")
    print("Rodada publicada com sucesso:", resp.json())


def _merge_respostas_csv(local_path: Path, remote_csv: str) -> int:
    cols = ["chave", "resposta", "justificativa", "data_resposta", "evidencia", "fonte"]
    seen: dict[tuple[str, str, str], dict[str, str]] = {}

    def ingest_text(text: str) -> None:
        for row in csv.DictReader(io.StringIO(text)):
            chave = (row.get("chave") or "").strip()
            resp = (row.get("resposta") or "").strip()
            just = (row.get("justificativa") or "").strip()
            if not chave or not resp:
                continue
            seen[(chave, resp, just)] = {c: (row.get(c) or "").strip() for c in cols}

    before = 0
    if local_path.exists():
        ingest_text(local_path.read_text(encoding="utf-8"))
        before = len(seen)
    ingest_text(remote_csv)

    local_path.parent.mkdir(parents=True, exist_ok=True)
    with open(local_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for row in sorted(seen.values(), key=lambda r: (r["data_resposta"], r["chave"])):
            w.writerow(row)
    return len(seen) - before


def cmd_pull(args: argparse.Namespace) -> None:
    import httpx

    url, token = _resolve_remote(args)
    headers = {"Authorization": f"Bearer {token}"}
    sis_dir = REPO_DIR / "dados" / "sistema"

    r_resp = httpx.get(f"{url}/api/sync/respostas.csv", headers=headers, timeout=60.0)
    r_resp.raise_for_status()
    novas = _merge_respostas_csv(sis_dir / "respostas.csv", r_resp.text)
    print(f"respostas.csv atualizado (+{novas} novas respostas).")

    r_cad = httpx.get(f"{url}/api/sync/cadastros_aprovados.csv", headers=headers, timeout=60.0)
    r_cad.raise_for_status()
    cad_path = sis_dir / "cadastros_ipt_aprovados.csv"
    cad_path.write_text(r_cad.text, encoding="utf-8")
    n_cad = max(0, len(r_cad.text.strip().splitlines()) - 1)
    print(f"cadastros_ipt_aprovados.csv salvo ({n_cad} registros aprovados).")

    r_per = httpx.get(f"{url}/api/sync/periodicidades.csv", headers=headers, timeout=60.0)
    r_per.raise_for_status()
    per_path = sis_dir / "periodicidades_portal.csv"
    per_path.write_text(r_per.text, encoding="utf-8")
    print(f"periodicidades_portal.csv salvo em {per_path}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sincronização do portal Coleções <-> CTFB")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pack = sub.add_parser("pack", help="Empacota uma rodada local em .tar.gz")
    p_pack.add_argument("rodada", help="Identificador da rodada (ex.: 2026-12)")
    p_pack.add_argument("-o", "--output", help="Caminho do arquivo .tar.gz de saída")
    p_pack.add_argument(
        "--incluir-artefatos",
        action="store_true",
        help="Inclui também .xlsx e .html pré-gerados (não necessário; portal gera sob demanda)",
    )
    p_pack.set_defaults(func=cmd_pack)

    p_load = sub.add_parser("load-local", help="Carrega rodada local em .portal_data/")
    p_load.add_argument("rodada", help="Identificador da rodada (ex.: 2026-12)")
    p_load.add_argument("--incluir-artefatos", action="store_true")
    p_load.set_defaults(func=cmd_load_local)

    p_push = sub.add_parser("push", help="Envia rodada local para o portal no Railway")
    p_push.add_argument("rodada", help="Identificador da rodada (ex.: 2026-12)")
    p_push.add_argument("--url", help="URL base do portal (ou env PORTAL_URL)")
    p_push.add_argument("--token", help="Token admin Bearer (ou env PORTAL_TOKEN)")
    p_push.add_argument("--incluir-artefatos", action="store_true")
    p_push.set_defaults(func=cmd_push)

    p_pull = sub.add_parser("pull", help="Baixa respostas e cadastros aprovados do portal")
    p_pull.add_argument("--url", help="URL base do portal (ou env PORTAL_URL)")
    p_pull.add_argument("--token", help="Token admin Bearer (ou env PORTAL_TOKEN)")
    p_pull.set_defaults(func=cmd_pull)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
