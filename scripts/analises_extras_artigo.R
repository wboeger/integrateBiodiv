#!/usr/bin/env Rscript
# Análises complementares para a revisão do artigo (comentários de Eduardo Dalcin [C2, C5, C7, C8],
# Michel Valim [C4, C6, C9, C10] e as 5 análises extras de iluminação recíproca).
# Roda em integrateBiodiv-rerun após targets::tar_make().

suppressMessages({
  library(targets)
  library(dplyr)
  library(tidyr)
  library(readr)
  library(duckdb)
  library(DBI)
  library(arrow)
  library(sf)
  library(ggplot2)
  library(patchwork)
  library(scales)
  library(jsonlite)
})

source("R/utils.R")
source("R/geografia.R")
source("R/regioes.R")
source("R/figuras.R")
source("R/retroalimentacao.R")
source("R/conformidade.R")
source("R/artigo.R")

dir_tab <- file.path(OUT, "tabelas")
dir_fig_en <- file.path(OUT, "figuras_en")
dir.create(dir_tab, showWarnings = FALSE, recursive = TRUE)
dir.create(dir_fig_en, showWarnings = FALSE, recursive = TRUE)

d        <- tar_read(dados)
uni_path <- tar_read(universo)$universo
reg_path <- tar_read(registros)
db_path  <- tar_read(snapshot_duckdb)
ctfb_db  <- tar_read(ctfb_duckdb)
ctfb_uf  <- tar_read(ctfb_uf)
inst_pq  <- tar_read(instituicoes)
dst      <- tar_read(distribuicao)
bac      <- tar_read(dist_bacias)
hab      <- tar_read(hab_marinho)
tip      <- tar_read(tipos_col)
dmr      <- tar_read(dom_marinho)
cob      <- tar_read(cobertura)
mods     <- setNames(tar_read(modelos), vapply(tar_read(modelos), `[[`, "", "desfecho"))
cm       <- tar_read(conf)
lac      <- tar_read(lacunas)
polig    <- tar_read(poligonos)
setores  <- tar_read(setores_mar)
regioes  <- tar_read(regioes)

# Classificação origem das coleções: Brasil x Exterior (etapa 1.3) x Repatriados
intl_csv <- "dados/sistema/ipts_internacionais.csv"
intl_tags <- if (file.exists(intl_csv)) {
  x <- read_csv(intl_csv, show_col_types = FALSE)
  unique(x$tag[x$situacao %in% c("incluida", "incluida_manual")])
} else character()

d <- d |> mutate(
  origem_colecao = case_when(
    grepl("^repatriados_", colecao) ~ "repatriados",
    colecao %in% intl_tags ~ "exterior",
    TRUE ~ "brasil"
  )
)

con <- dbConnect(duckdb::duckdb())
on.exit(dbDisconnect(con, shutdown = TRUE))
dbExecute(con, sprintf("ATTACH '%s' AS bd (READ_ONLY)", db_path))

# ==============================================================================
# 1. [C8] Coerência interna coordenada x UF declarada (IBGE 2026 etapa 3.5)
#    + Confirmação de distribuição CTFB em dois níveis (piso coord vs teto + sem coord)
# ==============================================================================
uf_coer <- d |>
  filter(tem_coord, !invalida %in% TRUE, !is.na(uf), !is.na(uf_declarada)) |>
  summarise(
    n_comparaveis = n(),
    n_concordam = sum(uf == uf_declarada),
    n_contradizem = sum(uf != uf_declarada),
    pct_contradicao = 100 * mean(uf != uf_declarada)
  )

# Teto de confirmação: pares (taxonid, uf) listados no CTFB que têm espécime validado por coord
# OU espécime sem coordenada com nome resolvido e stateProvince válido (uf_declarada)
pares_ctfb <- read_parquet(ctfb_uf) |> distinct(taxonid, uf)
pares_coord <- dst$tabela |> filter(status == "confirmada") |> distinct(taxonid, uf)
pares_sem_coord <- d |>
  filter(!tem_coord, categoria_taxonomica %in% c("valido", "sinonimo"),
         !is.na(taxonid_ctfb), !is.na(uf_declarada)) |>
  transmute(taxonid = as.character(taxonid_ctfb), uf = uf_declarada) |>
  distinct() |>
  inner_join(pares_ctfb, by = c("taxonid", "uf"))
pares_teto <- bind_rows(pares_coord, pares_sem_coord) |> distinct()

conf_piso_teto <- tibble(
  n_pares_ctfb = nrow(pares_ctfb),
  n_confirmados_piso_coord = nrow(pares_coord),
  pct_piso_coord = 100 * nrow(pares_coord) / nrow(pares_ctfb),
  n_adicionados_uf_declarada_sem_coord = nrow(pares_teto) - nrow(pares_coord),
  n_confirmados_teto = nrow(pares_teto),
  pct_teto = 100 * nrow(pares_teto) / nrow(pares_ctfb)
)
write_csv(uf_coer, file.path(dir_tab, "extra_coerencia_uf_coord.csv"))
write_csv(conf_piso_teto, file.path(dir_tab, "extra_confirmacao_piso_teto.csv"))

# ==============================================================================
# 2. [C4] Diagnóstico de mzusp_ornitologia_01 e top coleções fora da jurisdição
# ==============================================================================
mzusp_diag <- dbGetQuery(con, sprintf("
  SELECT r.colecao,
         count(*) AS n_fora_jur,
         sum((r.inversao_corrigivel)::INT) AS n_inversao_corrigivel,
         sum((r.uf_declarada IS NOT NULL)::INT) AS n_com_uf_br_declarada,
         sum((coalesce(trim(u.\"stateProvince\"), '') <> '' AND r.uf_declarada IS NULL)::INT) AS n_com_state_estrangeiro,
         sum((coalesce(trim(u.\"stateProvince\"), '') = '')::INT) AS n_sem_state,
         round(avg(r.lat), 2) AS lat_media, round(avg(r.lon), 2) AS lon_media
  FROM read_parquet('%s') r
  JOIN read_parquet('%s') u USING (\"occurrenceID\")
  WHERE r.fora_jurisdicao
  GROUP BY 1 ORDER BY 2 DESC LIMIT 15
", reg_path, uni_path))

mzusp_states <- dbGetQuery(con, sprintf("
  SELECT coalesce(trim(u.\"stateProvince\"), '(vazio)') AS stateProvince,
         count(*) AS n,
         sum((r.inversao_corrigivel)::INT) AS n_inversao,
         round(median(r.lat), 2) AS lat_med, round(median(r.lon), 2) AS lon_med
  FROM read_parquet('%s') r
  JOIN read_parquet('%s') u USING (\"occurrenceID\")
  WHERE r.colecao = 'mzusp_ornitologia_01' AND r.fora_jurisdicao
  GROUP BY 1 ORDER BY 2 DESC LIMIT 20
", reg_path, uni_path))
write_csv(mzusp_diag, file.path(dir_tab, "extra_top_fora_jurisdicao_diagnostico.csv"))
write_csv(mzusp_states, file.path(dir_tab, "extra_mzusp_ornitologia_states.csv"))

# ==============================================================================
# 3. Iluminação Recíproca #1: Contribuição exclusiva Brasil x Exterior x Repatriados
# ==============================================================================
sp_por_orig <- d |>
  filter(categoria_taxonomica %in% c("valido", "sinonimo"), !is.na(taxonid_ctfb)) |>
  distinct(taxonid = as.character(taxonid_ctfb), origem_colecao)

sp_br   <- unique(sp_por_orig$taxonid[sp_por_orig$origem_colecao == "brasil"])
sp_ext  <- unique(sp_por_orig$taxonid[sp_por_orig$origem_colecao == "exterior"])
sp_rep  <- unique(sp_por_orig$taxonid[sp_por_orig$origem_colecao == "repatriados"])
sp_all  <- unique(sp_por_orig$taxonid)
sp_ext_only <- setdiff(sp_ext, union(sp_br, sp_rep))
sp_ext_or_rep_only <- setdiff(union(sp_ext, sp_rep), sp_br)

# Pares espécie-UF validados por origem
uf_orig <- d |>
  filter(uf_ctfb_status %in% c("dentro_uf_ctfb", "fora_uf_ctfb"),
         !is.na(taxonid_ctfb), !is.na(uf_dist), !erro_tipico, !outlier_f) |>
  distinct(taxonid = as.character(taxonid_ctfb), uf = uf_dist, origem_colecao) |>
  mutate(par = paste(taxonid, uf, sep = "|"))

par_br   <- unique(uf_orig$par[uf_orig$origem_colecao == "brasil"])
par_ext  <- unique(uf_orig$par[uf_orig$origem_colecao == "exterior"])
par_rep  <- unique(uf_orig$par[uf_orig$origem_colecao == "repatriados"])
par_all  <- unique(uf_orig$par)

# Espécimes-tipo por origem
tipos_orig <- dbGetQuery(con, sprintf("
  SELECT r.colecao, count(*) AS n_tipos, count(DISTINCT r.taxonid_ctfb) AS n_sp_tipo,
         sum((r.categoria_taxonomica = 'valido')::INT) AS n_valido,
         sum((r.categoria_taxonomica = 'sinonimo')::INT) AS n_sinonimo,
         sum((r.categoria_taxonomica = 'ausente_ctfb')::INT) AS n_ausente,
         sum((r.categoria_taxonomica = 'so_genero_ou_acima')::INT) AS n_genero
  FROM read_parquet('%s') r
  JOIN (SELECT DISTINCT \"occurrenceID\", \"typeStatus\" FROM bd.occurrence
        WHERE coalesce(trim(\"typeStatus\"), '') <> ''
          AND lower(trim(\"typeStatus\")) NOT IN ('not a type', 'non-type', 'nontype', 'none', 'na', 'n/a', 'false', '0')) o
    USING (\"occurrenceID\")
  GROUP BY 1
", reg_path)) |>
  mutate(origem_colecao = case_when(
    grepl("^repatriados_", colecao) ~ "repatriados",
    colecao %in% intl_tags ~ "exterior",
    TRUE ~ "brasil"
  ))

# Quantos tipos ancoram candidatos fortes a omissão?
na_csv <- file.path(OUT, "tabelas", "nomes_ausentes.csv")
tipos_omissao <- dbGetQuery(con, sprintf("
  WITH o AS (
    SELECT DISTINCT \"occurrenceID\", \"typeStatus\"
    FROM bd.occurrence
    WHERE coalesce(trim(\"typeStatus\"), '') <> ''
      AND lower(trim(\"typeStatus\")) NOT IN ('not a type', 'non-type', 'nontype', 'none', 'na', 'n/a', 'false', '0')
  )
  SELECT n.categoria, count(*) AS n_especimes_tipo, count(DISTINCT n.nome) AS n_nomes_com_tipo
  FROM read_parquet('%s') r
  JOIN o USING (\"occurrenceID\")
  JOIN read_parquet('%s') u USING (\"occurrenceID\")
  JOIN read_csv('%s') n
    ON n.genero IS NOT DISTINCT FROM trim(u.genus)
   AND n.epiteto IS NOT DISTINCT FROM lower(trim(u.\"specificEpithet\"))
  WHERE r.categoria_taxonomica = 'ausente_ctfb'
  GROUP BY 1 ORDER BY 2 DESC
", reg_path, uni_path, na_csv))

resumo_origem <- d |>
  group_by(origem_colecao) |>
  summarise(
    n_colecoes = n_distinct(colecao),
    n_registros = n(),
    n_com_coord = sum(tem_coord),
    pct_valido_sl = 100 * mean(categoria_taxonomica == "valido" & !is.na(prob_tax), na.rm = TRUE) /
                    mean(!is.na(prob_tax)),
    pct_prob_tax = 100 * mean(prob_tax, na.rm = TRUE),
    pct_prob_geo = 100 * mean(prob_geo, na.rm = TRUE),
    .groups = "drop"
  )

rede_global <- list(
  por_origem = resumo_origem,
  especies_ctfb_total = length(sp_all),
  especies_brasil = length(sp_br),
  especies_exterior = length(sp_ext),
  especies_exclusivas_exterior = length(sp_ext_only),
  especies_exclusivas_exterior_ou_repat = length(sp_ext_or_rep_only),
  pares_uf_total = length(par_all),
  pares_uf_brasil = length(par_br),
  pares_uf_exclusivos_exterior = length(setdiff(par_ext, union(par_br, par_rep))),
  pares_uf_exclusivos_exterior_ou_repat = length(setdiff(union(par_ext, par_rep), par_br)),
  tipos_por_origem = tipos_orig |> group_by(origem_colecao) |> summarise(
    n_colecoes_com_tipo = n(), n_tipos = sum(n_tipos),
    n_valido = sum(n_valido), n_sinonimo = sum(n_sinonimo),
    n_ausente = sum(n_ausente), n_genero = sum(n_genero), .groups = "drop"),
  tipos_em_nomes_ausentes = tipos_omissao
)
write_csv(resumo_origem, file.path(dir_tab, "extra_resumo_por_origem.csv"))
write_csv(rede_global$tipos_por_origem, file.path(dir_tab, "extra_tipos_por_origem.csv"))
write_csv(tipos_omissao, file.path(dir_tab, "extra_tipos_nomes_ausentes.csv"))

# ==============================================================================
# 4. Iluminação Recíproca #2: Cascata de usabilidade (fitness-for-use)
# ==============================================================================
cascata <- dbGetQuery(con, sprintf("
  WITH x AS (
    SELECT r.*, u.coord_origem,
           (r.categoria_taxonomica IN ('valido', 'sinonimo')) AS tax_resolvido,
           (r.categoria_taxonomica = 'valido') AS tax_valido,
           (NOT coalesce(r.erro_tipico, false) AND NOT r.outlier_f AND r.uf_ctfb_status <> 'fora_uf_ctfb') AS geo_limpo_sem_jur
    FROM read_parquet('%s') r
    JOIN read_parquet('%s') u USING (\"occurrenceID\")
  )
  SELECT
    count(*) AS n_total,
    -- Passo 0: como publicado só com decimalLatitude/Longitude e nome válido exato
    sum((tax_valido AND coord_origem = 'decimal' AND NOT coalesce(fora_jurisdicao, false) AND geo_limpo_sem_jur)::INT) AS passo0_bruto_decimal,
    -- Passo 1: + recuperação mecânica de coordenadas verbatim*
    sum((tax_valido AND tem_coord AND NOT coalesce(fora_jurisdicao, false) AND geo_limpo_sem_jur)::INT) AS passo1_mais_verbatim,
    -- Passo 2: + atualização automática de sinônimos via CTFB
    sum((tax_resolvido AND tem_coord AND NOT coalesce(fora_jurisdicao, false) AND geo_limpo_sem_jur)::INT) AS passo2_mais_sinonimos,
    -- Passo 3: + potencial se inversões/trocas lat-lon recuperáveis forem corrigidas pelo curador
    sum((tax_resolvido AND tem_coord AND (NOT coalesce(fora_jurisdicao, false) OR coalesce(inversao_corrigivel, false)) AND geo_limpo_sem_jur)::INT) AS passo3_mais_inversoes
  FROM x
", reg_path, uni_path)) |>
  mutate(
    pct0 = 100 * passo0_bruto_decimal / n_total,
    pct1 = 100 * passo1_mais_verbatim / n_total,
    pct2 = 100 * passo2_mais_sinonimos / n_total,
    pct3 = 100 * passo3_mais_inversoes / n_total,
    ganho_total_registros = passo3_mais_inversoes - passo0_bruto_decimal,
    ganho_relativo_pct = 100 * (passo3_mais_inversoes - passo0_bruto_decimal) / pmax(passo0_bruto_decimal, 1)
  )
write_csv(cascata, file.path(dir_tab, "extra_cascata_usabilidade.csv"))

# ==============================================================================
# 5. Iluminação Recíproca #3: Balanço 2x2 por Classe Taxonômica
# ==============================================================================
# Eixo X: o que o CTFB entrega às coleções (% de registros nível-espécie com sinônimo/grafia/problema atualizável)
# Eixo Y: o que as coleções entregam ao CTFB (nº de leads fortes: omissões fortes + UFs novas fortes + bacias fortes + MEOW fortes + tipos)
ctfb_para_col <- d |>
  filter(!is.na(classe), !is.na(prob_tax)) |>
  group_by(classe) |>
  summarise(
    n_reg_sl = n(),
    pct_nao_valido = 100 * mean(prob_tax),
    pct_sinonimo = 100 * mean(categoria_taxonomica == "sinonimo"),
    n_sinonimos = sum(categoria_taxonomica == "sinonimo"),
    .groups = "drop"
  )

# Mapeia nomes ausentes fortes para classe (via registros)
om_classe <- dbGetQuery(con, sprintf("
  SELECT r.classe, count(DISTINCT n.nome) AS n_omissao_forte
  FROM read_parquet('%s') r
  JOIN read_parquet('%s') u USING (\"occurrenceID\")
  JOIN read_csv('%s') n
    ON n.genero IS NOT DISTINCT FROM trim(u.genus)
   AND n.epiteto IS NOT DISTINCT FROM lower(trim(u.\"specificEpithet\"))
  WHERE r.categoria_taxonomica = 'ausente_ctfb' AND n.categoria = 'candidato_omissao_forte' AND r.classe IS NOT NULL
  GROUP BY 1
", reg_path, uni_path, na_csv))

uf_nova_classe <- dst$tabela |>
  filter(status == "nova_forte", !is.na(classe)) |>
  count(classe, name = "n_uf_nova_forte")

bac_classe <- if (nrow(bac$tabela)) {
  bac$tabela |> filter(status == "forte", !is.na(classe)) |> count(classe, name = "n_bacia_forte")
} else tibble(classe = character(), n_bacia_forte = integer())

dmr_classe <- if (nrow(dmr$tabela)) {
  dmr$tabela |> filter(status == "forte", !is.na(classe)) |> count(classe, name = "n_meow_forte")
} else tibble(classe = character(), n_meow_forte = integer())

quadrante <- ctfb_para_col |>
  filter(n_reg_sl >= 5000) |>
  left_join(om_classe, by = "classe") |>
  left_join(uf_nova_classe, by = "classe") |>
  left_join(bac_classe, by = "classe") |>
  left_join(dmr_classe, by = "classe") |>
  mutate(across(c(n_omissao_forte, n_uf_nova_forte, n_bacia_forte, n_meow_forte), ~ coalesce(.x, 0L)),
         total_leads_ctfb = n_omissao_forte + n_uf_nova_forte + n_bacia_forte + n_meow_forte) |>
  arrange(desc(total_leads_ctfb))
write_csv(quadrante, file.path(dir_tab, "extra_quadrante_iluminacao_reciproca.csv"))

# ==============================================================================
# 6. Iluminação Recíproca #5: Idade da publicação no IPT x taxa de problemas
#    (calculada diretamente de ingest_runs.dwcaPubDate para todas as coleções)
# ==============================================================================
ipt_idade <- tryCatch({
  pubs <- dbGetQuery(con, '
    SELECT source AS colecao, arg_max("dwcaPubDate", "startedAt") AS pub_date
    FROM bd.ingest_runs
    WHERE status = \'success\' AND coalesce(trim("dwcaPubDate"), \'\') <> \'\'
    GROUP BY 1
  ') |>
    mutate(pub_dt = suppressWarnings(as.Date(substr(pub_date, 1, 10))),
           idade_dias = as.numeric(as.Date("2026-12-14") - pub_dt)) |>
    filter(!is.na(idade_dias), idade_dias >= 0, idade_dias <= 10000)

  res_col <- tar_read(resumo) |>
    inner_join(pubs, by = "colecao") |>
    filter(n_tax >= 100) |>
    mutate(estagnada_mais_1ano = idade_dias > 365)

  sp_cor <- suppressWarnings(cor.test(res_col$idade_dias, res_col$pct_prob_tax, method = "spearman", exact = FALSE))
  wt <- wilcox.test(pct_prob_tax ~ estagnada_mais_1ano, data = res_col)
  resumo_stale <- res_col |>
    group_by(estagnada_mais_1ano) |>
    summarise(
      n_colecoes = n(),
      mediana_idade_dias = median(idade_dias, na.rm = TRUE),
      mediana_prob_tax = median(pct_prob_tax, na.rm = TRUE),
      media_prob_tax = mean(pct_prob_tax, na.rm = TRUE),
      mediana_prob_geo = median(pct_prob_geo, na.rm = TRUE),
      .groups = "drop"
    ) |>
    mutate(
      n_total_com_data = nrow(res_col),
      pct_estagnadas_mais_1ano = 100 * mean(res_col$estagnada_mais_1ano),
      wilcox_p_tax = wt$p.value,
      spearman_rho_idade_tax = unname(sp_cor$estimate),
      spearman_p_idade_tax = sp_cor$p.value
    )
  write_csv(resumo_stale, file.path(dir_tab, "extra_idade_ipt_vs_problemas.csv"))
  resumo_stale
}, error = function(e) tibble(erro = conditionMessage(e)))

# ==============================================================================
# 7. [C6] Figuras em INGLÊS para o manuscrito da Zoologia (output/figuras_en/)
# ==============================================================================
salvar_en <- function(p, nome, w = 9, h = 7) salvar_fig(p, nome, w, h, dir = dir_fig_en)

# Fig 1: Forest plot (EN) — anonymized as Collection 1..60 (no collection name disclosure)
b_mod <- purrr::map_dfr(mods, \(m) if (is.null(m$blup)) NULL else mutate(m$blup, desfecho = m$desfecho)) |>
  filter(n_col >= 1000) |>
  mutate(outcome = factor(desfecho, c("prob_tax", "prob_geo", "prob_comb"),
                          c("Taxonomic", "Geographic", "Combined")))
top_cols_f <- b_mod |> filter(outcome == "Combined") |> arrange(desc(n_col)) |> slice_head(n = 60) |> pull(colecao)
b_mod_plot <- b_mod |> filter(colecao %in% top_cols_f)
ord_f <- b_mod_plot |> filter(outcome == "Combined") |> arrange(p) |> pull(colecao)
ord_f_all <- unique(c(ord_f, sort(unique(b_mod_plot$colecao))))
# Collection 1 at top (highest combined probability) down to Collection N at bottom
anon_map_fig1 <- tibble(
  colecao = rev(ord_f_all),
  anon_label = paste("Collection", seq_along(ord_f_all))
)
b_mod_plot <- b_mod_plot |>
  left_join(anon_map_fig1, by = "colecao") |>
  mutate(anon_label = factor(anon_label, levels = rev(anon_map_fig1$anon_label)))
p_fig1 <- ggplot(b_mod_plot, aes(p, anon_label)) +
  geom_pointrange(aes(xmin = lo, xmax = hi), size = 0.2, linewidth = 0.3) +
  geom_point(aes(p_bruta), shape = 4, colour = "firebrick", size = 0.9) +
  facet_wrap(~outcome, nrow = 1) +
  scale_x_continuous(labels = percent) +
  labs(x = "Adjusted problem probability (GLMM, 95% CI; x = raw proportion)", y = NULL) +
  theme_minimal(base_size = 7.5)
salvar_en(p_fig1, "fig1_forest_collections_en", 11, 10)

# Fig 2: Geographic categories map (EN) — same anonymized Collection N identifiers
poly <- carregar_poligonos(polig)
maiores_geo <- names(sort(table(d$colecao[d$tem_coord]), decreasing = TRUE))[1:5]
# Reuse exact Collection N IDs from Fig 1; assign next sequential numbers if any falls outside top 60
extra_geo <- setdiff(maiores_geo, anon_map_fig1$colecao)
anon_map_all <- bind_rows(
  anon_map_fig1,
  if (length(extra_geo)) tibble(
    colecao = extra_geo,
    anon_label = paste("Collection", nrow(anon_map_fig1) + seq_along(extra_geo))
  )
)
# Save local-only lookup table (outside public outputs) for author reference
write_csv(anon_map_all, file.path("dados", "intermediarios", "chave_anonimizacao_colecoes.csv"))
maiores_geo_labels <- anon_map_all$anon_label[match(maiores_geo, anon_map_all$colecao)]
p_geo <- d |> filter(tem_coord, !invalida %in% TRUE) |>
  mutate(cat = case_when(
    fora_jurisdicao ~ "Outside jurisdiction",
    erro_tipico ~ "Typical coordinate error",
    outlier_f ~ "Geographic outlier",
    uf_ctfb_status == "fora_uf_ctfb" ~ "Unlisted CTFB state",
    TRUE ~ "Consistent"
  )) |>
  distinct(colecao, lon, lat, cat)
cores_en <- c(
  "Consistent" = "grey65",
  "Unlisted CTFB state" = "#E69F00",
  "Geographic outlier" = "#56B4E9",
  "Typical coordinate error" = "#D55E00",
  "Outside jurisdiction" = "#CC79A7"
)
dd_geo <- bind_rows(
  mutate(p_geo, panel = "All collections"),
  p_geo |>
    filter(colecao %in% maiores_geo) |>
    left_join(anon_map_all, by = "colecao") |>
    mutate(panel = anon_label) |>
    select(-anon_label)
) |> mutate(
  cat = factor(cat, levels = names(cores_en)),
  panel = factor(panel, levels = c("All collections", maiores_geo_labels))
) |> arrange(cat)
p_fig2 <- ggplot()
if (length(poly$ecs)) p_fig2 <- p_fig2 + geom_sf(data = poly$ecs, fill = "#F3F7FB", colour = NA)
p_fig2 <- p_fig2 +
  geom_sf(data = poly$zee, fill = "#EAF2F8", colour = NA) +
  geom_sf(data = poly$mt12, fill = "#D6E6F2", colour = "grey70", linewidth = 0.1) +
  geom_sf(data = poly$uf, fill = "white", colour = "grey60", linewidth = 0.1) +
  geom_point(data = dd_geo, aes(lon, lat, colour = cat), size = 0.15, alpha = 0.6) +
  scale_colour_manual(values = cores_en, drop = FALSE, name = "Geographic category",
                      guide = guide_legend(override.aes = list(size = 2.2, alpha = 1))) +
  coord_sf(xlim = c(-75, -20), ylim = c(-36, 8), expand = FALSE) +
  facet_wrap(~panel, ncol = 3) +
  theme_minimal(base_size = 9) +
  theme(legend.position = "bottom", axis.title = element_blank(),
        axis.text = element_blank(), panel.grid = element_blank())
salvar_en(p_fig2, "fig2_map_geographic_en", 11, 8)

# Fig 3: CTFB coverage by class (EN)
pc_en <- cob$por_classe |> filter(n_especies_ctfb >= 50) |> arrange(pct_coberta)
p_fig3 <- ggplot(pc_en, aes(pct_coberta / 100, reorder(classe, pct_coberta))) +
  geom_col(fill = "#2B6CB0") +
  geom_text(aes(label = sprintf("%s / %s", format(n_cobertas, big.mark = ","), format(n_especies_ctfb, big.mark = ","))),
            hjust = -0.05, size = 2.6) +
  scale_x_continuous(labels = percent, expand = expansion(mult = c(0, 0.28))) +
  labs(x = "Share of accepted CTFB species with >= 1 published specimen", y = NULL) +
  theme_minimal(base_size = 9)
salvar_en(p_fig3, "fig3_ctfb_coverage_class_en", 9, 6.5)

# Fig 4: Inventory gaps by state (EN)
uf_sf <- poly$uf |> left_join(lac$por_uf, by = c("SIGLA_UF" = "uf"))
p_fig4 <- ggplot(uf_sf) +
  geom_sf(aes(fill = pct_confirmada), colour = "white", linewidth = 0.2) +
  scale_fill_viridis_c(name = "% of CTFB species-state\npairs with validated\nspecimen", option = "magma", direction = -1) +
  theme_void(base_size = 10)
salvar_en(p_fig4, "fig4_inventory_gaps_state_en", 7, 7)

# Fig 5: Darwin Core compliance (EN)
val_en <- cm$valores |>
  mutate(
    pct_col = n_colecoes_95 / pmax(n_colecoes_avaliadas, 1),
    group = if_else(tipo == "presence", "Completeness (filled)", "Validity among filled")
  )
p_fig5 <- ggplot(val_en, aes(pct_col, reorder(criterio, pct_col), fill = group)) +
  geom_col() +
  scale_x_continuous(labels = percent, limits = c(0, 1)) +
  scale_fill_manual(values = c("Completeness (filled)" = "#4A90E2", "Validity among filled" = "#2E7D32"), name = NULL) +
  labs(x = "Share of collections in which >= 95% of records meet the criterion", y = NULL) +
  theme_minimal(base_size = 9) +
  theme(legend.position = "bottom")
salvar_en(p_fig5, "fig5_dwc_compliance_en", 8, 5.5)

# Fig 6 (NEW): Reciprocal Illumination Quadrant (2x2 by class, EN)
quad_plot <- quadrante |> filter(total_leads_ctfb > 0)
p_fig6 <- ggplot(quad_plot, aes(pct_nao_valido, total_leads_ctfb, size = n_reg_sl)) +
  geom_point(colour = "#047857", alpha = 0.78) +
  geom_text(aes(label = classe), vjust = -0.8, size = 3, check_overlap = TRUE) +
  scale_y_continuous(trans = "log10", labels = comma) +
  scale_size_continuous(name = "Species-level\nrecords", labels = comma, range = c(2.5, 11)) +
  labs(
    x = "Checklist -> Collections: % of species-level records needing taxonomic update or resolution",
    y = "Collections -> Checklist: strong candidate additions (species + states + basins + MEOW, log10)"
  ) +
  theme_minimal(base_size = 9.5)
salvar_en(p_fig6, "fig6_reciprocal_illumination_quadrant_en", 9, 6.5)

# Fig 7 (NEW): Marine sectors & river basins in EN
t_dist <- dst$tabela
if (!"n_registros_mar" %in% names(t_dist)) t_dist$n_registros_mar <- 0
mar_uf <- t_dist |> filter(status == "nova_forte", n_registros_mar > 0) |> count(uf, name = "n_especies")
s_mar <- st_read(setores, quiet = TRUE); names(s_mar) <- tolower(names(s_mar))
st_geometry(s_mar) <- names(s_mar)[vapply(s_mar, \(x) inherits(x, "sfc"), TRUE)][1]
s_mar <- left_join(s_mar, mar_uf, by = c("sigla_uf" = "uf"))
pm1 <- ggplot(s_mar) + geom_sf(aes(fill = n_especies), colour = "grey40", linewidth = 0.1) +
  scale_fill_viridis_c(name = "Species with new\nstate via sea", option = "mako", direction = -1, na.value = "grey92") +
  labs(title = "a. Marine sectors by coastal state") + theme_void(base_size = 9.5)

rg_nom <- nomear_regioes(regioes)
m_rh <- st_make_valid(st_transform(st_read(rg_nom[["meso_rh"]], quiet = TRUE), 4326))
names(m_rh) <- tolower(names(m_rh))
st_geometry(m_rh) <- names(m_rh)[vapply(m_rh, \(x) inherits(x, "sfc"), TRUE)][1]
nb_rh <- if (nrow(bac$tabela)) bac$tabela |> filter(status == "forte") |> count(cd_mesorh, name = "n_especies") else
  tibble(cd_mesorh = character(), n_especies = integer())
m_rh$cd_mesorh <- as.character(m_rh$cd_mesorh)
m_rh <- left_join(m_rh, nb_rh, by = "cd_mesorh")
pm2 <- ggplot(m_rh) + geom_sf(aes(fill = n_especies), colour = "white", linewidth = 0.1) +
  scale_fill_viridis_c(name = "Freshwater species\nwith strong basin\nevidence", option = "viridis", direction = -1, na.value = "grey92") +
  labs(title = "b. Hydrographic mesoregions (IBGE DHN250)") + theme_void(base_size = 9.5)
salvar_en(pm1 + pm2, "fig7_marine_and_basins_en", 12, 6.5)

# Consolida tudo em JSON para comparação e atualização do manuscrito
resumo_final <- list(
  uf_coerencia = uf_coer,
  confirmacao_piso_teto = conf_piso_teto,
  mzusp_top_fora = head(mzusp_diag, 5),
  mzusp_states = head(mzusp_states, 10),
  rede_global = rede_global,
  cascata_usabilidade = cascata,
  quadrante_top10 = head(quadrante, 10),
  idade_ipt = ipt_idade
)
write_json(resumo_final, file.path(dir_tab, "resumo_extras_artigo.json"), auto_unbox = TRUE, pretty = TRUE)
cat("Análises extras e figuras em inglês geradas com sucesso em", dir_tab, "e", dir_fig_en, "\n")
