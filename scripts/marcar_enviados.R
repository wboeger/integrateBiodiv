# arquitetura.md: 10.5 Periodicidade por destinatário
# Registra em dados/sistema/destinatarios.csv a data do relatório enviado, para que a próxima
# rodada saiba quando cada pessoa deve receber de novo (e o que mudou desde então).
# Uso: Rscript scripts/marcar_enviados.R AAAA-MM [id1 id2 ...]
#   sem ids: marca todos os destinatários com e-mail da rodada (destinatarios_da_rodada.csv)
args <- commandArgs(trailingOnly = TRUE)
if (!length(args)) stop("Uso: Rscript scripts/marcar_enviados.R AAAA-MM [id ...]")
source("R/utils.R"); source("R/recomendacoes.R")
rodada <- args[1]; ids <- args[-1]
man <- readr::read_csv(file.path(OUT, "destinatarios", rodada, "destinatarios_da_rodada.csv"), show_col_types = FALSE,
                       col_types = readr::cols(.default = "c"))
man <- man[man$sem_email %in% c("FALSE", "false") & (!length(ids) | man$id %in% ids), ]
arq <- file.path(sis_dir(), "destinatarios.csv")
dest <- readr::read_csv(arq, show_col_types = FALSE, col_types = readr::cols(.default = "c"), na = "")
dest$id <- paste(slug(dest$nome), ifelse(dest$papel == "curador", "curador", "ctfb"), sep = "_")
alvo <- dest$id %in% man$id
dest$ultimo_relatorio[alvo] <- as.character(Sys.Date())
readr::write_csv(dplyr::select(dest, -id), arq, na = "")
cat(sum(alvo), "linhas atualizadas:", paste(unique(dest$id[alvo]), collapse = ", "), "\n")
