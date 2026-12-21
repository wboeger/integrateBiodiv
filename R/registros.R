# arquitetura.md: 3 + 4 -> tabela única de registros com todas as classificações
# (taxonomia, geografia, erro típico, outlier, coerência com o CTFB por UF).

CHAVE_COORD <- 'round("decimalLatitude", 5) = g.lat AND round("decimalLongitude", 5) = g.lon
                AND ceil("coordinateUncertaintyInMeters" / 100) * 100 IS NOT DISTINCT FROM g.inc'

uf_regiao <- function(uf_shp = "dados/poligonos/uf/BR_UF_2022.shp") {
  tibble::as_tibble(sf::st_drop_geometry(sf::st_read(uf_shp, quiet = TRUE)))[, c("SIGLA_UF", "NM_REGIAO")]
}

# Normaliza stateProvince declarado em texto para uma das 27 siglas de UF (sem usar coordenadas;
# usado para evitar circularidade no GLMM geográfico [C2] e para coerência UF x coordenada [C8]).
sql_uf_declarada <- function(col = 'u."stateProvince"') {
  norm <- sprintf("regexp_replace(lower(strip_accents(trim(coalesce(%s, '')))), '[^a-z]+', ' ', 'g')", col)
  sprintf("CASE trim(%s)
    WHEN 'ac' THEN 'AC' WHEN 'acre' THEN 'AC'
    WHEN 'al' THEN 'AL' WHEN 'alagoas' THEN 'AL'
    WHEN 'ap' THEN 'AP' WHEN 'amapa' THEN 'AP'
    WHEN 'am' THEN 'AM' WHEN 'amazonas' THEN 'AM'
    WHEN 'ba' THEN 'BA' WHEN 'bahia' THEN 'BA'
    WHEN 'ce' THEN 'CE' WHEN 'ceara' THEN 'CE'
    WHEN 'df' THEN 'DF' WHEN 'distrito federal' THEN 'DF'
    WHEN 'es' THEN 'ES' WHEN 'espirito santo' THEN 'ES'
    WHEN 'go' THEN 'GO' WHEN 'goias' THEN 'GO'
    WHEN 'ma' THEN 'MA' WHEN 'maranhao' THEN 'MA'
    WHEN 'mt' THEN 'MT' WHEN 'mato grosso' THEN 'MT'
    WHEN 'ms' THEN 'MS' WHEN 'mato grosso do sul' THEN 'MS'
    WHEN 'mg' THEN 'MG' WHEN 'minas gerais' THEN 'MG'
    WHEN 'pa' THEN 'PA' WHEN 'para' THEN 'PA'
    WHEN 'pb' THEN 'PB' WHEN 'paraiba' THEN 'PB'
    WHEN 'pr' THEN 'PR' WHEN 'parana' THEN 'PR'
    WHEN 'pe' THEN 'PE' WHEN 'pernambuco' THEN 'PE'
    WHEN 'pi' THEN 'PI' WHEN 'piaui' THEN 'PI'
    WHEN 'rj' THEN 'RJ' WHEN 'rio de janeiro' THEN 'RJ'
    WHEN 'rn' THEN 'RN' WHEN 'rio grande do norte' THEN 'RN'
    WHEN 'rs' THEN 'RS' WHEN 'rio grande do sul' THEN 'RS'
    WHEN 'ro' THEN 'RO' WHEN 'rondonia' THEN 'RO'
    WHEN 'rr' THEN 'RR' WHEN 'roraima' THEN 'RR'
    WHEN 'sc' THEN 'SC' WHEN 'santa catarina' THEN 'SC'
    WHEN 'sp' THEN 'SP' WHEN 'sao paulo' THEN 'SP'
    WHEN 'se' THEN 'SE' WHEN 'sergipe' THEN 'SE'
    WHEN 'to' THEN 'TO' WHEN 'tocantins' THEN 'TO'
    ELSE NULL END", norm)
}

# Une universo + taxonomia + geografia + erros por coordenada (ainda sem outlier/UF-CTFB)
# regioes (etapa 4.5, opcional): UF costeira no mar (uf_mar), ecorregião marinha, mar aberto e bacia hidrográfica.
# uf_dist = UF que vale para a distribuição: a UF do IBGE em terra; no mar, a UF costeira defronte.
registros_base <- function(universo, tax, geo, erros, saida = "dados/intermediarios/registros_base.parquet", regioes = NULL) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbWriteTable(con, "uf_regiao", uf_regiao(), temporary = TRUE)
  rg_sql <- if (!is.null(regioes) && file.exists(regioes)) sprintf("read_parquet('%s')", regioes) else
    "(SELECT NULL::DOUBLE AS lat, NULL::DOUBLE AS lon, NULL::DOUBLE AS inc, NULL::VARCHAR AS uf_mar, NULL::VARCHAR AS ecorregiao_marinha,
             NULL::VARCHAR AS provincia_marinha, NULL::VARCHAR AS dominio_ctfb, NULL::BOOLEAN AS meow_por_proximidade,
             NULL::BOOLEAN AS mar_aberto, NULL::VARCHAR AS cd_macrorh, NULL::VARCHAR AS nm_macrorh, NULL::VARCHAR AS cd_mesorh,
             NULL::VARCHAR AS nm_mesorh WHERE false)"
  DBI::dbExecute(con, sprintf("
    COPY (
      SELECT u.\"occurrenceID\", u.colecao, u.class AS classe, u.\"order\" AS ordem,
        CASE WHEN u.year IS NULL OR u.year < 1700 OR u.year > 2026 THEN NULL
             WHEN u.year < 1900 THEN 1890 ELSE (u.year // 10) * 10 END AS decada,
        t.categoria_taxonomica, t.nome_validado, t.\"taxonID_ctfb\" AS taxonid_ctfb,
        u.\"decimalLatitude\" AS lat, u.\"decimalLongitude\" AS lon,
        (g.lat IS NOT NULL) AS tem_coord, g.classe AS geo_classe, g.uf, r.\"NM_REGIAO\" AS regiao,
        %s AS uf_declarada, rd.\"NM_REGIAO\" AS regiao_declarada,
        coalesce(g.dentro_br, false) AS dentro_br, coalesce(g.dentro_zee, false) AS dentro_zee,
        coalesce(g.toca_br, false) AS toca_br, g.inversao,
        g.zona_jur, coalesce(g.dentro_terra, false) AS dentro_terra, coalesce(g.dentro_jur, false) AS dentro_jur,
        coalesce(g.toca_terra, false) AS toca_terra, coalesce(g.toca_jur, false) AS toca_jur,
        coalesce(e.erro_tipico, false) AS erro_tipico,
        e.zero, e.lat_igual_lon, e.centroide_pais_uf, e.capital, e.instituicao, e.centroide_uf_mun, e.invalida,
        rg.uf_mar, coalesce(g.uf, rg.uf_mar) AS uf_dist, rg.ecorregiao_marinha, rg.provincia_marinha, rg.dominio_ctfb,
        coalesce(rg.meow_por_proximidade, false) AS meow_por_proximidade, coalesce(rg.mar_aberto, false) AS mar_aberto,
        rg.cd_macrorh, rg.nm_macrorh, rg.cd_mesorh, rg.nm_mesorh
      FROM read_parquet('%s') u
      LEFT JOIN read_parquet('%s') t USING (\"occurrenceID\")
      LEFT JOIN read_parquet('%s') g ON u.\"decimalLatitude\" IS NOT NULL AND %s
      LEFT JOIN read_parquet('%s') e ON e.lat = g.lat AND e.lon = g.lon
      LEFT JOIN uf_regiao r ON r.\"SIGLA_UF\" = g.uf
      LEFT JOIN uf_regiao rd ON rd.\"SIGLA_UF\" = (%s)
      LEFT JOIN %s rg ON rg.lat = g.lat AND rg.lon = g.lon AND rg.inc IS NOT DISTINCT FROM g.inc
    ) TO '%s' (FORMAT PARQUET)", sql_uf_declarada(), universo, tax, geo, gsub('"decimal', 'u."decimal', gsub('"coordinateU', 'u."coordinateU', CHAVE_COORD)), erros, sql_uf_declarada(), rg_sql, saida))
  saida
}

# arquitetura.md: 4.3 Outlier geográfico por espécie (todas as coleções juntas)
# Nome validado (sinônimo -> válido); só registros dentro do Brasil e sem erro típico.
# Unidade = localidade única da espécie (0,01° ~ 1 km): evita pseudorreplicação por
# lotes da mesma localidade. N mínimo = 7 localidades. Método: quantil das distâncias (cc_outl).
outliers_especie <- function(base, saida = "dados/intermediarios/outliers.parquet", min_n = 7, mltpl = 5) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  loc <- DBI::dbGetQuery(con, sprintf("
    SELECT nome_validado AS especie, round(lon, 2) AS lon, round(lat, 2) AS lat
    FROM read_parquet('%s')
    WHERE dentro_br AND NOT erro_tipico AND categoria_taxonomica <> 'so_genero_ou_acima' AND nome_validado IS NOT NULL
    GROUP BY 1, 2, 3", base))
  n_sp <- table(loc$especie)
  loc$testada <- n_sp[loc$especie] >= min_n
  alvo <- loc[loc$testada, ]
  alvo$outlier <- FALSE
  if (nrow(alvo)) {
    ok <- CoordinateCleaner::cc_outl(alvo[, c("especie", "lon", "lat")], lon = "lon", lat = "lat",
                                     species = "especie", method = "quantile", mltpl = mltpl, tdi = 1000,
                                     value = "flagged", verbose = FALSE, min_occs = min_n)
    alvo$outlier <- !ok
  }
  loc$outlier <- FALSE
  loc$outlier[loc$testada] <- alvo$outlier
  loc$testada <- as.logical(loc$testada)
  arrow::write_parquet(loc, saida)
  saida
}

# arquitetura.md: 4.4 Coerência com a distribuição do CTFB (UF); + consolidação dos desfechos
registros_finais <- function(base, outl, ctfb_uf, saida = "dados/intermediarios/registros.parquet") {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE taxon_uf AS SELECT DISTINCT taxonid, uf AS uf_ctfb FROM read_parquet('%s')", ctfb_uf))
  DBI::dbExecute(con, "CREATE TEMP TABLE taxon_tem_dist AS SELECT DISTINCT taxonid FROM taxon_uf")
  DBI::dbExecute(con, sprintf("
    COPY (
      WITH b AS (
        SELECT b.*, o.outlier, coalesce(o.testada, false) AS outlier_testado
        FROM read_parquet('%s') b
        LEFT JOIN read_parquet('%s') o ON o.especie = b.nome_validado
          AND o.lon = round(b.lon, 2) AND o.lat = round(b.lat, 2)
          AND b.dentro_br AND NOT b.erro_tipico),
      c AS (
        SELECT b.*,
          -- 4.4 (+ 4.5): em terra vale a UF do IBGE; no mar (Amazônia Azul; anfíbios não), a UF costeira defronte (uf_dist)
          CASE WHEN b.erro_tipico OR b.uf_dist IS NULL OR b.taxonid_ctfb IS NULL
                    OR NOT (CASE WHEN coalesce(b.classe, '') IN (%s) THEN b.uf IS NOT NULL ELSE b.dentro_br OR b.dentro_jur END) THEN 'nao_avaliado'
               WHEN d.taxonid IS NULL THEN 'sem_distribuicao_ctfb'
               WHEN EXISTS (SELECT 1 FROM taxon_uf x WHERE x.taxonid = CAST(b.taxonid_ctfb AS VARCHAR) AND x.uf_ctfb = b.uf_dist)
                 THEN 'dentro_uf_ctfb' ELSE 'fora_uf_ctfb' END AS uf_ctfb_status
        FROM b LEFT JOIN taxon_tem_dist d ON d.taxonid = CAST(b.taxonid_ctfb AS VARCHAR))
      SELECT c.*,
        (c.categoria_taxonomica NOT IN ('valido', 'so_genero_ou_acima')) AS prob_tax_bruto,
        -- desfecho geográfico (decisão de 04/12/2026): só fora da jurisdição é erro estrito (anfíbios: fora da terra e águas interiores)
        %s AS fora_jurisdicao,
        CASE WHEN c.tem_coord THEN c.zona_jur END AS zona_jurisdicao,
        CASE WHEN c.classe IN (%s) THEN 'terra_aguas_interiores' ELSE 'amazonia_azul' END AS area_valida,
        (%s AND c.inversao IS NOT NULL) AS inversao_corrigivel,
        -- sensibilidade: terra + 12 mn (critério anterior) e terra + 12 mn + ZEE, sem a plataforma e sem a regra dos anfíbios
        (c.tem_coord AND NOT c.dentro_br AND NOT c.toca_br) AS fora_brasil,
        (c.tem_coord AND NOT c.dentro_zee AND NOT c.toca_br) AS fora_zee,
        coalesce(c.outlier, false) AS outlier_f
      FROM c) TO '%s' (FORMAT PARQUET)", base, outl, paste0("'", CLASSES_SO_TERRA, "'", collapse = ", "), sql_fora_jurisdicao("c."),
      paste0("'", CLASSES_SO_TERRA, "'", collapse = ", "), sql_fora_jurisdicao("c."), saida))
  saida
}

# Desfechos binários (decisão 10): taxonômico, geográfico, combinado.
carregar_registros <- function(registros) {
  d <- arrow::read_parquet(registros) |> dplyr::as_tibble()
  d |> dplyr::mutate(
    prob_tax = dplyr::if_else(categoria_taxonomica == "so_genero_ou_acima", NA, prob_tax_bruto),
    # Desfecho geográfico = só presença no Brasil: o registro declara o país como Brasil (universo) e as
    # coordenadas caem fora da jurisdição brasileira (terra e águas interiores + Amazônia Azul: mar territorial,
    # ZEE e plataforma continental; anfíbios: só terra e águas interiores). Decisão de 04/12/2026 (IBGE 2026).
    # Erro típico, outlier e UF fora do CTFB seguem como diagnósticos separados: a lista de UFs do CTFB é
    # incompleta e não pode definir erro do registro.
    prob_geo = dplyr::if_else(!tem_coord | invalida %in% TRUE, NA, fora_jurisdicao),
    # sensibilidade: critério anterior (terra + 12 mn) e terra + 12 mn + ZEE
    prob_geo_12mn = dplyr::if_else(!tem_coord | invalida %in% TRUE, NA, fora_brasil),
    prob_geo_zee = dplyr::if_else(!tem_coord | invalida %in% TRUE, NA, fora_zee),
    prob_comb = dplyr::case_when(
      prob_tax %in% TRUE | prob_geo %in% TRUE ~ TRUE,
      is.na(prob_tax) & is.na(prob_geo) ~ NA,
      TRUE ~ FALSE),
    decada = dplyr::coalesce(as.character(decada), "sem_data"),
    regiao = dplyr::coalesce(regiao, dplyr::if_else(tem_coord, "mar_ou_fora", "sem_coord")),
    regiao_declarada = dplyr::coalesce(regiao_declarada, "sem_uf_declarada"))
}
