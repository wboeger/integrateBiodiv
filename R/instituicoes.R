# arquitetura.md: 6.3 e 6.4 (critério de coleções independentes) e 10. Sistema de recomendações
# Decisão do Walter (02/12/2026): "coleções independentes" = INSTITUIÇÕES distintas. Dois recursos IPT
# da mesma instituição (ex.: MPEG Ophidia e MPEG Lacertilia) contam como uma só fonte de evidência.
# A instituição de cada recurso vem, nesta ordem:
#   0. planilha de coleção sem IPT (colecao "planilha:<slug>"): a instituição declarada no envio (metadados.json);
#   1. dados/instituicoes_correcoes.csv (colecao, instituicao), revisão manual;
#   2. institutionCode majoritário no recurso (> 50% dos registros), normalizado;
#   3. organização publicadora no GBIF (dados/ipts_candidatos.csv, coluna instituicao);
#   4. o próprio recurso (sem informação: conta como instituição própria).

normaliza_inst <- function(x) {
  x <- toupper(trimws(iconv(x, to = "ASCII//TRANSLIT")))
  x <- gsub("[^A-Z0-9]+", " ", x)
  x <- trimws(gsub("\\s+", " ", x))
  x[x %in% c("", "NA", "NULL", "NONE", "S N", "SN")] <- NA_character_
  x
}

# Pura: escolhe a instituição de cada coleção a partir das contagens de institutionCode
# cod : colecao, institutionCode, n   | pub : colecao, instituicao   | cor : colecao, instituicao
# pla : colecao, instituicao das planilhas aprovadas (arquitetura.md: Entrada por planilha), prioridade máxima
escolher_instituicao <- function(colecoes, cod = NULL, pub = NULL, cor = NULL, min_frac = 0.5, pla = NULL) {
  out <- tibble::tibble(colecao = unique(colecoes), instituicao = NA_character_, fonte = NA_character_)
  usa <- function(d, fonte) {
    if (is.null(d) || !nrow(d)) return(invisible())
    m <- match(out$colecao, d$colecao)
    ok <- is.na(out$instituicao) & !is.na(m) & !is.na(d$instituicao[m])
    out$instituicao[ok] <<- d$instituicao[m[ok]]
    out$fonte[ok] <<- fonte
  }
  if (!is.null(pla)) usa(dplyr::mutate(pla, instituicao = normaliza_inst(instituicao)), "planilha")
  usa(cor, "correcao_manual")
  if (!is.null(cod) && nrow(cod)) {
    cod$institutionCode <- normaliza_inst(cod$institutionCode)
    tot <- dplyr::summarise(dplyr::group_by(cod, colecao), total = sum(n), .groups = "drop")
    top <- cod |> dplyr::filter(!is.na(institutionCode)) |> dplyr::group_by(colecao, institutionCode) |>
      dplyr::summarise(n = sum(n), .groups = "drop") |> dplyr::group_by(colecao) |> dplyr::slice_max(n, n = 1, with_ties = FALSE) |>
      dplyr::ungroup() |> dplyr::left_join(tot, by = "colecao") |> dplyr::filter(n / total > min_frac)
    usa(dplyr::transmute(top, colecao, instituicao = institutionCode), "institutionCode")
  }
  if (!is.null(pub)) usa(dplyr::mutate(pub, instituicao = normaliza_inst(instituicao)), "publicador_gbif")
  sem <- is.na(out$instituicao)
  out$instituicao[sem] <- paste0("RECURSO:", out$colecao[sem]); out$fonte[sem] <- "proprio_recurso"
  out
}

# Leitura: grava dados/intermediarios/instituicoes.parquet (lido também pelo Python) e uma tabela para revisão
instituicoes_colecoes <- function(universo, ipts_cand = "dados/ipts_candidatos.csv",
                                  correcoes = "dados/instituicoes_correcoes.csv", saida = file.path(INT, "instituicoes.parquet"),
                                  planilhas = NULL) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  cod <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf(
    "SELECT colecao, \"institutionCode\", count(*) AS n FROM read_parquet('%s') GROUP BY 1, 2", universo)))
  pub <- if (file.exists(ipts_cand)) readr::read_csv(ipts_cand, show_col_types = FALSE, col_types = readr::cols(.default = "c")) |>
    dplyr::transmute(colecao = tag, instituicao) |> dplyr::distinct(colecao, .keep_all = TRUE)
  cor <- if (file.exists(correcoes)) readr::read_csv(correcoes, show_col_types = FALSE, col_types = readr::cols(.default = "c"))
  inst <- escolher_instituicao(unique(cod$colecao), cod, pub, cor, pla = planilhas)
  dir.create(dirname(saida), showWarnings = FALSE, recursive = TRUE)
  arrow::write_parquet(inst, saida)
  dir.create(file.path(OUT, "tabelas"), showWarnings = FALSE, recursive = TRUE)
  readr::write_csv(dplyr::arrange(inst, instituicao, colecao), file.path(OUT, "tabelas", "instituicoes_colecoes.csv"))
  saida
}
