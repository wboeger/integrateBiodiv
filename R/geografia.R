# arquitetura.md: 4.1 Dentro do Brasil? + 4.2 Testes de erro típico
# Trabalha sobre coordenadas DISTINTAS (arredondadas a 5 casas, ~1 m), não sobre
# registros: milhões de registros repetem poucos milhares de localidades.

# --- Polígonos --------------------------------------------------------------
# IBGE (terra + ilhas oceânicas, já dentro das UFs; inclui as águas continentais) e Marine Regions/VLIZ:
# águas interiores (aquém das linhas de base), mar territorial (12 mn), ZEE (200 mn) e plataforma continental
# estendida. Mar territorial + ZEE + plataforma = Amazônia Azul (IBGE 2026). Decisão de 04/12/2026.
baixar_poligonos <- function(dir = "dados/poligonos") {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  uf_zip <- file.path(dir, "uf.zip")
  if (!file.exists(uf_zip))
    download.file("https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/Brasil/BR/BR_UF_2022.zip",
                  uf_zip, mode = "wb", quiet = TRUE)
  if (!dir.exists(file.path(dir, "uf"))) unzip(uf_zip, exdir = file.path(dir, "uf"))
  wfs <- function(camada, arq, obrigatoria = TRUE) {
    f <- file.path(dir, arq)
    if (!file.exists(f)) {
      u <- httr2::request("https://geo.vliz.be/geoserver/MarineRegions/wfs") |>
        httr2::req_url_query(service = "WFS", version = "1.0.0", request = "GetFeature",
                             outputFormat = "application/json", typeName = camada,
                             CQL_FILTER = FILTRO_MR_BR) |>  # sovereign1: inclui Trindade e Martim Vaz (R/recorte.R)
        httr2::req_timeout(if (obrigatoria) 1200 else 300)
      ok <- tryCatch({ httr2::req_perform(u, path = f); TRUE }, error = function(e) { unlink(f); FALSE })
      if (!ok && obrigatoria) stop("Falha ao baixar ", camada, " do Marine Regions.")
      # camada opcional que não respondeu: arquivo vazio, registrado em versoes_poligonos.csv (o IBGE já traz as águas continentais)
      if (!ok) writeLines('{"type":"FeatureCollection","features":[]}', f)
    }
    f
  }
  arq <- c(uf = file.path(dir, "uf", "BR_UF_2022.shp"), mt12 = wfs("MarineRegions:eez_12nm", "mt12_br.json"),
           zee = wfs("MarineRegions:eez", "eez_br.json"), ecs = wfs("MarineRegions:ecs", "ecs_br.json"),
           ai = wfs("MarineRegions:eez_internal_waters", "aguas_interiores_br.json", obrigatoria = FALSE))
  # mesmas feições obrigatórias e mesmo teste das ilhas oceânicas do recorte (etapa 9); para se falhar
  for (k in list(list(arq[["mt12"]], MRGID_OBRIGATORIOS$mt12), list(arq[["zee"]], MRGID_OBRIGATORIOS$zee))) {
    falta <- setdiff(k[[2]], sf::st_read(k[[1]], quiet = TRUE)$mrgid)
    if (length(falta)) stop("Camada ", k[[1]], " sem as feições MRGID ", paste(falta, collapse = ", "), ". Apague o arquivo e rode de novo.")
  }
  p <- carregar_poligonos(arq); vazio <- sf::st_sfc(crs = 4326)
  testar_ilhas(list(terra = sf::st_union(p$uf), mt = p$mt12, zc = vazio, zee = p$zee, ecs_rec = vazio, ecs = vazio, buf = vazio),
               file.path(OUT, "tabelas", "teste_ilhas_poligonos.csv"))
  dir.create(file.path(OUT, "tabelas"), showWarnings = FALSE, recursive = TRUE)
  readr::write_csv(tibble::tibble(camada = names(arq), arquivo = unname(arq), md5 = unname(tools::md5sum(arq)),
                                  n_feicoes = vapply(arq, \(f) nrow(sf::st_read(f, quiet = TRUE)), 1L),
                                  baixado_em = format(file.mtime(arq), "%Y-%m-%d")),
                   file.path(OUT, "tabelas", "versoes_poligonos.csv"))
  arq
}

# Aceita o vetor antigo (uf, mt12, zee) ou o atual (uf, mt12, zee, ecs, ai); camadas ausentes ficam vazias.
carregar_poligonos <- function(arquivos) {
  sf::sf_use_s2(TRUE)
  if (is.null(names(arquivos))) names(arquivos) <- c("uf", "mt12", "zee", "ecs", "ai")[seq_along(arquivos)]
  vazio <- sf::st_sfc(crs = 4326)
  ler <- function(nm) {
    f <- arquivos[nm]
    if (is.na(f) || !file.exists(f)) return(vazio)
    x <- sf::st_read(f, quiet = TRUE)
    if (!nrow(x)) return(vazio)
    sf::st_union(sf::st_make_valid(sf::st_transform(x, 4326)))
  }
  uf <- sf::st_make_valid(sf::st_transform(sf::st_read(arquivos[["uf"]], quiet = TRUE), 4326))
  mt <- ler("mt12"); zee <- ler("zee")
  list(uf = uf[, c("SIGLA_UF", "NM_UF", "NM_REGIAO")],
       mt12 = mt, zee = zee, ecs = ler("ecs"), ai = ler("ai"),
       # área "Brasil 12 mn" = terra + mar territorial (análise de sensibilidade e mapas)
       br12 = sf::st_union(c(sf::st_union(uf), mt)))
}

# --- Classificação de pontos -------------------------------------------------
# Zona por ponto, em ordem de prioridade: terra (IBGE, com UF), aguas_interiores (Marine Regions, fora da malha do
# IBGE), mar_territorial (12 mn), zee (200 mn, inclui a zona contígua), plataforma (estendida, além da ZEE), fora.
classificar_pontos <- function(lat, lon, poly, bloco = 100000L) {
  n <- length(lat)
  classe <- rep("fora", n); uf <- rep(NA_character_, n)
  camadas <- list(aguas_interiores = poly$ai, mar_territorial = poly$mt12, zee = poly$zee, plataforma = poly$ecs)
  camadas <- camadas[lengths(camadas) > 0]
  ok <- is.finite(lat) & is.finite(lon) & abs(lat) <= 90 & abs(lon) <= 180
  for (i in split(which(ok), ceiling(seq_along(which(ok)) / bloco))) {
    pts <- sf::st_as_sf(data.frame(lon = lon[i], lat = lat[i]), coords = c("lon", "lat"), crs = 4326)
    j <- sf::st_intersects(pts, poly$uf)
    na_terra <- lengths(j) > 0
    uf[i[na_terra]] <- poly$uf$SIGLA_UF[vapply(j[na_terra], `[`, 1L, FUN.VALUE = 1L)]
    classe[i[na_terra]] <- "terra"
    pend <- which(!na_terra)
    for (nm in names(camadas)) {
      if (!length(pend)) break
      h <- lengths(sf::st_intersects(pts[pend, ], camadas[[nm]])) > 0
      classe[i[pend[h]]] <- nm; pend <- pend[!h]
    }
  }
  tibble::tibble(classe = classe, uf = uf)
}

# arquitetura.md: 4.1 Dentro do Brasil? (quatro zonas de jurisdição)
# Zona de jurisdição a partir da classe do ponto: terra e águas interiores / mar territorial /
# ZEE e plataforma continental (estendida) / fora da jurisdição brasileira.
zona_jurisdicao <- function(classe) {
  z <- dplyr::case_when(classe %in% c("terra", "aguas_interiores") ~ "terra_aguas_interiores",
                        classe == "mar_territorial" ~ "mar_territorial",
                        classe %in% c("zee", "plataforma") ~ "zee_plataforma",
                        TRUE ~ "fora_jurisdicao")
  factor(z, ZONAS_JURISDICAO)
}
ZONAS_JURISDICAO <- c("terra_aguas_interiores", "mar_territorial", "zee_plataforma", "fora_jurisdicao")
# Grupos para os quais vale só terra + águas interiores (IBGE 2026: a Amazônia Azul vale para todos os animais, exceto anfíbios)
CLASSES_SO_TERRA <- c("Amphibia")

# Ponto a até `inc` metros de alguma das geometrias (círculo de incerteza que toca a área). inc já vem
# arredondada a 100 m; o s2 aceita uma única distância por chamada, então agrupa por valor.
toca_area <- function(lat, lon, inc, geoms, idx) {
  out <- rep(FALSE, length(lat))
  geoms <- geoms[lengths(geoms) > 0]
  idx <- idx[!is.na(inc[idx]) & inc[idx] > 0 & abs(lat[idx]) <= 90]
  for (v in split(idx, inc[idx])) for (b in split(v, ceiling(seq_along(v) / 50000))) {
    p <- sf::st_as_sf(data.frame(lon = lon[b], lat = lat[b]), coords = c("lon", "lat"), crs = 4326)
    hit <- rep(FALSE, length(b))
    for (g in geoms) {
      if (all(hit)) break
      hit[!hit] <- lengths(sf::st_is_within_distance(p[!hit, ], g, dist = inc[b[1]], sparse = TRUE)) > 0
    }
    out[b] <- hit
  }
  out
}

# arquitetura.md: 4.1
# Gera tabela por coordenada distinta (+ incerteza) com classe, zona de jurisdição, UF, "toca" a área pela
# incerteza e teste de sinal invertido / lat-lon trocadas.
geo_coordenadas <- function(universo, sem_pais, poligonos, db, saida = "dados/intermediarios/geo_coord.parquet") {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  fontes <- sprintf("SELECT * FROM read_parquet('%s') UNION ALL BY NAME SELECT * FROM read_parquet('%s')", universo, sem_pais)
  d <- DBI::dbGetQuery(con, sprintf("
    SELECT DISTINCT round(\"decimalLatitude\", 5) AS lat, round(\"decimalLongitude\", 5) AS lon,
      ceil(\"coordinateUncertaintyInMeters\" / 100) * 100 AS inc
    FROM (%s) WHERE \"decimalLatitude\" IS NOT NULL AND \"decimalLongitude\" IS NOT NULL", fontes))
  poly <- carregar_poligonos(poligonos)
  g <- classificar_geo(d, poly)
  arrow::write_parquet(g, saida)
  saida
}

# Classificação de coordenadas distintas (lat, lon, inc) sobre os polígonos; separada para teste.
classificar_geo <- function(d, poly) {
  g <- dplyr::bind_cols(d, classificar_pontos(d$lat, d$lon, poly))
  g$zona_jur <- as.character(zona_jurisdicao(g$classe))
  g$dentro_terra <- g$zona_jur == "terra_aguas_interiores"                    # anfíbios
  g$dentro_br <- g$classe %in% c("terra", "aguas_interiores", "mar_territorial")  # terra + 12 mn (sensibilidade)
  g$dentro_zee <- g$classe %in% c("terra", "aguas_interiores", "mar_territorial", "zee")  # sem a plataforma (sensibilidade)
  g$dentro_jur <- g$zona_jur != "fora_jurisdicao"                             # Amazônia Azul (demais animais)

  # incerteza: ponto fora, mas o círculo de incerteza toca a área (pontos costeiros ou de borda)
  terra_ai <- list(sf::st_union(poly$uf), poly$ai)
  g$toca_terra <- g$dentro_terra | toca_area(g$lat, g$lon, g$inc, terra_ai, which(!g$dentro_terra))
  g$toca_br <- g$dentro_br | toca_area(g$lat, g$lon, g$inc, c(terra_ai, list(poly$mt12)), which(!g$dentro_br & g$toca_terra %in% FALSE))
  g$toca_br[!g$dentro_br & g$toca_terra] <- TRUE
  g$toca_jur <- g$dentro_jur | toca_area(g$lat, g$lon, g$inc, c(terra_ai, list(poly$mt12, poly$zee, poly$ecs)),
                                         which(!g$dentro_jur & !g$toca_br))
  g$toca_jur[!g$dentro_jur & g$toca_br] <- TRUE

  # sinal invertido / lat-lon trocadas: só para pontos fora da terra e águas interiores; a correção vale se cair
  # na terra, nas águas interiores ou no mar territorial. No registro só conta quando ele é erro estrito.
  g$inversao <- NA_character_
  f <- which(!g$dentro_terra)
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
      g$inversao[ff[cl %in% c("terra", "aguas_interiores", "mar_territorial")]] <- nm
    }
  }
  g
}

# Regra do erro geográfico estrito (SQL, usada em registros_finais): fora da jurisdição brasileira e fora do raio
# de incerteza. Anfíbios: só terra e águas interiores contam como Brasil (decisão de 04/12/2026, IBGE 2026).
sql_fora_jurisdicao <- function(p = "") {
  so_terra <- paste0("'", CLASSES_SO_TERRA, "'", collapse = ", ")
  sprintf("(%1$stem_coord AND CASE WHEN %1$sclasse IN (%2$s) THEN NOT coalesce(%1$sdentro_terra, false) AND NOT coalesce(%1$stoca_terra, false)
                         ELSE NOT coalesce(%1$sdentro_jur, false) AND NOT coalesce(%1$stoca_jur, false) END)", p, so_terra)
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
