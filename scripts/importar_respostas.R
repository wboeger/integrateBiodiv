# arquitetura.md: 10.4 Estado e respostas
# Lê as planilhas devolvidas pelos destinatários (coloque os .xlsx em dados/sistema/respostas_recebidas/)
# e acrescenta as respostas preenchidas a dados/sistema/respostas.csv. A evidência de cada item vem do
# histórico da rodada, para que um "não adotada" só volte se a evidência mudar.
# Uso: Rscript scripts/importar_respostas.R
source("R/utils.R"); source("R/recomendacoes.R")
dir_in <- file.path(sis_dir(), "respostas_recebidas")
arqs <- list.files(dir_in, pattern = "\\.xlsx$", full.names = TRUE)
if (!length(arqs)) { cat("Nenhuma planilha em", dir_in, "\n"); quit(save = "no") }
validas <- c("adotada", "nao_adotada", "ja_corrigida_base_interna", "a_verificar")
hist <- sort(list.files(file.path(sis_dir(), "historico"), pattern = "^recs_.*\\.rds$", full.names = TRUE))
ev <- if (length(hist)) { h <- readRDS(utils::tail(hist, 1)); stats::setNames(as.character(h$evidencia), h$chave) } else character()
novas <- list()
for (a in arqs) for (aba in setdiff(openxlsx::getSheetNames(a), "Resumo")) {
  d <- openxlsx::read.xlsx(a, sheet = aba, startRow = if (aba == "Prioritarias") 3 else 1)  # respostas também valem na aba Prioritarias
  if (!all(c("chave", "resposta") %in% names(d))) next
  if (!"justificativa" %in% names(d)) d$justificativa <- NA
  d <- d[!is.na(d$resposta) & nzchar(trimws(d$resposta)), c("chave", "resposta", "justificativa"), drop = FALSE]
  if (!nrow(d)) next
  d$resposta <- trimws(d$resposta)
  ruins <- !d$resposta %in% validas
  if (any(ruins)) warning(basename(a), "/", aba, ": respostas fora do vocabulário ignoradas: ", paste(unique(d$resposta[ruins]), collapse = ", "))
  d <- d[!ruins, ]
  d$data_resposta <- format(file.mtime(a), "%Y-%m-%d"); d$evidencia <- unname(ev[d$chave]); d$fonte <- basename(a)
  novas[[length(novas) + 1]] <- d
}
arq <- file.path(sis_dir(), "respostas.csv")
ant <- readr::read_csv(arq, show_col_types = FALSE, col_types = readr::cols(.default = "c"), na = "")
tudo <- dplyr::distinct(dplyr::bind_rows(ant, lapply(novas, function(x) dplyr::mutate(x, dplyr::across(dplyr::everything(), as.character)))),
                        chave, resposta, justificativa, .keep_all = TRUE)
readr::write_csv(tudo, arq, na = "")
cat(nrow(tudo) - nrow(ant), "respostas novas importadas de", length(arqs), "planilhas\n")
