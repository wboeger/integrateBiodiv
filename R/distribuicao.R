# arquitetura.md: 6.4 Distribuição corrigida (B2)
# Só registros validados (coordenadas, dentro do Brasil, sem erro típico, sem
# outlier, nome válido ou sinônimo resolvido no CTFB) servem de evidência de distribuição.
# O CTFB nunca perde UF por esta análise; ele só ganha candidatas a inclusão.
# 05/12/2026 (etapa 4.5): o CTFB guarda a distribuição marinha pela UF costeira; registros no mar (Amazônia Azul) contam
# para a UF defronte (uf_dist). Anfíbios: só terra. Colunas n_registros_mar/n_localidades_mar mostram a parte marinha.

# Registros validados (SQL), comuns às etapas 6.4, 6.8 e 6.9 e aos vouchers. ambiente: terra / marinho.
# Compatível com registros.parquet antigos (sem uf_dist): só terra, como antes.
sql_registros_validados <- function(registros) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  cols <- names(DBI::dbGetQuery(con, sprintf("SELECT * FROM read_parquet('%s') LIMIT 0", registros)))
  so_terra <- paste0("'", CLASSES_SO_TERRA, "'", collapse = ", ")
  opc <- function(x, tipo = "VARCHAR") if (x %in% cols) x else sprintf("NULL::%s AS %s", tipo, x)
  if ("uf_dist" %in% cols) {
    uf <- "uf_dist"
    onde <- sprintf("(geo_classe = 'terra' OR (geo_classe IN ('aguas_interiores', 'mar_territorial', 'zee', 'plataforma')
                      AND coalesce(classe, '') NOT IN (%s)))", so_terra)
    extra <- paste("mar_aberto, cd_macrorh, nm_macrorh, cd_mesorh, nm_mesorh", opc("ecorregiao_marinha"), opc("provincia_marinha"),
                   opc("dominio_ctfb"), sep = ", ")
  } else {
    uf <- "uf"; onde <- "geo_classe = 'terra'"
    extra <- "false AS mar_aberto, NULL::VARCHAR AS cd_macrorh, NULL::VARCHAR AS nm_macrorh, NULL::VARCHAR AS cd_mesorh,
              NULL::VARCHAR AS nm_mesorh, NULL::VARCHAR AS ecorregiao_marinha, NULL::VARCHAR AS provincia_marinha,
              NULL::VARCHAR AS dominio_ctfb"
  }
  sprintf("
    SELECT \"occurrenceID\", colecao, CAST(taxonid_ctfb AS VARCHAR) AS taxonid, %5$s, %6$s, %1$s AS uf,
           %7$s, %8$s,
           CASE WHEN geo_classe = 'terra' THEN 'terra' ELSE 'marinho' END AS ambiente, %2$s
    FROM read_parquet('%3$s')
    WHERE tem_coord AND %4$s AND NOT erro_tipico AND NOT outlier_f
      AND %1$s IS NOT NULL AND taxonid_ctfb IS NOT NULL
      AND categoria_taxonomica IN ('valido', 'sinonimo')", uf, extra, registros, onde, opc("nome_validado"), opc("classe"),
          if ("lon" %in% cols) "round(lon, 2) AS lon" else "NULL::DOUBLE AS lon",
          if ("lat" %in% cols) "round(lat, 2) AS lat" else "NULL::DOUBLE AS lat")
}

# "Coleções independentes" = instituições distintas (decisão do Walter, 02/12/2026; ver R/instituicoes.R).
distribuicao_corrigida <- function(registros, ctfb_uf, instituicoes = NULL, dir = file.path(OUT, "tabelas"),
                                   min_colecoes = 2, min_localidades = 3) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE ctfb_uf AS SELECT DISTINCT taxonid, uf, origem, especie, classe, ordem FROM read_parquet('%s')", ctfb_uf))
  DBI::dbExecute(con, sprintf("CREATE TEMP TABLE val AS %s", sql_registros_validados(registros)))
  if (!is.null(instituicoes)) {
    DBI::dbExecute(con, sprintf("CREATE TEMP TABLE inst AS SELECT colecao, instituicao FROM read_parquet('%s')", instituicoes))
    DBI::dbExecute(con, "ALTER TABLE val ADD COLUMN instituicao VARCHAR")
    DBI::dbExecute(con, "UPDATE val SET instituicao = inst.instituicao FROM inst WHERE inst.colecao = val.colecao")
  } else {
    DBI::dbExecute(con, "ALTER TABLE val ADD COLUMN instituicao VARCHAR")
  }
  DBI::dbExecute(con, "UPDATE val SET instituicao = 'RECURSO:' || colecao WHERE instituicao IS NULL")
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE ev AS
    SELECT taxonid, any_value(nome_validado) AS especie, uf, count(*) AS n_registros,
           count(DISTINCT colecao) AS n_colecoes, count(DISTINCT instituicao) AS n_instituicoes,
           count(DISTINCT (lon, lat)) AS n_localidades, count(*) FILTER (WHERE ambiente = 'marinho') AS n_registros_mar,
           count(DISTINCT (lon, lat)) FILTER (WHERE ambiente = 'marinho') AS n_localidades_mar
    FROM val GROUP BY taxonid, uf"))
  # todos os pares espécie-UF do CTFB entram (inclusive sem nenhum registro): servem ao planejamento de inventários
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE corrigida AS
    SELECT coalesce(e.taxonid, c.taxonid) AS taxonid, coalesce(e.especie, c.especie) AS especie,
           coalesce(c.classe, (SELECT any_value(k.classe) FROM ctfb_uf k WHERE k.taxonid = e.taxonid)) AS classe,
           coalesce(c.ordem, (SELECT any_value(k.ordem) FROM ctfb_uf k WHERE k.taxonid = e.taxonid)) AS ordem, c.origem, coalesce(e.uf, c.uf) AS uf, coalesce(e.n_registros, 0) AS n_registros,
           coalesce(e.n_colecoes, 0) AS n_colecoes, coalesce(e.n_instituicoes, 0) AS n_instituicoes,
           coalesce(e.n_localidades, 0) AS n_localidades, coalesce(e.n_registros_mar, 0) AS n_registros_mar,
           coalesce(e.n_localidades_mar, 0) AS n_localidades_mar,
           CASE WHEN c.uf IS NOT NULL AND e.uf IS NOT NULL THEN 'confirmada'
                WHEN c.uf IS NOT NULL THEN 'ctfb_sem_registro'
                WHEN e.n_instituicoes >= %d AND e.n_localidades >= %d THEN 'nova_forte'
                ELSE 'nova_fraca' END AS status
    FROM ev e FULL JOIN ctfb_uf c ON c.taxonid = e.taxonid AND c.uf = e.uf", min_colecoes, min_localidades))
  tab <- DBI::dbGetQuery(con, "SELECT * FROM corrigida ORDER BY status, especie, uf")
  readr::write_csv(tab, file.path(dir, "distribuicao_corrigida.csv"))
  # flag por registro (para as coleções): registro validado numa UF que o CTFB não lista
  flag <- DBI::dbGetQuery(con, "
    SELECT v.\"occurrenceID\", v.colecao, v.taxonid, v.nome_validado, v.uf, v.ambiente, k.status AS status_uf
    FROM val v JOIN corrigida k ON k.taxonid = v.taxonid AND k.uf = v.uf
    WHERE k.status IN ('nova_forte', 'nova_fraca')")
  readr::write_csv(flag, file.path(dir, "registros_uf_fora_ctfb.csv"))
  list(tabela = tibble::as_tibble(tab), flag = tibble::as_tibble(flag),
       resumo = dplyr::count(tab, status))
}

# Instituição de cada registro validado (coleções independentes = instituições; decisão de 02/12/2026)
val_com_instituicao <- function(con, registros, instituicoes = NULL) {
  DBI::dbExecute(con, sprintf("CREATE OR REPLACE TEMP TABLE val AS %s", sql_registros_validados(registros)))
  DBI::dbExecute(con, "ALTER TABLE val ADD COLUMN instituicao VARCHAR")
  if (!is.null(instituicoes)) {
    DBI::dbExecute(con, sprintf("CREATE OR REPLACE TEMP TABLE inst AS SELECT colecao, instituicao FROM read_parquet('%s')", instituicoes))
    DBI::dbExecute(con, "UPDATE val SET instituicao = inst.instituicao FROM inst WHERE inst.colecao = val.colecao")
  }
  DBI::dbExecute(con, "UPDATE val SET instituicao = 'RECURSO:' || colecao WHERE instituicao IS NULL")
  invisible(TRUE)
}

# arquitetura.md: 6.8 Distribuição por bacia hidrográfica (pedido do Walter, 05/12/2026)
# O CTFB não tem campo de bacia. Para as espécies de água doce no CTFB (hábitat), conta por espécie e mesorregião
# hidrográfica do IBGE (DHN250) os registros validados em terra, as instituições e as localidades (0,01°), com o
# mesmo limiar da UF nova: `forte` = >= 2 instituições e >= 3 localidades (sugestão CTFB-08, proposta de campo novo);
# `fraca` = evidência menor (só tabela). Saída: output/tabelas/distribuicao_bacias.csv.
distribuicao_bacias <- function(registros, ctfb_atributos, instituicoes = NULL, dir = file.path(OUT, "tabelas"),
                                min_colecoes = 2, min_localidades = 3) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  val_com_instituicao(con, registros, instituicoes)
  tab <- DBI::dbGetQuery(con, sprintf("
    SELECT v.taxonid, any_value(v.nome_validado) AS especie, any_value(a.classe) AS classe, any_value(a.ordem) AS ordem,
           any_value(a.familia) AS familia, v.cd_mesorh, any_value(v.nm_mesorh) AS nm_mesorh,
           any_value(v.cd_macrorh) AS cd_macrorh, any_value(v.nm_macrorh) AS nm_macrorh,
           count(*) AS n_registros, count(DISTINCT v.colecao) AS n_colecoes, count(DISTINCT v.instituicao) AS n_instituicoes,
           count(DISTINCT (v.lon, v.lat)) AS n_localidades, string_agg(DISTINCT v.colecao, '; ') AS colecoes,
           CASE WHEN count(DISTINCT v.instituicao) >= %d AND count(DISTINCT (v.lon, v.lat)) >= %d THEN 'forte' ELSE 'fraca' END AS status
    FROM val v JOIN read_parquet('%s') a ON a.taxonid = v.taxonid AND a.agua_doce
    WHERE v.ambiente = 'terra' AND v.cd_mesorh IS NOT NULL
    GROUP BY v.taxonid, v.cd_mesorh ORDER BY especie, cd_mesorh", min_colecoes, min_localidades, ctfb_atributos))
  tab <- tibble::as_tibble(tab); tab$taxonid <- as.character(tab$taxonid); tab$cd_mesorh <- as.character(tab$cd_mesorh)
  readr::write_csv(tab, file.path(dir, "distribuicao_bacias.csv"))
  macro <- if (nrow(tab)) tab |> dplyr::group_by(nm_macrorh) |>
    dplyr::summarise(n_especies = dplyr::n_distinct(taxonid), n_especies_forte = dplyr::n_distinct(taxonid[status == "forte"]),
                     .groups = "drop") else tibble::tibble(nm_macrorh = character(), n_especies = integer(), n_especies_forte = integer())
  readr::write_csv(macro, file.path(dir, "distribuicao_bacias_macro.csv"))
  list(tabela = tab, macro = macro, resumo = dplyr::count(tab, status))
}

# arquitetura.md: 6.9 Hábitat marinho (campo "substrato" do CTFB)
# Espécie válida cujo hábitat no CTFB não inclui "marinho" (ou está vazio), com registros validados no mar aberto
# (a >= 5 km da terra, para não confundir com ponto costeiro impreciso de espécie terrestre ou de água doce):
# `forte` = >= 2 instituições e >= 3 localidades (CTFB-09). Anfíbios ficam de fora (só terra vale para eles).
habitat_marinho <- function(registros, ctfb_atributos, instituicoes = NULL, dir = file.path(OUT, "tabelas"),
                            min_colecoes = 2, min_localidades = 3) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  val_com_instituicao(con, registros, instituicoes)
  tab <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    SELECT v.taxonid, any_value(v.nome_validado) AS especie, any_value(a.classe) AS classe, any_value(a.ordem) AS ordem,
           any_value(a.familia) AS familia, any_value(a.habitat_ctfb) AS habitat_ctfb,
           count(*) AS n_registros, count(DISTINCT v.colecao) AS n_colecoes, count(DISTINCT v.instituicao) AS n_instituicoes,
           count(DISTINCT (v.lon, v.lat)) AS n_localidades, string_agg(DISTINCT v.colecao, '; ') AS colecoes,
           string_agg(DISTINCT v.uf, '; ') AS ufs_costeiras,
           CASE WHEN count(DISTINCT v.instituicao) >= %d AND count(DISTINCT (v.lon, v.lat)) >= %d THEN 'forte' ELSE 'fraca' END AS status
    FROM val v JOIN read_parquet('%s') a ON a.taxonid = v.taxonid AND NOT a.marinho
    WHERE v.ambiente = 'marinho' AND v.mar_aberto
    GROUP BY v.taxonid ORDER BY especie", min_colecoes, min_localidades, ctfb_atributos)))
  tab$taxonid <- as.character(tab$taxonid)
  readr::write_csv(tab, file.path(dir, "habitat_marinho_candidatas.csv"))
  list(tabela = tab, resumo = dplyr::count(tab, status))
}

# arquitetura.md: 6.10 Material-tipo publicado pelas coleções (campo de tipos do CTFB)
# A tabela de tipos do CTFB veio vazia (6.5 suspensa), mas as coleções publicam typeStatus. Por espécie válida do
# CTFB (nome válido ou sinônimo resolvido), lista os espécimes com typeStatus de material-tipo (CTFB-10, informativa):
# é o que o coordenador pode registrar no campo de tipos do CTFB. Não exige coordenada.
material_tipo_colecoes <- function(registros, snapshot_db, instituicoes = NULL, dir = file.path(OUT, "tabelas")) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  vazio <- tibble::tibble(taxonid = character(), occurrenceID = character(), colecao = character())
  if (is.null(snapshot_db) || !file.exists(snapshot_db)) return(list(tabela = vazio))
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("ATTACH '%s' AS snapt (READ_ONLY)", snapshot_db))
  cols <- names(DBI::dbGetQuery(con, "SELECT * FROM snapt.occurrence LIMIT 0"))
  if (!"typeStatus" %in% cols) return(list(tabela = vazio))
  inst <- if (!is.null(instituicoes)) sprintf("LEFT JOIN read_parquet('%s') i ON i.colecao = r.colecao", instituicoes) else ""
  inst_c <- if (!is.null(instituicoes)) "i.instituicao" else "NULL::VARCHAR"
  t <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    WITH o AS (SELECT \"occurrenceID\", any_value(\"typeStatus\") AS \"typeStatus\", any_value(\"catalogNumber\") AS \"catalogNumber\",
                      any_value(\"institutionCode\") AS \"institutionCode\", any_value(\"collectionCode\") AS \"collectionCode\",
                      any_value(\"scientificName\") AS nome_publicado
               FROM snapt.occurrence WHERE \"typeStatus\" IS NOT NULL AND trim(\"typeStatus\") <> '' GROUP BY 1)
    SELECT CAST(r.taxonid_ctfb AS VARCHAR) AS taxonid, r.nome_validado AS especie, r.classe, r.ordem, r.categoria_taxonomica,
           r.\"occurrenceID\", r.colecao, %s AS instituicao, o.\"institutionCode\", o.\"collectionCode\", o.\"catalogNumber\",
           o.\"typeStatus\", o.nome_publicado, r.uf_dist AS uf
    FROM read_parquet('%s') r JOIN o USING (\"occurrenceID\") %s
    WHERE r.taxonid_ctfb IS NOT NULL AND r.categoria_taxonomica IN ('valido', 'sinonimo')", inst_c, registros, inst)))
  t <- t[eh_tipo(t$typeStatus), , drop = FALSE]; t$taxonid <- as.character(t$taxonid)
  readr::write_csv(t, file.path(dir, "material_tipo_colecoes.csv"))
  list(tabela = t)
}

# arquitetura.md: 6.11 Domínio biogeográfico marinho (campo "Marine Biogeographic Domain" do workspace do CTFB)
# O campo usa as ecorregiões e províncias MEOW do Brasil e "Oceanic islands" (print do Walter, 05/12/2026), mas não
# sai no IPT nem na busca pública: não dá para saber o que já está marcado. Por espécie e ecorregião, com os registros
# validados no mar (anfíbios não): `forte` = >= 2 instituições e >= 3 localidades (CTFB-11, "conferir e marcar").
# A sugestão traz a ecorregião, a província e, nas ilhas oceânicas, também "Oceanic islands".
dominio_marinho <- function(registros, instituicoes = NULL, dir = file.path(OUT, "tabelas"), min_colecoes = 2, min_localidades = 3) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  val_com_instituicao(con, registros, instituicoes)
  tab <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    SELECT v.taxonid, any_value(v.nome_validado) AS especie, any_value(v.classe) AS classe, v.ecorregiao_marinha,
           any_value(v.provincia_marinha) AS provincia_marinha, any_value(v.dominio_ctfb) AS dominio_ctfb,
           count(*) AS n_registros, count(DISTINCT v.colecao) AS n_colecoes, count(DISTINCT v.instituicao) AS n_instituicoes,
           count(DISTINCT (v.lon, v.lat)) AS n_localidades, string_agg(DISTINCT v.colecao, '; ') AS colecoes,
           string_agg(DISTINCT v.uf, '; ') AS ufs_costeiras,
           CASE WHEN count(DISTINCT v.instituicao) >= %d AND count(DISTINCT (v.lon, v.lat)) >= %d THEN 'forte' ELSE 'fraca' END AS status
    FROM val v WHERE v.ambiente = 'marinho' AND v.ecorregiao_marinha IS NOT NULL
    GROUP BY v.taxonid, v.ecorregiao_marinha ORDER BY especie, ecorregiao_marinha", min_colecoes, min_localidades)))
  tab$taxonid <- as.character(tab$taxonid)
  if (nrow(tab)) {
    tab$dominios_ctfb <- paste0(dplyr::coalesce(tab$dominio_ctfb, tab$ecorregiao_marinha), "; ",
                                dplyr::coalesce(unname(PROVINCIA_CTFB[tab$provincia_marinha]), tab$provincia_marinha, "?"),
                                ifelse(tab$ecorregiao_marinha %in% ILHAS_OCEANICAS, "; Oceanic islands", ""))
  } else tab$dominios_ctfb <- character()
  readr::write_csv(tab, file.path(dir, "dominio_marinho.csv"))
  list(tabela = tab, resumo = dplyr::count(tab, status))
}
