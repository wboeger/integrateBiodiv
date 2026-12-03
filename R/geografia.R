# arquitetura.md: 4.1 Dentro do Brasil? + 4.2 Testes de erro típico
# Trabalha sobre coordenadas DISTINTAS (arredondadas a 5 casas, ~1 m), não sobre
# registros: milhões de registros repetem poucos milhares de localidades.

# --- Polígonos --------------------------------------------------------------
# IBGE (terra + ilhas oceânicas, já dentro das UFs) e Marine Regions/VLIZ (12 mn, ZEE).
baixar_poligonos <- function(dir = "dados/poligonos") {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  uf_zip <- file.path(dir, "uf.zip")
  if (!file.exists(uf_zip))
    download.file("https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/Brasil/BR/BR_UF_2022.zip",
                  uf_zip, mode = "wb", quiet = TRUE)
  if (!dir.exists(file.path(dir, "uf"))) unzip(uf_zip, exdir = file.path(dir, "uf"))
  wfs <- function(camada, arq) {
    f <- file.path(dir, arq)
    if (!file.exists(f)) {
      u <- httr2::request("https://geo.vliz.be/geoserver/MarineRegions/wfs") |>
        httr2::req_url_query(service = "WFS", version = "1.0.0", request = "GetFeature",
                             outputFormat = "application/json", typeName = camada,
                             CQL_FILTER = FILTRO_MR_BR)  # sovereign1: inclui Trindade e Martim Vaz (R/recorte.R)
      httr2::req_perform(u, path = f)
    }
    f
  }
  arq <- c(file.path(dir, "uf", "BR_UF_2022.shp"), wfs("MarineRegions:eez_12nm", "mt12_br.json"),
           wfs("MarineRegions:eez", "eez_br.json"))
  # mesmas feições obrigatórias e mesmo teste das ilhas oceânicas do recorte (etapa 9); para se falhar
  for (k in list(list(arq[2], MRGID_OBRIGATORIOS$mt12), list(arq[3], MRGID_OBRIGATORIOS$zee))) {
    falta <- setdiff(k[[2]], sf::st_read(k[[1]], quiet = TRUE)$mrgid)
    if (length(falta)) stop("Camada ", k[[1]], " sem as feições MRGID ", paste(falta, collapse = ", "), ". Apague o arquivo e rode de novo.")
  }
  p <- carregar_poligonos(arq); vazio <- sf::st_sfc(crs = 4326)
  testar_ilhas(list(terra = sf::st_union(p$uf), mt = p$mt12, zc = vazio, zee = p$zee, ecs_rec = vazio, ecs = vazio, buf = vazio),
               file.path(OUT, "tabelas", "teste_ilhas_poligonos.csv"))
  arq
}

carregar_poligonos <- function(arquivos) {
  sf::sf_use_s2(TRUE)
  uf <- sf::st_make_valid(sf::st_transform(sf::st_read(arquivos[1], quiet = TRUE), 4326))
  mt <- sf::st_make_valid(sf::st_read(arquivos[2], quiet = TRUE))
  zee <- sf::st_make_valid(sf::st_read(arquivos[3], quiet = TRUE))
  list(uf = uf[, c("SIGLA_UF", "NM_UF", "NM_REGIAO")],
       mt12 = sf::st_union(mt), zee = sf::st_union(zee),
       # área "Brasil 12 mn" = terra + mar territorial
       br12 = sf::st_union(c(sf::st_union(uf), sf::st_union(mt))))
}

# --- Classificação de pontos -------------------------------------------------
# Devolve, por ponto: classe (terra / mar_territorial / zee / fora) e UF (terra).
classificar_pontos <- function(lat, lon, poly, bloco = 100000L) {
  n <- length(lat)
  classe <- rep("fora", n); uf <- rep(NA_character_, n)
  ok <- is.finite(lat) & is.finite(lon) & abs(lat) <= 90 & abs(lon) <= 180
  for (i in split(which(ok), ceiling(seq_along(which(ok)) / bloco))) {
    pts <- sf::st_as_sf(data.frame(lon = lon[i], lat = lat[i]), coords = c("lon", "lat"), crs = 4326)
    j <- sf::st_intersects(pts, poly$uf)
    na_terra <- lengths(j) > 0
    uf[i[na_terra]] <- poly$uf$SIGLA_UF[vapply(j[na_terra], `[`, 1L, FUN.VALUE = 1L)]
    classe[i[na_terra]] <- "terra"
    r <- which(!na_terra)
    if (length(r)) {
      m <- lengths(sf::st_intersects(pts[r, ], poly$mt12)) > 0
      classe[i[r[m]]] <- "mar_territorial"
      r2 <- r[!m]
      if (length(r2)) classe[i[r2[lengths(sf::st_intersects(pts[r2, ], poly$zee)) > 0]]] <- "zee"
    }
  }
  tibble::tibble(classe = classe, uf = uf)
}

# arquitetura.md: 4.1
# Gera tabela por coordenada distinta (+ incerteza) com classe, UF, "toca Brasil"
# pela incerteza e teste de sinal invertido / lat-lon trocadas.
geo_coordenadas <- function(universo, sem_pais, poligonos, db, saida = "dados/intermediarios/geo_coord.parquet") {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  fontes <- sprintf("SELECT * FROM read_parquet('%s') UNION ALL BY NAME SELECT * FROM read_parquet('%s')", universo, sem_pais)
  d <- DBI::dbGetQuery(con, sprintf("
    SELECT DISTINCT round(\"decimalLatitude\", 5) AS lat, round(\"decimalLongitude\", 5) AS lon,
      ceil(\"coordinateUncertaintyInMeters\" / 100) * 100 AS inc
    FROM (%s) WHERE \"decimalLatitude\" IS NOT NULL AND \"decimalLongitude\" IS NOT NULL", fontes))
  poly <- carregar_poligonos(poligonos)
  g <- dplyr::bind_cols(d, classificar_pontos(d$lat, d$lon, poly))
  g$dentro_br <- g$classe %in% c("terra", "mar_territorial")
  g$dentro_zee <- g$classe %in% c("terra", "mar_territorial", "zee")

  # incerteza: ponto fora, mas o círculo de incerteza toca terra/12 mn (pontos costeiros)
  g$toca_br <- g$dentro_br
  i <- which(!g$dentro_br & !is.na(g$inc) & g$inc > 0 & abs(g$lat) <= 90)
    # s2 aceita uma única distância por chamada; inc já é arredondada a 100 m, então há poucos valores distintos
  for (v in split(i, g$inc[i])) {
    for (b in split(v, ceiling(seq_along(v) / 50000))) {
      p <- sf::st_as_sf(g[b, c("lon", "lat")], coords = c("lon", "lat"), crs = 4326)
      g$toca_br[b] <- lengths(sf::st_is_within_distance(p, poly$br12, dist = g$inc[b[1]], sparse = TRUE)) > 0
    }
  }

  # sinal invertido / lat-lon trocadas: só para pontos fora, testa se a correção cai no Brasil
  g$inversao <- NA_character_
  f <- which(!g$dentro_br)
  if (length(f)) {
    v <- list(sinal_lat = \(a, o) cbind(-a, o), sinal_lon = \(a, o) cbind(a, -o),
              sinal_ambos = \(a, o) cbind(-a, -o), troca_lat_lon = \(a, o) cbind(o, a),
              troca_sinal_lat = \(a, o) cbind(-o, a), troca_sinal_lon = \(a, o) cbind(o, -a),
              troca_sinal_ambos = \(a, o) cbind(-o, -a))
    for (nm in names(v)) {
      ff <- f[is.na(g$inversao[f])]
      if (!length(ff)) break
      m <- v[[nm]](g$lat[ff], g$lon[ff])
      cl <- classificar_pontos(m[, 1], m[, 2], poly)$classe
      g$inversao[ff[cl %in% c("terra", "mar_territorial")]] <- nm
    }
  }
  arrow::write_parquet(g, saida)
  saida
}

# arquitetura.md: 4.2 Testes de erro típico (CoordinateCleaner + centroides UF/município do IBGE)
baixar_municipios <- function(dir = "dados/poligonos") {
  z <- file.path(dir, "mun.zip")
  if (!file.exists(z))
    download.file("https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/Brasil/BR/BR_Municipios_2022.zip",
                  z, mode = "wb", quiet = TRUE)
  if (!dir.exists(file.path(dir, "mun"))) unzip(z, exdir = file.path(dir, "mun"))
  file.path(dir, "mun", "BR_Municipios_2022.shp")
}

erros_tipicos <- function(geo_parquet, municipios_shp, uf_shp = "dados/poligonos/uf/BR_UF_2022.shp",
                          saida = "dados/intermediarios/erros_coord.parquet", tol_centroide_m = 1000) {
  g <- arrow::read_parquet(geo_parquet)
  d <- unique(as.data.frame(g[, c("lat", "lon")]))
  d$invalida <- !CoordinateCleaner::cc_val(d, lon = "lon", lat = "lat", value = "flagged", verbose = FALSE)
  v <- d$invalida == FALSE
  teste <- function(f, ...) {
    r <- rep(FALSE, nrow(d))
    r[v] <- !f(d[v, c("lat", "lon")], lon = "lon", lat = "lat", value = "flagged", verbose = FALSE, ...)
    r
  }
  d$zero <- teste(CoordinateCleaner::cc_zero)
  d$lat_igual_lon <- teste(CoordinateCleaner::cc_equ)
  d$centroide_pais_uf <- teste(CoordinateCleaner::cc_cen, test = "both", buffer = tol_centroide_m)
  d$capital <- teste(CoordinateCleaner::cc_cap, buffer = tol_centroide_m)
  d$instituicao <- teste(CoordinateCleaner::cc_inst, buffer = 100)

  # centroides de UF e município (IBGE): ponto a <= tol do centroide de qualquer um
  cent <- function(shp) sf::st_centroid(sf::st_transform(sf::st_make_valid(sf::st_read(shp, quiet = TRUE)), 4326))
  ce <- c(sf::st_geometry(cent(uf_shp)), sf::st_geometry(cent(municipios_shp)))
  d$centroide_uf_mun <- FALSE
  idx <- which(v & abs(d$lat) <= 90)
  for (b in split(idx, ceiling(seq_along(idx) / 100000))) {
    p <- sf::st_as_sf(d[b, c("lon", "lat")], coords = c("lon", "lat"), crs = 4326)
    d$centroide_uf_mun[b] <- lengths(sf::st_is_within_distance(p, ce, dist = tol_centroide_m)) > 0
  }
  d$erro_tipico <- d$invalida | d$zero | d$lat_igual_lon | d$centroide_pais_uf | d$capital |
    d$instituicao | d$centroide_uf_mun
  arrow::write_parquet(d, saida)
  saida
}

# arquitetura.md: 2.3 (decisão 6) Registros sem `country` mas com coordenadas: quantos caem no Brasil
resumo_sem_pais <- function(sem_pais, geo, dir = file.path(OUT, "tabelas")) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  t <- DBI::dbGetQuery(con, sprintf("
    SELECT s.colecao, count(*) AS n_sem_pais_com_coord,
      count(*) FILTER (WHERE g.dentro_br) AS n_no_brasil
    FROM read_parquet('%s') s
    LEFT JOIN read_parquet('%s') g ON round(s.\"decimalLatitude\", 5) = g.lat
      AND round(s.\"decimalLongitude\", 5) = g.lon
      AND ceil(s.\"coordinateUncertaintyInMeters\" / 100) * 100 IS NOT DISTINCT FROM g.inc
    GROUP BY 1 ORDER BY 2 DESC", sem_pais, geo))
  readr::write_csv(t, file.path(dir, "sem_pais_com_coordenadas.csv")); tibble::as_tibble(t)
}
