# arquitetura.md: 9. Recorte pelo território brasileiro inteiro (terra, mar e plataforma estendida).
# Uso (na raiz do projeto, depois de `targets::tar_make()` ter gerado universo e registros):
#   Rscript scripts/recorte_territorial.R
# Saídas: output/recorte/ (tabelas, figuras, sessionInfo.txt), dados/intermediarios/recorte/ e
# dados/intermediarios/recorte_registros.parquet (lido pelo COL-05 do sistema de recomendações).
# As versões das camadas ficam em output/recorte/tabelas/recorte_versoes_camadas.csv.
suppressMessages({library(dplyr); library(sf)})
for (f in list.files("R", pattern = "[.]R$", full.names = TRUE)) source(f)
set.seed(2026)
executar_recorte(universo = file.path(INT, "universo.parquet"), registros = file.path(INT, "registros.parquet"),
                 ctfb_uf = file.path(INT, "ctfb_uf.parquet"), ctfb_db = Sys.getenv("ANALISE_CTFB", "dados/ctfb/ctfb.duckdb"),
                 instituicoes = file.path(INT, "instituicoes.parquet"),
                 snapshot = Sys.getenv("ANALISE_DB", "dados/biodiversidade.duckdb"))
