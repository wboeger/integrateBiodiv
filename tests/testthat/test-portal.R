# Exportação da rodada para o portal (arquitetura.md, etapa 10.7)

test_that("exportar_portal grava todas as recomendações com a hierarquia para filtrar por táxon", {
  skip_if_not_installed("jsonlite")
  dir_sis <- file.path(tempdir(), "sis_portal"); dir.create(dir_sis, showWarnings = FALSE)
  readr::write_csv(fx_extra(), file.path(dir_sis, "hierarquia_extra.csv"))
  old_env <- Sys.getenv("SISTEMA_DIR"); Sys.setenv(SISTEMA_DIR = dir_sis); on.exit(Sys.setenv(SISTEMA_DIR = old_env))
  b <- fx_recs_brutas()
  recs <- recomendacoes_rodada(b$col, b$ctfb, NULL, as.Date("2026-12-05"), resp = NULL, dest = fx_dest(),
                               dir_h = file.path(dir_sis, "historico"), resumo_csv = NULL)
  saida <- file.path(tempdir(), "portal_saida")
  arqs <- exportar_portal(recs, list(ctfb_versao = "1.58", data_snapshot = "2026-11-30"), as.Date("2026-12-05"), dir = saida)
  expect_true(all(file.exists(arqs)))
  d <- readr::read_csv(file.path(saida, "2026-12", "recomendacoes.csv"), show_col_types = FALSE)
  expect_equal(nrow(d), nrow(recs))
  expect_true(all(c("chave", "codigo", "tipo_destino", "destino", "estado", "hierarquia", "rotulo", "evidencia") %in% names(d)))
  expect_false(anyDuplicated(d$chave) > 0)
  # a hierarquia extra sobe Coccinellidae -> Coccinelloidea -> Coleoptera
  h <- d$hierarquia[d$tipo_destino == "ctfb" & grepl(";Coccinellidae;", d$hierarquia)]
  if (length(h)) expect_true(all(grepl(";Coccinelloidea;", h)))
  meta <- jsonlite::read_json(file.path(saida, "2026-12", "rodada.json"))
  expect_equal(meta$rodada, "2026-12"); expect_equal(meta$ctfb_versao, "1.58"); expect_equal(meta$n_itens, nrow(recs))
})
