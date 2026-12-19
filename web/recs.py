"""Consultas DuckDB sobre o Parquet de recomendações da rodada.

Espelha exatamente o roteamento, a priorização e os rótulos de R/recomendacoes.R
sem precisar carregar os 700 mil registros em memória.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import duckdb

ROTULOS_CODIGO: dict[str, str] = {
    "COL-01": "Nome válido do CTFB",
    "COL-02": "Nome ambíguo",
    "COL-03": "Grafia do nome",
    "COL-04": "Nome ausente do CTFB",
    "COL-05": "País x coordenada",
    "COL-06": "Georreferência",
    "COL-07": "UF fora do CTFB",
    "COL-08": "Coordenadas verbatim",
    "COL-09": "Darwin Core",
    "COL-10": "Publicação no IPT",
    "COL-11": "Outlier da espécie",
    "CTFB-01": "Inclusão de espécie",
    "CTFB-02": "Ampliação de UF",
    "CTFB-03": "Distribuição ausente",
    "CTFB-04": "Sinonímia pouco adotada",
    "CTFB-05": "Lacunas de acervo",
    "CTFB-07": "Discordâncias de curadores",
}

SO_PLANILHA = ("COL-09", "COL-10")
CODIGOS_MAPA = ("COL-05", "COL-06", "COL-11")
CONFIANCA_ROTULOS = {
    "alta": "Alta",
    "media": "Média",
    "baixa": "Baixa",
    "informativa": "Informativa",
}
ESTADO_ROTULOS = {
    "nova": "Nova",
    "persistente": "Persistente",
    "reaberta": "Reaberta",
    "resolvida": "Resolvida",
    "nao_adotada": "Não adotada",
    "ja_corrigida_base_interna": "Já corrigida na base interna",
}

OPTIONAL_COLS_TYPES: dict[str, str] = {
    "chave": "VARCHAR",
    "codigo": "VARCHAR",
    "destino": "VARCHAR",
    "tipo_destino": "VARCHAR",
    "occurrenceID": "VARCHAR",
    "catalogNumber": "VARCHAR",
    "nome_publicado": "VARCHAR",
    "nome_ctfb": "VARCHAR",
    "taxon": "VARCHAR",
    "classe": "VARCHAR",
    "ordem": "VARCHAR",
    "familia": "VARCHAR",
    "genero": "VARCHAR",
    "uf": "VARCHAR",
    "lat": "DOUBLE",
    "lon": "DOUBLE",
    "n_registros": "BIGINT",
    "n_colecoes": "BIGINT",
    "n_instituicoes": "BIGINT",
    "n_localidades": "BIGINT",
    "n_especies": "BIGINT",
    "colecoes": "VARCHAR",
    "numeros_catalogo": "VARCHAR",
    "exemplos": "VARCHAR",
    "detalhe": "VARCHAR",
    "confianca": "VARCHAR",
    "evidencia": "VARCHAR",
    "primeira_vez": "VARCHAR",
    "resolvida_em": "VARCHAR",
    "estado": "VARCHAR",
    "atualidade": "VARCHAR",
    "gbif_id": "VARCHAR",
    "gbif_issues": "VARCHAR",
    "gbif_outros_conjuntos": "BIGINT",
    "gbif_outros_registros": "BIGINT",
    "gbif_backbone": "VARCHAR",
    "impede_carga": "BOOLEAN",
}


def expand_target_taxa(
    target_taxa: list[str], hierarquia_extra: list[tuple[str, str]]
) -> list[str]:
    """Expande os táxons de um coordenador para baixo usando hierarquia_extra.

    Em R/recomendacoes.R, cada registro sobe a hierarquia extra (ex.: Coccinellidae ->
    Coccinelloidea -> Coleoptera). Aqui fazemos a operação equivalente descendo a partir
    dos táxons do coordenador (ex.: Coleoptera -> Coccinelloidea -> Coccinellidae),
    o que permite filtrar diretamente via SQL no DuckDB.
    """
    children: dict[str, set[str]] = {}
    for tax, sup in hierarquia_extra:
        t = tax.strip()
        s = sup.strip()
        if t and s:
            children.setdefault(s, set()).add(t)

    result = {t.strip() for t in target_taxa if t and t.strip()}
    frontier = set(result)
    while frontier:
        nxt: set[str] = set()
        for node in frontier:
            for ch in children.get(node, ()):
                if ch not in result:
                    result.add(ch)
                    nxt.add(ch)
        frontier = nxt
    return sorted(result)


def _parquet_columns(con: duckdb.DuckDBPyConnection, parquet_path: Path) -> set[str]:
    rows = con.execute(
        "DESCRIBE SELECT * FROM read_parquet(?)", [str(parquet_path)]
    ).fetchall()
    return {r[0] for r in rows}


def _normalized_select(available_cols: set[str]) -> str:
    exprs: list[str] = []
    for col, dtype in OPTIONAL_COLS_TYPES.items():
        if col in available_cols:
            exprs.append(f'CAST("{col}" AS {dtype}) AS "{col}"')
        else:
            exprs.append(f'CAST(NULL AS {dtype}) AS "{col}"')
    return ", ".join(exprs)


def _taxon_match_sql(taxa: list[str]) -> tuple[str, list[Any]]:
    if not taxa:
        return "1 = 0", []
    ph = ", ".join("?" for _ in taxa)
    clause = (
        "("
        f"trim(coalesce(classe, '')) IN ({ph}) OR "
        f"trim(coalesce(ordem, '')) IN ({ph}) OR "
        f"trim(coalesce(familia, '')) IN ({ph}) OR "
        f"trim(coalesce(genero, '')) IN ({ph})"
        ")"
    )
    return clause, [*taxa, *taxa, *taxa, *taxa]


def resolve_dest_taxon(dest: dict[str, Any], taxon: str = "") -> str:
    """Valida e normaliza o táxon selecionado para o destinatário."""
    sel = (taxon or "").strip()
    if not sel:
        return ""
    dest_taxa = [t.strip() for t in (dest.get("taxa") or []) if t and t.strip()]
    if dest.get("papel") == "coordenador_ctfb" or dest_taxa:
        for t in dest_taxa:
            if t.lower() == sel.lower():
                return t
        return ""
    return sel


def _dest_scope_sql(
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    taxon_filtro: str = "",
    *,
    is_subtaxon: bool = False,
) -> tuple[str, list[Any]]:
    """Constrói cláusula WHERE para o escopo do destinatário (curador ou CTFB)."""
    papel = dest.get("papel", "curador")
    params: list[Any] = []
    raw_sel = (taxon_filtro or "").strip()
    taxon_sel = raw_sel if is_subtaxon else resolve_dest_taxon(dest, raw_sel)

    if papel == "curador":
        tags = [t for t in dest.get("tags_ipt", []) if t]
        if not tags:
            return "1 = 0", []
        ph = ", ".join("?" for _ in tags)
        clause = f"tipo_destino = 'colecao' AND destino IN ({ph})"
        params.extend(tags)
        if taxon_sel:
            exp_taxa = expand_target_taxa([taxon_sel], hierarquia_extra)
            t_sql, t_params = _taxon_match_sql(exp_taxa)
            clause += f" AND {t_sql}"
            params.extend(t_params)
    else:
        base_taxa = expand_target_taxa(dest.get("taxa", []), hierarquia_extra)
        if not base_taxa:
            return "1 = 0", []
        if is_subtaxon and taxon_sel:
            # Intersecta estritamente o escopo do coordenador com o subgrupo delegado (ex.: Ixodidae)
            base_sql, base_params = _taxon_match_sql(base_taxa)
            sub_taxa = expand_target_taxa([taxon_sel], hierarquia_extra)
            sub_sql, sub_params = _taxon_match_sql(sub_taxa)
            clause = f"tipo_destino = 'ctfb' AND {base_sql} AND {sub_sql}"
            params.extend(base_params)
            params.extend(sub_params)
        else:
            alvos = [taxon_sel] if taxon_sel else dest.get("taxa", [])
            taxa = expand_target_taxa(alvos, hierarquia_extra)
            if not taxa:
                return "1 = 0", []
            t_sql, t_params = _taxon_match_sql(taxa)
            clause = f"tipo_destino = 'ctfb' AND {t_sql}"
            params.extend(t_params)

    # Exclui itens já encerrados em rodadas anteriores (espelha R/recomendacoes.R)
    clause += " AND coalesce(estado, 'nova') NOT IN ('nao_adotada', 'ja_corrigida_base_interna')"

    ultimo = (dest.get("ultimo_relatorio") or "").strip()
    if not ultimo:
        clause += " AND coalesce(estado, 'nova') != 'resolvida'"
    else:
        clause += " AND NOT (coalesce(estado, '') = 'resolvida' AND NOT (coalesce(resolvida_em, '') > ?))"
        params.append(ultimo)

    return clause, params


def _estado_dest_expr(dest: dict[str, Any]) -> tuple[str, list[Any]]:
    ultimo = (dest.get("ultimo_relatorio") or "").strip()
    if not ultimo:
        return (
            "CASE WHEN estado IN ('persistente', 'reaberta') THEN 'nova' ELSE coalesce(estado, 'nova') END",
            [],
        )
    return (
        """
        CASE
            WHEN estado = 'resolvida' THEN 'resolvida'
            WHEN estado = 'reaberta' THEN 'reaberta'
            WHEN estado IN ('nova', 'persistente') AND coalesce(primeira_vez, '') > ? THEN 'nova'
            WHEN estado IN ('nova', 'persistente') THEN 'persistente'
            ELSE coalesce(estado, 'nova')
        END
        """,
        [ultimo],
    )


def _clean_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            out[k] = None
        else:
            out[k] = v
    gbif_id = out.get("gbif_id")
    out["link_gbif"] = (
        f"https://www.gbif.org/occurrence/{gbif_id}" if gbif_id else None
    )
    out["rotulo_codigo"] = ROTULOS_CODIGO.get(out.get("codigo") or "", out.get("codigo") or "")
    out["colecoes_lista"] = [
        c.strip() for c in str(out.get("colecoes") or "").split(";") if c.strip()
    ]
    out["tem_mapa"] = (
        out.get("lat") is not None
        and out.get("lon") is not None
        and -90 <= float(out["lat"]) <= 90
        and -180 <= float(out["lon"]) <= 180
    )
    return out


def query_dest_taxa_options(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    max_curador_taxa: int = 15,
) -> dict[str, Any]:
    """Lista os táxons clicáveis sob responsabilidade do pesquisador/curador com contagem de itens em aberto."""
    papel = dest.get("papel", "curador")
    dest_taxa = [t.strip() for t in (dest.get("taxa") or []) if t and t.strip()]
    eh_ctfb = papel == "coordenador_ctfb"

    if eh_ctfb or dest_taxa:
        rotulo = "Táxons sob sua coordenação" if eh_ctfb else "Táxons sob sua responsabilidade"
        if not parquet_path.exists() or not dest_taxa:
            return {
                "rotulo": rotulo,
                "total_aberto": 0,
                "opcoes": [{"nome": t, "total": 0} for t in dest_taxa],
            }
        con = duckdb.connect(":memory:")
        try:
            cols = _parquet_columns(con, parquet_path)
            norm_sel = _normalized_select(cols)
            where_sql, where_params = _dest_scope_sql(dest, hierarquia_extra)
            est_expr, est_params = _estado_dest_expr(dest)

            sum_exprs = ["COUNT(*) AS _total_geral"]
            sum_params: list[Any] = []
            for idx, t in enumerate(dest_taxa):
                exp = expand_target_taxa([t], hierarquia_extra)
                t_sql, t_params = _taxon_match_sql(exp)
                sum_exprs.append(f"SUM(CASE WHEN {t_sql} THEN 1 ELSE 0 END) AS _t_{idx}")
                sum_params.extend(t_params)

            row = con.execute(
                f"""
                WITH raw_norm AS (
                    SELECT {norm_sel} FROM read_parquet(?)
                ),
                scoped AS (
                    SELECT *, {est_expr} AS estado_dest
                    FROM raw_norm
                    WHERE {where_sql}
                )
                SELECT {", ".join(sum_exprs)}
                FROM scoped
                WHERE estado_dest != 'resolvida'
                  AND codigo NOT IN ('COL-09', 'COL-10')
                """,
                [str(parquet_path), *est_params, *where_params, *sum_params],
            ).fetchone()

            total_aberto = int((row[0] if row else 0) or 0)
            opcoes = [
                {"nome": t, "total": int((row[idx + 1] if row else 0) or 0)}
                for idx, t in enumerate(dest_taxa)
            ]
            return {"rotulo": rotulo, "total_aberto": total_aberto, "opcoes": opcoes}
        finally:
            con.close()

    # Curador de coleção sem lista explícita de táxons: deriva das classes (ou ordens se houver 1 só classe)
    if not parquet_path.exists():
        return {"rotulo": "Táxons na coleção", "total_aberto": 0, "opcoes": []}

    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(dest, hierarquia_extra)
        est_expr, est_params = _estado_dest_expr(dest)

        cte = f"""
        WITH raw_norm AS (
            SELECT {norm_sel} FROM read_parquet(?)
        ),
        scoped AS (
            SELECT *, {est_expr} AS estado_dest
            FROM raw_norm
            WHERE {where_sql}
        ),
        abertas AS (
            SELECT * FROM scoped
            WHERE estado_dest != 'resolvida'
              AND codigo NOT IN ('COL-09', 'COL-10')
        )
        """
        base_params = [str(parquet_path), *est_params, *where_params]

        total_aberto = int(
            con.execute(f"{cte} SELECT COUNT(*) FROM abertas", base_params).fetchone()[0]
        )
        cls_rows = con.execute(
            f"""
            {cte}
            SELECT trim(classe) AS nome, COUNT(*) AS n
            FROM abertas
            WHERE trim(coalesce(classe, '')) != ''
            GROUP BY 1
            ORDER BY 2 DESC, 1 ASC
            LIMIT ?
            """,
            [*base_params, max_curador_taxa],
        ).fetchall()

        if len(cls_rows) >= 2:
            return {
                "rotulo": "Táxons na coleção (classe)",
                "total_aberto": total_aberto,
                "opcoes": [{"nome": r[0], "total": int(r[1])} for r in cls_rows],
            }

        ord_rows = con.execute(
            f"""
            {cte}
            SELECT trim(ordem) AS nome, COUNT(*) AS n
            FROM abertas
            WHERE trim(coalesce(ordem, '')) != ''
            GROUP BY 1
            ORDER BY 2 DESC, 1 ASC
            LIMIT ?
            """,
            [*base_params, max_curador_taxa],
        ).fetchall()

        if len(ord_rows) >= 2:
            return {
                "rotulo": "Táxons na coleção (ordem)",
                "total_aberto": total_aberto,
                "opcoes": [{"nome": r[0], "total": int(r[1])} for r in ord_rows],
            }

        if cls_rows:
            return {
                "rotulo": "Táxon na coleção",
                "total_aberto": total_aberto,
                "opcoes": [{"nome": cls_rows[0][0], "total": int(cls_rows[0][1])}],
            }

        return {"rotulo": "Táxons na coleção", "total_aberto": total_aberto, "opcoes": []}
    finally:
        con.close()


def query_dest_summary(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    *,
    taxon: str = "",
    is_subtaxon: bool = False,
    respostas_chaves: set[str] | None = None,
) -> dict[str, Any]:
    """Calcula contagens por código/confiança/estado e alertas de carga."""
    if not parquet_path.exists():
        return {
            "por_codigo": [],
            "estados": {"nova": 0, "persistente": 0, "resolvida": 0, "reaberta": 0},
            "total_aberto": 0,
            "total_so_planilha": 0,
            "problemas_carga": [],
            "n_respondidas": 0,
        }

    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(
            dest, hierarquia_extra, taxon_filtro=taxon, is_subtaxon=is_subtaxon
        )
        est_expr, est_params = _estado_dest_expr(dest)

        cte = f"""
        WITH raw_norm AS (
            SELECT {norm_sel} FROM read_parquet(?)
        ),
        scoped AS (
            SELECT *, {est_expr} AS estado_dest
            FROM raw_norm
            WHERE {where_sql}
        )
        """
        base_params = [str(parquet_path), *est_params, *where_params]

        est_rows = con.execute(
            f"{cte} SELECT estado_dest, COUNT(*) FROM scoped GROUP BY 1",
            base_params,
        ).fetchall()
        estados = {"nova": 0, "persistente": 0, "resolvida": 0, "reaberta": 0}
        for est, cnt in est_rows:
            if est in estados:
                estados[est] = int(cnt)

        cod_rows = con.execute(
            f"""
            {cte}
            SELECT codigo,
                   COUNT(*) AS total,
                   SUM(CASE WHEN confianca = 'alta' THEN 1 ELSE 0 END) AS alta,
                   SUM(CASE WHEN confianca = 'media' THEN 1 ELSE 0 END) AS media,
                   SUM(CASE WHEN confianca = 'baixa' THEN 1 ELSE 0 END) AS baixa,
                   SUM(CASE WHEN confianca = 'informativa' THEN 1 ELSE 0 END) AS informativa
            FROM scoped
            WHERE estado_dest != 'resolvida'
            GROUP BY codigo
            ORDER BY codigo
            """,
            base_params,
        ).fetchall()

        por_codigo = []
        total_aberto = 0
        total_so_planilha = 0
        for r in cod_rows:
            cod = r[0]
            tot = int(r[1])
            if cod in SO_PLANILHA:
                total_so_planilha += tot
            else:
                total_aberto += tot
            por_codigo.append(
                {
                    "codigo": cod,
                    "rotulo": ROTULOS_CODIGO.get(cod, cod),
                    "so_planilha": cod in SO_PLANILHA,
                    "total": tot,
                    "alta": int(r[2] or 0),
                    "media": int(r[3] or 0),
                    "baixa": int(r[4] or 0),
                    "informativa": int(r[5] or 0),
                }
            )

        carga_rows = con.execute(
            f"""
            {cte}
            SELECT detalhe FROM scoped
            WHERE coalesce(impede_carga, FALSE) = TRUE AND estado_dest != 'resolvida'
            LIMIT 20
            """,
            base_params,
        ).fetchall()
        problemas_carga = [r[0] for r in carga_rows if r[0]]

        n_respondidas = 0
        if respostas_chaves:
            ch_list = list(respostas_chaves)
            ph = ", ".join("?" for _ in ch_list)
            n_respondidas = int(
                con.execute(
                    f"{cte} SELECT COUNT(*) FROM scoped WHERE chave IN ({ph})",
                    [*base_params, *ch_list],
                ).fetchone()[0]
            )

        return {
            "por_codigo": por_codigo,
            "estados": estados,
            "total_aberto": total_aberto,
            "total_so_planilha": total_so_planilha,
            "problemas_carga": problemas_carga,
            "n_respondidas": n_respondidas,
        }
    finally:
        con.close()


def query_dest_recs(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    *,
    aba: str = "prioritarias",
    codigo: str = "",
    confianca: str = "",
    estado: str = "",
    uf: str = "",
    busca: str = "",
    taxon: str = "",
    is_subtaxon: bool = False,
    page: int = 1,
    per_page: int = 50,
    max_prioritarias: int = 300,
    respostas_map: dict[str, dict[str, Any]] | None = None,
    filtro_resposta: str = "",
) -> dict[str, Any]:
    """Consulta paginada das recomendações de um destinatário."""
    if not parquet_path.exists():
        return {"items": [], "total": 0, "page": 1, "pages": 1, "per_page": per_page}

    page = max(1, page)
    per_page = max(10, min(per_page, 200))

    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(
            dest, hierarquia_extra, taxon_filtro=taxon, is_subtaxon=is_subtaxon
        )
        est_expr, est_params = _estado_dest_expr(dest)

        extra_conds: list[str] = []
        extra_params: list[Any] = []

        if aba == "prioritarias":
            extra_conds.append("estado_dest != 'resolvida'")
            extra_conds.append("codigo NOT IN ('COL-09', 'COL-10')")
        elif aba == "dwc_ipt":
            extra_conds.append("codigo IN ('COL-09', 'COL-10')")
        elif aba == "mapa":
            extra_conds.append("estado_dest != 'resolvida'")
            extra_conds.append("lat IS NOT NULL AND lon IS NOT NULL")

        if codigo:
            extra_conds.append("codigo = ?")
            extra_params.append(codigo)
        if confianca:
            extra_conds.append("confianca = ?")
            extra_params.append(confianca)
        if estado:
            extra_conds.append("estado_dest = ?")
            extra_params.append(estado)
        if uf:
            extra_conds.append("upper(coalesce(uf, '')) = upper(?)")
            extra_params.append(uf.strip())
        if busca.strip():
            like = f"%{busca.strip().lower()}%"
            extra_conds.append(
                "("
                "lower(coalesce(nome_publicado, '')) LIKE ? OR "
                "lower(coalesce(nome_ctfb, '')) LIKE ? OR "
                "lower(coalesce(taxon, '')) LIKE ? OR "
                "lower(coalesce(catalogNumber, '')) LIKE ? OR "
                "lower(coalesce(occurrenceID, '')) LIKE ? OR "
                "lower(coalesce(detalhe, '')) LIKE ?"
                ")"
            )
            extra_params.extend([like] * 6)

        if respostas_map is not None and filtro_resposta in ("respondidas", "sem_resposta"):
            chaves_resp = list(respostas_map.keys())
            if filtro_resposta == "respondidas":
                if not chaves_resp:
                    extra_conds.append("1 = 0")
                else:
                    ph = ", ".join("?" for _ in chaves_resp)
                    extra_conds.append(f"chave IN ({ph})")
                    extra_params.extend(chaves_resp)
            elif filtro_resposta == "sem_resposta" and chaves_resp:
                ph = ", ".join("?" for _ in chaves_resp)
                extra_conds.append(f"chave NOT IN ({ph})")
                extra_params.extend(chaves_resp)

        extra_where = (" AND " + " AND ".join(extra_conds)) if extra_conds else ""

        # Priorização idêntica a R/recomendacoes.R::priorizar()
        cte = f"""
        WITH raw_norm AS (
            SELECT {norm_sel} FROM read_parquet(?)
        ),
        scoped AS (
            SELECT *, {est_expr} AS estado_dest
            FROM raw_norm
            WHERE {where_sql}
        ),
        filtered AS (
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
            FROM scoped
            WHERE 1 = 1 {extra_where}
        ),
        ranked AS (
            SELECT *,
                ROW_NUMBER() OVER (
                    PARTITION BY _conf_ord, codigo
                    ORDER BY _est_ord, chave
                ) AS _k
            FROM filtered
        )
        """
        params = [str(parquet_path), *est_params, *where_params, *extra_params]

        if aba == "prioritarias":
            base_from = f"""
            (
                SELECT * FROM ranked
                ORDER BY _conf_ord, _k, codigo
                LIMIT {int(max_prioritarias)}
            ) AS prio
            """
            order_sql = "ORDER BY _conf_ord, _k, codigo"
        else:
            base_from = "ranked"
            order_sql = "ORDER BY _conf_ord, _est_ord, codigo, chave"

        total = int(
            con.execute(f"{cte} SELECT COUNT(*) FROM {base_from}", params).fetchone()[0]
        )
        pages = max(1, math.ceil(total / per_page))
        page = min(page, pages)
        offset = (page - 1) * per_page

        cur = con.execute(
            f"{cte} SELECT * FROM {base_from} {order_sql} LIMIT ? OFFSET ?",
            [*params, per_page, offset],
        )
        col_names = [desc[0] for desc in cur.description]
        rows = [_clean_row(dict(zip(col_names, r))) for r in cur.fetchall()]

        if respostas_map:
            for item in rows:
                resp = respostas_map.get(item["chave"])
                if resp:
                    item["resposta_atual"] = resp["resposta"]
                    item["justificativa_atual"] = resp.get("justificativa") or ""
                    item["data_resposta"] = resp.get("data_resposta")
                else:
                    item["resposta_atual"] = ""
                    item["justificativa_atual"] = ""
                    item["data_resposta"] = None
        else:
            for item in rows:
                item["resposta_atual"] = ""
                item["justificativa_atual"] = ""
                item["data_resposta"] = None

        return {
            "items": rows,
            "total": total,
            "page": page,
            "pages": pages,
            "per_page": per_page,
        }
    finally:
        con.close()


def query_single_rec_for_dest(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    chave: str,
    *,
    taxon: str = "",
    is_subtaxon: bool = False,
) -> dict[str, Any] | None:
    """Confirma que uma chave pertence ao escopo do destinatário e retorna seus metadados."""
    if not parquet_path.exists():
        return None
    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(
            dest, hierarquia_extra, taxon_filtro=taxon, is_subtaxon=is_subtaxon
        )
        cur = con.execute(
            f"""
            WITH raw_norm AS (SELECT {norm_sel} FROM read_parquet(?))
            SELECT * FROM raw_norm
            WHERE ({where_sql}) AND chave = ?
            LIMIT 1
            """,
            [str(parquet_path), *where_params, chave],
        )
        row = cur.fetchone()
        if not row:
            return None
        col_names = [desc[0] for desc in cur.description]
        return _clean_row(dict(zip(col_names, row)))
    finally:
        con.close()


def query_vouchers_for_chave(
    parquet_path: Path,
    chave: str,
    colecao: str = "",
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Retorna espécimes-testemunho (vouchers) de uma recomendação a partir de vouchers.parquet."""
    v_path = parquet_path.parent / "vouchers.parquet"
    if not v_path.exists():
        return []
    con = duckdb.connect(":memory:")
    try:
        extra = ""
        params: list[Any] = [str(v_path), chave]
        if colecao.strip():
            extra = "AND lower(trim(coalesce(colecao, ''))) = lower(?)"
            params.append(colecao.strip())
        cur = con.execute(
            f"""
            SELECT * FROM read_parquet(?)
            WHERE chave = ? {extra}
            LIMIT ?
            """,
            [*params, limit],
        )
        col_names = [d[0] for d in cur.description]
        out: list[dict[str, Any]] = []
        for raw in cur.fetchall():
            row = _clean_row(dict(zip(col_names, raw)))
            out.append(row)
        return out
    finally:
        con.close()


def query_dest_subtaxa(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    *,
    taxon: str = "",
    limit: int = 80,
) -> list[dict[str, Any]]:
    """Lista subgrupos (famílias, ordens e táxons coordenados) dentro do escopo para encaminhamento."""
    if not parquet_path.exists():
        return []
    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(dest, hierarquia_extra, taxon_filtro=taxon)
        est_expr, est_params = _estado_dest_expr(dest)

        cte = f"""
        WITH raw_norm AS (
            SELECT {norm_sel} FROM read_parquet(?)
        ),
        scoped AS (
            SELECT *, {est_expr} AS estado_dest
            FROM raw_norm
            WHERE {where_sql}
        ),
        abertas AS (
            SELECT * FROM scoped
            WHERE estado_dest != 'resolvida'
              AND codigo NOT IN ('COL-09', 'COL-10')
        )
        """
        base_params = [str(parquet_path), *est_params, *where_params]
        rows = con.execute(
            f"""
            {cte}
            SELECT nivel, nome, COUNT(*) AS n
            FROM (
                SELECT 'Família' AS nivel, trim(familia) AS nome
                FROM abertas
                WHERE trim(coalesce(familia, '')) != ''
                  AND NOT starts_with(trim(familia), '(')
                UNION ALL
                SELECT 'Ordem' AS nivel, trim(ordem) AS nome
                FROM abertas
                WHERE trim(coalesce(ordem, '')) != ''
            ) sub
            GROUP BY 1, 2
            ORDER BY CASE nivel WHEN 'Família' THEN 1 ELSE 2 END, n DESC, nome ASC
            LIMIT ?
            """,
            [*base_params, limit],
        ).fetchall()
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for nivel, nome, n in rows:
            key = nome.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"nivel": nivel, "nome": nome, "total": int(n)})
        return out
    finally:
        con.close()


def query_map_points(
    parquet_path: Path,
    dest: dict[str, Any],
    hierarquia_extra: list[tuple[str, str]],
    codigo: str = "",
    limit: int = 500,
    taxon: str = "",
    is_subtaxon: bool = False,
) -> list[dict[str, Any]]:
    """Retorna até `limit` pontos com coordenadas para o mapa Leaflet."""
    if not parquet_path.exists():
        return []
    con = duckdb.connect(":memory:")
    try:
        cols = _parquet_columns(con, parquet_path)
        norm_sel = _normalized_select(cols)
        where_sql, where_params = _dest_scope_sql(
            dest, hierarquia_extra, taxon_filtro=taxon, is_subtaxon=is_subtaxon
        )
        extra = ""
        params: list[Any] = [str(parquet_path), *where_params]
        if codigo:
            extra = "AND codigo = ?"
            params.append(codigo)
        cur = con.execute(
            f"""
            WITH raw_norm AS (SELECT {norm_sel} FROM read_parquet(?))
            SELECT chave, codigo, confianca, catalogNumber, occurrenceID,
                   nome_publicado, nome_ctfb, uf, lat, lon, detalhe, gbif_id
            FROM raw_norm
            WHERE ({where_sql})
              AND lat IS NOT NULL AND lon IS NOT NULL
              AND lat BETWEEN -90 AND 90
              AND lon BETWEEN -180 AND 180
              {extra}
            LIMIT ?
            """,
            [*params, limit],
        )
        col_names = [desc[0] for desc in cur.description]
        return [_clean_row(dict(zip(col_names, r))) for r in cur.fetchall()]
    finally:
        con.close()
