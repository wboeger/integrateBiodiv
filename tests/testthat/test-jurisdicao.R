# arquitetura.md: 4.1 Dentro do Brasil? (quatro zonas de jurisdição; decisão de 04/12/2026)
# Polígonos fictícios, sem rede: terra | águas interiores | mar territorial | ZEE | plataforma | fora (de oeste para leste).
source(file.path(raiz, "R", "geografia.R"))

quadrado <- function(x0, x1, y0 = -10, y1 = -5)
  sf::st_sfc(sf::st_polygon(list(rbind(c(x0, y0), c(x1, y0), c(x1, y1), c(x0, y1), c(x0, y0)))), crs = 4326)

poly_teste <- function() {
  uf <- sf::st_sf(SIGLA_UF = "XX", NM_UF = "Teste", NM_REGIAO = "Norte", geometry = quadrado(-50, -45))
  list(uf = uf, ai = quadrado(-45, -44), mt12 = quadrado(-44, -43), zee = quadrado(-44, -40), ecs = quadrado(-40, -38))
}

test_that("zona_jurisdicao agrupa as classes nas quatro zonas", {
  z <- zona_jurisdicao(c("terra", "aguas_interiores", "mar_territorial", "zee", "plataforma", "fora"))
  expect_equal(as.character(z), c("terra_aguas_interiores", "terra_aguas_interiores", "mar_territorial",
                                  "zee_plataforma", "zee_plataforma", "fora_jurisdicao"))
  expect_equal(levels(z), ZONAS_JURISDICAO)
})

test_that("classificar_geo atribui zona, incerteza e inversão", {
  d <- data.frame(lat = c(-7, -7, -7, -7, -7, -7, -7, -47),
                  lon = c(-47, -44.5, -43.5, -41, -39, -35, -37.95, -7),
                  inc = c(NA, NA, NA, NA, NA, NA, 20000, NA))
  g <- classificar_geo(d, poly_teste())
  expect_equal(g$classe, c("terra", "aguas_interiores", "mar_territorial", "zee", "plataforma", "fora", "fora", "fora"))
  expect_equal(g$zona_jur, c("terra_aguas_interiores", "terra_aguas_interiores", "mar_territorial", "zee_plataforma",
                             "zee_plataforma", "fora_jurisdicao", "fora_jurisdicao", "fora_jurisdicao"))
  expect_equal(g$uf[1], "XX")
  expect_equal(g$dentro_terra, c(TRUE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE))
  expect_equal(g$dentro_br, c(TRUE, TRUE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE))
  expect_equal(g$dentro_zee, c(TRUE, TRUE, TRUE, TRUE, FALSE, FALSE, FALSE, FALSE))
  expect_equal(g$dentro_jur, c(TRUE, TRUE, TRUE, TRUE, TRUE, FALSE, FALSE, FALSE))
  # 7: a ~5,5 km da plataforma, incerteza de 20 km: toca a jurisdição, não a terra
  expect_true(g$toca_jur[7]); expect_false(g$toca_terra[7]); expect_false(g$toca_br[7])
  expect_false(g$toca_jur[6])
  # 8: lat/lon trocadas cai na terra
  expect_equal(g$inversao[8], "troca_lat_lon")
  expect_true(is.na(g$inversao[1]))
})

test_that("erro estrito: só fora da jurisdição; anfíbios só terra e águas interiores", {
  skip_if_not_installed("duckdb")
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  x <- data.frame(
    caso = c("anfibio_mar", "anfibio_terra", "peixe_mar", "peixe_zee", "peixe_fora", "peixe_fora_toca", "sem_coord", "anfibio_toca_terra"),
    classe = c("Amphibia", "Amphibia", "Actinopterygii", "Actinopterygii", "Actinopterygii", "Actinopterygii", "Insecta", "Amphibia"),
    tem_coord = c(TRUE, TRUE, TRUE, TRUE, TRUE, TRUE, FALSE, TRUE),
    dentro_terra = c(FALSE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE),
    toca_terra = c(FALSE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE),
    dentro_jur = c(TRUE, TRUE, TRUE, TRUE, FALSE, FALSE, FALSE, TRUE),
    toca_jur = c(TRUE, TRUE, TRUE, TRUE, FALSE, TRUE, FALSE, TRUE))
  DBI::dbWriteTable(con, "x", x)
  r <- DBI::dbGetQuery(con, sprintf("SELECT caso, %s AS fora FROM x c", sql_fora_jurisdicao("c.")))
  esperado <- c(anfibio_mar = TRUE, anfibio_terra = FALSE, peixe_mar = FALSE, peixe_zee = FALSE, peixe_fora = TRUE,
                peixe_fora_toca = FALSE, sem_coord = FALSE, anfibio_toca_terra = FALSE)
  expect_equal(setNames(r$fora, r$caso)[names(esperado)], esperado)
})

test_that("COL-05 usa fora_jurisdicao e explica a regra dos anfíbios", {
  r <- fx_registros()
  r$fora_jurisdicao <- c(rep(FALSE, 8), TRUE, FALSE)  # o registro 5 (fora_brasil) passa a valer; o 9 é erro estrito
  r$area_valida <- c(rep("amazonia_azul", 8), "terra_aguas_interiores", "amazonia_azul")
  r$fora_zee <- TRUE; r$fora_recorte <- TRUE           # reservas ignoradas quando fora_jurisdicao existe
  lim <- limite_col05(r)
  expect_equal(lim$limite, "jurisdicao")
  col <- regras_colecoes(r, fx_ausentes(), fx_ufw())
  expect_equal(col$occurrenceID[col$codigo == "COL-05"], "urn:occ:09")
  expect_match(col$detalhe[col$codigo == "COL-05"], "anfíbios")
  r$area_valida[9] <- "amazonia_azul"
  col2 <- regras_colecoes(r, fx_ausentes(), fx_ufw())
  expect_match(col2$detalhe[col2$codigo == "COL-05"], "plataforma continental")
})
