# arquitetura.md: Saídas (figuras). Todas gravadas em output/figuras/ (PNG + PDF).

salvar_fig <- function(p, nome, w = 9, h = 7, dir = file.path(OUT, "figuras")) {
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  f <- file.path(dir, paste0(nome, c(".png", ".pdf")))
  ggplot2::ggsave(f[1], p, width = w, height = h, dpi = 300)
  ggplot2::ggsave(f[2], p, width = w, height = h)
  f
}

CORES_GEO <- c(ok = "grey60", fora_uf_ctfb = "#E69F00", outlier = "#56B4E9",
               erro_tipico = "#D55E00", fora_jurisdicao = "#CC79A7")

# arquitetura.md: Figura mapa do Brasil (terra, águas interiores e Amazônia Azul), por categoria geográfica
# fora_jurisdicao = erro estrito (decisão de 04/12/2026; anfíbios: fora da terra e águas interiores)
fig_mapa_brasil <- function(d, poligonos, n_paineis = 6) {
  poly <- carregar_poligonos(poligonos)
  maiores <- names(sort(table(d$colecao[d$tem_coord]), decreasing = TRUE))[seq_len(n_paineis)]
  rotulos_maiores <- stats::setNames(paste("Collection", seq_along(maiores)), maiores)
  p <- d |> dplyr::filter(tem_coord, !invalida %in% TRUE) |>
    dplyr::mutate(cat = dplyr::case_when(fora_jurisdicao ~ "fora_jurisdicao", erro_tipico ~ "erro_tipico",
                                         outlier_f ~ "outlier", uf_ctfb_status == "fora_uf_ctfb" ~ "fora_uf_ctfb",
                                         TRUE ~ "ok")) |>
    dplyr::distinct(colecao, lon, lat, cat)
  todas <- dplyr::mutate(p, painel = "Todas as coleções")
  pc <- p |> dplyr::filter(colecao %in% maiores) |> dplyr::mutate(painel = unname(rotulos_maiores[colecao]))
  dd <- dplyr::bind_rows(todas, pc) |> dplyr::mutate(
    cat = factor(cat, levels = names(CORES_GEO)),
    painel = factor(painel, levels = c("Todas as coleções", unname(rotulos_maiores)))) |>
    dplyr::arrange(cat)  # problemas por cima
  g <- ggplot2::ggplot()
  if (length(poly$ecs)) g <- g + ggplot2::geom_sf(data = poly$ecs, fill = "#F3F7FB", colour = NA)
  g +
    ggplot2::geom_sf(data = poly$zee, fill = "#EAF2F8", colour = NA) +
    ggplot2::geom_sf(data = poly$mt12, fill = "#D6E6F2", colour = "grey70", linewidth = 0.1) +
    ggplot2::geom_sf(data = poly$uf, fill = "white", colour = "grey60", linewidth = 0.1) +
    ggplot2::geom_point(data = dd, ggplot2::aes(lon, lat, colour = cat), size = 0.15, alpha = 0.6) +
    ggplot2::scale_colour_manual(values = CORES_GEO, drop = FALSE, name = "Categoria geográfica",
                                 guide = ggplot2::guide_legend(override.aes = list(size = 2, alpha = 1))) +
    ggplot2::coord_sf(xlim = c(-75, -20), ylim = c(-36, 8), expand = FALSE) +
    ggplot2::facet_wrap(~painel, ncol = 3) + ggplot2::theme_minimal(base_size = 9) +
    ggplot2::theme(legend.position = "bottom", axis.title = ggplot2::element_blank(),
                   axis.text = ggplot2::element_blank(), panel.grid = ggplot2::element_blank())
}

# arquitetura.md: Figura mapa hexbin da proporção de registros problemáticos
fig_hexbin <- function(d, poligonos, desfecho = "prob_comb", min_n = 10) {
  poly <- carregar_poligonos(poligonos)
  x <- d[!is.na(d[[desfecho]]) & d$tem_coord & d$dentro_jur & !d$invalida %in% TRUE, ]
  x$z <- as.numeric(x[[desfecho]])
  ggplot2::ggplot() +
    ggplot2::geom_sf(data = poly$uf, fill = "grey95", colour = "grey70", linewidth = 0.1) +
    ggplot2::stat_summary_hex(data = x, ggplot2::aes(lon, lat, z = z), bins = 70,
                              fun = \(v) if (length(v) >= min_n) mean(v) else NA_real_) +
    ggplot2::scale_fill_viridis_c(name = "Proporção\nproblemática", labels = scales::percent, na.value = NA) +
    ggplot2::coord_sf(xlim = c(-75, -30), ylim = c(-35, 6), expand = FALSE) +
    ggplot2::labs(caption = sprintf("Hexágonos com >= %d registros", min_n)) +
    ggplot2::theme_minimal(base_size = 10) + ggplot2::theme(axis.title = ggplot2::element_blank())
}

# arquitetura.md: Figura ranking / forest plot das coleções (proporção de problemas, IC 95%)
fig_forest <- function(modelos, min_n = 500) {
  if (all(vapply(modelos, \(m) is.null(m$blup), logical(1))))
    stop("Nenhum modelo ajustado: ", paste(vapply(modelos, \(m) m$erro %||% "?", ""), collapse = " | "))
  b <- purrr::map_dfr(modelos, \(m) if (is.null(m$blup)) NULL else dplyr::mutate(m$blup, desfecho = m$desfecho)) |>
    dplyr::filter(n_col >= min_n) |>
    dplyr::mutate(desfecho = factor(desfecho, c("prob_tax", "prob_geo", "prob_comb"),
                                    c("Taxonômico", "Geográfico", "Combinado")))
  ordem <- b |> dplyr::filter(desfecho == "Combinado") |> dplyr::arrange(p) |> dplyr::pull(colecao)
  ord_all <- unique(c(ordem, sort(unique(b$colecao))))
  anon_map <- stats::setNames(paste("Collection", seq_along(ord_all)), rev(ord_all))
  b$colecao_anon <- factor(unname(anon_map[b$colecao]), levels = rev(unname(anon_map)))
  ggplot2::ggplot(b, ggplot2::aes(p, colecao_anon)) +
    ggplot2::geom_pointrange(ggplot2::aes(xmin = lo, xmax = hi), size = 0.2, linewidth = 0.3) +
    ggplot2::geom_point(ggplot2::aes(p_bruta), shape = 4, colour = "firebrick", size = 0.8) +
    ggplot2::facet_wrap(~desfecho, nrow = 1) + ggplot2::scale_x_continuous(labels = scales::percent) +
    ggplot2::labs(x = "P(problema), ajustada por grupo, década, região e tamanho (GLMM; IC 95%). x = proporção bruta",
                  y = NULL) +
    ggplot2::theme_minimal(base_size = 7)
}

# arquitetura.md: Figura proporção de problemas por grupo taxonômico e por década
fig_grupo_decada <- function(gd) {
  p1 <- ggplot2::ggplot(gd$grupo, ggplot2::aes(p, stats::reorder(grupo, p))) +
    ggplot2::geom_pointrange(ggplot2::aes(xmin = lo, xmax = hi)) +
    ggplot2::scale_x_continuous(labels = scales::percent) +
    ggplot2::labs(x = "Proporção de registros com problema (IC 95% Wilson)", y = NULL, title = "Classe") +
    ggplot2::theme_minimal(base_size = 10)
  p2 <- ggplot2::ggplot(gd$decada, ggplot2::aes(decada, p)) +
    ggplot2::geom_pointrange(ggplot2::aes(ymin = lo, ymax = hi)) + ggplot2::geom_line(linewidth = 0.3) +
    ggplot2::scale_y_continuous(labels = scales::percent) +
    ggplot2::labs(x = "Década de coleta (1890 = antes de 1900)", y = NULL, title = "Década") +
    ggplot2::theme_minimal(base_size = 10)
  patchwork::wrap_plots(p1, p2, nrow = 1)
}
