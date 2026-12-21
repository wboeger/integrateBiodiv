# arquitetura.md: 5. Análise por coleção (independente e comparativa)

wilson <- function(x, n, z = 1.96) {
  p <- x / n; d <- 1 + z^2 / n
  c0 <- (p + z^2 / (2 * n)) / d; h <- z * sqrt(p * (1 - p) / n + z^2 / (4 * n^2)) / d
  tibble::tibble(p = p, lo = pmax(0, c0 - h), hi = pmin(1, c0 + h))
}

# arquitetura.md: Tabela universo de dados (fontes, registros e efeito de cada filtro, por coleção)
tabela_universo <- function(contagem, dir = file.path(OUT, "tabelas")) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  t <- dplyr::mutate(contagem,
    removidos_nao_animalia = n_total - n_animalia,
    removidos_basis = n_animalia - n_preservado,
    removidos_pais = n_preservado - n_universo)
  readr::write_csv(t, file.path(dir, "universo_filtros.csv")); t
}

# arquitetura.md: Tabela estado taxonômico por coleção (categorias da etapa 3, n e %)
tabela_taxonomica <- function(d, dir = file.path(OUT, "tabelas")) {
  t <- d |> dplyr::count(colecao, categoria_taxonomica) |>
    dplyr::group_by(colecao) |> dplyr::mutate(total = sum(n), pct = 100 * n / total) |> dplyr::ungroup()
  readr::write_csv(t, file.path(dir, "estado_taxonomico_por_colecao.csv")); t
}

# arquitetura.md: Tabela estado geográfico por coleção (categorias da etapa 4, n e %)
tabela_geografica <- function(d, dir = file.path(OUT, "tabelas")) {
  t <- d |> dplyr::group_by(colecao) |> dplyr::summarise(
    n = dplyr::n(), n_coord = sum(tem_coord), pct_coord = 100 * mean(tem_coord),
    # quatro zonas (decisão de 04/12/2026); só fora_jurisdicao é erro estrito
    pct_terra_aguas_interiores = 100 * sum(zona_jurisdicao %in% "terra_aguas_interiores") / max(sum(tem_coord), 1),
    pct_mar_territorial = 100 * sum(zona_jurisdicao %in% "mar_territorial") / max(sum(tem_coord), 1),
    pct_zee_plataforma = 100 * sum(zona_jurisdicao %in% "zee_plataforma") / max(sum(tem_coord), 1),
    pct_zona_fora = 100 * sum(zona_jurisdicao %in% "fora_jurisdicao") / max(sum(tem_coord), 1),
    pct_fora_jurisdicao = 100 * sum(fora_jurisdicao) / max(sum(tem_coord), 1),
    # sensibilidade: critério anterior (terra + 12 mn) e terra + 12 mn + ZEE
    pct_fora_brasil = 100 * sum(fora_brasil) / max(sum(tem_coord), 1),
    pct_fora_zee = 100 * sum(fora_zee) / max(sum(tem_coord), 1),
    pct_erro_tipico = 100 * sum(erro_tipico) / max(sum(tem_coord), 1),
    pct_inversao_corrigivel = 100 * sum(inversao_corrigivel %in% TRUE) / max(sum(tem_coord), 1),
    n_outlier_testados = sum(outlier_testado),
    pct_outlier = 100 * sum(outlier_f) / max(sum(outlier_testado), 1),
    n_uf_avaliados = sum(uf_ctfb_status %in% c("dentro_uf_ctfb", "fora_uf_ctfb")),
    pct_fora_uf_ctfb = 100 * sum(uf_ctfb_status == "fora_uf_ctfb") / max(n_uf_avaliados, 1))
  readr::write_csv(t, file.path(dir, "estado_geografico_por_colecao.csv")); t
}

# arquitetura.md: 4.1 Dentro do Brasil? (quatro zonas de jurisdição)
# Registros com coordenada válida por zona (terra e águas interiores / mar territorial / ZEE e plataforma /
# fora da jurisdição), em anfíbios e nos demais animais, com o erro estrito de cada regra e os três critérios
# de limite lado a lado (12 mn, ZEE, jurisdição). Também as coleções que mais contribuem para cada critério.
tabela_jurisdicao <- function(d, dir = file.path(OUT, "tabelas"), top = 10) {
  ev <- dplyr::filter(d, tem_coord, !invalida %in% TRUE) |>
    dplyr::mutate(regra = dplyr::if_else(area_valida == "terra_aguas_interiores", "Anfíbios (terra e águas interiores)",
                                         "Demais animais (terra, águas interiores e Amazônia Azul)"))
  resumo <- function(x) dplyr::summarise(x, n = dplyr::n(),
    n_terra_aguas_interiores = sum(zona_jurisdicao %in% "terra_aguas_interiores"),
    n_mar_territorial = sum(zona_jurisdicao %in% "mar_territorial"),
    n_zee_plataforma = sum(zona_jurisdicao %in% "zee_plataforma"),
    n_zona_fora = sum(zona_jurisdicao %in% "fora_jurisdicao"),
    n_erro_estrito = sum(fora_jurisdicao), n_fora_12mn = sum(fora_brasil), n_fora_zee = sum(fora_zee),
    pct_erro_estrito = 100 * n_erro_estrito / n, pct_fora_12mn = 100 * n_fora_12mn / n, pct_fora_zee = 100 * n_fora_zee / n,
    .groups = "drop")
  zonas <- dplyr::bind_rows(resumo(dplyr::group_by(ev, regra)), dplyr::mutate(resumo(ev), regra = "Todos"))
  contrib <- function(v, criterio) ev |> dplyr::filter(.data[[v]]) |> dplyr::count(colecao, name = "n_registros", sort = TRUE) |>
    dplyr::mutate(criterio = criterio, pct_do_criterio = 100 * n_registros / sum(n_registros), rank = dplyr::row_number()) |>
    dplyr::filter(rank <= top)
  col <- dplyr::bind_rows(contrib("fora_brasil", "fora de terra + 12 mn"), contrib("fora_zee", "fora de terra + 12 mn + ZEE"),
                          contrib("fora_jurisdicao", "fora da jurisdição (erro estrito)"))
  readr::write_csv(zonas, file.path(dir, "zonas_jurisdicao.csv"))
  readr::write_csv(col, file.path(dir, "zonas_jurisdicao_colecoes.csv"))
  list(zonas = zonas, colecoes = col)
}

# arquitetura.md: 5.1 Resumo por coleção (todos os desfechos)
resumo_colecao <- function(d, dir = file.path(OUT, "tabelas")) {
  t <- d |> dplyr::group_by(colecao) |> dplyr::summarise(
    n_registros = dplyr::n(), n_especies = dplyr::n_distinct(nome_validado[categoria_taxonomica != "so_genero_ou_acima"]),
    n_tax = sum(!is.na(prob_tax)), pct_prob_tax = 100 * mean(prob_tax, na.rm = TRUE),
    n_geo = sum(!is.na(prob_geo)), pct_prob_geo = 100 * mean(prob_geo, na.rm = TRUE),
    n_comb = sum(!is.na(prob_comb)), pct_prob_comb = 100 * mean(prob_comb, na.rm = TRUE),
    pct_so_genero = 100 * mean(categoria_taxonomica == "so_genero_ou_acima")) |>
    dplyr::arrange(dplyr::desc(n_registros))
  readr::write_csv(t, file.path(dir, "resumo_colecao.csv")); t
}

# arquitetura.md: Tabela suplementar (registros sinalizados, para os curadores)
tabela_sinalizados <- function(d, dir = file.path(OUT, "tabelas")) {
  s <- d |> dplyr::filter(prob_comb %in% TRUE) |> dplyr::transmute(
    occurrenceID, colecao,
    problema_taxonomico = dplyr::if_else(prob_tax %in% TRUE, categoria_taxonomica, NA_character_),
    nome_sugerido = dplyr::if_else(prob_tax %in% TRUE, nome_validado, NA_character_),
    fora_jurisdicao = fora_jurisdicao, zona_jurisdicao = zona_jurisdicao, erro_tipico = erro_tipico,
    inversao_corrigivel = dplyr::if_else(inversao_corrigivel %in% TRUE, inversao, NA_character_),
    outlier = outlier_f, uf_ctfb = uf_ctfb_status)
  readr::write_csv(s, file.path(dir, "registros_sinalizados.csv")); s
}

# arquitetura.md: 5.4 Por grupo taxonômico (classe) e por década
por_grupo_decada <- function(d, desfecho = "prob_comb", top = 10) {
  y <- d[[desfecho]]
  d$y <- y; d <- d[!is.na(d$y), ]
  cl <- names(sort(table(d$classe), decreasing = TRUE))[seq_len(top)]
  g <- d |> dplyr::mutate(grupo = dplyr::if_else(classe %in% cl, classe, "Outros", missing = "Outros")) |>
    dplyr::group_by(grupo) |> dplyr::summarise(x = sum(y), n = dplyr::n(), .groups = "drop")
  dec <- d |> dplyr::filter(decada != "sem_data") |> dplyr::group_by(decada) |>
    dplyr::summarise(x = sum(y), n = dplyr::n(), .groups = "drop") |> dplyr::mutate(decada = as.integer(decada))
  list(grupo = dplyr::bind_cols(g, wilson(g$x, g$n)), decada = dplyr::bind_cols(dec, wilson(dec$x, dec$n)))
}

# arquitetura.md: 5.2 / decisão 7: GLMM binomial, coleção como efeito aleatório
# P(problema) ~ grupo + década (+ região) + log(n da coleção) + (1 | coleção)
# Para desfechos geográficos (prob_geo*), usa regiao_declarada (derivada de stateProvince em texto)
# em vez de regiao (derivada da coordenada), eliminando circularidade preditor-desfecho (sugestão Eduardo Dalcin [C2]).
modelo_colecoes <- function(d, desfecho, min_n_colecao = 30, top_grupos = 8, min_n_glm = 200) {
  d$y <- d[[desfecho]]
  d <- d[!is.na(d$y), ]
  reg_col <- if (grepl("^prob_geo", desfecho) && "regiao_declarada" %in% names(d)) "regiao_declarada" else "regiao"
  d$.reg <- d[[reg_col]]
  n_col <- dplyr::count(d, colecao, name = "n_col")
  d <- dplyr::inner_join(d, n_col, by = "colecao") |> dplyr::filter(n_col >= min_n_colecao)
  cl <- names(sort(table(d$classe), decreasing = TRUE))[seq_len(top_grupos)]
  d$grupo <- dplyr::if_else(d$classe %in% cl, d$classe, "Outros", missing = "Outros")
  agg <- d |> dplyr::group_by(colecao, grupo, decada, regiao = .reg, n_col) |>
    dplyr::summarise(n_prob = sum(y), n_ok = sum(!y), .groups = "drop") |>
    dplyr::mutate(log_n = as.numeric(scale(log(n_col))), grupo = factor(grupo), decada = factor(decada),
                  regiao = factor(regiao))
  # termos fixos com < 2 níveis (ex.: dado de uma só região) saem da fórmula
  termos <- Filter(\(v) nlevels(agg[[v]]) >= 2, c("grupo", "decada", "regiao"))
  if (dplyr::n_distinct(agg$colecao) > 2 && stats::sd(agg$log_n) > 0) termos <- c(termos, "log_n")
  f_mod <- stats::reformulate(c(termos, "(1 | colecao)"), response = "cbind(n_prob, n_ok)")
  fit <- tryCatch(glmmTMB::glmmTMB(f_mod, family = stats::binomial, data = agg), error = function(e) e)
  if (inherits(fit, "error")) return(list(desfecho = desfecho, erro = conditionMessage(fit)))
  ok_conv <- isTRUE(fit$sdr$pdHess)
  eta0 <- stats::weighted.mean(stats::predict(fit, re.form = NA, type = "link"), agg$n_prob + agg$n_ok)
  re <- as.data.frame(glmmTMB::ranef(fit, condVar = TRUE))
  blup <- tibble::tibble(colecao = as.character(re$grp), u = re$condval, sd = re$condsd) |>
    dplyr::mutate(p = stats::plogis(eta0 + u), lo = stats::plogis(eta0 + u - 1.96 * sd),
                  hi = stats::plogis(eta0 + u + 1.96 * sd)) |>
    dplyr::left_join(dplyr::distinct(agg, colecao, n_col), by = "colecao")
  bruto <- d |> dplyr::group_by(colecao) |> dplyr::summarise(x = sum(y), n = dplyr::n(), .groups = "drop")
  blup <- dplyr::left_join(blup, dplyr::bind_cols(bruto, wilson(bruto$x, bruto$n)) |>
                             dplyr::rename(p_bruta = p, lo_bruta = lo, hi_bruta = hi), by = "colecao")
  # sensibilidade: GLM com coleção como efeito fixo (só coleções com n suficiente)
  agg2 <- dplyr::filter(agg, n_col >= min_n_glm) |> dplyr::mutate(colecao = stats::relevel(factor(colecao), ref = names(which.max(table(colecao)))))
  termos2 <- Filter(\(v) nlevels(droplevels(agg2[[v]])) >= 2, c("grupo", "decada", "regiao"))
  glm_fit <- tryCatch(stats::glm(stats::reformulate(c("colecao", termos2), response = "cbind(n_prob, n_ok)"),
                                 family = stats::binomial, data = agg2), error = function(e) NULL)
  rho <- NA_real_
  if (!is.null(glm_fit)) {
    cf <- stats::coef(glm_fit); cf <- cf[grepl("^colecao", names(cf))]
    nm <- sub("^colecao", "", names(cf))
    mm <- dplyr::inner_join(tibble::tibble(colecao = nm, b_glm = cf), blup, by = "colecao")
    if (nrow(mm) > 3) rho <- stats::cor(mm$b_glm, mm$u, method = "spearman", use = "complete.obs")
  }
  list(desfecho = desfecho, convergiu = ok_conv, formula = deparse(f_mod), n_celulas = nrow(agg), n_colecoes = nrow(blup),
       sd_colecao = attr(glmmTMB::VarCorr(fit)$cond$colecao, "stddev")[[1]],
       efeitos_fixos = broom.mixed::tidy(fit, effects = "fixed"), blup = blup,
       sens_glm_spearman_vs_blup = rho, n_colecoes_glm = dplyr::n_distinct(agg2$colecao))
}
