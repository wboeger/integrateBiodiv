# arquitetura.md: Análises de apoio ao artigo (comparabilidade, erro estrito x inadequado, inventários)

# Categorias por NOME distinto (verbatim), comparáveis a Zermoglio et al. (2016), que contam cadeias de nome
# e não registros; e por registro, comparáveis a Goodwin et al. (2015).
nomes_distintos <- function(registros, universo, dir = file.path(OUT, "tabelas")) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  base <- sprintf("read_parquet('%s') r JOIN read_parquet('%s') u USING (\"occurrenceID\")", registros, universo)
  nomes <- DBI::dbGetQuery(con, sprintf("
    SELECT categoria, count(*) AS n FROM (
      SELECT u.\"scientificName\" AS nome,
             CASE WHEN count(DISTINCT r.categoria_taxonomica) = 1 THEN any_value(r.categoria_taxonomica) ELSE 'misto' END AS categoria
      FROM %s WHERE u.\"scientificName\" IS NOT NULL GROUP BY 1) GROUP BY 1 ORDER BY 2 DESC", base))
  nomes$pct <- 100 * nomes$n / sum(nomes$n)
  regs <- DBI::dbGetQuery(con, sprintf("SELECT categoria_taxonomica AS categoria, count(*) AS n FROM read_parquet('%s') GROUP BY 1 ORDER BY 2 DESC", registros))
  regs$pct <- 100 * regs$n / sum(regs$n)
  readr::write_csv(nomes, file.path(dir, "categorias_por_nome_distinto.csv"))
  list(nomes = tibble::as_tibble(nomes), registros = tibble::as_tibble(regs))
}

# Erro estrito x inadequado ao uso (Zizka et al. 2020).
# Estrito: coordenada impossível ou fora da jurisdição brasileira (terra e águas interiores + Amazônia Azul;
# anfíbios: só terra e águas interiores; decisão de 04/12/2026); nome malformado ou grafia errada de nome do CTFB.
# Inadequado: sinal que pode tornar o registro impróprio para um uso (centroide, capital, instituição, outlier,
# fora da UF do CTFB, nome desatualizado ou sem resolução). Inadequado inclui o erro estrito.
erro_vs_inadequado <- function(registros, nomes_ausentes, universo, dir = file.path(OUT, "tabelas")) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE r AS
    SELECT r.*, n.categoria AS cat_nome
    FROM read_parquet('%s') r JOIN read_parquet('%s') u USING (\"occurrenceID\")
    LEFT JOIN read_csv('%s') n
      ON n.genero IS NOT DISTINCT FROM trim(u.genus)
     AND n.epiteto IS NOT DISTINCT FROM lower(trim(u.\"specificEpithet\"))
     AND r.categoria_taxonomica = 'ausente_ctfb'", registros, universo, nomes_ausentes))
  q <- function(sql) DBI::dbGetQuery(con, sql)
  geo <- q("
    WITH g AS (SELECT *, (coalesce(invalida, false) OR coalesce(zero, false) OR coalesce(lat_igual_lon, false)
                          OR coalesce(fora_jurisdicao, false)) AS estrito,
                         (coalesce(centroide_pais_uf, false) OR coalesce(capital, false) OR coalesce(instituicao, false)
                          OR coalesce(centroide_uf_mun, false) OR outlier_f OR uf_ctfb_status = 'fora_uf_ctfb') AS sinal
               FROM r WHERE tem_coord)
    SELECT count(*) AS n, sum(estrito::INT) AS n_erro_estrito, sum((NOT estrito AND sinal)::INT) AS n_so_inadequado,
           sum((estrito OR sinal)::INT) AS n_inadequado FROM g")
  tax <- q("
    WITH t AS (SELECT *, categoria_taxonomica AS c,
                 (categoria_taxonomica = 'ausente_ctfb'
                  AND cat_nome IN ('variante_grafia', 'genero_variante', 'malformado_ou_aberto')) AS estrito
               FROM r WHERE categoria_taxonomica <> 'so_genero_ou_acima')
    SELECT count(*) AS n, sum(estrito::INT) AS n_erro_estrito,
           sum((c = 'ausente_ctfb' AND cat_nome = 'malformado_ou_aberto')::INT) AS n_malformado_ou_aberto,
           sum((c = 'ausente_ctfb' AND cat_nome = 'variante_grafia')::INT) AS n_variante_grafia,
           sum((c = 'ausente_ctfb' AND cat_nome = 'genero_variante')::INT) AS n_genero_variante,
           sum((c = 'sinonimo')::INT) AS n_desatualizado, sum((c IN ('ausente_ctfb', 'homonimo_ambiguo'))::INT) AS n_sem_resolucao,
           sum((c <> 'valido')::INT) AS n_inadequado_antes, sum((c IN ('ausente_ctfb', 'homonimo_ambiguo'))::INT) AS n_inadequado_apos_atualizar
    FROM t")
  uso <- q("
    SELECT count(*) AS n_total,
           sum((categoria_taxonomica = 'so_genero_ou_acima')::INT) AS n_so_genero,
           sum((NOT tem_coord)::INT) AS n_sem_coord,
           sum((categoria_taxonomica IN ('valido', 'sinonimo') AND tem_coord AND NOT (
               coalesce(erro_tipico, false) OR coalesce(fora_jurisdicao, false) OR outlier_f OR uf_ctfb_status = 'fora_uf_ctfb'))::INT) AS n_apto_distribuicao_apos_atualizar,
           sum((categoria_taxonomica = 'valido' AND tem_coord AND NOT (
               coalesce(erro_tipico, false) OR coalesce(fora_jurisdicao, false) OR outlier_f OR uf_ctfb_status = 'fora_uf_ctfb'))::INT) AS n_apto_distribuicao_sem_atualizar
    FROM r")
  out <- list(geografico = tibble::as_tibble(geo), taxonomico = tibble::as_tibble(tax), uso = tibble::as_tibble(uso))
  readr::write_csv(dplyr::bind_cols(geo, tax, uso), file.path(dir, "erro_estrito_vs_inadequado.csv"))
  out
}

# Planejamento de inventários: pares espécie-UF listados no CTFB com e sem espécime validado, por UF.
lacunas_inventario <- function(distribuicao, dir = file.path(OUT, "tabelas")) {
  t <- distribuicao$tabela
  por_uf <- t |> dplyr::group_by(uf) |> dplyr::summarise(
    n_listadas = sum(status %in% c("confirmada", "ctfb_sem_registro")), n_confirmadas = sum(status == "confirmada"),
    n_sem_registro = sum(status == "ctfb_sem_registro"), n_novas_fortes = sum(status == "nova_forte"), .groups = "drop") |>
    dplyr::mutate(pct_confirmada = 100 * n_confirmadas / pmax(n_listadas, 1)) |> dplyr::arrange(pct_confirmada)
  por_classe <- t |> dplyr::filter(!is.na(classe)) |> dplyr::group_by(classe) |> dplyr::summarise(
    n_listados = sum(status %in% c("confirmada", "ctfb_sem_registro")), n_confirmados = sum(status == "confirmada"), .groups = "drop") |>
    dplyr::mutate(pct_confirmada = 100 * n_confirmados / pmax(n_listados, 1)) |> dplyr::filter(n_listados >= 1000) |> dplyr::arrange(pct_confirmada)
  readr::write_csv(por_uf, file.path(dir, "lacunas_inventario_por_uf.csv"))
  readr::write_csv(por_classe, file.path(dir, "lacunas_inventario_por_classe.csv"))
  list(por_uf = por_uf, por_classe = por_classe)
}

fig_lacunas <- function(lac, poligonos) {
  uf <- carregar_poligonos(poligonos)$uf |> dplyr::left_join(lac$por_uf, by = c("SIGLA_UF" = "uf"))
  ggplot2::ggplot(uf) + ggplot2::geom_sf(ggplot2::aes(fill = pct_confirmada), colour = "white", linewidth = 0.2) +
    ggplot2::scale_fill_viridis_c(name = "% dos pares\nespécie-UF do CTFB\ncom espécime\nvalidado", option = "magma", direction = -1) +
    ggplot2::theme_void(base_size = 10)
}

# Sensibilidade: três IPTs "repatriados" reúnem espécimes brasileiros de coleções estrangeiras (via GBIF);
# não são coleções individuais. Resultados gerais com e sem eles.
sensibilidade_repatriados <- function(dados, dir = file.path(OUT, "tabelas")) {
  f <- function(d) dplyr::summarise(d, n_registros = dplyr::n(), n_colecoes = dplyr::n_distinct(colecao),
    pct_prob_tax = 100 * mean(prob_tax, na.rm = TRUE), pct_prob_geo = 100 * mean(prob_geo, na.rm = TRUE),
    pct_prob_comb = 100 * mean(prob_comb, na.rm = TRUE))
  rep <- grepl("^repatriados_", dados$colecao)
  t <- dplyr::bind_rows(dplyr::mutate(f(dados), conjunto = "todas as fontes"),
                        dplyr::mutate(f(dados[!rep, ]), conjunto = "sem os repatriados"),
                        dplyr::mutate(f(dados[rep, ]), conjunto = "só os repatriados"))
  readr::write_csv(t, file.path(dir, "sensibilidade_repatriados.csv")); t
}

# arquitetura.md: 4.5 / 6.4 / 6.8 Figura: o que os registros marinhos e as bacias acrescentam ao CTFB.
# (a) por setor marinho da UF costeira: espécies com UF nova (nova_forte) sustentada por registros no mar;
# (b) por mesorregião hidrográfica (IBGE DHN250): espécies de água doce com evidência consistente na bacia.
fig_regioes <- function(distribuicao, bacias, setores, regioes) {
  regioes <- nomear_regioes(regioes)
  tema <- ggplot2::theme_void(base_size = 10)
  t <- distribuicao$tabela
  if (!"n_registros_mar" %in% names(t)) t$n_registros_mar <- 0
  mar <- t |> dplyr::filter(status == "nova_forte", n_registros_mar > 0) |> dplyr::count(uf, name = "n_especies")
  s <- sf::st_read(setores, quiet = TRUE); names(s) <- tolower(names(s)); sf::st_geometry(s) <- names(s)[vapply(s, \(x) inherits(x, "sfc"), TRUE)][1]
  s <- dplyr::left_join(s, mar, by = c("sigla_uf" = "uf"))
  p1 <- ggplot2::ggplot(s) + ggplot2::geom_sf(ggplot2::aes(fill = n_especies), colour = "grey40", linewidth = 0.1) +
    ggplot2::scale_fill_viridis_c(name = "Espécies com UF\nnova pelo mar", option = "mako", direction = -1, na.value = "grey92") +
    ggplot2::labs(title = "a. Setores marinhos por UF costeira") + tema
  m <- sf::st_make_valid(sf::st_transform(sf::st_read(regioes[["meso_rh"]], quiet = TRUE), 4326)); names(m) <- tolower(names(m))
  sf::st_geometry(m) <- names(m)[vapply(m, \(x) inherits(x, "sfc"), TRUE)][1]
  b <- bacias$tabela
  nb <- if (nrow(b)) b |> dplyr::filter(status == "forte") |> dplyr::count(cd_mesorh, name = "n_especies") else
    tibble::tibble(cd_mesorh = character(), n_especies = integer())
  m$cd_mesorh <- as.character(m$cd_mesorh)
  m <- dplyr::left_join(m, nb, by = "cd_mesorh")
  p2 <- ggplot2::ggplot(m) + ggplot2::geom_sf(ggplot2::aes(fill = n_especies), colour = "white", linewidth = 0.1) +
    ggplot2::scale_fill_viridis_c(name = "Espécies de água\ndoce com evidência\nconsistente", option = "viridis", direction = -1,
                                  na.value = "grey92") +
    ggplot2::labs(title = "b. Mesorregiões hidrográficas (IBGE DHN250)") + tema
  patchwork::wrap_plots(p1, p2, nrow = 1)
}
