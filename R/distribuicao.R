# arquitetura.md: 6.4 Distribuição corrigida (B2)
# Só registros validados (coordenadas, dentro do Brasil em terra, sem erro típico, sem
# outlier, nome válido ou sinônimo resolvido no CTFB) servem de evidência de distribuição.
# O CTFB nunca perde UF por esta análise; ele só ganha candidatas a inclusão.

distribuicao_corrigida <- function(registros, db, dir = file.path(OUT, "tabelas"),
                                   min_colecoes = 2, min_localidades = 3) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- abrir_db(db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, "
    CREATE TEMP TABLE ctfb_uf AS
    SELECT DISTINCT CAST(\"taxonID\" AS VARCHAR) AS taxonid, replace(u, 'BR-', '') AS uf FROM (
      SELECT \"taxonID\", unnest(\"occurrence\") AS u FROM taxon_distribution)
    WHERE u LIKE 'BR-%'")
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE val AS
    SELECT \"occurrenceID\", colecao, CAST(taxonid_ctfb AS VARCHAR) AS taxonid, nome_validado, uf,
           round(lon, 2) AS lon, round(lat, 2) AS lat
    FROM read_parquet('%s')
    WHERE tem_coord AND geo_classe = 'terra' AND NOT erro_tipico AND NOT outlier_f
      AND uf IS NOT NULL AND taxonid_ctfb IS NOT NULL
      AND categoria_taxonomica IN ('valido', 'sinonimo')", registros))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE ev AS
    SELECT taxonid, any_value(nome_validado) AS especie, uf, count(*) AS n_registros,
           count(DISTINCT colecao) AS n_colecoes, count(DISTINCT (lon, lat)) AS n_localidades
    FROM val GROUP BY taxonid, uf"))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE corrigida AS
    SELECT coalesce(e.taxonid, c.taxonid) AS taxonid, e.especie,
           coalesce(e.uf, c.uf) AS uf, coalesce(e.n_registros, 0) AS n_registros,
           coalesce(e.n_colecoes, 0) AS n_colecoes, coalesce(e.n_localidades, 0) AS n_localidades,
           CASE WHEN c.uf IS NOT NULL AND e.uf IS NOT NULL THEN 'confirmada'
                WHEN c.uf IS NOT NULL THEN 'ctfb_sem_registro'
                WHEN e.n_colecoes >= %d AND e.n_localidades >= %d THEN 'nova_forte'
                ELSE 'nova_fraca' END AS status
    FROM ev e FULL JOIN ctfb_uf c ON c.taxonid = e.taxonid AND c.uf = e.uf
    WHERE e.taxonid IS NOT NULL OR c.taxonid IN (SELECT taxonid FROM ev)", min_colecoes, min_localidades))
  tab <- DBI::dbGetQuery(con, "SELECT * FROM corrigida ORDER BY status, especie, uf")
  readr::write_csv(tab, file.path(dir, "distribuicao_corrigida.csv"))
  # flag por registro (para as coleções): registro validado numa UF que o CTFB não lista
  flag <- DBI::dbGetQuery(con, "
    SELECT v.\"occurrenceID\", v.colecao, v.taxonid, v.nome_validado, v.uf, k.status AS status_uf
    FROM val v JOIN corrigida k ON k.taxonid = v.taxonid AND k.uf = v.uf
    WHERE k.status IN ('nova_forte', 'nova_fraca')")
  readr::write_csv(flag, file.path(dir, "registros_uf_fora_ctfb.csv"))
  list(tabela = tibble::as_tibble(tab), flag = tibble::as_tibble(flag),
       resumo = dplyr::count(tab, status))
}
