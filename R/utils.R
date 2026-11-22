# Utilitários compartilhados. OUT e INT podem ser redefinidos por variável de ambiente
# (usado para rodar o pipeline em um DuckDB de teste sem tocar nos resultados reais).
OUT <- Sys.getenv("ANALISE_OUT", "output")
INT <- Sys.getenv("ANALISE_INT", "dados/intermediarios")

# Roda um script Python do projeto (.venv) e devolve o caminho de saída (último argumento).
rodar_python <- function(script, ...) {
  args <- c(script, as.character(list(...)))
  st <- system2(".venv/bin/python", args, stdout = "", stderr = "")
  if (st != 0) stop("Falha em ", script, " (status ", st, ")")
  args[length(args)]
}
