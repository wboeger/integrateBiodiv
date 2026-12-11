# Teste de ponta a ponta das saídas por destinatário (planilha, resumo.json, relatório HTML)

test_that("saídas por pessoa-papel: pastas, planilhas, resumo.json e manifesto", {
  skip_if_not_installed("openxlsx"); skip_if_not_installed("jsonlite")
  tem_quarto <- nzchar(Sys.which("quarto"))
  dir_sis <- file.path(tempdir(), "sis_saidas"); dir.create(dir_sis, showWarnings = FALSE)
  readr::write_csv(fx_extra(), file.path(dir_sis, "hierarquia_extra.csv"))
  withr_env <- Sys.getenv("SISTEMA_DIR"); Sys.setenv(SISTEMA_DIR = dir_sis); on.exit(Sys.setenv(SISTEMA_DIR = withr_env))
  b <- fx_recs_brutas()
  # COL-09 só na planilha
  b$col <- dplyr::bind_rows(b$col, tibble::tibble(chave = "COL-09|ufpr_dzup_coleoptera_01|licenca", codigo = "COL-09",
                                                  destino = "ufpr_dzup_coleoptera_01", detalhe = "Darwin Core / EML: critério não atendido: licenca",
                                                  confianca_base = "alta", evidencia = "", tipo_destino = "colecao"))
  # problema que impede a carga (problemas_publicacao.csv): planilha + destaque no texto do curador
  diag <- tibble::tibble(tag_ipt = "ufpr_dzup_coleoptera_01", problema = "Coordenadas com vírgula decimal",
                         como_corrigir = "Republicar com ponto decimal", detectado_em = "2026-12-02")
  b$col <- dplyr::bind_rows(b$col, dplyr::mutate(recs_dwc_ipt(NULL, NULL, NULL, diag = diag), tipo_destino = "colecao"))
  dest <- fx_dest()
  recs <- recomendacoes_rodada(b$col, b$ctfb, NULL, as.Date("2026-12-05"), resp = NULL, dest = dest,
                               dir_h = file.path(dir_sis, "historico"), resumo_csv = NULL)
  saida <- file.path(tempdir(), "dest_saidas")
  old <- setwd(raiz); on.exit(setwd(old), add = TRUE)
  arqs <- saidas_destinatarios(recs, list(ctfb_versao = "1.2.3", ctfb_pubdate = "2026-11-01", data_snapshot = "2026-11-30"),
                               as.Date("2026-12-05"), dir = saida, dest = dest, renderizar = tem_quarto)
  raiz_r <- file.path(saida, "2026-12")
  man <- readr::read_csv(file.path(raiz_r, "destinatarios_da_rodada.csv"), show_col_types = FALSE)
  # Dani pediu "nunca"; o técnico só vai em cópia
  expect_setequal(man$id, c("ana_curadora_curador", "ana_curadora_ctfb", "bia_coleop_ctfb", "caio_aranha_ctfb"))
  expect_equal(man$cc[man$id == "ana_curadora_curador"], "tec@x.br")
  expect_true(man$sem_email[man$id == "caio_aranha_ctfb"])
  for (id in man$id) {
    expect_true(file.exists(file.path(raiz_r, id, sprintf("recomendacoes_%s.xlsx", id))))
    expect_true(file.exists(file.path(raiz_r, id, "resumo.json")))
    if (tem_quarto) expect_true(file.exists(file.path(raiz_r, id, sprintf("relatorio_%s.html", id))))
  }
  res <- jsonlite::read_json(file.path(raiz_r, "ana_curadora_curador", "resumo.json"))
  expect_equal(res$papel, "curador"); expect_equal(res$ctfb_versao, "1.2.3")
  expect_equal(res$n_so_planilha, 2)
  expect_match(unlist(res$problemas_carga), "vírgula decimal")
  expect_true(res$n_alta >= 3)
  rb <- jsonlite::read_json(file.path(raiz_r, "bia_coleop_ctfb", "resumo.json"))
  expect_equal(rb$n_ctfb01, 1); expect_equal(rb$n_ctfb02, 1)
  # a planilha da curadora tem a aba de Darwin Core e a coluna de resposta
  abas <- openxlsx::getSheetNames(file.path(raiz_r, "ana_curadora_curador", "recomendacoes_ana_curadora_curador.xlsx"))
  expect_true("COL-09 Darwin Core" %in% abas); expect_true("Resumo" %in% abas)
  a1 <- openxlsx::read.xlsx(file.path(raiz_r, "ana_curadora_curador", "recomendacoes_ana_curadora_curador.xlsx"), sheet = "COL-01 Nome válido do CTFB")
  expect_true(all(c("chave", "resposta", "justificativa", "estado") %in% names(a1)))
  if (tem_quarto) {
    html <- paste(readLines(file.path(raiz_r, "ana_curadora_curador", "relatorio_ana_curadora_curador.html"), warn = FALSE), collapse = "\n")
    expect_match(html, "sugestões, não exigências")
    expect_false(grepl("COL-09", html, fixed = TRUE))                 # só na planilha
    expect_match(html, "problemas no arquivo publicado")
    expect_false(grepl("problemas no arquivo publicado", hc <- paste(readLines(file.path(raiz_r, "ana_curadora_ctfb",
      "relatorio_ana_curadora_ctfb.html"), warn = FALSE), collapse = "\n"), fixed = TRUE))
    hc <- paste(readLines(file.path(raiz_r, "ana_curadora_ctfb", "relatorio_ana_curadora_ctfb.html"), warn = FALSE), collapse = "\n")
    expect_match(hc, "Coccinelloidea")
    expect_false(grepl("Calosoma", hc, fixed = TRUE))                 # Carabidae não é da Ana
    # coordenador de Coleoptera: vouchers de CTFB-01/02 no texto, com link ao GBIF, e o pedido de citá-los no CTFB
    hb <- paste(readLines(file.path(raiz_r, "bia_coleop_ctfb", "relatorio_bia_coleop_ctfb.html"), warn = FALSE), collapse = "\n")
    expect_match(hb, "Vouchers para citar no CTFB", fixed = TRUE)
    expect_match(hb, "MZSP 5555", fixed = TRUE)
    expect_match(hb, "https://www.gbif.org/occurrence/search?dataset_key=k-dzup&amp;catalog_number=DZUP%2030", fixed = TRUE)
    expect_false(grepl("Vouchers para citar no CTFB", html, fixed = TRUE))  # curadora não recebe esta seção
    expect_match(hb, "Séries de espécimes dos nomes novos", fixed = TRUE)
    expect_match(hb, "CAT-20 (Paratype)", fixed = TRUE)
  }
  # planilha do coordenador: colunas vouchers e vouchers_gbif em CTFB-01
  pb <- file.path(raiz_r, "bia_coleop_ctfb", "recomendacoes_bia_coleop_ctfb.xlsx")
  c1 <- openxlsx::read.xlsx(pb, sheet = "CTFB-01 Inclusão de espécie")
  expect_true(all(c("vouchers", "vouchers_gbif") %in% names(c1)))
  expect_match(c1$vouchers[1], "MZSP 5555", fixed = TRUE)
  expect_true("Serie de especimes" %in% openxlsx::getSheetNames(pb))
  se <- openxlsx::read.xlsx(pb, sheet = "Serie de especimes", startRow = 3)
  expect_equal(nrow(se), 4); expect_true("material_tipo" %in% names(se))
})

test_that("a versão do CTFB nos relatórios vem do faunabr, não do dwcaVersion antigo", {
  skip_if_not_installed("arrow")
  d <- file.path(tempdir(), "fb"); dir.create(file.path(d, "1.58"), recursive = TRUE, showWarnings = FALSE)
  pq <- file.path(tempdir(), "ctfb_uf.parquet")
  arrow::write_parquet(data.frame(taxonid = "1", versao_ctfb = c("1.57", "1.58")), pq)
  si <- info_ctfb_relatorio(list(ctfb_versao = "2015-08-10T11:33:16.996-03:00"), pq, d)
  expect_equal(si$ctfb_versao, "1.58"); expect_match(si$ctfb_pubdate, "^obtida em")
  expect_equal(info_ctfb_relatorio(list(ctfb_versao = "x"), NULL)$ctfb_versao, "x")
})

test_that("diagnóstico de publicação some quando a fonte volta a carregar", {
  diag <- tibble::tibble(tag_ipt = c("a", "b"), problema = c("p1", "p2"), como_corrigir = "c", detectado_em = "2026-12-02")
  falhas <- list(falhas = tibble::tibble(colecao = "a", problema = "falha na ingestão"))
  r <- recs_dwc_ipt(NULL, falhas, NULL, diag = diag)
  expect_setequal(r$destino[r$impede_carga %in% TRUE], "a")          # b carregou: item resolvido
  expect_true(all(r$codigo == "COL-10"))
  expect_equal(nrow(recs_dwc_ipt(NULL, NULL, NULL, diag = diag)), 2)  # sem prob_ipt, mantém todos
})

test_that("falha de renderização de uma pessoa não derruba as demais", {
  skip_if_not_installed("openxlsx"); skip_if_not_installed("jsonlite")
  skip_on_os("windows")
  # Quarto falso: falha para o Caio, escreve um HTML mínimo para os outros
  bin <- file.path(tempdir(), "quarto_falso"); dir.create(bin, showWarnings = FALSE)
  writeLines(c("#!/bin/sh",
               "out=''; dados=''",
               "while [ $# -gt 0 ]; do case \"$1\" in --output) out=\"$2\"; shift;; dados:*) dados=\"$1\";; esac; shift; done",
               "case \"$dados\" in *caio_aranha*) echo 'ERROR: chunk quebrado de propósito' >&2; exit 1;; esac",
               "echo '<html></html>' > \"$out\""), file.path(bin, "quarto"))
  Sys.chmod(file.path(bin, "quarto"), "0755")
  old_path <- Sys.getenv("PATH"); Sys.setenv(PATH = paste(bin, old_path, sep = ":")); on.exit(Sys.setenv(PATH = old_path))
  dir_sis <- file.path(tempdir(), "sis_saidas_falha"); dir.create(dir_sis, showWarnings = FALSE)
  readr::write_csv(fx_extra(), file.path(dir_sis, "hierarquia_extra.csv"))
  old_sis <- Sys.getenv("SISTEMA_DIR"); Sys.setenv(SISTEMA_DIR = dir_sis); on.exit(Sys.setenv(SISTEMA_DIR = old_sis), add = TRUE)
  b <- fx_recs_brutas(); dest <- fx_dest()
  recs <- recomendacoes_rodada(b$col, b$ctfb, NULL, as.Date("2026-12-05"), resp = NULL, dest = dest,
                               dir_h = file.path(dir_sis, "historico"), resumo_csv = NULL)
  saida <- file.path(tempdir(), "dest_saidas_falha"); unlink(saida, recursive = TRUE)
  wd <- file.path(tempdir(), "wd_falha"); dir.create(wd, showWarnings = FALSE)
  old <- setwd(wd); on.exit(setwd(old), add = TRUE)
  expect_warning(
    saidas_destinatarios(recs, list(ctfb_versao = "1.2.3"), as.Date("2026-12-05"), dir = saida, dest = dest,
                         qmd = "qualquer.qmd", renderizar = TRUE),
    "Caio")
  raiz_r <- file.path(saida, "2026-12")
  man <- readr::read_csv(file.path(raiz_r, "destinatarios_da_rodada.csv"), show_col_types = FALSE,
                         col_types = readr::cols(falhas_render = "c"))
  expect_match(man$falhas_render[man$id == "caio_aranha_ctfb"], "chunk quebrado de propósito")
  ok <- man$id != "caio_aranha_ctfb"
  expect_true(all(is.na(man$falhas_render[ok]) | man$falhas_render[ok] == ""))
  rc <- jsonlite::read_json(file.path(raiz_r, "caio_aranha_ctfb", "resumo.json"))
  expect_false(rc$render_ok)
  expect_true(file.exists(file.path(raiz_r, "caio_aranha_ctfb", "recomendacoes_caio_aranha_ctfb.xlsx")))
  expect_true(file.exists(file.path(raiz_r, "caio_aranha_ctfb", "quarto.log")))
  ra <- jsonlite::read_json(file.path(raiz_r, "ana_curadora_curador", "resumo.json"))
  expect_true(ra$render_ok)
  expect_true(file.exists(file.path(raiz_r, "ana_curadora_curador", "relatorio_ana_curadora_curador.html")))
  expect_false(file.exists(file.path(raiz_r, "ana_curadora_curador", "quarto.log")))
  # todos falhando: aí sim a rodada para
  writeLines(c("#!/bin/sh", "echo 'ERROR: tudo quebrado' >&2", "exit 1"), file.path(bin, "quarto"))
  expect_error(suppressWarnings(
    saidas_destinatarios(recs, list(ctfb_versao = "1.2.3"), as.Date("2026-12-05"), dir = saida, dest = dest,
                         qmd = "qualquer.qmd", renderizar = TRUE)), "todos os relatórios")
})
