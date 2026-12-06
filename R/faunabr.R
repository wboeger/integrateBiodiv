# arquitetura.md: 4.4 Coerência com a distribuição do CTFB (UF), via pacote {faunabr}
# O {faunabr} (CRAN; Trindade 2025) baixa e processa o CTFB (Darwin Core Archive do IPT do JBRJ).
# Aqui ele é a fonte da distribuição por UF e da versão do CTFB; a tabela taxon_distribution do
# BiodiversidadeDB só serve de conferência (confere_faunabr).

ctfb_uf_faunabr <- function(dir = "dados/ctfb/faunabr", saida = "dados/intermediarios/ctfb_uf.parquet") {
  if (!length(list.dirs(dir, recursive = FALSE)))
    faunabr::get_faunabr(output_dir = dir, data_version = "latest", overwrite = FALSE, verbose = FALSE)
  versao <- basename(utils::tail(sort(list.dirs(dir, recursive = FALSE)), 1))
  d <- faunabr::load_faunabr(dir, data_version = "latest", type = "complete")
  x <- d[d$taxonomicStatus == "valid" & !is.na(d$states) & nzchar(d$states), c("id", "species", "class", "order", "states", "origin")]
  s <- lapply(strsplit(x$states, ";", fixed = TRUE), \(v) { v <- trimws(v); v[grepl("^[A-Z]{2}$", v)] })
  pares <- data.frame(taxonid = as.character(rep(x$id, lengths(s))), uf = unlist(s),
                      origem = rep(x$origin, lengths(s)), especie = rep(x$species, lengths(s)),
                      classe = rep(x$class, lengths(s)), ordem = rep(x$order, lengths(s)), versao_ctfb = versao)
  arrow::write_parquet(unique(pares), saida)
  saida
}

# Conferência: os pares táxon-UF do {faunabr} coincidem com a taxon_distribution do BiodiversidadeDB?
confere_faunabr <- function(ctfb_uf, ctfb_db) {
  con <- abrir_db(ctfb_db); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbGetQuery(con, sprintf("
    WITH a AS (SELECT DISTINCT taxonid, uf FROM read_parquet('%s')),
         b AS (SELECT DISTINCT CAST(\"taxonID\" AS VARCHAR) AS taxonid, replace(u, 'BR-', '') AS uf
               FROM (SELECT \"taxonID\", unnest(\"occurrence\") AS u FROM taxon_distribution) WHERE u LIKE 'BR-%%')
    SELECT (SELECT count(*) FROM a) AS pares_faunabr, (SELECT count(*) FROM b) AS pares_dwca,
           (SELECT count(*) FROM a JOIN b USING (taxonid, uf)) AS pares_comuns,
           (SELECT max(versao_ctfb) FROM read_parquet('%s')) AS versao_ctfb", ctfb_uf, ctfb_uf))
}

# arquitetura.md: 4.5 / 6.8 / 6.9 Outros campos do CTFB que as coleções podem alimentar (pedido do Walter, 05/12/2026)
# Por espécie válida: substrato/hábitat (marinho, água doce, terrestre...), países e endemismo. O CTFB não tem campo
# de bacia nem de região marinha; o hábitat diz a que espécies a bacia se aplica (água doce) e permite sugerir
# "marinho" quando há espécimes no mar aberto (CTFB-09). Países/endemismo ficam guardados para a etapa futura que
# usar os registros de fora do Brasil (o universo da análise só tem registros do Brasil).
ctfb_atributos_faunabr <- function(ctfb_uf, dir = "dados/ctfb/faunabr", saida = "dados/intermediarios/ctfb_atributos.parquet") {
  force(ctfb_uf)   # depende do download feito por ctfb_uf_faunabr()
  d <- faunabr::load_faunabr(dir, data_version = "latest", type = "complete")
  x <- d[d$taxonomicStatus == "valid", intersect(c("id", "species", "class", "order", "family", "habitat", "countryCode", "origin"), names(d))]
  for (v in c("habitat", "countryCode", "family")) if (!v %in% names(x)) x[[v]] <- NA_character_
  h <- tolower(dplyr::coalesce(x$habitat, ""))
  paises <- tolower(dplyr::coalesce(x$countryCode, ""))
  out <- data.frame(taxonid = as.character(x$id), especie = x$species, classe = x$class, ordem = x$order, familia = x$family,
                    habitat_ctfb = x$habitat,
                    marinho = grepl("marin", h), agua_doce = grepl("fresh|agua_doce|água doce|dulc", h),
                    terrestre = grepl("terrest", h), sem_habitat = !nzchar(trimws(h)),
                    paises_ctfb = x$countryCode,
                    endemica = nzchar(paises) & !grepl(";", paises) & grepl("^(br|brazil|brasil)$", trimws(paises)),
                    stringsAsFactors = FALSE)
  arrow::write_parquet(unique(out), saida)
  saida
}
