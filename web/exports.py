"""Geração sob demanda de planilhas (.xlsx) e relatórios imprimíveis (.html).

Elimina a necessidade de armazenar centenas de arquivos pré-gerados no Volume do
Railway: tudo é montado em streaming direto do recs.parquet (DuckDB) + respostas
atuais do SQLite, suportando com folga até coleções com 85 mil+ recomendações.
"""

from __future__ import annotations

import io
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import duckdb
from openpyxl import Workbook

from web.recs import (
    CONFIANCA_ROTULOS,
    ROTULOS_CODIGO,
    SO_PLANILHA,
    _dest_scope_sql,
    _estado_dest_expr,
    _normalized_select,
    _parquet_columns,
    query_dest_summary,
    resolve_dest_taxon,
)

COLS_PLANILHA: list[str] = [
    "chave",
    "codigo",
    "confianca",
    "estado_dest",
    "primeira_vez",
    "resolvida_em",
    "occurrenceID",
    "catalogNumber",
    "nome_publicado",
    "nome_ctfb",
    "taxon",
    "classe",
    "ordem",
    "familia",
    "uf",
    "lat",
    "lon",
    "n_registros",
    "n_colecoes",
    "n_instituicoes",
    "n_localidades",
    "n_especies",
    "colecoes",
    "numeros_catalogo",
    "exemplos",
    "detalhe",
    "atualidade",
    "gbif_issues",
    "gbif_outros_conjuntos",
    "gbif_outros_registros",
    "gbif_backbone",
    "link_gbif",
    "resposta",
    "justificativa",
]


def _safe_sheet_title(raw: str, used: set[str]) -> str:
    cleaned = "".join(ch if ch not in r"[]:*?/\\" else "-" for ch in raw).strip()
    base = (cleaned or "Aba")[:31]
    title = base
    i = 2
    while title in used:
        suffix = f"_{i}"
        title = f"{base[:31 - len(suffix)]}{suffix}"
        i += 1
    used.add(title)
    return title


def _row_to_export_dict(
    col_names: list[str],
    values: tuple[Any, ...],
    respostas_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    d = dict(zip(col_names, values))
    gbif_id = d.get("gbif_id")
    d["link_gbif"] = f"https://www.gbif.org/occurrence/{gbif_id}" if gbif_id else None
    resp = respostas_map.get(d["chave"])
    if resp:
        d["resposta"] = resp.get("resposta") or ""
        d["justificativa"] = resp.get("justificativa") or ""
    else:
        d["resposta"] = ""
        d["justificativa"] = ""
    return d


def _active_columns(rows: list[dict[str, Any]], include_prio: bool = False) -> list[str]:
    candidates = (["prioridade"] if include_prio else []) + COLS_PLANILHA
    keep: list[str] = []
    for col in candidates:
        if col in ("resposta", "justificativa"):
            keep.append(col)
            continue
        if any(r.get(col) not in (None, "") for r in rows):
            keep.append(col)
    return keep


def _header_name(col: str) -> str:
    return "estado" if col == "estado_dest" else col


def _titulo_dest(
    dest: dict[str, Any],
    rodada: dict[str, Any] | None,
    taxon: str = "",
    *,
    is_subtaxon: bool = False,
) -> str:
    eh_ctfb = dest.get("papel") == "coordenador_ctfb"
    taxon_sel = taxon.strip() if is_subtaxon else resolve_dest_taxon(dest, taxon)
    if eh_ctfb:
        rotulo_dest = f"CTFB: {taxon_sel}" if taxon_sel else f"CTFB: {', '.join(dest.get('taxa') or [])}"
    else:
        base_col = dest.get("colecao") or ", ".join(dest.get("tags_ipt") or [])
        rotulo_dest = f"{base_col} · táxon: {taxon_sel}" if taxon_sel else base_col
    rodada_id = rodada["id"] if rodada else "atual"
    return f"Recomendações coleções ↔ CTFB, {rodada_id}, para {dest['nome']} ({rotulo_dest})"


def build_xlsx_bytes(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    respostas_map: dict[str, dict[str, Any]],
    rodada: dict[str, Any] | None,
    max_prioritarias: int = 300,
    taxon: str = "",
    *,
    is_subtaxon: bool = False,
) -> bytes:
    """Gera a planilha .xlsx completa sob demanda em modo streaming (write_only)."""
    wb = Workbook(write_only=True)
    used_titles: set[str] = set()
    taxon_sel = taxon.strip() if is_subtaxon else resolve_dest_taxon(dest, taxon)
    titulo = _titulo_dest(dest, rodada, taxon=taxon_sel, is_subtaxon=is_subtaxon)

    ws_res = wb.create_sheet(_safe_sheet_title("Resumo", used_titles))
    ws_res.append([titulo])
    ws_res.append(
        [
            "Estas são sugestões, não exigências: a sua opinião taxonômica pode ser diferente, e isso é legítimo."
        ]
    )
    ws_res.append(
        [
            "Se quiser, preencha as colunas 'resposta' (adotada, nao_adotada, ja_corrigida_base_interna, a_verificar) e 'justificativa'. Não responder também está tudo bem."
        ]
    )
    ws_res.append(
        [
            "Itens marcados nao_adotada deixam de ser reenviados, a menos que a evidência mude."
        ]
    )
    ws_res.append([])

    if not parquet_path.exists():
        ws_res.append(["Nenhuma recomendação disponível nesta rodada."])
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(
            dest, hierarquia_extra, taxon_filtro=taxon_sel, is_subtaxon=is_subtaxon
        )
        est_expr, est_params = _estado_dest_expr(dest)

        # Materializa apenas o subconjunto deste destinatário uma única vez (evita re-escanear o Parquet a cada aba)
        con.execute(
            f"""
            CREATE TEMP TABLE scoped AS
            SELECT * FROM (
                SELECT {norm_sel} FROM read_parquet(?)
            ) AS raw_norm
            WHERE {where_sql}
            """,
            [str(parquet_path), *where_params],
        )
        con.execute(
            f"CREATE TEMP TABLE scoped_dest AS SELECT *, {est_expr} AS estado_dest FROM scoped",
            est_params,
        )

        # Completa numeros_catalogo para registros de coleção (destino: catalogNumber) e via vouchers.parquet para CTFB
        con.execute(
            """
            UPDATE scoped_dest
            SET numeros_catalogo = destino || ': ' || trim(catalogNumber)
            WHERE tipo_destino = 'colecao'
              AND trim(coalesce(numeros_catalogo, '')) = ''
              AND trim(coalesce(catalogNumber, '')) != ''
            """
        )
        v_path = parquet_path.parent / "vouchers.parquet"
        if v_path.exists():
            con.execute(
                """
                WITH v_col AS (
                    SELECT chave,
                           colecao,
                           string_agg(DISTINCT coalesce(nullif(trim(catalogNumber), ''), trim(occurrenceID)), ', ') AS cats
                    FROM read_parquet(?)
                    WHERE trim(coalesce(catalogNumber, '')) != '' OR trim(coalesce(occurrenceID, '')) != ''
                    GROUP BY chave, colecao
                ),
                v_agg AS (
                    SELECT chave, string_agg(colecao || ': ' || cats, '; ' ORDER BY colecao) AS nc
                    FROM v_col
                    GROUP BY chave
                )
                UPDATE scoped_dest
                SET numeros_catalogo = v_agg.nc
                FROM v_agg
                WHERE scoped_dest.chave = v_agg.chave
                  AND trim(coalesce(scoped_dest.numeros_catalogo, '')) = ''
                """,
                [str(v_path)],
            )

        # 1) Resumo por código e estado
        res_rows = con.execute(
            "SELECT codigo, estado_dest, COUNT(*) FROM scoped_dest GROUP BY 1, 2 ORDER BY 1, 2"
        ).fetchall()

        if not res_rows:
            ws_res.append(["Nenhuma recomendação nesta rodada."])
            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue()

        estados_ord: list[str] = []
        counts_by_cod: dict[str, Counter[str]] = defaultdict(Counter)
        total_abertas_texto = 0
        for cod, est, cnt in res_rows:
            c = int(cnt)
            counts_by_cod[cod][est] += c
            if est not in estados_ord:
                estados_ord.append(est)
            if est != "resolvida" and cod not in SO_PLANILHA:
                total_abertas_texto += c

        ws_res.append(["codigo", "recomendacao", *estados_ord])
        for cod in sorted(counts_by_cod):
            ws_res.append(
                [
                    cod,
                    ROTULOS_CODIGO.get(cod, cod),
                    *[counts_by_cod[cod].get(est, 0) for est in estados_ord],
                ]
            )

        # 2) Aba Prioritárias (se houver mais itens abertos que o limite)
        if total_abertas_texto > max_prioritarias:
            cur_p = con.execute(
                """
                WITH open_recs AS (
                    SELECT *,
                        CASE confianca
                            WHEN 'alta' THEN 1
                            WHEN 'media' THEN 2
                            WHEN 'baixa' THEN 3
                            WHEN 'informativa' THEN 4
                            ELSE 5
                        END AS _conf_ord,
                        CASE estado_dest
                            WHEN 'nova' THEN 1
                            WHEN 'reaberta' THEN 2
                            WHEN 'persistente' THEN 3
                            ELSE 4
                        END AS _est_ord
                    FROM scoped_dest
                    WHERE estado_dest != 'resolvida' AND codigo NOT IN ('COL-09', 'COL-10')
                ),
                ranked AS (
                    SELECT *,
                        ROW_NUMBER() OVER (PARTITION BY _conf_ord, codigo ORDER BY _est_ord, chave) AS _k
                    FROM open_recs
                )
                SELECT * FROM ranked ORDER BY _conf_ord, _k, codigo LIMIT ?
                """,
                [int(max_prioritarias)],
            )
            p_names = [d[0] for d in cur_p.description]
            prio_dicts = []
            for idx, raw in enumerate(cur_p.fetchall(), start=1):
                item = _row_to_export_dict(p_names, raw, respostas_map)
                item["prioridade"] = idx
                prio_dicts.append(item)

            if prio_dicts:
                p_cols = _active_columns(prio_dicts, include_prio=True)
                ws_p = wb.create_sheet(_safe_sheet_title("Prioritarias", used_titles))
                ws_p.append(
                    [
                        f"As {len(prio_dicts)} sugestões mais importantes desta rodada (lista completa nas abas por código)."
                    ]
                )
                ws_p.append([])
                ws_p.append([_header_name(c) for c in p_cols])
                for item in prio_dicts:
                    ws_p.append([item.get(c) for c in p_cols])

        # 3) Uma aba por código (streaming por chunks de 5.000 linhas para baixo uso de RAM)
        for cod in sorted(counts_by_cod):
            ws_cod = wb.create_sheet(
                _safe_sheet_title(f"{cod} {ROTULOS_CODIGO.get(cod, '')}", used_titles)
            )
            cur = con.execute(
                """
                SELECT * FROM scoped_dest
                WHERE codigo = ?
                ORDER BY CASE confianca WHEN 'alta' THEN 1 WHEN 'media' THEN 2 WHEN 'baixa' THEN 3 ELSE 4 END,
                         chave
                """,
                [cod],
            )
            c_names = [d[0] for d in cur.description]

            # Usa primeiro lote para decidir quais colunas têm dados nesta aba
            first_batch = cur.fetchmany(5000)
            if not first_batch:
                continue
            first_dicts = [_row_to_export_dict(c_names, r, respostas_map) for r in first_batch]
            cols_cod = _active_columns(first_dicts, include_prio=False)
            ws_cod.append([_header_name(c) for c in cols_cod])
            for item in first_dicts:
                ws_cod.append([item.get(c) for c in cols_cod])

            while True:
                batch = cur.fetchmany(5000)
                if not batch:
                    break
                for r in batch:
                    item = _row_to_export_dict(c_names, r, respostas_map)
                    ws_cod.append([item.get(c) for c in cols_cod])
    finally:
        con.close()

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_report_context(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    respostas_map: dict[str, dict[str, Any]],
    rodada: dict[str, Any] | None,
    max_prioritarias: int = 300,
    taxon: str = "",
    *,
    is_subtaxon: bool = False,
) -> dict[str, Any]:
    """Monta os dados do relatório HTML imprimível (espelha relatorio_destinatario.qmd)."""
    taxon_sel = taxon.strip() if is_subtaxon else resolve_dest_taxon(dest, taxon)
    summary = query_dest_summary(
        parquet_path, dest, hierarquia_extra, taxon=taxon_sel, is_subtaxon=is_subtaxon
    )
    eh_ctfb = dest.get("papel") == "coordenador_ctfb"
    titulo = _titulo_dest(dest, rodada, taxon=taxon_sel, is_subtaxon=is_subtaxon)

    destaques: list[dict[str, Any]] = []
    n_especies_lacuna = 0
    n_familias_lacuna = 0

    if parquet_path.exists():
        con = duckdb.connect(":memory:")
        try:
            cols = _parquet_columns(con, parquet_path)
            norm_sel = _normalized_select(cols)
            where_sql, where_params = _dest_scope_sql(
                dest, hierarquia_extra, taxon_filtro=taxon_sel, is_subtaxon=is_subtaxon
            )
            est_expr, est_params = _estado_dest_expr(dest)
            con.execute(
                f"""
                CREATE TEMP TABLE scoped AS
                SELECT * FROM (
                    SELECT {norm_sel} FROM read_parquet(?)
                ) AS raw_norm
                WHERE {where_sql}
                """,
                [str(parquet_path), *where_params],
            )
            con.execute(
                f"CREATE TEMP TABLE scoped_dest AS SELECT *, {est_expr} AS estado_dest FROM scoped",
                est_params,
            )

            lac = con.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(n_especies), 0)
                FROM scoped_dest
                WHERE codigo = 'CTFB-05' AND estado_dest != 'resolvida'
                """
            ).fetchone()
            if lac:
                n_familias_lacuna = int(lac[0] or 0)
                n_especies_lacuna = int(lac[1] or 0)

            prio_counts = con.execute(
                """
                SELECT codigo, COUNT(*) AS n
                FROM scoped_dest
                WHERE confianca IN ('alta', 'media')
                  AND estado_dest IN ('nova', 'persistente', 'reaberta')
                  AND codigo NOT IN ('COL-09', 'COL-10')
                GROUP BY codigo
                ORDER BY codigo
                """
            ).fetchall()

            for cod, n_tot in prio_counts:
                cur = con.execute(
                    """
                    SELECT chave, codigo, confianca, catalogNumber, occurrenceID,
                           nome_publicado, nome_ctfb, taxon, uf, colecoes, n_colecoes,
                           n_instituicoes, n_localidades, gbif_outros_conjuntos,
                           atualidade, detalhe, gbif_id
                    FROM scoped_dest
                    WHERE codigo = ?
                      AND confianca IN ('alta', 'media')
                      AND estado_dest IN ('nova', 'persistente', 'reaberta')
                    ORDER BY CASE confianca WHEN 'alta' THEN 1 ELSE 2 END, chave
                    LIMIT 10
                    """,
                    [cod],
                )
                c_names = [d[0] for d in cur.description]
                exemplos = []
                for raw in cur.fetchall():
                    item = _row_to_export_dict(c_names, raw, respostas_map)
                    exemplos.append(item)
                destaques.append(
                    {
                        "codigo": cod,
                        "rotulo": ROTULOS_CODIGO.get(cod, cod),
                        "total": int(n_tot),
                        "detalhe_geral": exemplos[0]["detalhe"] if exemplos else "",
                        "exemplos": exemplos,
                        "restantes": max(0, int(n_tot) - len(exemplos)),
                    }
                )
        finally:
            con.close()

    return {
        "titulo": titulo,
        "dest": dest,
        "eh_ctfb": eh_ctfb,
        "rodada": rodada,
        "summary": summary,
        "destaques": destaques,
        "max_prioritarias": max_prioritarias,
        "n_especies_lacuna": n_especies_lacuna,
        "n_familias_lacuna": n_familias_lacuna,
        "CONFIANCA_ROTULOS": CONFIANCA_ROTULOS,
    }
