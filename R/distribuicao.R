# arquitetura.md: 6.4 Distribuição corrigida (B2)
# Só registros validados (coordenadas, dentro do Brasil em terra, sem erro típico, sem
# outlier, nome válido ou sinônimo resolvido no CTFB) servem de evidência de distribuição.
# O CTFB nunca perde UF por esta análise; ele só ganha candidatas a inclusão.

# "Coleções independentes" = instituições distintas (decisão do Walter, 02/12/2026; ver R/instituicoes.R).
distribuicao_corrigida <- function(registros, ctfb_uf, instituicoes = NULL, dir = file.path(OUT, "tabelas"),
                                   min_colecoes = 2, min_localidades = 3) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE ctfb_uf AS SELECT DISTINCT taxonid, uf, origem, especie, classe, ordem FROM read_parquet('%s')", ctfb_uf))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE val AS
    SELECT \"occurrenceID\", colecao, CAST(taxonid_ctfb AS VARCHAR) AS taxonid, nome_validado, uf,
           round(lon, 2) AS lon, round(lat, 2) AS lat
    FROM read_parquet('%s')
    WHERE tem_coord AND geo_classe = 'terra' AND NOT erro_tipico AND NOT outlier_f
      AND uf IS NOT NULL AND taxonid_ctfb IS NOT NULL
      AND categoria_taxonomica IN ('valido', 'sinonimo')", registros))
  if (!is.null(instituicoes)) {
    DBI::dbExecute(con, sprintf("CREATE TEMP TABLE inst AS SELECT colecao, instituicao FROM read_parquet('%s')", instituicoes))
    DBI::dbExecute(con, "ALTER TABLE val ADD COLUMN instituicao VARCHAR")
    DBI::dbExecute(con, "UPDATE val SET instituicao = inst.instituicao FROM inst WHERE inst.colecao = val.colecao")
  } else {
    DBI::dbExecute(con, "ALTER TABLE val ADD COLUMN instituicao VARCHAR")
  }
  DBI::dbExecute(con, "UPDATE val SET instituicao = 'RECURSO:' || colecao WHERE instituicao IS NULL")
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE ev AS
    SELECT taxonid, any_value(nome_validado) AS especie, uf, count(*) AS n_registros,
           count(DISTINCT colecao) AS n_colecoes, count(DISTINCT instituicao) AS n_instituicoes,
           count(DISTINCT (lon, lat)) AS n_localidades
    FROM val GROUP BY taxonid, uf"))
  # todos os pares espécie-UF do CTFB entram (inclusive sem nenhum registro): servem ao planejamento de inventários
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE corrigida AS
    SELECT coalesce(e.taxonid, c.taxonid) AS taxonid, coalesce(e.especie, c.especie) AS especie,
           coalesce(c.classe, (SELECT any_value(k.classe) FROM ctfb_uf k WHERE k.taxonid = e.taxonid)) AS classe,
           coalesce(c.ordem, (SELECT any_value(k.ordem) FROM ctfb_uf k WHERE k.taxonid = e.taxonid)) AS ordem, c.origem, coalesce(e.uf, c.uf) AS uf, coalesce(e.n_registros, 0) AS n_registros,
           coalesce(e.n_colecoes, 0) AS n_colecoes, coalesce(e.n_instituicoes, 0) AS n_instituicoes,
           coalesce(e.n_localidades, 0) AS n_localidades,
           CASE WHEN c.uf IS NOT NULL AND e.uf IS NOT NULL THEN 'confirmada'
                WHEN c.uf IS NOT NULL THEN 'ctfb_sem_registro'
                WHEN e.n_instituicoes >= %d AND e.n_localidades >= %d THEN 'nova_forte'
                ELSE 'nova_fraca' END AS status
    FROM ev e FULL JOIN ctfb_uf c ON c.taxonid = e.taxonid AND c.uf = e.uf", min_colecoes, min_localidades))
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
