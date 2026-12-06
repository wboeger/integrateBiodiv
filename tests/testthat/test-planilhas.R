# arquitetura.md: Entrada por planilha (coleções sem IPT). Dados sintéticos.
source(file.path(raiz, "R", "universo.R")); source(file.path(raiz, "R", "planilhas.R"))

universo_falso <- function(dir) {
  u <- tibble::tibble(occurrenceID = c("urn:a:1", "urn:a:2"), colecao = "ipt_mz_peixes", institutionCode = "MZ",
                      collectionCode = "PEIXES", datasetName = NA_character_, scientificName = c("Astyanax lacustris", "Hypostomus sp."),
                      scientificNameAuthorship = NA_character_, genus = c("Astyanax", "Hypostomus"), specificEpithet = c("lacustris", NA),
                      infraspecificEpithet = NA_character_, taxonRank = NA_character_, class = "Actinopterygii", order = NA_character_,
                      family = NA_character_, decimalLatitude = -25.4, decimalLongitude = -49.2, coordinateUncertaintyInMeters = NA_real_,
                      geodeticDatum = NA_character_, year = 2000L, stateProvince = "PR", municipality = NA_character_, country = "Brasil",
                      countryCode = "BR", hasSuspectCoordinates = NA, coord_origem = "decimal")
  f_u <- file.path(dir, "universo.parquet"); f_s <- file.path(dir, "sem_pais.parquet")
  arrow::write_parquet(u, f_u); arrow::write_parquet(u[0, ], f_s)
  list(universo = f_u, sem_pais = f_s)
}

planilha_falsa <- function(dir, slug = "mz-peixes-velhos", inst = "MZ", consent = TRUE, aprovado = TRUE) {
  d <- file.path(dir, slug); dir.create(d, recursive = TRUE, showWarnings = FALSE)
  arrow::write_parquet(tibble::tibble(
    occurrenceID = paste0("urn:planilha:mz:pv:", 1:4), catalogNumber = c("MZ 0001", "MZ 77", "MZ 78", "MZ 79"),
    scientificName = c("Astyanax lacustris", "Astyanax bimaculatus", "Rhamdia quelen", "Rhamdia quelen"),
    genus = c("Astyanax", "Astyanax", "Rhamdia", "Rhamdia"), specificEpithet = c("lacustris", "bimaculatus", "quelen", "quelen"),
    decimalLatitude = c(-25.4, -23.5, NA, -10), decimalLongitude = c(-49.2, -46.6, NA, -40),
    stateProvince = c("PR", "SP", "RS", NA), country = c("Brasil", "Brasil", "Brasil", NA), year = c(1990L, 1991L, NA, 1993L),
    basisOfRecord = "PreservedSpecimen", kingdom = "Animalia"), file.path(d, "registros.parquet"))
  jsonlite::write_json(list(slug = slug, colecao = paste0("planilha:", slug), instituicao = inst, nome_colecao = "Peixes velhos",
                            consentimento = consent, aprovado = aprovado, arquivo = "peixes.xlsx"),
                       file.path(d, "metadados.json"), auto_unbox = TRUE)
  d
}

test_that("só planilhas aprovadas entram; o README garante vetor não vazio", {
  dir <- file.path(tempdir(), "pla_aprov"); unlink(dir, recursive = TRUE); dir.create(dir)
  writeLines("x", file.path(dir, "README.md"))
  expect_equal(basename(planilhas_aprovadas(dir)), "README.md")
  planilha_falsa(dir, "a-ok"); planilha_falsa(dir, "b-pendente", aprovado = FALSE)
  arq <- planilhas_aprovadas(dir)
  expect_true(any(grepl("a-ok/registros.parquet", arq))); expect_false(any(grepl("b-pendente", arq)))
  m <- ler_planilhas_meta(arq)
  expect_equal(m$colecao, "planilha:a-ok"); expect_true(m$consentimento); expect_equal(m$instituicao, "MZ")
  expect_equal(nrow(ler_planilhas_meta(file.path(dir, "README.md"))), 0)
})

test_that("universo_todos une IPT e planilha, tira o que já está no IPT e marca a origem", {
  dir <- file.path(tempdir(), "pla_univ"); unlink(dir, recursive = TRUE); dir.create(dir)
  u <- universo_falso(dir)
  planilha_falsa(dir)
  meta <- ler_planilhas_meta(planilhas_aprovadas(dir))
  # catálogo do IPT: MZ "1" (= "MZ 0001" normalizado, sem sigla e sem zeros)
  cat_ipt <- file.path(dir, "cat.parquet"); arrow::write_parquet(tibble::tibble(inst = "MZ", cat = "1"), cat_ipt)
  r <- universo_com_planilhas(u, meta, cat_ipt, dir_saida = dir)
  t <- arrow::read_parquet(r$universo)
  expect_equal(sum(t$origem == "ipt"), 2)
  pla <- t[t$origem == "planilha", ]
  expect_setequal(pla$catalogNumber, c("MZ 77", "MZ 78"))         # MZ 0001 já no IPT; MZ 79 sem país
  expect_true(all(pla$colecao == "planilha:mz-peixes-velhos"))
  sp <- arrow::read_parquet(r$sem_pais)
  expect_equal(sp$catalogNumber, "MZ 79")                          # sem país, com coordenada
  expect_equal(r$resumo$n_ja_no_ipt, 1); expect_equal(r$resumo$n_universo, 2); expect_equal(r$resumo$n_uf_sem_coord, 1)
  fora <- readr::read_csv(file.path(dir, "mz-peixes-velhos", "fora_do_ipt.csv"), show_col_types = FALSE)
  expect_equal(nrow(fora), 3)
  expect_equal(readr::read_csv(file.path(dir, "mz-peixes-velhos", "uf_sem_coordenada.csv"), show_col_types = FALSE)$catalogNumber, "MZ 78")
  # sem planilhas: cópia do universo do IPT com origem
  r0 <- universo_com_planilhas(u, meta[0, ], cat_ipt, dir_saida = dir)
  expect_equal(unique(arrow::read_parquet(r0$universo)$origem), "ipt")
})

test_that("normalização do catálogo é conservadora", {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  n <- function(cat, inst) DBI::dbGetQuery(con, sprintf("SELECT %s AS x", sql_cat_norm(sprintf("'%s'", cat), sprintf("'%s'", inst))))$x
  expect_equal(n("MZ 0001", "MZ"), "1"); expect_equal(n("0001", "MZ"), "1"); expect_equal(n("mz-1", "MZ"), "1")
  expect_equal(n("1a", "MZ"), "1A"); expect_false(identical(n("12", "MZ"), n("1-2b", "MZ")))
  expect_true(is.na(n("000", "MZ")))
})

test_that("instituição declarada na planilha tem prioridade máxima", {
  i <- escolher_instituicao(c("planilha:x", "ipt_y"), cor = tibble::tibble(colecao = "planilha:x", instituicao = "OUTRA"),
                            pla = tibble::tibble(colecao = "planilha:x", instituicao = "ufpr"))
  expect_equal(i$instituicao[i$colecao == "planilha:x"], "UFPR"); expect_equal(i$fonte[i$colecao == "planilha:x"], "planilha")
  expect_equal(i$fonte[i$colecao == "ipt_y"], "proprio_recurso")
})

test_that("CTFB: item só da planilha é marcado e limitado a média; item do IPT fica como está", {
  ipt <- tibble::tibble(chave = "CTFB-02|1|PR", codigo = "CTFB-02", detalhe = "x", confianca_base = "alta")
  pla <- tibble::tibble(chave = c("CTFB-02|1|PR", "CTFB-02|1|SC"), codigo = "CTFB-02", detalhe = c("y", "z"), confianca_base = "alta")
  r <- combinar_ctfb(ipt, pla)
  expect_equal(nrow(r), 2)
  expect_equal(r$confianca_base[r$chave == "CTFB-02|1|PR"], "alta"); expect_false(r$evidencia_nao_publicada[1])
  sc <- r[r$chave == "CTFB-02|1|SC", ]
  expect_true(sc$evidencia_nao_publicada); expect_equal(sc$confianca_base, "media"); expect_match(sc$detalhe, "Evidência não publicada")
  expect_false(combinar_ctfb(ipt, NULL)$evidencia_nao_publicada)
})

test_that("voucher de planilha não ganha link do GBIF", {
  recs <- tibble::tibble(voucher_occurrenceIDs = "urn:a:1 | urn:planilha:x:1", voucher_catalogos = "1 | MZ 77",
                         voucher_colecoes = "ipt_mz_peixes | planilha:mz-peixes-velhos")
  v <- links_vouchers(recs, tibble::tibble(tag = "ipt_mz_peixes", gbif_key = "k1"))$vouchers_gbif
  expect_match(v, "dataset_key=k1"); expect_true(endsWith(v, SEP_VOUCHER))   # segundo voucher: sem link
})

test_that("filtrar_registros separa IPT e planilhas com consentimento", {
  dir <- file.path(tempdir(), "pla_filtro"); dir.create(dir, showWarnings = FALSE)
  f <- file.path(dir, "r.parquet")
  arrow::write_parquet(tibble::tibble(occurrenceID = 1:3, colecao = c("ipt", "planilha:a", "planilha:b"),
                                      origem = c("ipt", "planilha", "planilha")), f)
  expect_equal(nrow(arrow::read_parquet(filtrar_registros(f, file.path(dir, "i.parquet")))), 1)
  expect_equal(arrow::read_parquet(filtrar_registros(f, file.path(dir, "c.parquet"), "planilha:a"))$colecao, c("ipt", "planilha:a"))
})
