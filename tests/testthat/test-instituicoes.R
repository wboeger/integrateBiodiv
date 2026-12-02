# "Coleções independentes" = instituições distintas (decisão do Walter, 02/12/2026)

test_that("instituição: correção manual > institutionCode predominante > publicador > próprio recurso", {
  cod <- tibble::tibble(colecao = c("mpeg_ophidia", "mpeg_lacertilia", "dzup_col", "dzup_col", "misto", "misto", "vazio"),
                        institutionCode = c("MPEG", " mpeg ", "DZUP", "UFPR", "A", "B", NA),
                        n = c(100, 50, 90, 10, 50, 50, 10))
  pub <- tibble::tibble(colecao = c("misto", "dzup_col"), instituicao = c("Universidade Misto", "Outra"))
  cor <- tibble::tibble(colecao = "dzup_col", instituicao = "UFPR")
  x <- escolher_instituicao(c(cod$colecao, "sem_nada"), cod, pub, cor)
  i <- stats::setNames(x$instituicao, x$colecao); f <- stats::setNames(x$fonte, x$colecao)
  expect_equal(unname(i["mpeg_ophidia"]), "MPEG"); expect_equal(unname(i["mpeg_lacertilia"]), "MPEG")  # um só
  expect_equal(unname(i["dzup_col"]), "UFPR"); expect_equal(unname(f["dzup_col"]), "correcao_manual")
  expect_equal(unname(i["misto"]), "UNIVERSIDADE MISTO")       # empate 50/50 não é maioria: vale o publicador
  expect_equal(unname(f["vazio"]), "proprio_recurso"); expect_equal(unname(i["sem_nada"]), "RECURSO:sem_nada")
})

test_that("CTFB usa o número de instituições na evidência", {
  i <- fx_ctfb_in()
  i$aus$n_instituicoes <- c(2, 1)
  d <- regras_ctfb(i$aus, i$dist, i$sin, i$cob)
  expect_true("n_instituicoes" %in% names(d))
  expect_match(d$detalhe[d$codigo == "CTFB-01"], "instituições")
})
