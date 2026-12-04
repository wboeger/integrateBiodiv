# arquitetura.md: 9. Recorte pelo território brasileiro inteiro (terra, mar e plataforma estendida)
# Camadas: IBGE (terra e águas interiores) e Marine Regions (mar territorial 12 mn, zona contígua 24 mn,
# ZEE 200 mn e plataforma continental estendida). Tudo é reunido num polígono único.

URL_IBGE_PAIS <- "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/Brasil/BR_Pais_2025.zip"
URL_WFS_MR <- "https://geo.vliz.be/geoserver/MarineRegions/wfs"
# sovereign1 = 'Brazil' traz as feições do continente E as de Trindade e Martim Vaz (territory1 = 'Trindade').
# O filtro territory1 = 'Brazil' (usado na análise principal) perde Trindade: foi a falha da rodada de 24/11/2026.
FILTRO_MR_BR <- "sovereign1='Brazil'"
# MRGIDs que precisam vir no download (Marine Regions, World EEZ v12 / 12 NM v4 / 24 NM v4)
MRGID_OBRIGATORIOS <- list(zee = c(8464, 8381), mt12 = c(49178, 49103), zc24 = c(49410, 49336))

# arquitetura.md: 9.1 Território (download e versões das camadas)
# Baixa (uma vez) e registra versão, URL, md5 e data de cada camada em versoes_camadas.csv.
# A versão de cada camada do Marine Regions vem do título no GetCapabilities do WFS (ex.: "(v12, world, 2023)").
baixar_camadas_recorte <- function(dir = "dados/poligonos/recorte") {
  options(timeout = 1800)
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  zip <- file.path(dir, "BR_Pais_2025.zip")
  if (!file.exists(zip)) download.file(URL_IBGE_PAIS, zip, mode = "wb", quiet = TRUE)
  if (!dir.exists(file.path(dir, "pais"))) unzip(zip, exdir = file.path(dir, "pais"))
  wfs <- function(camada, arq) {
    f <- file.path(dir, arq)
    if (!file.exists(f))
      httr2::request(URL_WFS_MR) |>
        httr2::req_url_query(service = "WFS", version = "1.0.0", request = "GetFeature", outputFormat = "application/json",
                             typeName = camada, CQL_FILTER = FILTRO_MR_BR) |>
        httr2::req_timeout(1200) |> httr2::req_perform(path = f)
    f
  }
  camadas <- c(mt12 = "MarineRegions:eez_12nm", zc24 = "MarineRegions:eez_24nm", zee = "MarineRegions:eez", ecs = "MarineRegions:ecs")
  arq <- c(pais = file.path(dir, "pais", "BR_Pais_2025.shp"),
           purrr::imap_chr(camadas, \(cm, nm) wfs(cm, paste0(nm, "_br.json"))))

  # todas as feições brasileiras precisam estar presentes (continente + Trindade e Martim Vaz)
  for (nm in names(MRGID_OBRIGATORIOS)) {
    m <- sf::st_read(arq[[nm]], quiet = TRUE)$mrgid
    falta <- setdiff(MRGID_OBRIGATORIOS[[nm]], m)
    if (length(falta)) stop("Camada ", nm, " sem as feições MRGID ", paste(falta, collapse = ", "),
                            ". Apague ", arq[[nm]], " e rode de novo.")
  }

  # versões publicadas pelo serviço (título de cada camada no GetCapabilities)
  caps <- file.path(dir, "wfs_capabilities.xml")
  if (!file.exists(caps))
    httr2::request(URL_WFS_MR) |> httr2::req_url_query(service = "WFS", version = "1.1.0", request = "GetCapabilities") |>
      httr2::req_timeout(600) |> httr2::req_perform(path = caps)
  cx <- paste(readLines(caps, warn = FALSE), collapse = " ")
  titulo <- function(camada) {
    m <- regmatches(cx, regexpr(paste0("<Name>", camada, "</Name>\\s*<Title>[^<]*</Title>"), cx))
    if (!length(m)) return(NA_character_)
    sub(".*<Title>([^<]*)</Title>.*", "\\1", m)
  }
  fonte <- c(pais = URL_IBGE_PAIS, camadas)
  ver <- purrr::imap_dfr(arq, function(f, nm) {
    x <- sf::st_read(f, quiet = TRUE)
    col_nome <- intersect(c("geoname", "NM_PAIS", "NM_PAIS_ING"), names(x))[1]
    tibble::tibble(
      camada = nm, fonte = unname(fonte[nm]), url = if (nm == "pais") URL_IBGE_PAIS else URL_WFS_MR,
      versao = if (nm == "pais") "IBGE, malha municipal 2025 (BR_Pais_2025)" else titulo(camadas[[nm]]),
      versao_fonte = if (nm == "pais") "nome do arquivo IBGE" else
        "título da camada no GetCapabilities do WFS (o serviço não expõe data de publicação nem DOI por camada)",
      filtro = if (nm == "pais") NA_character_ else FILTRO_MR_BR,
      arquivo = f, md5 = unname(tools::md5sum(f)),
      md5_zip = if (nm == "pais") unname(tools::md5sum(zip)) else NA_character_,
      n_feicoes = nrow(x), mrgids = if ("mrgid" %in% names(x)) paste(x$mrgid, collapse = "; ") else NA_character_,
      nomes = if (is.na(col_nome)) NA_character_ else paste(unique(x[[col_nome]]), collapse = "; "),
      baixado_em = format(file.mtime(f), "%Y-%m-%d"))
  })
  readr::write_csv(ver, file.path(dir, "versoes_camadas.csv"))
  arq
}

# --- Território: polígono único ---------------------------------------------
# União numa só geometria (st_union). O s2 rejeita vértices duplicados que surgem na união; ela é feita no plano
# e serve ao mapa e à conferência. A classificação usa as camadas por zona, que são válidas no s2.
unir_planar <- function(x) { sf::sf_use_s2(FALSE); on.exit(sf::sf_use_s2(TRUE)); sf::st_make_valid(sf::st_union(x)) }

# arquitetura.md: 9.1 Território (polígono)
# Buffer de `buffer_m` só ao longo da linha de costa: trechos da borda da terra que dão para o mar
# (a até 2 km de mar territorial, zona contígua ou ZEE). A borda terrestre com outros países não é ampliada.
carregar_territorio <- function(arq, dir = "dados/poligonos/recorte", buffer_m = 5000) {
  rds <- file.path(dir, sprintf("territorio_buf%d.rds", buffer_m))
  if (file.exists(rds)) return(readRDS(rds))
  sf::sf_use_s2(TRUE)
  ler <- function(f) sf::st_make_valid(sf::st_transform(sf::st_read(f, quiet = TRUE), 4326))
  rd <- function(f) sf::st_union(ler(f))
  terra <- rd(arq[["pais"]])  # IBGE já inclui as águas interiores (lagos, lagoas, baías)
  mt <- rd(arq[["mt12"]]); zc <- rd(arq[["zc24"]]); zee <- rd(arq[["zee"]])
  e <- ler(arq[["ecs"]])
  # a camada traz o limite recomendado pela CLCS e o pleito apresentado; o pleito fica como zona própria (PCE_pleito)
  ecs_rec <- sf::st_union(e[grepl("Recommendation", e$geoname), ])
  ecs <- sf::st_union(c(ecs_rec, sf::st_union(e[!grepl("Recommendation", e$geoname), ])))
  # Trindade e Martim Vaz: feições marinhas com territory1 = 'Trindade' (para o mapa e a comparação com 24/11)
  trin <- function(f) { x <- ler(f); x[x$territory1 %in% "Trindade", ] }
  trindade <- sf::st_union(c(sf::st_union(trin(arq[["zee"]])), sf::st_union(trin(arq[["mt12"]])), sf::st_union(trin(arq[["zc24"]]))))
  mar <- sf::st_union(c(mt, zc, zee))
  costa <- sf::st_intersection(sf::st_boundary(terra), sf::st_buffer(mar, 2000))
  buf <- sf::st_union(sf::st_buffer(costa, buffer_m))
  t <- list(terra = terra, mt = mt, zc = zc, zee = zee, ecs_rec = ecs_rec, ecs = ecs, buf = buf, trindade = trindade,
            territorio = unir_planar(c(terra, mt, zc, zee, ecs, buf)))
  saveRDS(t, rds); t
}

# arquitetura.md: 9.3 Recorte (classificação por zona)
# Classe (terrestre / costeiro / marinho / fora) e zona (terrestre, MT, ZC, ZEE, PCE, PCE_pleito, costeiro, fora)
# Prioridade: terra, mar territorial, zona contígua, ZEE, plataforma estendida, e por último o buffer de costa.
classificar_territorio <- function(lat, lon, terr, bloco = 100000L) {
  n <- length(lat); zona <- rep("fora", n)
  camadas <- list(terrestre = terr$terra, MT = terr$mt, ZC = terr$zc, ZEE = terr$zee, PCE = terr$ecs_rec, PCE_pleito = terr$ecs, costeiro = terr$buf)
  ok <- is.finite(lat) & is.finite(lon) & abs(lat) <= 90 & abs(lon) <= 180
  for (i in split(which(ok), ceiling(seq_along(which(ok)) / bloco))) {
    pts <- sf::st_as_sf(data.frame(lon = lon[i], lat = lat[i]), coords = c("lon", "lat"), crs = 4326)
    pend <- seq_along(i)
    for (nm in names(camadas)) {
      if (!length(pend)) break
      h <- lengths(sf::st_intersects(pts[pend, ], camadas[[nm]])) > 0
      zona[i[pend[h]]] <- nm; pend <- pend[!h]
    }
  }
  classe <- dplyr::case_when(zona == "terrestre" ~ "terrestre", zona == "costeiro" ~ "costeiro",
                             zona == "fora" ~ "fora", TRUE ~ "marinho")
  tibble::tibble(classe = classe, zona = zona)
}

# arquitetura.md: 9.1 Território (teste das ilhas oceânicas)
# Pontos de mar a 20 km e a 100 mn (185,2 km) de cada ilha, nos quatro rumos, devem cair na ZEE (camada `eez`);
# pontos em terra das ilhas devem cair na terra do IBGE ou no mar territorial. Grava o resultado e para se falhar.
testar_ilhas <- function(terr, saida) {
  ilhas <- tibble::tribble(~ilha, ~lat, ~lon,
    "Fernando de Noronha", -3.854, -32.424, "Atol das Rocas", -3.863, -33.803,
    "Sao Pedro e Sao Paulo", 0.917, -29.346, "Trindade", -20.513, -29.324, "Martim Vaz", -20.473, -28.847)
  destino <- function(lat, lon, km, rumo) {  # ponto à distância km no rumo (graus), esfera de 6371 km
    R <- 6371; p1 <- lat * pi / 180; l1 <- lon * pi / 180; b <- rumo * pi / 180; d <- km / R
    p2 <- asin(sin(p1) * cos(d) + cos(p1) * sin(d) * cos(b))
    l2 <- l1 + atan2(sin(b) * sin(d) * cos(p1), cos(d) - sin(p1) * sin(p2))
    c(lat = p2 * 180 / pi, lon = l2 * 180 / pi)
  }
  mar <- tidyr::expand_grid(ilhas, dist_km = c(20, 185.2), rumo = c(0, 90, 180, 270))
  xy <- do.call(rbind, purrr::pmap(list(mar$lat, mar$lon, mar$dist_km, mar$rumo), destino))
  mar <- dplyr::mutate(mar, tipo = "mar", ponto = sprintf("%s, %s km, rumo %d", ilha, dist_km, rumo),
                       lat = xy[, "lat"], lon = xy[, "lon"], esperado = "ZEE")
  terra <- tibble::tribble(~ilha, ~lat, ~lon, ~ponto,
    "Fernando de Noronha", -3.85, -32.42, "Noronha, ilha principal (terra)",
    "Trindade", -20.51, -29.32, "Trindade, ilha (terra)") |>
    dplyr::mutate(tipo = "terra", esperado = "terra (IBGE) ou MT")
  pts <- dplyr::bind_rows(mar, terra)
  p <- sf::st_as_sf(pts, coords = c("lon", "lat"), crs = 4326, remove = FALSE)
  em <- function(g) lengths(sf::st_intersects(p, g)) > 0
  pts$na_terra <- em(terr$terra); pts$no_mt <- em(terr$mt); pts$na_zee <- em(terr$zee)
  pts$zona_atribuida <- classificar_territorio(pts$lat, pts$lon, terr)$zona
  pts$ok <- ifelse(pts$tipo == "mar", pts$na_zee, pts$na_terra | pts$no_mt)
  pts <- dplyr::select(pts, ilha, tipo, ponto, lat, lon, dist_km, rumo, esperado, na_terra, no_mt, na_zee, zona_atribuida, ok)
  dir.create(dirname(saida), showWarnings = FALSE, recursive = TRUE)
  readr::write_csv(pts, saida)
  if (!all(pts$ok)) stop("Teste das ilhas oceânicas falhou em ", sum(!pts$ok), " ponto(s): ",
                         paste(pts$ponto[!pts$ok], collapse = "; "), ". Ver ", saida)
  pts
}

# arquitetura.md: 9.2 Limpeza prévia (CoordinateCleaner) + 9.3 Recorte, por coordenada distinta, com log por etapa
# d: lat, lon, n (registros). Cada etapa só vê o que as anteriores não removeram.
# zona_espacial: zona de toda coordenada válida, mesmo das removidas pela limpeza (base de dentro_recorte, COL-05).
limpar_e_recortar <- function(d, terr, n_sem_coord = 0L) {
  stopifnot(all(c("lat", "lon", "n") %in% names(d)))
  d <- as.data.frame(d); d$etapa <- NA_character_; d$inversao <- NA_character_
  passo <- function(nome, fn) {
    v <- is.na(d$etapa); ok <- rep(TRUE, nrow(d))
    if (any(v)) ok[v] <- fn(d[v, c("lat", "lon")])
    d$etapa[v & !ok] <<- nome
  }
  limpo <- function(f, ...) function(x) f(x, lon = "lon", lat = "lat", value = "flagged", verbose = FALSE, ...)
  passo("coordenada invalida (fora do intervalo)", limpo(CoordinateCleaner::cc_val))
  d$zona_espacial <- NA_character_
  v <- is.na(d$etapa)
  d$zona_espacial[v] <- classificar_territorio(d$lat[v], d$lon[v], terr)$zona
  passo("coordenada 0,0", limpo(CoordinateCleaner::cc_zero))
  passo("latitude igual a longitude", limpo(CoordinateCleaner::cc_equ))
  passo("centroide de pais ou estado (1 km)", limpo(CoordinateCleaner::cc_cen, test = "both", buffer = 1000))
  passo("sede de instituicao (100 m)", limpo(CoordinateCleaner::cc_inst, buffer = 100))

  r <- which(is.na(d$etapa))
  d$zona <- NA_character_; d$zona[r] <- d$zona_espacial[r]
  d$classe <- NA_character_
  d$classe[r] <- dplyr::case_when(d$zona[r] == "terrestre" ~ "terrestre", d$zona[r] == "costeiro" ~ "costeiro",
                                  d$zona[r] == "fora" ~ "fora", TRUE ~ "marinho")

  # lat/long invertidas: ponto fora do território cuja versão invertida cai dentro
  f <- r[d$zona[r] == "fora"]
  vv <- list(sinal_lat = \(a, o) cbind(-a, o), sinal_lon = \(a, o) cbind(a, -o), sinal_ambos = \(a, o) cbind(-a, -o),
             troca_lat_lon = \(a, o) cbind(o, a), troca_sinal_lat = \(a, o) cbind(-o, a),
             troca_sinal_lon = \(a, o) cbind(o, -a), troca_sinal_ambos = \(a, o) cbind(-o, -a))
  for (nm in names(vv)) {
    ff <- f[is.na(d$inversao[f])]
    if (!length(ff)) break
    m <- vv[[nm]](d$lat[ff], d$lon[ff])
    d$inversao[ff[classificar_territorio(m[, 1], m[, 2], terr)$classe != "fora"]] <- nm
  }
  d$etapa[f[!is.na(d$inversao[f])]] <- "lat/long invertidas"
  d$etapa[f[is.na(d$inversao[f])]] <- "fora do territorio brasileiro"

  # Trindade e Martim Vaz (para isolar o efeito da correção de 03/12/2026)
  d$trindade <- FALSE
  tz <- which(d$zona_espacial %in% c("MT", "ZC", "ZEE"))
  if (length(tz)) {
    p <- sf::st_as_sf(d[tz, c("lon", "lat")], coords = c("lon", "lat"), crs = 4326)
    d$trindade[tz] <- lengths(sf::st_intersects(p, terr$trindade)) > 0
  }

  ordem <- c("coordenada invalida (fora do intervalo)", "coordenada 0,0", "latitude igual a longitude",
             "centroide de pais ou estado (1 km)", "sede de instituicao (100 m)", "lat/long invertidas",
             "fora do territorio brasileiro")
  total <- sum(d$n); resto <- total
  log <- tibble::tibble(etapa = "registros com coordenada", coordenadas_distintas = nrow(d), registros_removidos = 0, registros_restantes = total)
  for (e in ordem) {
    x <- d$etapa %in% e; resto <- resto - sum(d$n[x])
    log <- dplyr::bind_rows(log, tibble::tibble(etapa = e, coordenadas_distintas = sum(x), registros_removidos = sum(d$n[x]), registros_restantes = resto))
  }
  log <- dplyr::bind_rows(log, tibble::tibble(etapa = "registros sem coordenada (conjunto separado)", coordenadas_distintas = NA,
                                              registros_removidos = NA, registros_restantes = n_sem_coord))
  list(coord = tibble::as_tibble(d), log = log)
}

# arquitetura.md: 9.3 Recorte (registros sem coordenada)
# Normalização de stateProvince para comparar com as UFs: sem acento, só letras, sem "estado de"/"state";
# corrige os mojibakes frequentes (U+00B7, U+201E e U+FFFD no lugar de á/ã). Escapes \\u: o R pode ler o arquivo fora de UTF-8.
SQL_NORM <- function(x) sprintf("regexp_replace(regexp_replace(regexp_replace(lower(strip_accents(replace(replace(replace(coalesce(%s, ''), '\u00b7', 'a'), '\u201e', 'a'), '\ufffd', 'a'))),
  '[^a-z]', '', 'g'), '^(estado|etat|est)(de|do|da|du)?', ''), '(state|brazil|brasil)$', '')", x)
# valores que equivalem a estado vazio (sem informação ou só o país / uma região do Brasil)
SP_VAZIOS <- c("", "nd", "na", "sd", "none", "null", "unknown", "notstated", "naoespecificado", "naoinformado", "naodeterminado",
               "semprocedencia", "desconhecido", "indeterminado", "ignorado", "semdados", "brasil", "brazil", "br", "bra",
               "norte", "nordeste", "sudeste", "sul", "centrooeste", "regiaonorte", "regiaonordeste", "regiaosudeste", "regiaosul",
               "regiaocentrooeste")
# nomes históricos ou cidade-capital que identificam uma UF sem ambiguidade
SP_ALIAS <- c("brasilia", "guanabara", "guapore", "fernandodenoronha", "federaldistrict")
# países que, citados em locality/stateProvince/county, tornam o registro ambíguo (rios Paraguai e Uruguai não contam)
RE_OUTRO_PAIS <- "\\b(argentina|paraguay|paraguai|uruguay|uruguai|bolivia|peru|colombia|venezuela|ecuador|chile|guyana|guiana|guyane|suriname|surinam|panama|costa rica|mexico|estados unidos|united states)\\b"

# arquitetura.md: 9.3 Recorte (montagem dos registros)
# Com coordenada: dentro do território após a limpeza. Sem coordenada: Brasil sem ambiguidade, em dois conjuntos
# (estado confirmado; só país); os ambíguos ficam fora das métricas e são reportados. Grava também o arquivo do COL-05.
montar_registros_recorte <- function(registros, universo, coord, snapshot, dir_int, dir_tab, arq_col05,
                                     uf_shp = "dados/poligonos/uf/BR_UF_2022.shp") {
  dir.create(dir_int, showWarnings = FALSE, recursive = TRUE)
  so_terra <- paste0("'", CLASSES_SO_TERRA, "'", collapse = ", ")
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  q <- function(s) tibble::as_tibble(DBI::dbGetQuery(con, s))
  uf <- sf::st_drop_geometry(sf::st_read(uf_shp, quiet = TRUE))[, c("SIGLA_UF", "NM_UF")]
  DBI::dbWriteTable(con, "uf_nomes", data.frame(nome = c(uf$NM_UF, SP_ALIAS)), temporary = TRUE)
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE ufs AS SELECT %s AS n FROM uf_nomes", SQL_NORM("nome")))
  DBI::dbWriteTable(con, "siglas", data.frame(s = tolower(uf$SIGLA_UF)), temporary = TRUE)
  DBI::dbWriteTable(con, "sp_vazios", data.frame(n = SP_VAZIOS), temporary = TRUE)
  DBI::dbWriteTable(con, "coord", as.data.frame(coord[, c("lat", "lon", "etapa", "classe", "zona", "zona_espacial", "inversao", "trindade")]),
                    temporary = TRUE)

  # --- sem coordenada: texto de localidade do snapshot e classificação -------------------------------
  DBI::dbExecute(con, sprintf("ATTACH '%s' AS snap (READ_ONLY)", snapshot))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE sc AS
    SELECT r.\"occurrenceID\", r.colecao, u.\"stateProvince\" AS sp, u.country, u.\"countryCode\" AS cc
    FROM read_parquet('%s') r LEFT JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao)
    WHERE r.lat IS NULL OR r.lon IS NULL", registros, universo))
  DBI::dbExecute(con, "
    CREATE TEMP TABLE loc AS
    SELECT o.\"occurrenceID\", any_value(o.locality) AS locality, any_value(o.\"verbatimLocality\") AS verbatimLocality,
           any_value(o.county) AS county
    FROM snap.occurrence o SEMI JOIN sc ON sc.\"occurrenceID\" = o.\"occurrenceID\" GROUP BY 1")
  # cada parte de stateProvince ("MT/MS", "PA e TO") precisa ser UF: sigla exata ou nome com até 1 erro (2 se >= 9 letras)
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE sp_partes AS
    WITH p AS (SELECT DISTINCT sp, unnest(regexp_split_to_array(sp, '\\s*(/|\\||,|;|&|\\s+e\\s+|\\s+-\\s+)\\s*')) AS parte FROM sc WHERE sp IS NOT NULL),
         n AS (SELECT sp, parte, %s AS np, lower(trim(parte)) AS bruto, %s AS sp_n FROM p)
    SELECT sp, bool_or(sp_n IN (SELECT n FROM sp_vazios) OR sp_n IN (SELECT s FROM siglas)) OR bool_and(np IN (SELECT n FROM sp_vazios) OR bruto IN (SELECT s FROM siglas)
                        OR EXISTS (SELECT 1 FROM ufs WHERE damerau_levenshtein(ufs.n, np) <=
                                     CASE WHEN length(ufs.n) >= 9 THEN 2 WHEN length(ufs.n) >= 5 THEN 1 ELSE 0 END)) AS e_uf,
           bool_or(sp_n IN (SELECT n FROM sp_vazios)) OR bool_and(np IN (SELECT n FROM sp_vazios)) AS vazio
    FROM n GROUP BY sp", SQL_NORM("parte"), SQL_NORM("sp")))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE sc_class AS
    WITH b AS (
      SELECT sc.*, l.locality, l.county,
             coalesce(p.vazio, TRUE) AS sp_vazio, coalesce(p.e_uf, FALSE) AS sp_uf,
             regexp_replace(lower(strip_accents(concat_ws(' ', l.locality, l.\"verbatimLocality\", sc.sp, l.county))),
                            'rio (paraguai|paraguay|uruguai|uruguay)', '', 'g') AS txt,
             regexp_replace(lower(strip_accents(coalesce(sc.country, ''))), '[^a-z]', '', 'g') AS pais_n,
             upper(trim(coalesce(sc.cc, ''))) AS cc_n
      FROM sc LEFT JOIN loc l USING (\"occurrenceID\") LEFT JOIN sp_partes p ON p.sp = sc.sp)
    SELECT *,
      CASE WHEN (cc_n <> '' AND cc_n NOT IN ('BR', 'BRA'))
                OR (pais_n <> '' AND NOT regexp_matches(pais_n, 'bra[sz]il|bresil|^br$|^bra$'))
                OR regexp_matches(lower(strip_accents(coalesce(country, ''))), '%s')
             THEN 'pais conflitante'
           WHEN regexp_matches(txt, '%s') THEN 'menciona outro pais'
           WHEN NOT sp_vazio AND NOT sp_uf THEN 'estado nao e UF brasileira'
      END AS motivo_ambiguo,
      regexp_extract(txt, '%s', 1) AS pais_citado
    FROM b", RE_OUTRO_PAIS, RE_OUTRO_PAIS, RE_OUTRO_PAIS))

  # --- todos os registros com o status do recorte ------------------------------------------------
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE rr AS
    SELECT r.*, c.zona AS zona_recorte, c.classe AS classe_recorte, c.etapa AS etapa_exclusao, c.inversao AS inversao_recorte,
           coalesce(c.trindade, FALSE) AS trindade_martim_vaz,
           -- anfíbios: só terra e águas interiores (IBGE 2026; decisão de 04/12/2026); o buffer de costa conta como terra
           (r.classe IN (%s)) AS so_terra,
           CASE WHEN r.lat IS NOT NULL AND r.lon IS NOT NULL AND coalesce(c.etapa, '') NOT IN ('coordenada invalida (fora do intervalo)', 'coordenada 0,0')
                THEN CASE WHEN r.classe IN (%s) THEN coalesce(c.zona_espacial, 'fora') IN ('terrestre', 'costeiro')
                          ELSE coalesce(c.zona_espacial, 'fora') <> 'fora' END END AS dentro_recorte,
           CASE WHEN r.lat IS NULL OR r.lon IS NULL THEN
                  CASE WHEN s.motivo_ambiguo IS NOT NULL THEN 'sem_coordenada_ambiguo'
                       WHEN s.sp_uf AND NOT s.sp_vazio THEN 'sem_coordenada_estado_confirmado'
                       ELSE 'sem_coordenada_so_pais' END
                WHEN c.etapa IS NULL AND (r.classe NOT IN (%s) OR r.classe IS NULL OR c.zona IN ('terrestre', 'costeiro')) THEN 'dentro_do_territorio'
                ELSE 'excluido' END AS status_recorte
    FROM read_parquet('%s') r
    LEFT JOIN coord c ON c.lat = round(r.lat, 5) AND c.lon = round(r.lon, 5)
    LEFT JOIN sc_class s ON s.\"occurrenceID\" = r.\"occurrenceID\" AND s.colecao = r.colecao", so_terra, so_terra, so_terra, registros))
  DBI::dbExecute(con, "UPDATE rr SET etapa_exclusao = 'sem coordenada ambiguo' WHERE status_recorte = 'sem_coordenada_ambiguo'")
  DBI::dbExecute(con, "UPDATE rr SET etapa_exclusao = 'anfibio no mar (fora da terra e aguas interiores)'
                       WHERE status_recorte = 'excluido' AND etapa_exclusao IS NULL AND so_terra")

  f_rec <- file.path(dir_int, "registros_recorte.parquet"); f_exc <- file.path(dir_int, "registros_excluidos_recorte.parquet")
  f_uni <- file.path(dir_int, "universo_recorte.parquet")
  manter <- "status_recorte IN ('dentro_do_territorio', 'sem_coordenada_estado_confirmado', 'sem_coordenada_so_pais')"
  DBI::dbExecute(con, sprintf("COPY (SELECT * FROM rr WHERE %s) TO '%s' (FORMAT PARQUET)", manter, f_rec))
  DBI::dbExecute(con, sprintf("COPY (SELECT * FROM rr WHERE NOT (%s)) TO '%s' (FORMAT PARQUET)", manter, f_exc))
  DBI::dbExecute(con, sprintf("COPY (SELECT u.* FROM read_parquet('%s') u SEMI JOIN read_parquet('%s') k USING (\"occurrenceID\", colecao)) TO '%s' (FORMAT PARQUET)",
                              universo, f_rec, f_uni))
  # COL-05 (R/recomendacoes.R): um registro por linha, dentro_recorte lógico (NA sem coordenada, inválida ou 0,0)
  DBI::dbExecute(con, sprintf("COPY (SELECT \"occurrenceID\", colecao, dentro_recorte, zona_recorte, classe_recorte, status_recorte FROM rr)
                               TO '%s' (FORMAT PARQUET)", arq_col05))

  # ambíguos: contagem por motivo e exemplos (fora das métricas)
  amb <- q("SELECT motivo_ambiguo AS motivo, count(*) AS n_registros, count(DISTINCT colecao) AS n_colecoes FROM sc_class
            WHERE motivo_ambiguo IS NOT NULL GROUP BY 1 ORDER BY 2 DESC")
  ex <- q("SELECT motivo_ambiguo AS motivo, colecao, \"occurrenceID\", country, cc AS countryCode, sp AS stateProvince, county,
                  left(locality, 200) AS locality, pais_citado
           FROM (SELECT *, row_number() OVER (PARTITION BY motivo_ambiguo ORDER BY hash(\"occurrenceID\")) AS k FROM sc_class
                 WHERE motivo_ambiguo IS NOT NULL) WHERE k <= 30 ORDER BY motivo, colecao")
  sp_top <- q("SELECT sp AS stateProvince, motivo_ambiguo AS motivo, count(*) AS n_registros FROM sc_class
               WHERE motivo_ambiguo IS NOT NULL GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 100")
  readr::write_csv(amb, file.path(dir_tab, "recorte_sem_coordenada_ambiguo.csv"))
  readr::write_csv(ex, file.path(dir_tab, "recorte_sem_coordenada_ambiguo_exemplos.csv"))
  readr::write_csv(sp_top, file.path(dir_tab, "recorte_sem_coordenada_ambiguo_valores.csv"))
  c(registros = f_rec, excluidos = f_exc, universo = f_uni, col05 = arq_col05)
}

# arquitetura.md: 9.4 Métricas (tabelas por zona, por grupo e por conjunto, com e sem coordenada separados)
resumo_recorte <- function(rec, dir) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  q <- function(s) tibble::as_tibble(DBI::dbGetQuery(con, s))
  base <- sprintf("(SELECT *, CASE WHEN status_recorte = 'dentro_do_territorio' THEN 'com_coordenada' ELSE status_recorte END AS conjunto
                    FROM read_parquet('%s'))", rec)
  esp <- "count(DISTINCT CASE WHEN categoria_taxonomica IN ('valido', 'sinonimo') THEN taxonid_ctfb END)"
  agg <- sprintf("count(*) AS n_registros, count(DISTINCT colecao) AS n_colecoes, %s AS n_taxa_ctfb,
      round(100.0 * avg((categoria_taxonomica = 'valido')::INT), 1) AS pct_valido,
      round(100.0 * avg((categoria_taxonomica = 'sinonimo')::INT), 1) AS pct_sinonimo,
      round(100.0 * avg((categoria_taxonomica = 'ausente_ctfb')::INT), 1) AS pct_ausente_ctfb,
      round(100.0 * avg((categoria_taxonomica = 'so_genero_ou_acima')::INT), 1) AS pct_so_genero", esp)
  por_zona <- q(sprintf("SELECT conjunto, coalesce(zona_recorte, status_recorte) AS zona, %s FROM %s GROUP BY 1, 2 ORDER BY 1, n_registros DESC", agg, base))
  por_grupo <- q(sprintf("SELECT coalesce(classe, 'sem classe') AS grupo, conjunto, %s FROM %s GROUP BY 1, 2 ORDER BY 1, 2", agg, base))
  grupo_zona <- q(sprintf("SELECT coalesce(classe, 'sem classe') AS grupo, conjunto, coalesce(zona_recorte, status_recorte) AS zona,
      count(*) AS n_registros, %s AS n_taxa_ctfb FROM %s GROUP BY 1, 2, 3 ORDER BY 1, 4 DESC", esp, base))
  # táxons do CTFB: só com coordenada, só sem coordenada e total (com e sem juntos)
  taxa <- q(sprintf("SELECT 'com_coordenada' AS conjunto, %1$s AS n_taxa_ctfb, count(*) AS n_registros FROM %2$s WHERE conjunto = 'com_coordenada'
             UNION ALL SELECT 'sem_coordenada (estado confirmado + so pais)', %1$s, count(*) FROM %2$s WHERE conjunto <> 'com_coordenada'
             UNION ALL SELECT 'total', %1$s, count(*) FROM %2$s", esp, base))
  readr::write_csv(por_zona, file.path(dir, "recorte_por_zona.csv"))
  readr::write_csv(por_grupo, file.path(dir, "recorte_por_grupo.csv"))
  readr::write_csv(grupo_zona, file.path(dir, "recorte_grupo_por_zona.csv"))
  readr::write_csv(taxa, file.path(dir, "recorte_taxa_ctfb_por_conjunto.csv"))
  list(por_zona = por_zona, por_grupo = por_grupo, grupo_zona = grupo_zona, taxa = taxa)
}

# arquitetura.md: 9.4 Comparação com a análise principal (terra + 12 mn)
# Antes (registros da análise principal) x depois (recorte). O recorte é um subconjunto: o que muda é
# o que sai (limpeza, fora do território, sem coordenada ambíguo) e o que deixa de ser sinalizado como fora do Brasil.
comparar_recortes <- function(antes, rec, exc, dir) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  q <- function(s) tibble::as_tibble(DBI::dbGetQuery(con, s))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE a AS SELECT \"occurrenceID\", colecao, coalesce(classe, 'sem classe') AS grupo, categoria_taxonomica AS cat,
      CASE WHEN categoria_taxonomica IN ('valido', 'sinonimo') THEN taxonid_ctfb END AS taxa, fora_brasil FROM read_parquet('%s')", antes))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE n AS SELECT \"occurrenceID\", colecao, zona_recorte, status_recorte FROM read_parquet('%s')", rec))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE x AS SELECT \"occurrenceID\", colecao, etapa_exclusao FROM read_parquet('%s')", exc))
  por_grupo <- q("
    WITH t AS (SELECT a.grupo, a.taxa, a.fora_brasil, n.\"occurrenceID\" IS NOT NULL AS ficou, x.etapa_exclusao, n.zona_recorte
               FROM a LEFT JOIN n USING (\"occurrenceID\", colecao) LEFT JOIN x USING (\"occurrenceID\", colecao))
    SELECT grupo, count(*) AS registros_antes, sum(ficou::INT) AS registros_depois,
           sum((NOT ficou)::INT) AS registros_perdidos,
           sum((ficou AND fora_brasil)::INT) AS registros_reclassificados_fora_para_dentro,
           count(DISTINCT taxa) AS taxa_antes, count(DISTINCT CASE WHEN ficou THEN taxa END) AS taxa_depois
    FROM t GROUP BY 1 ORDER BY registros_antes DESC")
  por_grupo$taxa_perdidos <- por_grupo$taxa_antes - por_grupo$taxa_depois
  # táxons que antes só tinham registros sinalizados como fora do Brasil e agora têm registro dentro do território
  ganhos <- q("
    WITH t AS (SELECT a.grupo, a.taxa, a.fora_brasil, n.\"occurrenceID\" IS NOT NULL AS ficou FROM a LEFT JOIN n USING (\"occurrenceID\", colecao) WHERE a.taxa IS NOT NULL),
         p AS (SELECT grupo, taxa, bool_or(NOT coalesce(fora_brasil, FALSE)) AS tinha_dentro_antes, bool_or(ficou) AS tem_depois FROM t GROUP BY 1, 2)
    SELECT grupo, sum((NOT tinha_dentro_antes AND tem_depois)::INT) AS taxa_ganhos_so_pelas_zonas_novas,
           sum((tinha_dentro_antes AND NOT tem_depois)::INT) AS taxa_perdidos_so_por_exclusao,
           sum((NOT tinha_dentro_antes AND NOT tem_depois)::INT) AS taxa_so_registros_fora_e_excluidos
    FROM p GROUP BY 1")
  por_grupo <- dplyr::left_join(por_grupo, ganhos, by = "grupo")
  total <- q("SELECT count(*) AS registros_antes, sum((n.\"occurrenceID\" IS NOT NULL)::INT) AS registros_depois,
                     count(DISTINCT a.taxa) AS taxa_antes, count(DISTINCT CASE WHEN n.\"occurrenceID\" IS NOT NULL THEN a.taxa END) AS taxa_depois
              FROM a LEFT JOIN n USING (\"occurrenceID\", colecao)")
  motivo <- q("SELECT etapa_exclusao AS motivo, count(*) AS n_registros FROM x GROUP BY 1 ORDER BY 2 DESC")
  readr::write_csv(por_grupo, file.path(dir, "recorte_comparacao_por_grupo.csv"))
  readr::write_csv(total, file.path(dir, "recorte_comparacao_total.csv"))
  readr::write_csv(motivo, file.path(dir, "recorte_exclusoes_por_motivo.csv"))
  list(por_grupo = por_grupo, total = total, motivo = motivo)
}

# arquitetura.md: 9.4 Comparação com a rodada anterior do recorte (24/11/2026)
# Registros e táxons ganhos/perdidos por grupo e por zona. O motivo isola as duas mudanças de 03/12/2026:
# Trindade e Martim Vaz (registro ganho cuja coordenada cai nas feições de Trindade) e o novo critério dos
# registros sem coordenada (registro perdido por ser ambíguo). O resto entra como "outro".
comparar_rodada_anterior <- function(dir_antigo, rec, exc, saida) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  q <- function(s) tibble::as_tibble(DBI::dbGetQuery(con, s))
  ant <- file.path(dir_antigo, "registros_recorte.parquet")
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE t AS
    WITH a AS (SELECT \"occurrenceID\", colecao, coalesce(classe, 'sem classe') AS grupo, status_recorte AS status_a,
                      coalesce(zona_recorte, status_recorte) AS zona_a,
                      CASE WHEN categoria_taxonomica IN ('valido', 'sinonimo') THEN taxonid_ctfb END AS taxa FROM read_parquet('%s')),
         n AS (SELECT \"occurrenceID\", colecao, coalesce(classe, 'sem classe') AS grupo, status_recorte AS status_n,
                      coalesce(zona_recorte, status_recorte) AS zona_n, trindade_martim_vaz,
                      CASE WHEN categoria_taxonomica IN ('valido', 'sinonimo') THEN taxonid_ctfb END AS taxa FROM read_parquet('%s')),
         x AS (SELECT \"occurrenceID\", colecao, status_recorte AS status_x, etapa_exclusao FROM read_parquet('%s'))
    SELECT coalesce(n.\"occurrenceID\", a.\"occurrenceID\") AS id, coalesce(n.grupo, a.grupo) AS grupo,
           coalesce(n.taxa, a.taxa) AS taxa, a.\"occurrenceID\" IS NOT NULL AS antes, n.\"occurrenceID\" IS NOT NULL AS depois,
           coalesce(n.zona_n, a.zona_a) AS zona,
           CASE WHEN a.\"occurrenceID\" IS NULL AND n.trindade_martim_vaz THEN 'trindade_martim_vaz'
                WHEN n.\"occurrenceID\" IS NULL AND x.status_x = 'sem_coordenada_ambiguo' THEN 'criterio_sem_coordenada'
                WHEN (a.\"occurrenceID\" IS NULL) <> (n.\"occurrenceID\" IS NULL) THEN 'outro' END AS motivo
    FROM a FULL JOIN n USING (\"occurrenceID\", colecao)
    LEFT JOIN x ON x.\"occurrenceID\" = coalesce(a.\"occurrenceID\", n.\"occurrenceID\") AND x.colecao = coalesce(a.colecao, n.colecao)",
    ant, rec, exc))
  agg <- function(dim, nivel = dim) q(sprintf("
    WITH tx AS (SELECT %1$s AS valor, taxa, bool_or(antes) AS ta, bool_or(depois) AS td,
                       bool_or(depois AND motivo = 'trindade_martim_vaz') AS td_trin,
                       bool_or(depois AND coalesce(motivo, '') <> 'trindade_martim_vaz') AS td_resto,
                       bool_or(antes AND coalesce(motivo, '') <> 'criterio_sem_coordenada') AS ta_resto
                FROM t WHERE taxa IS NOT NULL GROUP BY 1, 2),
         tt AS (SELECT valor, sum(ta::INT) AS taxa_antes, sum(td::INT) AS taxa_depois,
                       sum((td AND NOT ta)::INT) AS taxa_ganhos, sum((ta AND NOT td)::INT) AS taxa_perdidos,
                       sum((td AND NOT ta AND td_trin AND NOT td_resto)::INT) AS taxa_ganhos_so_trindade,
                       sum((ta AND NOT td AND NOT ta_resto)::INT) AS taxa_perdidos_so_criterio_sem_coordenada
                FROM tx GROUP BY 1)
    SELECT '%2$s' AS nivel, r.valor, registros_antes, registros_depois, registros_depois - registros_antes AS saldo,
           ganhos_trindade_martim_vaz, ganhos_outros, perdidos_criterio_sem_coordenada, perdidos_outros,
           coalesce(taxa_antes, 0) AS taxa_antes, coalesce(taxa_depois, 0) AS taxa_depois, coalesce(taxa_ganhos, 0) AS taxa_ganhos,
           coalesce(taxa_perdidos, 0) AS taxa_perdidos, coalesce(taxa_ganhos_so_trindade, 0) AS taxa_ganhos_so_trindade,
           coalesce(taxa_perdidos_so_criterio_sem_coordenada, 0) AS taxa_perdidos_so_criterio_sem_coordenada
    FROM (SELECT %1$s AS valor, sum(antes::INT) AS registros_antes, sum(depois::INT) AS registros_depois,
                 sum((depois AND NOT antes AND motivo = 'trindade_martim_vaz')::INT) AS ganhos_trindade_martim_vaz,
                 sum((depois AND NOT antes AND motivo = 'outro')::INT) AS ganhos_outros,
                 sum((antes AND NOT depois AND motivo = 'criterio_sem_coordenada')::INT) AS perdidos_criterio_sem_coordenada,
                 sum((antes AND NOT depois AND motivo = 'outro')::INT) AS perdidos_outros
          FROM t GROUP BY 1) r LEFT JOIN tt USING (valor)
    ORDER BY abs(registros_depois - registros_antes) DESC", dim, nivel))
  tot <- agg("'total'", "total")
  out <- dplyr::bind_rows(tot, agg("grupo"), agg("zona"))
  readr::write_csv(out, saida)
  out
}

# arquitetura.md: 9.4 Mapa dos registros sobre o polígono
fig_mapa_recorte <- function(coord, terr, max_pts = 150000) {
  sf::sf_use_s2(FALSE); on.exit(sf::sf_use_s2(TRUE))
  simp <- function(g) sf::st_simplify(sf::st_make_valid(g), dTolerance = 0.02)
  zee <- simp(sf::st_union(c(terr$mt, terr$zc, terr$zee))); ecs <- simp(terr$ecs); terra <- simp(terr$terra)
  trin <- simp(terr$trindade)
  set.seed(2026)
  dentro <- coord[is.na(coord$etapa), ]; dentro <- dentro[sample(nrow(dentro), min(nrow(dentro), max_pts)), ]
  fora <- coord[coord$etapa %in% "fora do territorio brasileiro", ]; fora <- fora[sample(nrow(fora), min(nrow(fora), 20000)), ]
  dentro$zona <- factor(dentro$zona, c("terrestre", "costeiro", "MT", "ZC", "ZEE", "PCE", "PCE_pleito"),
                        c("Land", "Coastal buffer (5 km)", "Territorial sea", "Contiguous zone", "EEZ", "Extended shelf (CLCS recommendation)", "Extended shelf (claim only)"))
  ggplot2::ggplot() +
    ggplot2::geom_sf(data = ecs, fill = "#DCE9F2", colour = NA) + ggplot2::geom_sf(data = zee, fill = "#BFD7EA", colour = NA) +
    ggplot2::geom_sf(data = trin, fill = NA, colour = "#D55E00", linewidth = 0.5, linetype = "22") +
    ggplot2::geom_sf(data = terra, fill = "grey92", colour = "grey55", linewidth = 0.15) +
    ggplot2::geom_point(data = fora, ggplot2::aes(lon, lat), colour = "grey35", size = 0.15, alpha = 0.5, shape = 4) +
    ggplot2::geom_point(data = dentro, ggplot2::aes(lon, lat, colour = zona), size = 0.2, alpha = 0.6) +
    ggplot2::annotate("label", x = -29.1, y = -25.4, label = "Trindade and\nMartim Vaz EEZ", size = 2.8, colour = "#D55E00", fill = "white") +
    ggplot2::scale_colour_manual(values = c(Land = "#009E73", `Coastal buffer (5 km)` = "#E69F00", `Territorial sea` = "#0072B2",
                                            `Contiguous zone` = "#56B4E9", EEZ = "#CC79A7", `Extended shelf (CLCS recommendation)` = "#D55E00", `Extended shelf (claim only)` = "#882255"), name = NULL,
                                 guide = ggplot2::guide_legend(override.aes = list(size = 2, alpha = 1))) +
    ggplot2::coord_sf(xlim = c(-76, -22), ylim = c(-38, 8), expand = FALSE) +
    ggplot2::labs(x = NULL, y = NULL, caption = "Crosses: distinct coordinates outside the territory (sample). Points: distinct coordinates kept (sample). Dashed: Trindade and Martim Vaz.") +
    ggplot2::theme_minimal(base_size = 10) + ggplot2::theme(legend.position = "bottom")
}

# --- Execução completa --------------------------------------------------------------
# arquitetura.md: 9. Recorte pelo território brasileiro inteiro
# Entradas: universo.parquet e registros.parquet da análise principal. Saídas em dir_out e dir_int.
executar_recorte <- function(universo, registros, ctfb_uf, ctfb_db, instituicoes, snapshot,
                             dir_out = "output/recorte", dir_int = "dados/intermediarios/recorte",
                             dir_poligonos = "dados/poligonos/recorte",
                             arq_col05 = file.path(dirname(dir_int), "recorte_registros.parquet"),
                             dir_antigo = "dados/intermediarios/recorte_2026-11-24", buffer_m = 5000) {
  tab <- file.path(dir_out, "tabelas"); fig <- file.path(dir_out, "figuras")
  for (d in c(tab, fig, dir_int)) dir.create(d, showWarnings = FALSE, recursive = TRUE)
  arq <- baixar_camadas_recorte(dir_poligonos)
  terr <- carregar_territorio(arq, dir_poligonos, buffer_m = buffer_m)
  testar_ilhas(terr, file.path(tab, "recorte_teste_ilhas.csv"))  # para aqui se as ilhas não estiverem cobertas

  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  coord0 <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    SELECT round(lat, 5) AS lat, round(lon, 5) AS lon, count(*) AS n FROM read_parquet('%s')
    WHERE lat IS NOT NULL AND lon IS NOT NULL GROUP BY 1, 2", registros)))
  n_sem <- DBI::dbGetQuery(con, sprintf("SELECT count(*) FROM read_parquet('%s') WHERE lat IS NULL OR lon IS NULL", registros))[[1]]
  lr <- limpar_e_recortar(coord0, terr, n_sem)
  arrow::write_parquet(lr$coord, file.path(dir_int, "coord_recorte.parquet"))
  readr::write_csv(lr$log, file.path(tab, "recorte_log_limpeza.csv"))

  p <- montar_registros_recorte(registros, universo, lr$coord, snapshot, dir_int, tab, arq_col05)

  # Conjuntos separados: com coordenada (validados no espaço) e sem coordenada (só texto, três categorias)
  conj <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("SELECT status_recorte AS conjunto, count(*) AS n_registros,
            status_recorte IN ('dentro_do_territorio', 'sem_coordenada_estado_confirmado', 'sem_coordenada_so_pais') AS entra_nas_metricas
            FROM read_parquet('%s') GROUP BY 1 ORDER BY 2 DESC", p[["col05"]])))
  readr::write_csv(conj, file.path(tab, "recorte_conjuntos.csv"))
  rz <- resumo_recorte(p[["registros"]], tab)

  # Métricas da análise principal (CTFB) refeitas com o recorte
  dados <- carregar_registros(p[["registros"]])
  tabela_taxonomica(dados, tab); tabela_geografica(dados, tab); resumo_colecao(dados, tab)
  cobertura_ctfb(p[["registros"]], ctfb_db, tab); discordancia_colecoes(p[["registros"]], tab)
  nomes_distintos(p[["registros"]], p[["universo"]], tab)
  na <- rodar_python("python/nomes_ausentes.py", ctfb_db, p[["registros"]], p[["universo"]], instituicoes, file.path(tab, "nomes_ausentes.csv"))
  erro_vs_inadequado(p[["registros"]], na, p[["universo"]], tab)
  dist <- distribuicao_corrigida(p[["registros"]], ctfb_uf, instituicoes, tab); lacunas_inventario(dist, tab)

  comparar_recortes(registros, p[["registros"]], p[["excluidos"]], tab)
  if (file.exists(file.path(dir_antigo, "registros_recorte.parquet")))
    comparar_rodada_anterior(dir_antigo, p[["registros"]], p[["excluidos"]], file.path(tab, "recorte_comparacao_24nov.csv"))
  ggplot2::ggsave(file.path(fig, "mapa_recorte_territorial.png"), fig_mapa_recorte(lr$coord, terr), width = 10, height = 9, dpi = 200)
  writeLines(utils::capture.output(sessionInfo()), file.path(dir_out, "sessionInfo.txt"))
  file.copy(file.path(dir_poligonos, "versoes_camadas.csv"), file.path(tab, "recorte_versoes_camadas.csv"), overwrite = TRUE)
  c(log = file.path(tab, "recorte_log_limpeza.csv"), col05 = p[["col05"]])
}
