# arquitetura.md: 4.5 Unidades regionais (UF costeira no mar, ecorregião marinha, bacia hidrográfica)
# Pedido do Walter (05/12/2026): além da UF, avaliar as regiões marinhas e as bacias hidrográficas a partir das
# coordenadas, e sempre considerar todos os campos do CTFB que os dados das coleções podem alimentar.
#
# O CTFB publicado (IPT do JBRJ; {faunabr}) guarda a distribuição só por UF, também para as espécies marinhas
# (UF costeira); não tem campo de região marinha nem de bacia. Por isso:
#  - no mar (mar territorial, ZEE, plataforma estendida e águas interiores fora da malha do IBGE), cada ponto recebe
#    a UF costeira defronte (`uf_mar`): setores marinhos por UF, pela UF mais próxima da costa (Voronoi de pontos
#    da linha de costa a cada `passo_km`), recortados pela área marinha brasileira. As ilhas oceânicas já estão na
#    malha das UFs (PE, RN, ES), então o mar em volta delas fica com essas UFs. Com a UF do mar, os registros
#    marinhos validados passam a ser evidência de distribuição por UF (etapa 6.4; CTFB-02/03);
#  - também no mar, a ecorregião marinha MEOW (Spalding et al. 2007). O workspace do CTFB tem o campo "Marine
#    Biogeographic Domain" com as províncias e ecorregiões MEOW do Brasil e "Oceanic islands" (print enviado pelo
#    Walter em 05/12/2026); o campo não sai no IPT nem na busca pública, então a etapa 6.11 sugere os domínios com
#    evidência (CTFB-11) sem poder comparar com o que já está marcado. Ponto no mar brasileiro fora dos polígonos
#    da MEOW recebe a ecorregião mais próxima (`meow_por_proximidade`);
#  - em terra e águas interiores, a bacia hidrográfica: Divisão Hidrográfica Nacional do IBGE (DHN250, 2021),
#    macrorregião (as 12 regiões hidrográficas da Resolução CNRH 32/2003) e mesorregião hidrográfica (etapa 6.8).

DHN250_URL <- "https://geoftp.ibge.gov.br/informacoes_ambientais/estudos_ambientais/bacias_e_divisoes_hidrograficas_do_brasil/2021/Divisao_Hidrografica_Nacional_DHN250/vetores"
MEOW_WFS <- "https://geo.vliz.be/geoserver/Ecoregions/wfs"
CLASSES_MARINHAS <- c("aguas_interiores", "mar_territorial", "zee", "plataforma")
DIST_MAR_ABERTO_M <- 5000
# Ecorregiões MEOW do Brasil -> província (Spalding et al. 2007) e rótulos do campo "Marine Biogeographic Domain" do
# CTFB (workspace). "Oceanic islands" do CTFB = as três ecorregiões de ilhas oceânicas.
MEOW_BR <- tibble::tribble(
  ~ecoregion,                                ~provincia,                             ~dominio_ctfb,
  "Guianan",                                 "North Brazil Shelf",                   "Guianan",
  "Amazonia",                                "North Brazil Shelf",                   "Amazonian",
  "Sao Pedro and Sao Paulo Islands",         "Tropical Southwestern Atlantic",       "Sao Pedro and Sao Paulo Islands",
  "Fernando de Naronha and Atoll das Rocas", "Tropical Southwestern Atlantic",       "Fernando de Naronha and Atoll das Rocas",
  "Northeastern Brazil",                     "Tropical Southwestern Atlantic",       "Northeastern Brazil",
  "Eastern Brazil",                          "Tropical Southwestern Atlantic",       "Eastern Brazil",
  "Trindade and Martin Vaz Islands",         "Tropical Southwestern Atlantic",       "Trindade and Martin Vaz Islands",
  "Southeastern Brazil",                     "Warm Temperate Southwestern Atlantic", "Southeastern Brazil",
  "Rio Grande",                              "Warm Temperate Southwestern Atlantic", "Rio Grande")
PROVINCIA_CTFB <- c("North Brazil Shelf" = "Northern Brazil Continental Shelf",
                    "Tropical Southwestern Atlantic" = "Tropical Southwestern Atlantic",
                    "Warm Temperate Southwestern Atlantic" = "Warm Temperate Southwestern Atlantic")
ILHAS_OCEANICAS <- c("Sao Pedro and Sao Paulo Islands", "Fernando de Naronha and Atoll das Rocas", "Trindade and Martin Vaz Islands")
# Grafias do Marine Regions podem variar (acentos, "Noronha"/"Naronha", "Martim"/"Martin"): normaliza para casar
norm_eco <- function(x) {
  x <- tolower(iconv(x, to = "ASCII//TRANSLIT")); x <- gsub("noronha", "naronha", x); x <- gsub("martim", "martin", x)
  gsub("[^a-z]", "", x)
}   # registro "no mar aberto": a >= 5 km da terra (mesmo buffer de costa do recorte, etapa 9)

baixar_regioes <- function(dir = "dados/poligonos/regioes") {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  baixa_zip <- function(nome) {
    z <- file.path(dir, paste0(nome, ".zip"))
    if (!file.exists(z)) {
      ok <- tryCatch({ utils::download.file(file.path(DHN250_URL, paste0(nome, ".zip")), z, mode = "wb", quiet = TRUE); TRUE },
                     error = function(e) { unlink(z); FALSE })
      if (!ok) stop("Falha ao baixar ", nome, ".zip do IBGE (DHN250).")
    }
    d <- file.path(dir, nome)
    if (!dir.exists(d)) utils::unzip(z, exdir = d)
    shp <- list.files(d, pattern = "\\.shp$", recursive = TRUE, full.names = TRUE, ignore.case = TRUE)
    if (!length(shp)) stop("Sem .shp em ", z)
    shp[1]
  }
  meow <- file.path(dir, "meow_brasil.json")
  if (!file.exists(meow)) {
    u <- httr2::request(MEOW_WFS) |>
      httr2::req_url_query(service = "WFS", version = "1.0.0", request = "GetFeature", outputFormat = "application/json",
                           typeName = "Ecoregions:ecoregions", BBOX = "-60,-40,-20,10") |>
      httr2::req_timeout(600)
    ok <- tryCatch({ httr2::req_perform(u, path = meow); TRUE }, error = function(e) { unlink(meow); FALSE })
    # é o campo "Marine Biogeographic Domain" do CTFB: obrigatória
    if (!ok) stop("Falha ao baixar as ecorregiões MEOW do Marine Regions (", MEOW_WFS, ").")
  }
  arq <- c(macro_rh = baixa_zip("macro_RH"), meso_rh = baixa_zip("meso_RH"), meow = meow)
  dir.create(file.path(OUT, "tabelas"), showWarnings = FALSE, recursive = TRUE)
  readr::write_csv(tibble::tibble(camada = names(arq), arquivo = unname(arq), md5 = unname(tools::md5sum(arq)),
                                  n_feicoes = vapply(arq, \(f) nrow(sf::st_read(f, quiet = TRUE)), 1L),
                                  baixado_em = format(file.mtime(arq), "%Y-%m-%d")),
                   file.path(OUT, "tabelas", "versoes_regioes.csv"))
  arq
}

# Setores marinhos por UF costeira: Voronoi de pontos da costa (fronteira das UFs que toca o mar territorial),
# unido por UF e recortado pela área marinha (águas interiores + mar territorial + ZEE + plataforma estendida).
# Projeção policônica do Brasil (EPSG:5880) para o Voronoi.
# Um target format = "file" guarda só os caminhos, sem os nomes: recoloca-os (ordem de baixar_regioes()).
nomear_regioes <- function(regioes) {
  if (is.null(names(regioes)) || !all(nzchar(names(regioes))))
    names(regioes) <- c("macro_rh", "meso_rh", "meow")[seq_along(regioes)]
  regioes
}

setores_marinhos_uf <- function(poligonos, saida = "dados/poligonos/regioes/setores_marinhos_uf.gpkg", passo_km = 5) {
  poly <- carregar_poligonos(poligonos)
  mar <- Filter(\(g) length(g) > 0, list(poly$ai, poly$mt12, poly$zee, poly$ecs))
  setores <- construir_setores(poly$uf, mar, passo_km)
  dir.create(dirname(saida), showWarnings = FALSE, recursive = TRUE)
  if (file.exists(saida)) unlink(saida)
  sf::st_write(setores, saida, quiet = TRUE)
  saida
}

# Separada para teste: uf = sf com SIGLA_UF; mar = lista de geometrias (sfc) da área marinha.
construir_setores <- function(uf, mar, passo_km = 5) {
  s2 <- sf::sf_use_s2(); on.exit(sf::sf_use_s2(s2)); sf::sf_use_s2(FALSE)
  crs_p <- 5880
  ufp <- sf::st_make_valid(sf::st_transform(uf[, "SIGLA_UF"], crs_p))
  marp <- sf::st_make_valid(sf::st_union(do.call(c, lapply(mar, \(g) sf::st_transform(g, crs_p)))))
  # costa = fronteira de cada UF a até 2 km da área marinha
  perto <- sf::st_buffer(marp, 2000)
  costa <- suppressWarnings(sf::st_intersection(sf::st_cast(sf::st_boundary(ufp), "MULTILINESTRING"), perto))
  costa <- costa[!sf::st_is_empty(costa), ]
  # a interseção devolve tipos mistos (MULTILINESTRING, GEOMETRYCOLLECTION com pontos); st_line_sample só aceita LINESTRING
  costa <- suppressWarnings(sf::st_cast(sf::st_collection_extract(costa, "LINESTRING"), "LINESTRING"))
  if (!nrow(costa)) stop("Nenhuma UF toca a área marinha: confira as camadas.")
  # amostra por linha (mantém a UF de cada ponto)
  amostra <- lapply(seq_len(nrow(costa)), function(i) {
    g <- sf::st_line_sample(sf::st_geometry(costa)[i], density = 1 / (passo_km * 1000))
    p <- suppressWarnings(sf::st_cast(g, "POINT"))
    if (!length(p)) p <- suppressWarnings(sf::st_cast(sf::st_cast(sf::st_geometry(costa)[i], "LINESTRING")[1], "POINT"))[1]
    sf::st_sf(SIGLA_UF = rep(costa$SIGLA_UF[i], length(p)), geometry = p)
  })
  pts <- do.call(rbind, amostra)
  pts <- pts[!duplicated(sf::st_coordinates(pts)), ]
  caixa <- sf::st_as_sfc(sf::st_bbox(sf::st_buffer(marp, 50000)))
  vor <- sf::st_collection_extract(sf::st_voronoi(sf::st_union(pts), envelope = caixa), "POLYGON")
  vor <- sf::st_sf(geometry = vor)
  # célula -> UF do ponto gerador (o ponto que está dentro da célula)
  vor$SIGLA_UF <- pts$SIGLA_UF[sf::st_nearest_feature(sf::st_point_on_surface(vor), pts)]
  dentro <- sf::st_intersects(vor, pts)
  tem <- lengths(dentro) > 0
  vor$SIGLA_UF[tem] <- pts$SIGLA_UF[vapply(dentro[tem], `[`, 1L, FUN.VALUE = 1L)]
  set <- vor |> dplyr::group_by(SIGLA_UF) |> dplyr::summarise(do_union = TRUE, .groups = "drop")
  set <- suppressWarnings(sf::st_intersection(sf::st_make_valid(set), marp))
  set <- set[!sf::st_is_empty(set), c("SIGLA_UF")]
  sf::st_transform(sf::st_make_valid(set), 4326)
}

# Unidades regionais por coordenada distinta (mesma chave lat, lon, inc da etapa 4.1).
regioes_coordenadas <- function(geo, setores, regioes, poligonos, saida = "dados/intermediarios/regioes_coord.parquet") {
  g <- tibble::as_tibble(arrow::read_parquet(geo, col_select = c("lat", "lon", "inc", "classe", "uf")))
  r <- classificar_regioes(g, carregar_regioes(setores, regioes, poligonos))
  arrow::write_parquet(r, saida)
  saida
}

carregar_regioes <- function(setores, regioes, poligonos) {
  regioes <- nomear_regioes(regioes)
  ler <- function(f, cols) {
    if (is.na(f) || !file.exists(f)) return(NULL)
    x <- sf::st_read(f, quiet = TRUE)
    if (!nrow(x)) return(NULL)
    names(x) <- tolower(names(x)); sf::st_geometry(x) <- "geometry"
    x <- sf::st_make_valid(sf::st_transform(x, 4326))
    x[, intersect(cols, names(x))]
  }
  meow <- ler(regioes[["meow"]], c("ecoregion", "eco_code"))
  poly <- carregar_poligonos(poligonos)
  if (!is.null(meow)) {   # só as ecorregiões que tocam a área marinha brasileira
    area <- sf::st_union(do.call(c, Filter(\(g) length(g) > 0, list(poly$mt12, poly$zee, poly$ecs))))
    meow <- meow[lengths(sf::st_intersects(meow, area)) > 0, ]
  }
  list(setores = ler(setores, c("sigla_uf")), meow = meow,
       macro = ler(regioes[["macro_rh"]], c("cd_macrorh", "nm_macrorh")),
       meso = ler(regioes[["meso_rh"]], c("cd_mesorh", "nm_mesorh", "cd_macrorh", "nm_macrorh")),
       terra = sf::st_union(poly$uf))
}

# Separada para teste. g: lat, lon, inc, classe (da 4.1), uf. reg: saída de carregar_regioes().
classificar_regioes <- function(g, reg, bloco = 50000L) {
  n <- nrow(g)
  out <- tibble::tibble(lat = g$lat, lon = g$lon, inc = g$inc, uf_mar = NA_character_, ecorregiao_marinha = NA_character_,
                        meow_por_proximidade = FALSE, mar_aberto = FALSE, cd_macrorh = NA_character_, nm_macrorh = NA_character_,
                        cd_mesorh = NA_character_, nm_mesorh = NA_character_)
  if (!n) return(out)
  primeiro <- function(pts, camada, col) {
    if (is.null(camada) || !nrow(camada)) return(rep(NA_character_, length(pts)))
    j <- sf::st_intersects(pts, camada)
    v <- rep(NA_character_, length(j)); tem <- lengths(j) > 0
    v[tem] <- as.character(camada[[col]][vapply(j[tem], `[`, 1L, FUN.VALUE = 1L)])
    v
  }
  # águas interiores do Marine Regions (baías, estuários aquém das linhas de base) ficam fora da malha do IBGE: são mar
  marinho <- which(g$classe %in% CLASSES_MARINHAS)
  terra <- which(g$classe == "terra")
  for (i in split(marinho, ceiling(seq_along(marinho) / bloco))) {
    if (!length(i)) next
    pts <- sf::st_as_sf(data.frame(lon = g$lon[i], lat = g$lat[i]), coords = c("lon", "lat"), crs = 4326)
    uf <- primeiro(pts, reg$setores, "sigla_uf")
    # fora dos setores (borda do Voronoi), a UF do setor mais próximo
    sem <- which(is.na(uf))
    if (length(sem) && !is.null(reg$setores) && nrow(reg$setores))
      uf[sem] <- as.character(reg$setores$sigla_uf[sf::st_nearest_feature(pts[sem, ], reg$setores)])
    out$uf_mar[i] <- uf
    eco <- primeiro(pts, reg$meow, "ecoregion")
    sem_eco <- which(is.na(eco))
    if (length(sem_eco) && !is.null(reg$meow) && nrow(reg$meow)) {
      eco[sem_eco] <- as.character(reg$meow$ecoregion[sf::st_nearest_feature(pts[sem_eco, ], reg$meow)])
      out$meow_por_proximidade[i[sem_eco]] <- TRUE
    }
    out$ecorregiao_marinha[i] <- eco
    out$mar_aberto[i] <- if (length(reg$terra)) lengths(sf::st_is_within_distance(pts, reg$terra, dist = DIST_MAR_ABERTO_M)) == 0 else FALSE
  }
  for (i in split(terra, ceiling(seq_along(terra) / bloco))) {
    if (!length(i)) next
    pts <- sf::st_as_sf(data.frame(lon = g$lon[i], lat = g$lat[i]), coords = c("lon", "lat"), crs = 4326)
    if (!is.null(reg$meso) && nrow(reg$meso)) {
      j <- sf::st_intersects(pts, reg$meso); tem <- lengths(j) > 0
      k <- vapply(j[tem], `[`, 1L, FUN.VALUE = 1L)
      for (c in c("cd_mesorh", "nm_mesorh", "cd_macrorh", "nm_macrorh")) if (c %in% names(reg$meso))
        out[[c]][i[tem]] <- as.character(reg$meso[[c]][k])
    }
    falta <- is.na(out$cd_macrorh[i])
    if (any(falta)) {
      out$cd_macrorh[i[falta]] <- primeiro(pts[falta, ], reg$macro, "cd_macrorh")
      out$nm_macrorh[i[falta]] <- primeiro(pts[falta, ], reg$macro, "nm_macrorh")
    }
  }
  m <- match(norm_eco(out$ecorregiao_marinha), norm_eco(MEOW_BR$ecoregion))
  out$provincia_marinha <- MEOW_BR$provincia[m]
  out$dominio_ctfb <- MEOW_BR$dominio_ctfb[m]
  out
}

# Polígono simplificado em WKT (anti-horário), para a busca por geometria no GBIF (setores marinhos e bacias).
# O GBIF não indexa bacias nem o mar por UF (GADM é só terra), então a conferência usa a geometria.
wkt_simplificado <- function(geom, max_vertices = 250L) {
  s2 <- sf::sf_use_s2(); on.exit(sf::sf_use_s2(s2)); sf::sf_use_s2(FALSE)
  g <- sf::st_make_valid(sf::st_union(geom))
  tol <- 0.02
  repeat {
    h <- sf::st_make_valid(suppressWarnings(sf::st_simplify(g, dTolerance = tol, preserveTopology = TRUE)))
    if (nrow(sf::st_coordinates(h)) <= max_vertices || tol > 2) break
    tol <- tol * 2
  }
  h <- sf::st_sfc(sf::st_cast(h, "MULTIPOLYGON"), crs = 4326, check_ring_dir = TRUE)
  sf::st_as_text(h[[1]], digits = 4)
}

# Tabela das geometrias de conferência: unidade (U|UF-mar, B|cd_mesorh) -> WKT
geometrias_gbif <- function(setores, regioes, saida = "dados/intermediarios/geometrias_gbif.parquet") {
  regioes <- nomear_regioes(regioes)
  out <- list()
  if (file.exists(setores)) {
    s <- sf::st_read(setores, quiet = TRUE); names(s) <- tolower(names(s)); sf::st_geometry(s) <- "geom"
    out$mar <- tibble::tibble(unidade = paste0("MAR|", s$sigla_uf),
                              wkt = vapply(seq_len(nrow(s)), \(i) wkt_simplificado(sf::st_geometry(s)[i]), ""))
  }
  if (!is.na(regioes[["meso_rh"]]) && file.exists(regioes[["meso_rh"]])) {
    m <- sf::st_make_valid(sf::st_transform(sf::st_read(regioes[["meso_rh"]], quiet = TRUE), 4326)); names(m) <- tolower(names(m))
    sf::st_geometry(m) <- names(m)[vapply(m, \(x) inherits(x, "sfc"), TRUE)][1]
    out$bacia <- tibble::tibble(unidade = paste0("BACIA|", m$cd_mesorh),
                                wkt = vapply(seq_len(nrow(m)), \(i) wkt_simplificado(sf::st_geometry(m)[i]), ""))
  }
  if (!is.na(regioes[["meow"]]) && file.exists(regioes[["meow"]])) {
    e <- sf::st_read(regioes[["meow"]], quiet = TRUE); names(e) <- tolower(names(e))
    sf::st_geometry(e) <- names(e)[vapply(e, \(x) inherits(x, "sfc"), TRUE)][1]
    e <- e[norm_eco(e$ecoregion) %in% norm_eco(MEOW_BR$ecoregion), ]
    if (nrow(e)) out$meow <- tibble::tibble(unidade = paste0("MEOW|", MEOW_BR$ecoregion[match(norm_eco(e$ecoregion), norm_eco(MEOW_BR$ecoregion))]),
                                            wkt = vapply(seq_len(nrow(e)), \(i) wkt_simplificado(sf::st_geometry(e)[i]), ""))
  }
  x <- dplyr::bind_rows(out)
  arrow::write_parquet(x, saida)
  saida
}
