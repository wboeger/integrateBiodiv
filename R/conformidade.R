# arquitetura.md: 8. Conformidade dos IPTs com o Darwin Core (bloco D)

# Critérios de pacote (por coleção): proporção de coleções que atendem
criterios_pacote <- c(
  zip_valido = "Valid ZIP archive", meta_presente = "meta.xml present", arquivos_ok = "Files listed in meta.xml exist",
  eml_presente = "EML metadata present", eml_titulo = "EML: title", eml_resumo = "EML: abstract (50+ characters)",
  eml_criador = "EML: creator", eml_contato = "EML: contact", eml_data_publicacao = "EML: publication date",
  eml_cobertura_geografica = "EML: geographic coverage", eml_cobertura_taxonomica = "EML: taxonomic coverage",
  eml_metodos = "EML: methods", eml_citacao = "EML: preferred citation", eml_id_pacote = "EML: package identifier (version)")

# Critérios de valor: (presença = termo preenchido / registros; validade = valor correto / valor preenchido)
criterios_valor <- tibble::tribble(
  ~criterio,                                        ~tipo,      ~num,                    ~den,
  "occurrenceID filled",                            "presence", "pres_occurrenceID",     "n_registros",
  "occurrenceID unique",                            "validity", "occid_distintos",       "pres_occurrenceID",
  "basisOfRecord filled",                           "presence", "pres_basisOfRecord",    "n_registros",
  "basisOfRecord in recommended vocabulary (exact)","validity", "bor_vocab_exato",       "pres_basisOfRecord",
  "basisOfRecord in recommended vocabulary (any case)", "validity", "bor_vocab_ci",      "pres_basisOfRecord",
  "scientificName filled",                          "presence", "pres_scientificName",   "n_registros",
  "scientificName starts with a capitalized genus", "validity", "nome_inicia_genero",   "pres_scientificName",
  "scientificName without family prefix",           "validity", "nome_sem_prefixo",      "pres_scientificName",
  "scientificNameAuthorship filled",                "presence", "pres_autoria",          "n_registros",
  "authorship in zoological citation format",       "validity", "autoria_formato_iczn",  "pres_autoria",
  "eventDate filled",                               "presence", "pres_eventDate",        "n_registros",
  "eventDate in ISO 8601",                          "validity", "data_iso8601",          "pres_eventDate",
  "countryCode filled",                             "presence", "pres_countryCode",      "n_registros",
  "countryCode is ISO 3166-1 alpha-2",              "validity", "cc_iso2",               "pres_countryCode",
  "decimalLatitude filled",                         "presence", "pres_decimalLatitude",  "n_registros",
  "decimalLatitude numeric within range",           "validity", "lat_valida",            "pres_decimalLatitude",
  "decimalLongitude numeric within range",          "validity", "lon_valida",            "pres_decimalLongitude",
  "catalogNumber filled",                           "presence", "pres_catalogNumber",    "n_registros",
  "institutionCode filled",                         "presence", "pres_institutionCode",  "n_registros",
  "recordedBy filled",                              "presence", "pres_recordedBy",       "n_registros")

conformidade_dwc <- function(arq_colecoes, arq_termos, arq_ipt, resumo_col, dir = file.path(OUT, "tabelas")) {
  d_all <- readr::read_csv(arq_colecoes, show_col_types = FALSE)
  d <- if ("baixado" %in% names(d_all)) dplyr::filter(d_all, baixado %in% TRUE, !is.na(n_registros)) else dplyr::filter(d_all, !is.na(n_registros))
  d$nome_sem_prefixo <- d$pres_scientificName - d$nome_com_prefixo
  n_col <- nrow(d)

  pacote <- tibble::tibble(criterio = unname(criterios_pacote),
                           n_colecoes = vapply(names(criterios_pacote), function(k) sum(d[[k]] %in% TRUE), numeric(1))) |>
    dplyr::mutate(pct = 100 * n_colecoes / n_col)

  valores <- purrr::pmap_dfr(criterios_valor, function(criterio, tipo, num, den) {
    n <- d[[num]]; m <- d[[den]]; ok <- !is.na(n) & !is.na(m) & m > 0
    tibble::tibble(criterio = criterio, tipo = tipo,
                   pct_registros = 100 * sum(n[ok], na.rm = TRUE) / max(sum(m[ok], na.rm = TRUE), 1),
                   mediana_colecoes = stats::median(100 * n[ok] / m[ok], na.rm = TRUE),
                   n_colecoes_95 = sum(n[ok] / m[ok] >= 0.95, na.rm = TRUE), n_colecoes_avaliadas = sum(ok))
  })
  readr::write_csv(valores, file.path(dir, "conformidade_dwc_valores.csv"))
  readr::write_csv(pacote, file.path(dir, "conformidade_dwc_pacote.csv"))

  # Pontuações por coleção e relação com os problemas encontrados nas análises principais
  frac <- function(n, m) ifelse(m > 0, n / m, NA_real_)
  d$completude <- rowMeans(cbind(frac(d$pres_catalogNumber, d$n_registros), frac(d$pres_eventDate, d$n_registros),
                                 frac(d$pres_decimalLatitude, d$n_registros), frac(d$pres_recordedBy, d$n_registros),
                                 frac(d$pres_scientificName, d$n_registros)), na.rm = TRUE)
  d$validade <- rowMeans(cbind(frac(d$bor_vocab_exato, d$pres_basisOfRecord), frac(d$data_iso8601, d$pres_eventDate),
                               frac(d$lat_valida, d$pres_decimalLatitude), frac(d$nome_inicia_genero, d$pres_scientificName),
                               frac(d$nome_sem_prefixo, d$pres_scientificName)), na.rm = TRUE)
  rel <- dplyr::inner_join(d[, c("colecao", "n_registros", "completude", "validade")],
                           resumo_col[, c("colecao", "pct_prob_tax", "pct_prob_geo", "pct_so_genero")], by = "colecao",
                           suffix = c("", "_res")) |> dplyr::filter(n_registros >= 1000)
  rho <- function(x, y) { t <- suppressWarnings(stats::cor.test(x, y, method = "spearman", exact = FALSE)); c(rho = unname(t$estimate), p = t$p.value) }
  relacao <- dplyr::bind_rows(
    tibble::tibble(par = "value validity vs taxonomic problem", n = nrow(rel), !!!as.list(rho(rel$validade, rel$pct_prob_tax))),
    tibble::tibble(par = "value validity vs geographic problem", n = sum(!is.na(rel$pct_prob_geo)),
                   !!!as.list(rho(rel$validade[!is.na(rel$pct_prob_geo)], rel$pct_prob_geo[!is.na(rel$pct_prob_geo)]))),
    tibble::tibble(par = "completeness vs genus-only share", n = nrow(rel), !!!as.list(rho(rel$completude, rel$pct_so_genero))))
  readr::write_csv(relacao, file.path(dir, "conformidade_dwc_relacao_problemas.csv"))

  termos <- readr::read_csv(arq_termos, show_col_types = FALSE)
  licencas <- dplyr::count(d, licenca = dplyr::coalesce(eml_licenca, "not stated"), name = "n_colecoes") |> dplyr::arrange(dplyr::desc(n_colecoes))

  # Recuperação possível: coordenadas com vírgula decimal descartadas na carga
  virgula <- dplyr::filter(d, coord_virgula > 0) |> dplyr::arrange(dplyr::desc(coord_virgula)) |>
    dplyr::select(colecao, n_registros, coord_virgula)
  readr::write_csv(virgula, file.path(dir, "conformidade_dwc_coord_virgula.csv"))

  ipt <- NULL
  if (file.exists(arq_ipt)) {
    a <- readr::read_csv(arq_ipt, show_col_types = FALSE) |> dplyr::filter(!is.na(colecao))
    ipt <- list(achados = a, resumo = dplyr::count(a, id, severidade, name = "n_recursos") |> dplyr::arrange(severidade, dplyr::desc(n_recursos)),
                n_recursos = dplyr::n_distinct(a$colecao))
    readr::write_csv(ipt$resumo, file.path(dir, "ipt_saude_resumo.csv"))
  }
  list(n_colecoes = n_col, n_colecoes_tentadas = nrow(d_all), n_registros = sum(d$n_registros, na.rm = TRUE),
       pacote = pacote, valores = valores, licencas = licencas,
       termos_fora = termos, n_colecoes_termos_fora = sum(d$n_termos_fora_dwc > 0, na.rm = TRUE), relacao = relacao, virgula = virgula,
       ipt = ipt, pontuacao = d[, c("colecao", "n_registros", "completude", "validade")])
}

fig_conformidade <- function(cd) {
  v <- cd$valores |> dplyr::mutate(pct_col = 100 * n_colecoes_95 / n_colecoes_avaliadas,
                                   criterio = stats::reorder(criterio, pct_col))
  ggplot2::ggplot(v, ggplot2::aes(pct_col, criterio, fill = tipo)) + ggplot2::geom_col() +
    ggplot2::scale_fill_manual(values = c(presence = "grey70", validity = "grey25"), labels = c(presence = "Filled", validity = "Valid when filled"), name = NULL) +
    ggplot2::labs(x = "% of collections in which at least 95% of records meet the criterion", y = NULL) +
    ggplot2::theme_minimal(base_size = 10) + ggplot2::theme(legend.position = "bottom")
}
