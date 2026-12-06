# arquitetura.md: Entrada por planilha (coleções sem IPT)
# Planilhas de coleções que não publicam em IPT, já mapeadas para o Darwin Core por python/planilhas (portal ou linha
# de comando) e APROVADAS pelo administrador, ficam em dados/planilhas/<slug>/ (registros.parquet + metadados.json).
# Aqui elas entram no pipeline:
#   - universo_todos.parquet = universo dos IPTs (inalterado) UNION ALL registros das planilhas, com a coluna
#     origem ('ipt' | 'planilha') e colecao = "planilha:<slug>";
#   - espécime da planilha que já está no IPT da mesma instituição (instituição + catalogNumber normalizado) fica
#     de fora: vale o IPT. Os que ainda não estão no IPT são listados em dados/planilhas/<slug>/fora_do_ipt.csv;
#   - a análise do artigo continua só com origem = 'ipt' (universo.parquet e registros_ipt.parquet);
#   - sugestões ao CTFB só usam planilhas com consentimento (registros_ctfb.parquet), e o que só existe por causa
#     delas leva a marca "evidência não publicada (planilha)" e confiança no máximo média (combinar_ctfb()).
# Escolhas e justificativas em ANALISE.md.

DIR_PLANILHAS <- Sys.getenv("ANALISE_PLANILHAS", "dados/planilhas")

# Arquivos das planilhas aprovadas (para um tar_target format = "file"). O README entra sempre, para o vetor
# nunca ficar vazio quando ainda não há planilha aprovada.
planilhas_aprovadas <- function(dir = DIR_PLANILHAS) {
  readme <- file.path(dir, "README.md")
  metas <- Sys.glob(file.path(dir, "*", "metadados.json"))
  ok <- vapply(metas, function(m) {
    j <- tryCatch(jsonlite::read_json(m), error = function(e) list())
    isTRUE(j$aprovado) && file.exists(file.path(dirname(m), "registros.parquet"))
  }, TRUE)
  d <- dirname(metas[ok])
  c(readme[file.exists(readme)], file.path(d, "metadados.json"), file.path(d, "registros.parquet"))
}

# Uma linha por planilha aprovada: colecao ("planilha:<slug>"), instituição (normalizada), consentimento, arquivo
ler_planilhas_meta <- function(arquivos) {
  m <- grep("metadados\\.json$", arquivos, value = TRUE)
  vazio <- tibble::tibble(colecao = character(), slug = character(), instituicao = character(), nome_colecao = character(),
                          consentimento = logical(), arquivo = character(), registros = character(), dir = character())
  if (!length(m)) return(vazio)
  dplyr::bind_rows(vazio, lapply(m, function(f) {
    j <- jsonlite::read_json(f)
    tibble::tibble(colecao = j$colecao %||% paste0("planilha:", basename(dirname(f))), slug = basename(dirname(f)),
                   instituicao = normaliza_inst(j$instituicao %||% NA_character_), nome_colecao = j$nome_colecao %||% NA_character_,
                   consentimento = isTRUE(j$consentimento), arquivo = j$arquivo %||% NA_character_,
                   registros = file.path(dirname(f), "registros.parquet"), dir = dirname(f))
  }))
}

# SQL: chave de comparação do número de catálogo. Maiúsculas, só letras e dígitos, sem a sigla da instituição na
# frente e sem zeros à esquerda ("MZ 001" na instituição MZ = "1"). Conservador: na dúvida, NÃO considera duplicado.
sql_cat_norm <- function(cat, inst) {
  c <- sprintf("regexp_replace(upper(strip_accents(coalesce(%s, ''))), '[^A-Z0-9]', '', 'g')", cat)
  i <- sprintf("regexp_replace(upper(strip_accents(coalesce(%s, ''))), '[^A-Z0-9]', '', 'g')", inst)
  sprintf("nullif(ltrim(CASE WHEN length(%2$s) > 0 AND starts_with(%1$s, %2$s) THEN substr(%1$s, length(%2$s) + 1) ELSE %1$s END, '0'), '')",
          c, i)
}
sql_inst_norm <- function(x) sprintf("nullif(regexp_replace(upper(strip_accents(coalesce(%s, ''))), '[^A-Z0-9]', '', 'g'), '')", x)

# universo_todos / sem_pais_todos: IPT + planilhas aprovadas (sem os espécimes que já estão no IPT)
# universo: lista de construir_universo(); meta: ler_planilhas_meta(); ipt_cat: parquet (instituicao, cat) de
# catalogos_ipt(). Grava também, por planilha, fora_do_ipt.csv e uf_sem_coordenada.csv (dados não publicados:
# ficam em dados/planilhas/, fora do git).
universo_com_planilhas <- function(universo, meta, ipt_cat, dir_saida = INT) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  f_u <- file.path(dir_saida, "universo_todos.parquet"); f_s <- file.path(dir_saida, "sem_pais_todos.parquet")
  ipt <- function(f) sprintf("SELECT *, 'ipt' AS origem, NULL::VARCHAR AS \"catalogNumber\" FROM read_parquet('%s')", f)
  resumo <- tibble::tibble(colecao = character(), n_registros = integer(), n_ja_no_ipt = integer(), n_universo = integer(),
                           n_sem_pais_com_coord = integer(), n_fora_universo = integer(), n_uf_sem_coord = integer())
  if (!nrow(meta)) {
    DBI::dbExecute(con, sprintf("COPY (%s) TO '%s' (FORMAT PARQUET)", ipt(universo$universo), f_u))
    DBI::dbExecute(con, sprintf("COPY (%s) TO '%s' (FORMAT PARQUET)", ipt(universo$sem_pais), f_s))
    return(list(universo = f_u, sem_pais = f_s, resumo = resumo))
  }
  DBI::dbWriteTable(con, "meta", as.data.frame(meta[, c("colecao", "instituicao", "registros")]), temporary = TRUE)
  arqs <- paste0("'", meta$registros, "'", collapse = ", ")
  cols <- names(DBI::dbGetQuery(con, sprintf("SELECT * FROM read_parquet([%s], union_by_name = true, filename = true) LIMIT 0", arqs)))
  v <- function(x, tipo = "VARCHAR") if (x %in% cols) sprintf("try_cast(p.\"%s\" AS %s)", x, tipo) else sprintf("NULL::%s", tipo)
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE pla AS
    SELECT p.\"occurrenceID\", m.colecao, %s AS \"institutionCode\", %s AS \"collectionCode\", %s AS \"datasetName\",
      %s AS \"scientificName\", %s AS \"scientificNameAuthorship\", %s AS genus, %s AS \"specificEpithet\",
      %s AS \"infraspecificEpithet\", %s AS \"taxonRank\", %s AS class, %s AS \"order\", %s AS family,
      %s AS \"decimalLatitude\", %s AS \"decimalLongitude\", %s AS \"coordinateUncertaintyInMeters\",
      %s AS \"geodeticDatum\", %s AS year, %s AS \"stateProvince\", %s AS municipality, %s AS country,
      %s AS \"countryCode\", NULL::BOOLEAN AS \"hasSuspectCoordinates\",
      CASE WHEN %s IS NOT NULL AND %s IS NOT NULL THEN 'planilha' END AS coord_origem,
      'planilha' AS origem, %s AS \"catalogNumber\", m.instituicao AS inst_planilha
    FROM read_parquet([%s], union_by_name = true, filename = true) p JOIN meta m ON m.registros = p.filename",
    v("institutionCode"), v("collectionCode"), v("datasetName"), v("scientificName"), v("scientificNameAuthorship"),
    v("genus"), v("specificEpithet"), v("infraspecificEpithet"), v("taxonRank"), v("class"), v("order"), v("family"),
    v("decimalLatitude", "DOUBLE"), v("decimalLongitude", "DOUBLE"), v("coordinateUncertaintyInMeters", "DOUBLE"),
    v("geodeticDatum"), v("year", "BIGINT"), v("stateProvince"), v("municipality"), v("country"), v("countryCode"),
    v("decimalLatitude", "DOUBLE"), v("decimalLongitude", "DOUBLE"), v("catalogNumber"), arqs))
  # mesmos critérios de país de construir_universo() (2.3)
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE pla2 AS
    SELECT p.*,
      (upper(trim(coalesce(\"countryCode\", ''))) IN ('BR', 'BRA')
        OR regexp_replace(lower(strip_accents(coalesce(country, ''))), '[^a-z]', '', 'g') IN ('br', 'bra')
        OR regexp_matches(lower(strip_accents(coalesce(country, ''))), 'brasil|brazil')) AS is_br,
      (coalesce(trim(country), '') = '' AND coalesce(trim(\"countryCode\"), '') = '') AS sem_pais,
      (\"decimalLatitude\" IS NOT NULL AND \"decimalLongitude\" IS NOT NULL) AS tem_coord,
      EXISTS (SELECT 1 FROM read_parquet('%s') i WHERE i.inst = %s AND i.cat = %s) AS ja_no_ipt
    FROM pla p", ipt_cat, sql_inst_norm("p.inst_planilha"), sql_cat_norm("p.\"catalogNumber\"", "p.inst_planilha")))
  sel <- paste0('"', c(COLS_UNIVERSO, "origem", "catalogNumber"), '"', collapse = ", ")
  DBI::dbExecute(con, sprintf("COPY (%s UNION ALL BY NAME SELECT %s FROM pla2 WHERE is_br AND NOT ja_no_ipt) TO '%s' (FORMAT PARQUET)",
                              ipt(universo$universo), sel, f_u))
  DBI::dbExecute(con, sprintf("COPY (%s UNION ALL BY NAME SELECT %s FROM pla2 WHERE sem_pais AND tem_coord AND NOT ja_no_ipt) TO '%s' (FORMAT PARQUET)",
                              ipt(universo$sem_pais), sel, f_s))
  resumo <- tibble::as_tibble(DBI::dbGetQuery(con, "
    SELECT colecao, count(*) AS n_registros, count(*) FILTER (WHERE ja_no_ipt) AS n_ja_no_ipt,
      count(*) FILTER (WHERE is_br AND NOT ja_no_ipt) AS n_universo,
      count(*) FILTER (WHERE sem_pais AND tem_coord AND NOT ja_no_ipt) AS n_sem_pais_com_coord,
      count(*) FILTER (WHERE NOT ja_no_ipt AND NOT is_br AND NOT (sem_pais AND tem_coord)) AS n_fora_universo,
      count(*) FILTER (WHERE NOT ja_no_ipt AND NOT tem_coord AND coalesce(trim(\"stateProvince\"), '') <> '') AS n_uf_sem_coord
    FROM pla2 GROUP BY 1 ORDER BY 1"))
  for (i in seq_len(nrow(meta))) {
    q <- function(onde) DBI::dbGetQuery(con, sprintf("SELECT \"occurrenceID\", \"catalogNumber\", \"scientificName\", \"stateProvince\",
      municipality, \"decimalLatitude\", \"decimalLongitude\" FROM pla2 WHERE colecao = ? AND %s ORDER BY \"catalogNumber\"", onde),
      params = list(meta$colecao[i]))
    readr::write_csv(q("NOT ja_no_ipt"), file.path(meta$dir[i], "fora_do_ipt.csv"), na = "")
    readr::write_csv(q("NOT ja_no_ipt AND NOT tem_coord AND coalesce(trim(\"stateProvince\"), '') <> ''"),
                     file.path(meta$dir[i], "uf_sem_coordenada.csv"), na = "")
  }
  list(universo = f_u, sem_pais = f_s, resumo = resumo)
}

# (instituição normalizada, catálogo normalizado) de todos os espécimes preservados de animais nos IPTs, qualquer
# país. Instituição: correção manual (dados/instituicoes_correcoes.csv) ou institutionCode do registro.
catalogos_ipt <- function(db, ctfb_db, correcoes = "dados/instituicoes_correcoes.csv", saida = file.path(INT, "catalogos_ipt.parquet")) {
  con <- abrir_db(db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  cor <- if (file.exists(correcoes)) readr::read_csv(correcoes, show_col_types = FALSE, col_types = readr::cols(.default = "c")) else
    tibble::tibble(colecao = character(), instituicao = character())
  DBI::dbWriteTable(con, "cor", as.data.frame(cor[, c("colecao", "instituicao")]), temporary = TRUE)
  DBI::dbExecute(con, sprintf("
    COPY (SELECT DISTINCT %s AS inst, %s AS cat FROM (
      SELECT coalesce(c.instituicao, o.\"institutionCode\") AS i, o.\"catalogNumber\" AS k
      FROM occurrence o LEFT JOIN ingest_runs r ON r.id = o.\"ingestRunId\"
      LEFT JOIN cor c ON c.colecao = coalesce(r.source, o.\"datasetID\")
      WHERE o.\"catalogNumber\" IS NOT NULL AND regexp_replace(lower(coalesce(o.\"basisOfRecord\", '')), '[^a-z]', '', 'g') = 'preservedspecimen')
     WHERE %s IS NOT NULL AND %s IS NOT NULL) TO '%s' (FORMAT PARQUET)",
    sql_inst_norm("i"), sql_cat_norm("k", "i"), sql_inst_norm("i"), sql_cat_norm("k", "i"), saida))
  saida
}

# registros.parquet filtrado: origem 'ipt' (análise do artigo) ou IPT + planilhas com consentimento (sugestões ao CTFB)
filtrar_registros <- function(registros, saida, colecoes_planilha = character()) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  extra <- if (length(colecoes_planilha)) sprintf(" OR colecao IN (%s)", paste0("'", gsub("'", "''", colecoes_planilha), "'", collapse = ", ")) else ""
  DBI::dbExecute(con, sprintf("COPY (SELECT * FROM read_parquet('%s') WHERE coalesce(origem, 'ipt') = 'ipt'%s) TO '%s' (FORMAT PARQUET)",
                              registros, extra, saida))
  saida
}

# CTFB: recs só com IPT + recs com IPT e planilhas consentidas. Fica a versão do IPT de cada item; o que só existe por
# causa das planilhas entra marcado (evidência não publicada) e com confiança no máximo média. Não vai ao GBIF.
combinar_ctfb <- function(ipt, com_planilhas) {
  ipt$evidencia_nao_publicada <- rep(FALSE, nrow(ipt))
  if (is.null(com_planilhas) || !nrow(com_planilhas)) return(ipt)
  novo <- com_planilhas[!com_planilhas$chave %in% ipt$chave, , drop = FALSE]
  if (!nrow(novo)) return(ipt)
  novo$evidencia_nao_publicada <- TRUE
  novo$confianca_base <- ifelse(novo$confianca_base %in% "alta", "media", novo$confianca_base)
  novo$detalhe <- paste0("Evidência não publicada (planilha de coleção sem IPT). ", novo$detalhe)
  dplyr::bind_rows(ipt, novo)
}

# Relatórios de mapeamento das planilhas de uma lista de coleções (tags "planilha:<slug>"), para a seção
# "Dados recebidos por planilha" do relatório do destinatário
relatorios_planilhas <- function(tags, dir = DIR_PLANILHAS) {
  tags <- unique(grep("^planilha:", stats::na.omit(tags), value = TRUE))
  out <- lapply(tags, function(t) {
    d <- file.path(dir, sub("^planilha:", "", t))
    rel <- tryCatch(jsonlite::read_json(file.path(d, "relatorio_mapeamento.json")), error = function(e) NULL)
    meta <- tryCatch(jsonlite::read_json(file.path(d, "metadados.json")), error = function(e) NULL)
    if (is.null(rel) || !isTRUE(meta$aprovado)) return(NULL)
    rel$rejeitadas <- NULL
    rel$arquivo <- meta$arquivo %||% rel$arquivo
    rel$consentimento <- isTRUE(meta$consentimento)
    rel$aprovado_em <- meta$aprovado_em %||% NA_character_
    rel
  })
  Filter(Negate(is.null), out)
}
