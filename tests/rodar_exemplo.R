# Gera as saídas de exemplo (dados fictícios dos testes) em output_teste/destinatarios/, para ver o formato
# da planilha e do relatório sem o snapshot real. Uso: Rscript tests/rodar_exemplo.R
library(testthat)
source("tests/testthat/helper-fixtures.R")
dir_sis <- file.path(tempdir(), "sis_ex"); dir.create(dir_sis, showWarnings = FALSE)
readr::write_csv(fx_extra(), file.path(dir_sis, "hierarquia_extra.csv")); Sys.setenv(SISTEMA_DIR = dir_sis)
b <- fx_recs_brutas()
recs <- recomendacoes_rodada(b$col, b$ctfb, NULL, as.Date("2026-12-05"), resp = NULL, dest = fx_dest(),
                             dir_h = file.path(dir_sis, "historico"), resumo_csv = NULL)
print(saidas_destinatarios(recs, list(ctfb_versao = "exemplo", ctfb_pubdate = "-", data_snapshot = "-"), as.Date("2026-12-05"),
                           dir = "output_teste/destinatarios", dest = fx_dest()))
