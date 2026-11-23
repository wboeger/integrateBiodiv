# arquitetura.md: 2. Filtrar o universo de análise
# Filtra no próprio DuckDB (milhões de linhas) e grava Parquet; o R só lê
# contagens e, depois, as colunas de que precisa.

abrir_db <- function(db) DBI::dbConnect(duckdb::duckdb(), db, read_only = TRUE)

COLS_UNIVERSO <- c(
  "occurrenceID", "colecao", "institutionCode", "collectionCode", "datasetName",
  "scientificName", "scientificNameAuthorship", "genus", "specificEpithet",
  "infraspecificEpithet", "taxonRank", "class", "order", "family",
  "decimalLatitude", "decimalLongitude", "coordinateUncertaintyInMeters",
  "geodeticDatum", "year", "stateProvince", "municipality", "country",
  "countryCode", "hasSuspectCoordinates", "coord_origem"
)

# arquitetura.md: 2.1-2.4
construir_universo <- function(db, dir_saida = "dados/intermediarios", ctfb_db = "dados/ctfb/ctfb.duckdb") {
  con <- abrir_db(db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  dir.create(dir_saida, showWarnings = FALSE, recursive = TRUE)
  # CTFB (fauna) fica em banco próprio: os taxonID dele colidem com os da Flora no banco principal
  DBI::dbExecute(con, sprintf("ATTACH '%s' AS ctfb (READ_ONLY)", ctfb_db))
  cols <- paste0('o."', setdiff(COLS_UNIVERSO, "colecao"), '"', collapse = ", ")

  # Coordenadas: decimalLatitude/Longitude; na falta do par, verbatimLatitude/Longitude quando for um
  # número simples (aceita vírgula decimal) ou graus-minutos-segundos com hemisfério (S/W/O). UTM e formatos sem símbolo de grau não são lidos.
  num <- function(v) gsub("@V@", v, fixed = TRUE, r"(CASE
      WHEN regexp_matches(trim(@V@), '^-?[0-9]+([.,][0-9]+)?$') THEN try_cast(replace(trim(@V@), ',', '.') AS DOUBLE)
      WHEN regexp_matches(trim(@V@), '^-?\s*[0-9]+([.,][0-9]+)?\s*[°º]') THEN
        (CASE WHEN regexp_matches(upper(trim(@V@)), '(^-)|([SWO]\s*$)') THEN -1 ELSE 1 END) *
        (try_cast(regexp_extract_all(replace(trim(@V@), ',', '.'), '[0-9]+(\.[0-9]+)?', 0)[1] AS DOUBLE)
         + coalesce(try_cast(regexp_extract_all(replace(trim(@V@), ',', '.'), '[0-9]+(\.[0-9]+)?', 0)[2] AS DOUBLE), 0) / 60
         + coalesce(try_cast(regexp_extract_all(replace(trim(@V@), ',', '.'), '[0-9]+(\.[0-9]+)?', 0)[3] AS DOUBLE), 0) / 3600) END)")
  DBI::dbExecute(con, sprintf("
    CREATE TEMP VIEW occ AS
    WITH p AS (SELECT *, %s AS v_lat0, %s AS v_lon0 FROM occurrence),
    q AS (SELECT *, CASE WHEN abs(v_lat0) <= 90 AND abs(v_lon0) <= 180 THEN v_lat0 END AS v_lat,
                    CASE WHEN abs(v_lat0) <= 90 AND abs(v_lon0) <= 180 THEN v_lon0 END AS v_lon FROM p)
    SELECT * EXCLUDE (\"decimalLatitude\", \"decimalLongitude\", v_lat0, v_lon0, v_lat, v_lon),
      CASE WHEN \"decimalLatitude\" IS NOT NULL AND \"decimalLongitude\" IS NOT NULL THEN \"decimalLatitude\"
           WHEN v_lat IS NOT NULL AND v_lon IS NOT NULL THEN v_lat END AS \"decimalLatitude\",
      CASE WHEN \"decimalLatitude\" IS NOT NULL AND \"decimalLongitude\" IS NOT NULL THEN \"decimalLongitude\"
           WHEN v_lat IS NOT NULL AND v_lon IS NOT NULL THEN v_lon END AS \"decimalLongitude\",
      CASE WHEN \"decimalLatitude\" IS NOT NULL AND \"decimalLongitude\" IS NOT NULL THEN 'decimal'
           WHEN v_lat IS NOT NULL AND v_lon IS NOT NULL THEN 'verbatim' END AS coord_origem
    FROM q", num('"verbatimLatitude"'), num('"verbatimLongitude"')))

  # 2.1 kingdom: campo do registro; na falta, kingdom do nome (taxon/CTFB)
  # 2.2 basisOfRecord normalizado; 2.3 country harmonizado (Brasil/Brazil/BR/BRA)
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE base AS
    WITH k AS (
      SELECT lower(\"canonicalName\") AS nome, any_value(kingdom) AS kingdom
      FROM (SELECT \"canonicalName\", kingdom FROM ctfb.taxon UNION ALL SELECT \"canonicalName\", kingdom FROM main.taxon)
      WHERE kingdom IS NOT NULL GROUP BY 1),
    kg AS (
      SELECT lower(genus) AS genero, any_value(kingdom) AS kingdom
      FROM (SELECT genus, kingdom FROM ctfb.taxon UNION ALL SELECT genus, kingdom FROM main.taxon)
      WHERE kingdom IS NOT NULL AND genus IS NOT NULL GROUP BY 1 HAVING count(DISTINCT kingdom) = 1)
    SELECT coalesce(r.source, o.\"datasetID\", 'desconhecida') AS colecao, %s,
      coalesce(
        CASE WHEN lower(trim(o.kingdom)) LIKE 'anim%%' THEN 'Animalia'
             WHEN lower(trim(o.kingdom)) IN ('plantae', 'fungi', 'protozoa', 'chromista', 'bacteria', 'archaea', 'viruses')
               THEN trim(o.kingdom) END,
        k.kingdom, kg.kingdom) AS kingdom_final,
      regexp_replace(lower(coalesce(o.\"basisOfRecord\", '')), '[^a-z]', '', 'g') AS basis,
      (upper(trim(coalesce(o.\"countryCode\", ''))) IN ('BR', 'BRA')
        OR regexp_replace(lower(strip_accents(coalesce(o.country, ''))), '[^a-z]', '', 'g')
           IN ('br', 'bra')
        OR regexp_matches(lower(strip_accents(coalesce(o.country, ''))), 'brasil|brazil')) AS is_br,
      (coalesce(trim(o.country), '') = '' AND coalesce(trim(o.\"countryCode\"), '') = '') AS sem_pais,
      (o.\"decimalLatitude\" IS NOT NULL AND o.\"decimalLongitude\" IS NOT NULL) AS tem_coord
    FROM occ o
    LEFT JOIN ingest_runs r ON r.id = o.\"ingestRunId\"
    LEFT JOIN k ON k.nome = lower(trim(coalesce(o.genus, '') || ' ' || coalesce(o.\"specificEpithet\", '')))
    LEFT JOIN kg ON kg.genero = lower(trim(coalesce(o.genus, '')))
  ", cols))

  contagem <- DBI::dbGetQuery(con, "
    SELECT colecao,
      count(*) AS n_total,
      count(*) FILTER (WHERE kingdom_final IS NULL) AS n_kingdom_desconhecido,
      count(*) FILTER (WHERE lower(kingdom_final) = 'animalia') AS n_animalia,
      count(*) FILTER (WHERE lower(kingdom_final) = 'animalia' AND basis = 'materialsample') AS n_materialsample,
      count(*) FILTER (WHERE lower(kingdom_final) = 'animalia' AND basis = 'fossilspecimen') AS n_fossilspecimen,
      count(*) FILTER (WHERE lower(kingdom_final) = 'animalia' AND basis = 'preservedspecimen') AS n_preservado,
      count(*) FILTER (WHERE lower(kingdom_final) = 'animalia' AND basis = 'preservedspecimen' AND is_br) AS n_universo,
      count(*) FILTER (WHERE lower(kingdom_final) = 'animalia' AND basis = 'preservedspecimen' AND sem_pais AND tem_coord) AS n_sem_pais_com_coord
    FROM base GROUP BY colecao ORDER BY n_total DESC")

  filtro <- "lower(kingdom_final) = 'animalia' AND basis = 'preservedspecimen'"
  sel <- paste0('"', COLS_UNIVERSO, '"', collapse = ", ")
  f_univ <- file.path(dir_saida, "universo.parquet")
  f_sp <- file.path(dir_saida, "sem_pais.parquet")
  DBI::dbExecute(con, sprintf("COPY (SELECT %s FROM base WHERE %s AND is_br) TO '%s' (FORMAT PARQUET)", sel, filtro, f_univ))
  DBI::dbExecute(con, sprintf("COPY (SELECT %s FROM base WHERE %s AND sem_pais AND tem_coord) TO '%s' (FORMAT PARQUET)", sel, filtro, f_sp))
  list(contagem = tibble::as_tibble(contagem), universo = f_univ, sem_pais = f_sp)
}

# arquitetura.md: 1.2 Registrar data e versão do snapshot (inclui versão do CTFB e das fontes)
info_snapshot <- function(db, ipt_sources_csv, ctfb_db) {
  con <- abrir_db(db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  runs <- DBI::dbGetQuery(con, 'SELECT source, tipo, status, "dwcaVersion", "dwcaPubDate", "finishedAt", "recordsUpserted"
                                FROM ingest_runs ORDER BY "finishedAt"')
  con2 <- abrir_db(ctfb_db); on.exit(DBI::dbDisconnect(con2, shutdown = TRUE), add = TRUE)
  ctfb <- DBI::dbGetQuery(con2, 'SELECT "dwcaVersion", "dwcaPubDate", "recordsInserted" FROM ingest_runs WHERE status = \'success\'')
  list(data_snapshot = format(file.mtime(db), "%Y-%m-%d %H:%M"),
       md5_duckdb_tamanho_bytes = file.size(db),
       md5_ipt_sources = unname(tools::md5sum(ipt_sources_csv)),
       n_fontes_csv = nrow(readr::read_csv(ipt_sources_csv, show_col_types = FALSE)),
       ctfb_versao = utils::tail(ctfb$dwcaVersion, 1), ctfb_pubdate = utils::tail(ctfb$dwcaPubDate, 1),
       execucoes = table(runs$status),
       fontes_com_erro = runs[runs$status != "success", c("source", "status")],
       fontes_versao = runs[runs$tipo == "ocorrencias", c("source", "dwcaVersion", "dwcaPubDate")])
}

# Problemas encontrados nas listas/fontes IPT (para o uso da análise e devolutiva aos curadores)
problemas_ipt <- function(db, ipt_sources_csv, dir = file.path(OUT, "tabelas"), dir_log = "dados/intermediarios") {
  con <- abrir_db(db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  runs <- DBI::dbGetQuery(con, 'SELECT source, tipo, status, "dwcaUrl", "recordsRead", "recordsRejected",
                                "recordsUpserted", "errorMessage", "finishedAt" FROM ingest_runs')
  runs <- runs |> dplyr::group_by(source) |> dplyr::slice_max(finishedAt, n = 1, with_ties = FALSE) |> dplyr::ungroup()
  falhas <- runs |> dplyr::filter(status != "success" | recordsRejected > 0) |>
    dplyr::mutate(
      problema = dplyr::case_when(
        grepl("404", errorMessage) ~ "download: 404 (recurso ou IPT não existe mais)",
        grepl("503|server error", errorMessage) ~ "download: 503 (IPT indisponível)",
        grepl("download", errorMessage) ~ "download: outra falha",
        grepl("malformada", errorMessage) ~ "DwC-A malformado (colunas deslocadas; todas as linhas rejeitadas)",
        recordsRejected > 0 ~ "DwC-A com linhas rejeitadas (parcialmente carregado)",
        status != "success" ~ "falha na ingestão",
        TRUE ~ NA_character_),
      colecao = source) |>
    dplyr::select(colecao, problema, recordsRead, recordsRejected, recordsUpserted, dwcaUrl, errorMessage) |>
    dplyr::arrange(problema, colecao)
  ler <- function(f) if (file.exists(file.path(dir_log, f))) readr::read_csv(file.path(dir_log, f), show_col_types = FALSE) else NULL
  src <- readr::read_csv(ipt_sources_csv, show_col_types = FALSE)
  out <- list(
    falhas = falhas,
    resumo_falhas = dplyr::count(falhas, problema, name = "n_fontes"),
    relocadas = ler("ipt_sources_relocadas.csv"),
    removidas_sem_endereco = ler("ipt_sources_removidas.csv"),
    removidas_nao_animalia = ler("ipt_sources_nao_animalia.csv"),
    n_sem_kingdom = sum(src$tipo == "ocorrencias" & is.na(src$kingdom)),
    n_ocorrencia = sum(src$tipo == "ocorrencias"))
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  readr::write_csv(falhas, file.path(dir, "problemas_ipt.csv"))
  out
}
