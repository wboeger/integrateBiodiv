# arquitetura.md: 6. Retroalimentação lista <-> coleção (CTFB como única referência)

# arquitetura.md: 6.1 Cobertura do CTFB (A2, A3) e 6.7 cobertura x alinhamento por grupo (C1)
cobertura_ctfb <- function(registros, ctfb_db, dir = file.path(OUT, "tabelas")) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- abrir_db(ctfb_db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  esp <- DBI::dbGetQuery(con, sprintf("
    WITH r AS (
      SELECT CAST(taxonid_ctfb AS VARCHAR) AS taxonid, colecao, categoria_taxonomica AS cat
      FROM read_parquet('%s') WHERE taxonid_ctfb IS NOT NULL)
    SELECT CAST(t.\"taxonID\" AS VARCHAR) AS taxonid, t.canonicalName AS especie, t.class AS classe, t.\"order\" AS ordem,
           count(r.taxonid) AS n_registros, count(DISTINCT r.colecao) AS n_colecoes,
           count(*) FILTER (WHERE r.cat = 'valido') AS n_valido,
           count(*) FILTER (WHERE r.cat = 'sinonimo') AS n_sinonimo
    FROM taxon t LEFT JOIN r ON r.taxonid = CAST(t.\"taxonID\" AS VARCHAR)
    WHERE t.\"taxonomicStatus\" = 'accepted' AND lower(t.\"taxonRank\") IN ('species', 'especie')
    GROUP BY ALL", registros))
  esp$coberta <- esp$n_registros > 0
  esp$so_sinonimo <- esp$n_valido == 0 & esp$n_sinonimo > 0
  esp$unica_colecao <- esp$n_colecoes == 1
  readr::write_csv(esp, file.path(dir, "cobertura_especies_ctfb.csv"))
  res <- function(d) dplyr::summarise(d, n_especies_ctfb = dplyr::n(), n_cobertas = sum(coberta),
    pct_coberta = 100 * mean(coberta), n_so_sinonimo = sum(so_sinonimo), n_unica_colecao = sum(unica_colecao),
    pct_unica_entre_cobertas = 100 * sum(unica_colecao) / max(sum(coberta), 1))
  por_classe <- esp |> dplyr::group_by(classe) |> res() |> dplyr::arrange(dplyr::desc(n_especies_ctfb))
  readr::write_csv(por_classe, file.path(dir, "cobertura_ctfb_por_classe.csv"))
  list(total = res(esp), por_classe = por_classe)
}

# arquitetura.md: 6.2 Discordância entre coleções (A4)
# Espécie do CTFB registrada por >= 2 coleções: alguma usa o nome válido e outra, sinônimo.
discordancia_colecoes <- function(registros, dir = file.path(OUT, "tabelas")) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE pc AS
    SELECT taxonid_ctfb AS taxonid, colecao, count(*) FILTER (WHERE categoria_taxonomica = 'valido') AS n_valido,
           count(*) FILTER (WHERE categoria_taxonomica = 'sinonimo') AS n_sinonimo
    FROM read_parquet('%s') WHERE taxonid_ctfb IS NOT NULL GROUP BY 1, 2", registros))
  DBI::dbExecute(con, "
    CREATE TEMP TABLE sp AS
    SELECT taxonid, count(*) AS n_col, sum((n_valido > 0)::INT) AS col_valido, sum((n_sinonimo > 0)::INT) AS col_sin
    FROM pc GROUP BY 1 HAVING count(*) >= 2")
  tot <- DBI::dbGetQuery(con, "SELECT count(*) AS especies_multicolecao, sum((col_valido > 0 AND col_sin > 0)::INT) AS discordantes FROM sp")
  por_col <- DBI::dbGetQuery(con, "
    SELECT pc.colecao, count(*) AS n_especies_multicolecao,
           sum((pc.n_sinonimo > 0 AND sp.col_valido > 0)::INT) AS usa_sinonimo_enquanto_outra_usa_valido,
           round(100.0 * sum((pc.n_sinonimo > 0 AND sp.col_valido > 0)::INT) / count(*), 2) AS pct
    FROM pc JOIN sp USING (taxonid) GROUP BY 1 HAVING count(*) >= 50 ORDER BY pct DESC")
  readr::write_csv(por_col, file.path(dir, "discordancia_por_colecao.csv"))
  list(total = tibble::as_tibble(tot), por_colecao = tibble::as_tibble(por_col))
}

# arquitetura.md: 6.6 Identificação recente (C2): problemas taxonômicos por ano de identificação
ano_identificacao <- function(registros, db, dir = file.path(OUT, "tabelas")) {
  con <- abrir_db(db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  d <- DBI::dbGetQuery(con, sprintf("
    WITH r AS (SELECT \"occurrenceID\", categoria_taxonomica = 'valido' AS ok
               FROM read_parquet('%s') WHERE categoria_taxonomica <> 'so_genero_ou_acima'),
    a AS (SELECT o.\"occurrenceID\", year(o.\"dateIdentified\") AS ano
          FROM occurrence o)
    SELECT (a.ano // 10) * 10 AS decada_ident, count(*) AS n, sum((NOT r.ok)::INT) AS n_prob
    FROM r JOIN a USING (\"occurrenceID\") WHERE a.ano BETWEEN 1900 AND 2026
    GROUP BY 1 ORDER BY 1", registros))
  d <- dplyr::bind_cols(d, wilson(d$n_prob, d$n))
  readr::write_csv(d, file.path(dir, "problema_taxonomico_por_decada_identificacao.csv")); d
}

# arquitetura.md: 6.3 resumo dos nomes ausentes (B1), a partir de output/tabelas/nomes_ausentes.csv
resumo_nomes_ausentes <- function(arq) {
  d <- readr::read_csv(arq, show_col_types = FALSE)
  dplyr::group_by(d, categoria) |> dplyr::summarise(n_nomes = dplyr::n(), n_registros = sum(n_registros), .groups = "drop") |>
    dplyr::arrange(dplyr::desc(n_nomes))
}

fig_cobertura <- function(cob, min_esp = 300) {
  d <- dplyr::filter(cob$por_classe, n_especies_ctfb >= min_esp, !is.na(classe))
  ggplot2::ggplot(d, ggplot2::aes(pct_coberta, stats::reorder(classe, pct_coberta))) +
    ggplot2::geom_col(fill = "grey40") + ggplot2::geom_text(ggplot2::aes(label = scales::comma(n_especies_ctfb)), hjust = -0.1, size = 3) +
    ggplot2::scale_x_continuous(limits = c(0, 110)) +
    ggplot2::labs(x = "% das espécies válidas do CTFB com ao menos um espécime publicado (n = espécies no CTFB)", y = NULL) +
    ggplot2::theme_minimal(base_size = 10)
}

fig_ident <- function(d) {
  ggplot2::ggplot(d, ggplot2::aes(decada_ident, p)) + ggplot2::geom_pointrange(ggplot2::aes(ymin = lo, ymax = hi)) +
    ggplot2::geom_line(linewidth = 0.3) + ggplot2::scale_y_continuous(labels = scales::percent) +
    ggplot2::labs(x = "Década de identificação", y = "Registros com nome não válido no CTFB (IC 95%)") +
    ggplot2::theme_minimal(base_size = 10)
}

# arquitetura.md: 6.7 Cobertura x alinhamento por grupo (C1)
cobertura_alinhamento <- function(cob, dados, min_reg = 2000, dir = file.path(OUT, "tabelas")) {
  al <- dados |> dplyr::filter(categoria_taxonomica != "so_genero_ou_acima", !is.na(classe)) |>
    dplyr::group_by(classe) |> dplyr::summarise(n_registros = dplyr::n(), pct_valido = 100 * mean(categoria_taxonomica == "valido"), .groups = "drop") |>
    dplyr::filter(n_registros >= min_reg) |> dplyr::inner_join(cob$por_classe, by = "classe")
  readr::write_csv(al, file.path(dir, "cobertura_x_alinhamento_por_classe.csv"))
  list(tabela = al, spearman = if (nrow(al) > 3) stats::cor(al$pct_coberta, al$pct_valido, method = "spearman") else NA_real_)
}

fig_cob_alin <- function(ca) {
  ggplot2::ggplot(ca$tabela, ggplot2::aes(pct_coberta, pct_valido, label = classe)) + ggplot2::geom_point(ggplot2::aes(size = n_registros)) +
    ggplot2::geom_text(vjust = -0.8, size = 3, check_overlap = TRUE) +
    ggplot2::labs(x = "% das espécies do CTFB com espécime publicado", y = "% dos registros com nome válido",
                  size = "Registros", caption = sprintf("Spearman = %.2f", ca$spearman)) + ggplot2::theme_minimal(base_size = 10)
}
