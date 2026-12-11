# arquitetura.md: 10. Sistema de recomendações coleções <-> CTFB (detalhes em recomendacoes.md).
# Transforma os resultados da análise (etapas 3, 4, 6 e 8 de arquitetura.md) em
# recomendações com chave estável, conferidas no GBIF, com estado (nova/persistente/
# resolvida/reaberta) e resposta opcional do destinatário. As recomendações são sugestões:
# uma resposta "nao_adotada" encerra o item até a evidência mudar.
#
# Organização: as funções `regras_*`, `aplicar_*`, `estado_*`, `recs_do_destinatario` e
# `resumo_destinatario` são puras (só data frames) e são testadas em tests/testthat com
# dados fictícios. As funções sem prefixo (`recs_colecoes`, `recs_ctfb`, `saidas_destinatarios`)
# leem os arquivos do pipeline e chamam as puras.

SIS <- Sys.getenv("SISTEMA_DIR", "dados/sistema")
sis_dir <- function() Sys.getenv("SISTEMA_DIR", "dados/sistema")

ler_csv_sis <- function(nome, dir = sis_dir(), ...) {
  p <- file.path(dir, nome)
  if (!file.exists(p)) return(NULL)
  readr::read_csv(p, show_col_types = FALSE, col_types = readr::cols(.default = "c"), na = c(""), ...)
}

`%||%` <- function(a, b) if (is.null(a)) b else a

# "cycloneda sanguinea" -> "Cycloneda sanguinea" (nome_validado pode vir em minúsculas)
cap1 <- function(x) ifelse(is.na(x), NA_character_, paste0(toupper(substr(x, 1, 1)), substr(x, 2, nchar(x))))

# chave estável: código + identificador (registro ou táxon-UF)
chave_rec <- function(codigo, ...) paste(codigo, ..., sep = "|")

# Transliteração explícita (não depende do locale nem do iconv, que no macOS gera é -> 'e)
slug <- function(x) {
  x <- chartr("\u00e1\u00e0\u00e2\u00e3\u00e4\u00e9\u00e8\u00ea\u00eb\u00ed\u00ec\u00ee\u00ef\u00f3\u00f2\u00f4\u00f5\u00f6\u00fa\u00f9\u00fb\u00fc\u00e7\u00f1\u00fd\u00c1\u00c0\u00c2\u00c3\u00c4\u00c9\u00c8\u00ca\u00cb\u00cd\u00cc\u00ce\u00cf\u00d3\u00d2\u00d4\u00d5\u00d6\u00da\u00d9\u00db\u00dc\u00c7\u00d1\u00dd",
              "aaaaaeeeeiiiiooooouuuucnyaaaaaeeeeiiiiooooouuuucny", enc2utf8(x))
  gsub("^_|_$", "", gsub("[^a-z0-9]+", "_", tolower(x)))
}

# Códigos que ficam só na planilha (decisão 3 do Walter, 01/12/2026)
SO_PLANILHA <- c("COL-09", "COL-10")
ESTADOS_ABERTOS <- c("nova", "persistente", "reaberta")

# ===========================================================================
# 10.1 Recomendações para as coleções
# ===========================================================================

# recomendacoes.md: A. Recomendações para as coleções (COL-01 a COL-08)
# arquitetura.md: 10.1 Recomendações para as coleções
# r   : um registro por linha (registros.parquet + colunas do universo; ver recs_colecoes)
# aus : nomes ausentes do CTFB (etapa 6.3) com genus, epiteto, cat_ausente, sugestao_ctfb
# ufw : registros validados em UF que o CTFB não lista, com evidência fraca (occurrenceID, colecao)
regras_colecoes <- function(r, aus, ufw) {
  r <- tibble::as_tibble(r)
  for (v in c("familia", "genus", "catalogNumber", "coord_origem")) if (!v %in% names(r)) r[[v]] <- NA_character_
  # COL-05: limite do Brasil = jurisdição brasileira (terra e águas interiores + Amazônia Azul: mar territorial, ZEE e
  # plataforma continental; anfíbios: só terra e águas interiores), o mesmo erro estrito da análise principal
  # (fora_jurisdicao; decisões de 02/12 e 04/12/2026). Reserva: recorte territorial, terra + ZEE, terra + 12 mn.
  lim <- limite_col05(r)
  r$fora_lim <- lim$fora; r$txt_lim <- rep_len(lim$texto, nrow(r))
  base <- function(d, codigo, detalhe, confianca, evidencia = "") {
    if (is.null(d) || !nrow(d)) return(NULL)
    d$detalhe <- detalhe; d$evidencia <- evidencia
    dplyr::transmute(d, chave = chave_rec(codigo, colecao, occurrenceID), codigo = codigo, destino = colecao,
                     occurrenceID, catalogNumber, nome_publicado, nome_ctfb = cap1(nome_validado), classe, ordem, familia,
                     genero = genus, uf, lat, lon, detalhe, confianca_base = confianca, evidencia = as.character(evidencia))
  }
  ra <- dplyr::inner_join(dplyr::filter(r, categoria_taxonomica == "ausente_ctfb"), aus, by = c("genus", "epiteto"))
  em <- function(d, ids) paste(d$occurrenceID, d$colecao) %in% paste(ids$occurrenceID, ids$colecao)
  geo_det <- function(d) {
    tipos <- c(zero = "coordenada zero", lat_igual_lon = "latitude = longitude", centroide_pais_uf = "centroide de país/UF",
               capital = "capital", instituicao = "sede de instituição", centroide_uf_mun = "centroide de município",
               invalida = "coordenada inválida")
    for (t in names(tipos)) if (!t %in% names(d)) d[[t]] <- FALSE
    apply(as.data.frame(d[, names(tipos)]), 1, function(x) paste(tipos[which(x %in% TRUE)], collapse = "; "))
  }
  col01 <- dplyr::filter(r, categoria_taxonomica == "sinonimo")
  col03 <- dplyr::filter(ra, cat_ausente %in% c("variante_grafia", "genero_variante")) |> dplyr::mutate(nome_validado = sugestao_ctfb)
  col04 <- dplyr::filter(ra, cat_ausente %in% c("candidato_omissao_fraco", "epiteto_em_outro_genero", "genero_fora_ctfb"))
  col05 <- dplyr::filter(r, fora_lim %in% TRUE, !(invalida %in% TRUE))
  col06 <- dplyr::filter(r, erro_tipico %in% TRUE | inversao %in% TRUE)
  det06 <- if (nrow(col06)) {
    det <- geo_det(col06)
    det <- ifelse(col06$inversao %in% TRUE, paste0(det, ifelse(det == "", "", "; "), "sinal invertido ou lat/lon trocadas"), det)
    paste("Possível erro típico de georreferência:", det)
  } else character()
  dplyr::bind_rows(
    # a evidência de COL-01..04 é o nome sugerido: se o CTFB mudar a sugestão, um "não adotada" é reaberto
    base(col01, "COL-01", "Nome publicado é sinônimo no CTFB; considerar o nome válido indicado", "alta", col01$nome_validado),
    base(dplyr::filter(r, categoria_taxonomica == "homonimo_ambiguo"), "COL-02",
         "Nome ambíguo ou homônimo no CTFB; verificar a identificação", "media"),
    base(col03, "COL-03", "Grafia próxima de um nome do CTFB; verificar a grafia", "alta", col03$nome_validado),
    base(col04, "COL-04", "Nome ausente do CTFB (nem como sinônimo); verificar a identificação ou informar o CTFB", "baixa",
         col04$n_colecoes_nome),
    base(col05, "COL-05", paste0("País declarado Brasil, mas a coordenada cai fora ", col05$txt_lim, "; verificar país ou coordenada"), "alta"),
    base(col06, "COL-06", det06, "media"),
    # COL-07: UF que o CTFB não lista, com evidência fraca (só planilha); COL-11: outlier da espécie, à parte
    # (decisão do Walter, 02/12/2026), em confiança média
    base(dplyr::filter(r, em(r, ufw)), "COL-07",
         "Ocorrência numa UF que o CTFB não lista para a espécie, sem evidência consistente; verificar. Pode ser nova ocorrência",
         "baixa"),
    base(dplyr::filter(r, outlier_f %in% TRUE), "COL-11",
         "Ocorrência muito distante das demais localidades da espécie (outlier); verificar; pode ser nova ocorrência", "media"),
    base(dplyr::filter(r, coord_origem %in% "verbatim"), "COL-08",
         "Coordenadas só em verbatimLatitude/Longitude; considerar publicá-las em decimalLatitude/Longitude", "alta")
  )
}

limite_col05 <- function(r) {
  tem <- function(v) v %in% names(r) && any(!is.na(r[[v]]))
  if (tem("fora_jurisdicao")) {
    anf <- if ("area_valida" %in% names(r)) r$area_valida %in% "terra_aguas_interiores" else rep(FALSE, nrow(r))
    return(list(fora = r$fora_jurisdicao, limite = "jurisdicao",
                texto = ifelse(anf, "da terra e das águas interiores do Brasil (para anfíbios não vale o mar)",
                               "da jurisdição brasileira (terra, águas interiores, mar territorial, ZEE e plataforma continental)")))
  }
  if (tem("fora_recorte")) return(list(fora = r$fora_recorte, texto = "do território brasileiro (terra, mar territorial, ZEE e plataforma continental estendida)", limite = "recorte"))
  if (tem("fora_zee")) return(list(fora = r$fora_zee, texto = "do Brasil e da sua zona econômica exclusiva", limite = "zee"))
  list(fora = r$fora_brasil, texto = "do Brasil e do mar territorial", limite = "mar_territorial")
}

# COL-09 / COL-10: uma linha por coleção e critério não atendido (só planilha)
recs_dwc_ipt <- function(conf_arq = file.path(OUT, "tabelas", "conformidade_dwc_colecoes.csv"), prob_ipt = NULL,
                         saude_arq = file.path(OUT, "tabelas", "ipt_saude_achados.csv"),
                         diag = ler_csv_sis("problemas_publicacao.csv")) {
  out <- list()
  if (!is.null(conf_arq) && file.exists(conf_arq)) {
    d <- readr::read_csv(conf_arq, show_col_types = FALSE)
    lg <- names(d)[vapply(d, is.logical, TRUE)]
    if (length(lg)) {
      l <- tidyr::pivot_longer(d[, c("colecao", lg)], -colecao, names_to = "criterio", values_to = "ok") |>
        dplyr::filter(ok %in% FALSE)
      out$dwc <- dplyr::transmute(l, chave = chave_rec("COL-09", colecao, criterio), codigo = "COL-09", destino = colecao,
                                  detalhe = paste("Darwin Core / EML: critério não atendido:", criterio),
                                  confianca_base = "alta", evidencia = "")
    }
  }
  # prob_ipt (etapa 1) é uma lista; as falhas por coleção estão em $falhas (achado na rodada de teste de 02/12/2026)
  if (is.list(prob_ipt) && !is.data.frame(prob_ipt)) prob_ipt <- prob_ipt$falhas
  # Diagnósticos manuais (dados/sistema/problemas_publicacao.csv): o que impede a carga, em termos que o curador
  # possa corrigir. Decisão do Walter (02/12/2026): não tornar o carregador tolerante; o curador corrige na fonte.
  # Somem sozinhos quando a fonte volta a carregar sem falha (prob_ipt informado e sem a tag).
  if (is.data.frame(diag) && nrow(diag)) {
    if (is.data.frame(prob_ipt)) diag <- diag[diag$tag_ipt %in% prob_ipt$colecao, , drop = FALSE]
    if (nrow(diag))
      out$diag <- dplyr::transmute(diag, chave = chave_rec("COL-10", tag_ipt, problema), codigo = "COL-10", destino = tag_ipt,
                                   detalhe = paste0("Arquivo publicado: ", problema, ". Sugestão: ", como_corrigir),
                                   confianca_base = "alta", evidencia = "", impede_carga = TRUE)
  }
  if (is.data.frame(prob_ipt) && nrow(prob_ipt)) {
    out$ipt <- dplyr::transmute(prob_ipt, chave = chave_rec("COL-10", colecao, problema), codigo = "COL-10", destino = colecao,
                                detalhe = paste("Publicação no IPT:", problema), confianca_base = "alta", evidencia = "")
  }
  if (!is.null(saude_arq) && file.exists(saude_arq)) {
    a <- readr::read_csv(saude_arq, show_col_types = FALSE) |> dplyr::filter(!is.na(colecao))
    if (all(c("id", "severidade") %in% names(a)))
      out$saude <- dplyr::transmute(a, chave = chave_rec("COL-10", colecao, id), codigo = "COL-10", destino = colecao,
                                    detalhe = paste0("Saúde do recurso IPT (", severidade, "): ", id),
                                    confianca_base = "alta", evidencia = "")
  }
  dplyr::bind_rows(out)
}

# Leitura dos resultados da análise -> regras_colecoes()
recs_colecoes <- function(registros, universo, nomes_ausentes, distribuicao, snapshot_db, conf = NULL, prob_ipt = NULL,
                          recorte_registros = NULL) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("ATTACH '%s' AS snap (READ_ONLY)", snapshot_db))
  # catalogNumber não está no universo: vem do snapshot, pelo occurrenceID (normalmente um URN único)
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE cat AS SELECT o.\"occurrenceID\", any_value(o.\"catalogNumber\") AS \"catalogNumber\"
    FROM snap.occurrence o SEMI JOIN read_parquet('%s') u ON u.\"occurrenceID\" = o.\"occurrenceID\" GROUP BY 1", universo))
  r <- DBI::dbGetQuery(con, sprintf("
    SELECT r.\"occurrenceID\", r.colecao, r.classe, r.ordem, r.categoria_taxonomica, r.nome_validado,
           CAST(r.taxonid_ctfb AS VARCHAR) AS taxonid, r.uf, r.lat, r.lon, r.tem_coord, r.dentro_br, r.toca_br,
           r.fora_brasil, r.fora_zee, r.fora_jurisdicao, r.zona_jurisdicao, r.area_valida,
           r.erro_tipico, r.zero, r.lat_igual_lon, r.centroide_pais_uf, r.capital, r.instituicao,
           r.centroide_uf_mun, r.invalida, r.inversao_corrigivel AS inversao, r.outlier_f, r.uf_ctfb_status,
           u.\"scientificName\" AS nome_publicado, c.\"catalogNumber\" AS catalogNumber, u.\"collectionCode\" AS collectionCode,
           trim(u.genus) AS genus, u.family AS familia, lower(trim(u.\"specificEpithet\")) AS epiteto, u.coord_origem
    FROM read_parquet('%s') r LEFT JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao)
    LEFT JOIN cat c ON c.\"occurrenceID\" = r.\"occurrenceID\"",
    registros, universo))
  # recorte territorial (opcional): parquet com occurrenceID, colecao, dentro_recorte
  if (!is.null(recorte_registros) && file.exists(recorte_registros)) {
    rc <- tibble::as_tibble(arrow::read_parquet(recorte_registros, col_select = c("occurrenceID", "colecao", "dentro_recorte")))
    r <- dplyr::left_join(r, rc, by = c("occurrenceID", "colecao"))
    r$fora_recorte <- r$tem_coord %in% TRUE & r$dentro_recorte %in% FALSE
    r$fora_recorte[is.na(r$dentro_recorte)] <- NA
  }
  aus <- readr::read_csv(nomes_ausentes, show_col_types = FALSE) |>
    dplyr::transmute(genus = genero, epiteto, cat_ausente = categoria, sugestao_ctfb, n_colecoes_nome = n_colecoes)
  ufw <- dplyr::filter(distribuicao$flag, status_uf == "nova_fraca") |> dplyr::distinct(occurrenceID, colecao)
  col <- dplyr::bind_rows(regras_colecoes(r, aus, ufw), recs_dwc_ipt(prob_ipt = prob_ipt))
  col$tipo_destino <- "colecao"
  col
}

# ===========================================================================
# 10.2 Recomendações para o CTFB
# ===========================================================================

# recomendacoes.md: B. Recomendações para o CTFB (CTFB-01 a CTFB-05)
# arquitetura.md: 10.2 Recomendações para o CTFB
# aus : nomes ausentes (categoria, nome, n_registros, n_colecoes, n_localidades, colecoes, classe, ordem, familia)
# dist: distribuição corrigida (taxonid, especie, classe, ordem, familia, uf, status, n_*, colecoes)
# sin : espécies com sinônimo usado (taxonid, taxon, classe, ordem, familia, n_registros, n_colecoes, colecoes, algum_valido)
# cob : cobertura do CTFB (taxonid, especie, classe, ordem, familia, coberta)
# Os limiares (>= 2 coleções; >= 3 localidades para UF) já vêm aplicados das etapas 6.3 e 6.4
# (candidato_omissao_forte e nova_forte).
# bac: distribuição por bacia (6.8); hab: hábitat marinho (6.9); tip: material-tipo publicado (6.10)
# dom: domínio biogeográfico marinho (6.11; campo "Marine Biogeographic Domain" do workspace do CTFB)
regras_ctfb <- function(aus = NULL, dist = NULL, sin = NULL, cob = NULL, bac = NULL, hab = NULL, tip = NULL, dom = NULL) {
  completa <- function(d) {
    if (is.null(d)) return(NULL)
    for (v in c("classe", "ordem", "familia", "colecoes")) if (!v %in% names(d)) d[[v]] <- NA_character_
    if ("n_colecoes" %in% names(d) && !"n_instituicoes" %in% names(d)) d$n_instituicoes <- d$n_colecoes
    d
  }
  aus <- completa(aus); dist <- completa(dist); sin <- completa(sin); cob <- completa(cob)
  bac <- completa(bac); hab <- completa(hab); tip <- completa(tip); dom <- completa(dom)
  # UF pela costa: evidência só (ou também) de registros no mar, atribuídos à UF costeira defronte (etapa 4.5)
  nota_mar <- function(d) {   # texto acrescentado ao detalhe de CTFB-02/03
    nm <- if ("n_registros_mar" %in% names(d)) dplyr::coalesce(as.numeric(d$n_registros_mar), 0) else rep(0, nrow(d))
    ifelse(nm <= 0, "",
           ifelse(nm >= dplyr::coalesce(as.numeric(d$n_registros), 0),
                  " Evidência marinha: registros no mar atribuídos à UF costeira defronte (o CTFB registra a distribuição marinha por UF).",
                  paste0(" Inclui ", nm, " registro(s) no mar, atribuído(s) à UF costeira defronte.")))
  }
  out <- list()
  if (!is.null(aus) && nrow(aus)) {
    out$c1 <- dplyr::filter(aus, categoria == "candidato_omissao_forte") |>
      dplyr::transmute(chave = chave_rec("CTFB-01", nome), codigo = "CTFB-01", taxon = nome, classe, ordem, familia,
                       uf = NA_character_, n_registros, n_colecoes, n_instituicoes, n_localidades, colecoes,
                       detalhe = "Nome bem formado, ausente do CTFB, usado por coleções de pelo menos duas instituições; avaliar inclusão e, se incluir, citar no CTFB o(s) voucher(s) indicado(s)",
                       confianca_base = "media", evidencia = paste(n_instituicoes, n_localidades))
  }
  if (!is.null(dist) && nrow(dist)) {
    tem <- dist |> dplyr::group_by(taxonid) |>
      dplyr::summarise(tem_uf_ctfb = any(status %in% c("confirmada", "ctfb_sem_registro")), .groups = "drop")
    dist <- dplyr::left_join(dist, tem, by = "taxonid")
    dist$nota_mar <- nota_mar(dist)
    if (!"n_registros_mar" %in% names(dist)) dist$n_registros_mar <- 0
    out$c2 <- dist |> dplyr::filter(status == "nova_forte", tem_uf_ctfb) |>
      dplyr::transmute(chave = chave_rec("CTFB-02", taxonid, uf), codigo = "CTFB-02", taxonid, taxon = especie, classe, ordem, familia, uf,
                       n_registros_mar, n_registros, n_colecoes, n_instituicoes, n_localidades, colecoes,
                       detalhe = paste0("UF não listada no CTFB com evidência consistente (registros validados de ≥ 2 instituições e ≥ 3 localidades); avaliar ampliação da distribuição e, se ampliar, citar no CTFB o(s) voucher(s) da UF.", nota_mar),
                       confianca_base = "media", evidencia = paste(n_instituicoes, n_localidades))
    # CTFB-03: sem UF nenhuma no CTFB. Com evidência fraca (nova_fraca) fica em confiança baixa (só planilha),
    # para respeitar o limiar de >= 2 coleções e >= 3 localidades (ANALISE.md, 02/12/2026).
    out$c3 <- dist |> dplyr::filter(status %in% c("nova_forte", "nova_fraca"), !tem_uf_ctfb) |>
      dplyr::transmute(chave = chave_rec("CTFB-03", taxonid, uf), codigo = "CTFB-03", taxonid, taxon = especie, classe, ordem, familia, uf,
                       n_registros_mar, n_registros, n_colecoes, n_instituicoes, n_localidades, colecoes,
                       detalhe = paste0("Espécie sem distribuição por UF no CTFB; registros validados sugerem esta UF (citar no CTFB o(s) voucher(s) da UF).", nota_mar),
                       confianca_base = as.character(ifelse(status == "nova_forte", "media", "baixa")),
                       evidencia = paste(n_instituicoes, n_localidades))
  }
  if (!is.null(sin) && nrow(sin)) {
    out$c4 <- sin |>
      dplyr::transmute(chave = chave_rec("CTFB-04", taxonid), codigo = "CTFB-04", taxon, classe, ordem, familia, uf = NA_character_,
                       n_registros, n_colecoes, n_instituicoes, n_localidades = NA_real_, colecoes,
                       detalhe = ifelse(algum_valido %in% TRUE | algum_valido %in% "TRUE",
                                        "Sinônimo ainda usado por coleções de duas ou mais instituições; avaliar a divulgação da sinonímia",
                                        "Espécie visível nas coleções só por sinônimo; avaliar a divulgação da sinonímia"),
                       confianca_base = "informativa", evidencia = as.character(n_instituicoes))
  }
  if (!is.null(cob) && nrow(cob)) {
    # CTFB-05 resumido por família (decisão do Walter, 02/12/2026): uma linha por família com o número de espécies
    # válidas sem espécime e até 10 exemplos, em vez de uma linha por espécie (eram ~90 mil linhas)
    sem <- cob |> dplyr::filter(!(coberta %in% TRUE | coberta %in% "TRUE"))
    if (nrow(sem)) {
      sem$familia <- dplyr::coalesce(sem$familia, paste0("(família não informada; ", dplyr::coalesce(sem$ordem, sem$classe, "?"), ")"))
      out$c5 <- sem |> dplyr::group_by(classe, ordem, familia) |>
        dplyr::summarise(n_especies = dplyr::n(), exemplos = paste(utils::head(sort(especie), 10), collapse = "; "), .groups = "drop") |>
        dplyr::transmute(chave = chave_rec("CTFB-05", familia), codigo = "CTFB-05", taxon = familia, classe, ordem, familia,
                         uf = NA_character_, n_registros = 0, n_colecoes = 0, n_instituicoes = 0, n_localidades = 0,
                         colecoes = NA_character_, n_especies, exemplos,
                         detalhe = paste0(n_especies, " espécie(s) válida(s) sem nenhum espécime nas coleções publicadas (lacuna de acervo)"),
                         confianca_base = "informativa", evidencia = as.character(n_especies)) |>
        # a mesma família pode aparecer em mais de uma ordem (ex.: "Incertae sedis"): só então a chave leva classe e ordem
        dplyr::mutate(chave = ifelse(duplicated(chave) | duplicated(chave, fromLast = TRUE),
                                     chave_rec("CTFB-05", familia, classe, ordem), chave))
    }
  }
  if (!is.null(bac) && nrow(bac)) {
    # CTFB-08: bacia hidrográfica (campo que o CTFB não tem; proposta de campo novo). Só espécies de água doce no CTFB.
    out$c8 <- dplyr::filter(bac, status == "forte") |>
      dplyr::transmute(chave = chave_rec("CTFB-08", taxonid, cd_mesorh), codigo = "CTFB-08", taxonid, taxon = especie,
                       classe, ordem, familia, uf = NA_character_, cd_mesorh, bacia = paste0(nm_mesorh, " (", nm_macrorh, ")"),
                       n_registros, n_colecoes, n_instituicoes, n_localidades, colecoes,
                       detalhe = paste0("Espécie de água doce com registros validados de ≥ 2 instituições e ≥ 3 localidades na bacia ",
                                        nm_mesorh, " (região hidrográfica ", nm_macrorh, ", IBGE DHN250). O CTFB não tem campo de bacia: ",
                                        "informação para um campo novo, com o(s) voucher(s) da bacia"),
                       confianca_base = "media", evidencia = paste(n_instituicoes, n_localidades))
  }
  if (!is.null(hab) && nrow(hab)) {
    # CTFB-09: hábitat (substrato) marinho ausente no CTFB, com espécimes no mar aberto
    out$c9 <- dplyr::filter(hab, status == "forte") |>
      dplyr::transmute(chave = chave_rec("CTFB-09", taxonid), codigo = "CTFB-09", taxonid, taxon = especie, classe, ordem, familia,
                       uf = NA_character_, n_registros, n_colecoes, n_instituicoes, n_localidades, colecoes,
                       detalhe = paste0("Hábitat no CTFB: ", dplyr::coalesce(habitat_ctfb, "não informado"),
                                        ". Registros validados no mar aberto (a ≥ 5 km da terra; UF costeira: ", dplyr::coalesce(ufs_costeiras, "?"),
                                        ") de ≥ 2 instituições e ≥ 3 localidades; avaliar incluir o substrato marinho"),
                       confianca_base = "media", evidencia = paste(n_instituicoes, n_localidades))
  }
  if (!is.null(tip) && nrow(tip)) {
    # CTFB-10: material-tipo publicado pelas coleções (o campo de tipos do CTFB veio vazio; informativa)
    out$c10 <- tip |> dplyr::group_by(taxonid) |>
      dplyr::summarise(taxon = dplyr::first(especie), classe = dplyr::first(classe), ordem = dplyr::first(ordem),
                       familia = dplyr::first(familia), n_registros = dplyr::n(), n_colecoes = dplyr::n_distinct(colecao),
                       n_instituicoes = dplyr::n_distinct(dplyr::coalesce(instituicao, colecao)),
                       colecoes = paste(sort(unique(colecao)), collapse = "; "),
                       tipos = paste(sort(unique(trimws(typeStatus))), collapse = "; "),
                       nomes = paste(sort(unique(stats::na.omit(nome_publicado))), collapse = "; "), .groups = "drop") |>
      dplyr::transmute(chave = chave_rec("CTFB-10", taxonid), codigo = "CTFB-10", taxonid, taxon, classe, ordem, familia,
                       uf = NA_character_, n_registros, n_colecoes, n_instituicoes, n_localidades = NA_real_, colecoes,
                       detalhe = paste0(n_registros, " espécime(s) publicado(s) como material-tipo (", tipos, "; nome publicado: ",
                                        nomes, "); conferir e registrar no campo de tipos do CTFB"),
                       confianca_base = "informativa", evidencia = as.character(n_registros))
  }
  if (!is.null(dom) && nrow(dom)) {
    # CTFB-11: ecorregião/província MEOW com evidência consistente; o campo existe no workspace do CTFB mas não é exportado,
    # então a sugestão é "conferir e marcar" (pode já estar marcado)
    out$c11 <- dplyr::filter(dom, status == "forte") |>
      dplyr::transmute(chave = chave_rec("CTFB-11", taxonid, ecorregiao_marinha), codigo = "CTFB-11", taxonid, taxon = especie,
                       classe, ordem, familia, uf = NA_character_, ecorregiao_marinha, dominios_ctfb,
                       n_registros, n_colecoes, n_instituicoes, n_localidades, colecoes,
                       detalhe = paste0("Registros validados no mar de ≥ 2 instituições e ≥ 3 localidades na ecorregião ", ecorregiao_marinha,
                                        " (MEOW; UF costeira: ", dplyr::coalesce(ufs_costeiras, "?"), "). Conferir e, se faltar, marcar no campo ",
                                        "\"Marine Biogeographic Domain\" do CTFB: ", dominios_ctfb,
                                        " (o campo não é exportado; pode já estar marcado)"),
                       confianca_base = "media", evidencia = paste(n_instituicoes, n_localidades))
  }
  d <- dplyr::bind_rows(out)
  if (!nrow(d)) return(d)
  d$genero <- ifelse(d$codigo == "CTFB-05", NA_character_, sub(" .*", "", d$taxon))
  d$destino <- "ctfb"
  d$tipo_destino <- "ctfb"
  d
}

# Família e gênero de cada táxon do CTFB (para rotear às coordenações por qualquer nível)
hierarquia_ctfb <- function(ctfb_db) {
  if (is.null(ctfb_db) || !file.exists(ctfb_db)) return(NULL)
  con <- DBI::dbConnect(duckdb::duckdb(), dbdir = ctfb_db, read_only = TRUE); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  cols <- DBI::dbGetQuery(con, "SELECT column_name FROM information_schema.columns WHERE table_name = 'taxon'")$column_name
  extra <- intersect(c("class", "order", "family", "genus"), cols)
  if (!length(extra)) return(NULL)
  sel <- paste(sprintf("any_value(\"%s\") AS \"%s\"", extra, extra), collapse = ", ")
  tibble::as_tibble(DBI::dbGetQuery(con, sprintf("SELECT CAST(\"taxonID\" AS VARCHAR) AS taxonid, %s FROM taxon GROUP BY 1", sel)))
}

# ---------------------------------------------------------------------------
# Vouchers (decisão do Walter, 05/12/2026): toda sugestão de espécie nova para o Brasil/CTFB (CTFB-01) ou de
# UF nova (CTFB-02, CTFB-03) cita pelo menos um espécime-testemunho por condição (cada espécie; cada espécie × UF),
# com instituição, coleção e catalogNumber, e o link do registro no GBIF. É esse número de catálogo que o
# coordenador cita no CTFB para justificar a presença da espécie no Brasil ou na UF.
# ---------------------------------------------------------------------------
SEP_VOUCHER <- " | "
CODIGOS_VOUCHER <- c("CTFB-01", "CTFB-02", "CTFB-03", "CTFB-08", "CTFB-09", "CTFB-10", "CTFB-11")
MAX_VOUCHERS <- 3L

# Texto de um voucher: "INST COLEÇÃO catalogNumber" sem repetir a sigla quando o número já a traz (ex.: "MCP 1234",
# "UFPR DZUP 30" e não "UFPR DZUP DZUP 30")
texto_voucher <- function(institutionCode, collectionCode, catalogNumber, occurrenceID) {
  inst <- trimws(dplyr::coalesce(institutionCode, "")); colc <- trimws(dplyr::coalesce(collectionCode, ""))
  cat <- trimws(dplyr::coalesce(catalogNumber, ""))
  colc[toupper(colc) == toupper(inst) | (nzchar(colc) & startsWith(toupper(cat), toupper(colc)))] <- ""
  pref <- trimws(paste(inst, colc))
  ja_tem <- nzchar(inst) & startsWith(toupper(cat), toupper(inst))
  num <- ifelse(nzchar(cat), ifelse(ja_tem, cat, trimws(paste(pref, cat))),
                paste0(ifelse(nzchar(pref), paste0(pref, " "), ""), "sem catalogNumber publicado (occurrenceID ",
                       dplyr::coalesce(occurrenceID, "?"), ")"))
  num
}

# v: candidatos (chave_voucher, occurrenceID, colecao, instituicao, institutionCode, collectionCode, catalogNumber,
#    dentro = registro dentro da área que justifica a condição). Escolhe até n por chave: primeiro os com catalogNumber
#    e dentro da área, um por instituição (vouchers independentes), depois completa com os demais.
escolher_vouchers <- function(v, n = MAX_VOUCHERS) {
  if (is.null(v) || !nrow(v)) return(tibble::tibble(chave_voucher = character(), vouchers = character(),
                                                     voucher_occurrenceIDs = character(), voucher_catalogos = character(),
                                                     voucher_colecoes = character(), n_vouchers = integer()))
  for (c in c("instituicao", "institutionCode", "collectionCode", "catalogNumber", "typeStatus")) if (!c %in% names(v)) v[[c]] <- NA_character_
  if (!"dentro" %in% names(v)) v$dentro <- TRUE
  v$instituicao <- dplyr::coalesce(v$instituicao, v$institutionCode, paste0("RECURSO:", v$colecao))
  v$.tem_cat <- !is.na(v$catalogNumber) & nzchar(trimws(v$catalogNumber))
  v$.tipo <- eh_tipo(v$typeStatus)
  # material-tipo primeiro (é o voucher mais forte para um nome novo), depois com catalogNumber e dentro da área
  v <- v[order(v$chave_voucher, !v$.tipo, !v$.tem_cat, !(v$dentro %in% TRUE), v$instituicao, v$catalogNumber, v$occurrenceID), , drop = FALSE]
  v$.rank_inst <- stats::ave(seq_len(nrow(v)), v$chave_voucher, v$instituicao, FUN = seq_along)
  v <- v[order(v$chave_voucher, v$.rank_inst, !v$.tipo, !v$.tem_cat, !(v$dentro %in% TRUE), v$instituicao), , drop = FALSE]
  v <- v[stats::ave(seq_len(nrow(v)), v$chave_voucher, FUN = seq_along) <= n, , drop = FALSE]
  v$.txt <- paste0(texto_voucher(v$institutionCode, v$collectionCode, v$catalogNumber, v$occurrenceID),
                   ifelse(v$.tipo, paste0(" (", trimws(v$typeStatus), ")"), ""))
  j <- function(x) paste(dplyr::coalesce(as.character(x), ""), collapse = SEP_VOUCHER)
  v |> dplyr::group_by(chave_voucher) |>
    dplyr::summarise(vouchers = paste(.txt, collapse = SEP_VOUCHER), voucher_occurrenceIDs = j(occurrenceID),
                     voucher_catalogos = j(catalogNumber), voucher_colecoes = j(colecao), n_vouchers = dplyr::n(),
                     .groups = "drop")
}

# typeStatus que indica material-tipo (holótipo, parátipo, síntipo...); "not a type", "não tipo" etc. não contam
eh_tipo <- function(x) {
  x <- tolower(trimws(dplyr::coalesce(as.character(x), "")))
  nzchar(x) & !grepl("^(not? |non|não|nao|none|no type|-)", x) & grepl("typ|tipo", x)
}

# ---------------------------------------------------------------------------
# Série de espécimes dos nomes novos (CTFB-01; pedido do Walter, 05/12/2026): como um nome novo também se apoia
# em espécimes depositados, a recomendação lista a série inteira de espécimes que usam o nome, por coleção,
# com o material-tipo destacado quando a coleção publica typeStatus. Os vouchers (até 3) continuam sendo o
# resumo para citar; a série completa vai para a aba "Serie de especimes" da planilha.
# ---------------------------------------------------------------------------
MAX_SERIE_JSON <- 500L   # espécimes guardados por nome (a planilha lista estes); o total vem em n_especimes_serie
MAX_SERIE_TEXTO <- 60L   # espécimes escritos no texto agrupado (relatório e portal)

serie_especimes <- function(v) {
  vazio <- tibble::tibble(chave_voucher = character(), n_especimes_serie = integer(), n_colecoes_serie = integer(),
                          serie_especimes = character(), material_tipo = character(), serie_json = character())
  if (is.null(v) || !nrow(v)) return(vazio)
  v <- v[startsWith(v$chave_voucher, "N|") | startsWith(v$chave_voucher, "T|"), , drop = FALSE]
  if (!nrow(v)) return(vazio)
  for (c in c("instituicao", "institutionCode", "collectionCode", "catalogNumber", "typeStatus", "uf")) if (!c %in% names(v)) v[[c]] <- NA_character_
  v$instituicao <- dplyr::coalesce(v$instituicao, v$institutionCode, paste0("RECURSO:", v$colecao))
  v$.tipo <- eh_tipo(v$typeStatus)
  v$.rot <- trimws(paste(dplyr::coalesce(v$institutionCode, ""), ifelse(toupper(dplyr::coalesce(v$collectionCode, "")) ==
                     toupper(dplyr::coalesce(v$institutionCode, "")), "", dplyr::coalesce(v$collectionCode, ""))))
  v$.rot <- ifelse(nzchar(v$.rot), v$.rot, v$colecao)
  v$.num <- ifelse(!is.na(v$catalogNumber) & nzchar(trimws(v$catalogNumber)), trimws(v$catalogNumber),
                   paste0("[sem catalogNumber; ", v$occurrenceID, "]"))
  v$.num <- paste0(v$.num, ifelse(v$.tipo, paste0(" (", trimws(v$typeStatus), ")"), ""))
  v <- v[order(v$chave_voucher, !v$.tipo, v$.rot, v$catalogNumber, v$occurrenceID), , drop = FALSE]
  partes <- split(v, v$chave_voucher)
  out <- lapply(names(partes), function(k) {
    d <- partes[[k]]
    n <- nrow(d)
    txt_d <- utils::head(d, MAX_SERIE_TEXTO)
    grupos <- vapply(split(txt_d$.num, factor(txt_d$.rot, levels = unique(txt_d$.rot))),
                     function(x) paste(x, collapse = ", "), "")
    txt <- paste(paste0(names(grupos), ": ", grupos), collapse = "; ")
    if (n > MAX_SERIE_TEXTO) txt <- paste0(txt, sprintf("; ... e mais %d (lista completa na planilha)", n - MAX_SERIE_TEXTO))
    tipos <- d[d$.tipo, , drop = FALSE]
    js <- utils::head(d, MAX_SERIE_JSON)
    tibble::tibble(chave_voucher = k, n_especimes_serie = n, n_colecoes_serie = length(unique(d$colecao)),
                   serie_especimes = txt,
                   material_tipo = if (nrow(tipos)) paste(paste(tipos$.rot, tipos$.num), collapse = "; ") else NA_character_,
                   serie_json = as.character(jsonlite::toJSON(data.frame(
                     colecao = js$colecao, instituicao = js$instituicao, institutionCode = js$institutionCode,
                     collectionCode = js$collectionCode, catalogNumber = js$catalogNumber, typeStatus = js$typeStatus,
                     uf = js$uf, occurrenceID = js$occurrenceID, stringsAsFactors = FALSE), na = "null")))
  })
  dplyr::bind_rows(out)
}

# Série em formato longo (uma linha por espécime), para a aba da planilha
serie_longa <- function(r, chaves = chaves_gbif()) {
  if (!nrow(r) || !"serie_json" %in% names(r)) return(NULL)
  r <- r[!is.na(r$serie_json) & nzchar(r$serie_json), , drop = FALSE]
  if (!nrow(r)) return(NULL)
  enc <- function(x) utils::URLencode(x, reserved = TRUE)
  out <- lapply(seq_len(nrow(r)), function(i) {
    d <- jsonlite::fromJSON(r$serie_json[i])
    if (!length(d) || !NROW(d)) return(NULL)
    d <- tibble::as_tibble(d)
    for (c in c("institutionCode", "collectionCode", "catalogNumber", "typeStatus", "uf", "instituicao")) if (!c %in% names(d)) d[[c]] <- NA_character_
    ds <- chaves$gbif_key[match(d$colecao, chaves$tag)]
    q <- ifelse(!is.na(d$catalogNumber) & nzchar(d$catalogNumber), paste0("catalog_number=", vapply(d$catalogNumber, enc, "")),
                paste0("occurrence_id=", vapply(d$occurrenceID, enc, "")))
    tibble::tibble(chave = r$chave[i], codigo = r$codigo[i], taxon = r$taxon[i], instituicao = d$instituicao,
                   colecao = d$colecao, institutionCode = d$institutionCode, collectionCode = d$collectionCode,
                   catalogNumber = d$catalogNumber, material_tipo = ifelse(eh_tipo(d$typeStatus), d$typeStatus, NA_character_),
                   uf = d$uf, occurrenceID = d$occurrenceID,
                   link_gbif = paste0("https://www.gbif.org/occurrence/search?", ifelse(is.na(ds), "", paste0("dataset_key=", ds, "&")), q))
  })
  dplyr::bind_rows(out)
}

# Chave do voucher de cada recomendação: o nome (CTFB-01), taxonid|UF (CTFB-02, CTFB-03), taxonid|bacia (CTFB-08),
# taxonid (CTFB-09, hábitat marinho; CTFB-10, material-tipo)
chave_voucher_rec <- function(d) {
  if (!"cd_mesorh" %in% names(d)) d$cd_mesorh <- NA_character_
  if (!"ecorregiao_marinha" %in% names(d)) d$ecorregiao_marinha <- NA_character_
  tx <- dplyr::coalesce(as.character(d$taxonid), "")
  dplyr::case_when(d$codigo == "CTFB-01" ~ paste0("N|", d$taxon),
                   d$codigo == "CTFB-08" ~ paste0("B|", tx, "|", dplyr::coalesce(d$cd_mesorh, "")),
                   d$codigo == "CTFB-09" ~ paste0("H|", tx),
                   d$codigo == "CTFB-10" ~ paste0("T|", tx),
                   d$codigo == "CTFB-11" ~ paste0("D|", tx, "|", dplyr::coalesce(d$ecorregiao_marinha, "")),
                   TRUE ~ paste0("U|", tx, "|", dplyr::coalesce(d$uf, "")))
}

anexar_vouchers <- function(d, v) {
  if (is.null(d) || !nrow(d)) return(d)
  if (!"taxonid" %in% names(d)) d$taxonid <- NA_character_
  d$chave_voucher <- ifelse(d$codigo %in% CODIGOS_VOUCHER, chave_voucher_rec(d), NA_character_)
  ev <- escolher_vouchers(v)
  d <- dplyr::left_join(d[, setdiff(names(d), setdiff(names(ev), "chave_voucher")), drop = FALSE], ev, by = "chave_voucher")
  d$n_vouchers[d$codigo %in% CODIGOS_VOUCHER & is.na(d$n_vouchers)] <- 0L
  # CTFB-01: série completa de espécimes do nome novo
  se <- serie_especimes(v)
  d <- dplyr::left_join(d[, setdiff(names(d), setdiff(names(se), "chave_voucher")), drop = FALSE], se, by = "chave_voucher")
  d$n_especimes_serie[d$codigo %in% c("CTFB-01", "CTFB-10") & is.na(d$n_especimes_serie)] <- 0L
  dplyr::select(d, -chave_voucher)
}

# Candidatos a voucher, dos mesmos registros que formam a evidência de cada regra:
#  CTFB-01: registros do nome ausente do CTFB (categoria ausente_ctfb), preferindo os dentro da jurisdição brasileira;
#  CTFB-02/03: registros validados da etapa 6.4 (terra, sem erro típico nem outlier, nome válido ou sinônimo) na UF.
candidatos_voucher <- function(con, registros, universo, snapshot_db = NULL, instituicoes = NULL) {
  cat_sql <- "NULL::VARCHAR"; tipo_sql <- "NULL::VARCHAR"
  if (!is.null(snapshot_db) && file.exists(snapshot_db)) {
    DBI::dbExecute(con, sprintf("ATTACH '%s' AS snapv (READ_ONLY)", snapshot_db))
    # typeStatus (material-tipo), quando o snapshot o guarda
    cols_o <- DBI::dbGetQuery(con, "SELECT * FROM snapv.occurrence LIMIT 0")
    tipo_o <- if ("typeStatus" %in% names(cols_o)) "any_value(o.\"typeStatus\")" else "NULL::VARCHAR"
    DBI::dbExecute(con, sprintf("
      CREATE TEMP TABLE catv AS SELECT o.\"occurrenceID\", any_value(o.\"catalogNumber\") AS \"catalogNumber\",
             %s AS \"typeStatus\"
      FROM snapv.occurrence o SEMI JOIN read_parquet('%s') r ON r.\"occurrenceID\" = o.\"occurrenceID\"
        AND r.categoria_taxonomica IN ('ausente_ctfb', 'valido', 'sinonimo') GROUP BY 1", tipo_o, registros))
    cat_sql <- "c.\"catalogNumber\""; tipo_sql <- "c.\"typeStatus\""
  }
  junta_cat <- if (cat_sql == "NULL::VARCHAR") "" else "LEFT JOIN catv c ON c.\"occurrenceID\" = r.\"occurrenceID\""
  cols_r <- DBI::dbGetQuery(con, sprintf("SELECT * FROM read_parquet('%s') LIMIT 0", registros))
  tem <- function(x) x %in% names(cols_r)
  dentro_sql <- if (tem("fora_jurisdicao")) "NOT coalesce(r.fora_jurisdicao, false)" else "true"
  # instituição pela tabela de instituições (R/instituicoes.R); r.instituicao é outra coisa (coordenada na sede)
  inst_sql <- if (!is.null(instituicoes)) "i.instituicao" else "NULL::VARCHAR"
  junta_inst <- if (!is.null(instituicoes)) sprintf("LEFT JOIN read_parquet('%s') i ON i.colecao = r.colecao", instituicoes) else ""
  nomes <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    SELECT 'N|' || trim(u.genus) || ' ' || lower(trim(u.\"specificEpithet\")) AS chave_voucher,
           r.\"occurrenceID\", r.colecao, %s AS instituicao, u.\"institutionCode\", u.\"collectionCode\",
           %s AS \"catalogNumber\", %s AS \"typeStatus\", r.uf, %s AS dentro
    FROM read_parquet('%s') r JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao) %s %s
    WHERE r.categoria_taxonomica = 'ausente_ctfb' AND u.genus IS NOT NULL AND u.\"specificEpithet\" IS NOT NULL",
    inst_sql, cat_sql, tipo_sql, dentro_sql, registros, universo, junta_cat, junta_inst)))
  # UF (CTFB-02/03; terra e, desde 05/12/2026, mar pela UF costeira), bacia (CTFB-08) e hábitat marinho (CTFB-09):
  # os mesmos registros validados das etapas 6.4, 6.8 e 6.9 (sql_registros_validados)
  junta_cat_v <- if (cat_sql == "NULL::VARCHAR") "" else "LEFT JOIN catv c ON c.\"occurrenceID\" = r.\"occurrenceID\""
  junta_inst_v <- if (!is.null(instituicoes)) sprintf("LEFT JOIN read_parquet('%s') i ON i.colecao = r.colecao", instituicoes) else ""
  val <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    WITH r AS (%s)
    SELECT unnest(list_concat(['U|' || r.taxonid || '|' || r.uf],
                              CASE WHEN r.ambiente = 'terra' AND r.cd_mesorh IS NOT NULL THEN ['B|' || r.taxonid || '|' || r.cd_mesorh] ELSE [] END,
                              CASE WHEN r.ambiente = 'marinho' AND r.mar_aberto THEN ['H|' || r.taxonid] ELSE [] END,
                              CASE WHEN r.ambiente = 'marinho' AND r.ecorregiao_marinha IS NOT NULL
                                   THEN ['D|' || r.taxonid || '|' || r.ecorregiao_marinha] ELSE [] END)) AS chave_voucher,
           r.\"occurrenceID\", r.colecao, %s AS instituicao, u.\"institutionCode\", u.\"collectionCode\",
           %s AS \"catalogNumber\", %s AS \"typeStatus\", r.uf, true AS dentro
    FROM r JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao) %s %s",
    sql_registros_validados(registros), inst_sql, cat_sql, tipo_sql, universo, junta_cat_v, junta_inst_v)))
  txt <- c("chave_voucher", "occurrenceID", "colecao", "instituicao", "institutionCode", "collectionCode", "catalogNumber", "typeStatus", "uf")
  com_tipo <- function(x) { for (c in intersect(txt, names(x))) x[[c]] <- as.character(x[[c]]); x$dentro <- as.logical(x$dentro); x }
  dplyr::bind_rows(com_tipo(nomes), com_tipo(val))
}

# Links dos vouchers no GBIF: o registro exato quando a conferência no GBIF o encontrou (gbif_voucher_ids);
# senão, a busca no GBIF pelo conjunto de dados da coleção e o catalogNumber (ou occurrenceID).
links_vouchers <- function(recs, chaves = chaves_gbif()) {
  if (!nrow(recs) || !"voucher_occurrenceIDs" %in% names(recs)) { recs$vouchers_gbif <- rep(NA_character_, nrow(recs)); return(recs) }
  if (!"gbif_voucher_ids" %in% names(recs)) recs$gbif_voucher_ids <- NA_character_
  sp <- function(x) strsplit(dplyr::coalesce(as.character(x), ""), SEP_VOUCHER, fixed = TRUE)
  occ <- sp(recs$voucher_occurrenceIDs); cat <- sp(recs$voucher_catalogos); col <- sp(recs$voucher_colecoes)
  ids <- sp(recs$gbif_voucher_ids)
  enc <- function(x) utils::URLencode(x, reserved = TRUE)
  recs$vouchers_gbif <- vapply(seq_len(nrow(recs)), function(i) {
    if (is.na(recs$voucher_occurrenceIDs[i]) || !nzchar(recs$voucher_occurrenceIDs[i])) return(NA_character_)
    k <- length(occ[[i]])
    l <- vapply(seq_len(k), function(j) {
      id <- if (length(ids[[i]]) >= j) ids[[i]][j] else ""
      if (!is.na(id) && nzchar(id)) return(paste0("https://www.gbif.org/occurrence/", id))
      ds <- chaves$gbif_key[match(if (length(col[[i]]) >= j) col[[i]][j] else NA, chaves$tag)]
      cn <- if (length(cat[[i]]) >= j) cat[[i]][j] else ""
      q <- if (nzchar(cn)) paste0("catalog_number=", enc(cn)) else paste0("occurrence_id=", enc(occ[[i]][j]))
      paste0("https://www.gbif.org/occurrence/search?", if (!is.na(ds)) paste0("dataset_key=", ds, "&") else "", q)
    }, "")
    paste(l, collapse = SEP_VOUCHER)
  }, "")
  recs
}

# Leitura dos resultados da análise -> regras_ctfb()
# bacias, habitat, tipos: saídas das etapas 6.8, 6.9 e 6.10 (listas com $tabela), opcionais
recs_ctfb <- function(registros, universo, nomes_ausentes, distribuicao, ctfb_db = NULL, instituicoes = NULL,
                      cobertura_arq = file.path(OUT, "tabelas", "cobertura_especies_ctfb.csv"), snapshot_db = NULL,
                      bacias = NULL, habitat = NULL, tipos = NULL, dominio = NULL) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  gen <- DBI::dbGetQuery(con, sprintf("SELECT trim(genus) AS genero, any_value(class) AS classe, any_value(\"order\") AS ordem,
                                       mode(family) AS familia
                                       FROM read_parquet('%s') WHERE genus IS NOT NULL GROUP BY 1", universo))
  cols_nome <- DBI::dbGetQuery(con, sprintf("
    SELECT trim(u.genus) || ' ' || lower(trim(u.\"specificEpithet\")) AS nome, string_agg(DISTINCT r.colecao, '; ') AS colecoes
    FROM read_parquet('%s') r JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao)
    WHERE r.categoria_taxonomica = 'ausente_ctfb' GROUP BY 1", registros, universo))
  aus <- readr::read_csv(nomes_ausentes, show_col_types = FALSE) |>
    dplyr::left_join(gen, by = "genero") |> dplyr::left_join(cols_nome, by = "nome")
  cols_uf <- DBI::dbGetQuery(con, sprintf("
    SELECT CAST(taxonid_ctfb AS VARCHAR) AS taxonid, uf, string_agg(DISTINCT colecao, '; ') AS colecoes
    FROM read_parquet('%s') WHERE uf IS NOT NULL AND taxonid_ctfb IS NOT NULL GROUP BY 1, 2", registros))
  dist <- dplyr::left_join(distribuicao$tabela, cols_uf, by = c("taxonid", "uf"))
  inst_sql <- if (!is.null(instituicoes)) sprintf("read_parquet('%s')", instituicoes) else
    "(SELECT NULL::VARCHAR AS colecao, NULL::VARCHAR AS instituicao WHERE false)"
  # CTFB-04: sinônimo usado por coleções de >= 2 instituições
  sin <- tibble::as_tibble(DBI::dbGetQuery(con, sprintf("
    SELECT CAST(r.taxonid_ctfb AS VARCHAR) AS taxonid, any_value(r.nome_validado) AS taxon, any_value(r.classe) AS classe,
           any_value(r.ordem) AS ordem, count(*) AS n_registros, count(DISTINCT r.colecao) AS n_colecoes,
           count(DISTINCT coalesce(i.instituicao, 'RECURSO:' || r.colecao)) AS n_instituicoes,
           string_agg(DISTINCT r.colecao, '; ') AS colecoes,
           bool_or(r.categoria_taxonomica = 'valido') AS algum_valido
    FROM read_parquet('%s') r LEFT JOIN %s i ON i.colecao = r.colecao
    WHERE r.categoria_taxonomica IN ('sinonimo', 'valido')
    GROUP BY 1 HAVING count(DISTINCT coalesce(i.instituicao, 'RECURSO:' || r.colecao)) FILTER (WHERE r.categoria_taxonomica = 'sinonimo') >= 2",
    registros, inst_sql)))
  cob <- if (file.exists(cobertura_arq)) readr::read_csv(cobertura_arq, show_col_types = FALSE, col_types = readr::cols(taxonid = "c"))
  # família: do CTFB pelo taxonid quando houver; senão do universo pelo gênero
  h <- hierarquia_ctfb(ctfb_db)
  fam <- function(d) {
    if (is.null(d)) return(d)
    d$genero_tmp <- sub(" .*", "", d[[intersect(c("taxon", "especie", "nome"), names(d))[1]]])
    for (v in c("classe", "ordem")) if (!v %in% names(d)) d[[v]] <- NA_character_
    if (!is.null(h) && "taxonid" %in% names(d) && "family" %in% names(h)) {
      d <- dplyr::left_join(d, dplyr::select(h, taxonid, familia_ctfb = family,
                                             dplyr::any_of(c(classe_ctfb = "class", ordem_ctfb = "order"))), by = "taxonid")
      # espécies sem UF no CTFB (CTFB-03) chegam sem classe e ordem: completa pelo CTFB, para rotear ao coordenador
      if ("classe_ctfb" %in% names(d)) d$classe <- dplyr::coalesce(d$classe, d$classe_ctfb)
      if ("ordem_ctfb" %in% names(d)) d$ordem <- dplyr::coalesce(d$ordem, d$ordem_ctfb)
      d <- dplyr::select(d, -dplyr::any_of(c("classe_ctfb", "ordem_ctfb")))
    } else d$familia_ctfb <- NA_character_
    d <- dplyr::left_join(d, dplyr::select(gen, genero_tmp = genero, familia_univ = familia), by = "genero_tmp")
    d$familia <- dplyr::coalesce(d$familia_ctfb, if ("familia" %in% names(d)) d$familia else NA_character_, d$familia_univ)
    dplyr::select(d, -genero_tmp, -familia_ctfb, -familia_univ)
  }
  tab <- function(x) if (!is.null(x) && !is.null(x$tabela) && nrow(x$tabela)) x$tabela else NULL
  tip <- tab(tipos)
  dom <- tab(dominio)
  d <- regras_ctfb(aus, fam(dist), fam(sin), fam(cob), bac = tab(bacias), hab = tab(habitat), tip = if (!is.null(tip)) fam(tip),
                   dom = if (!is.null(dom)) fam(dom))
  # vouchers por condição (CTFB-01/02/03/08/09; até MAX_VOUCHERS, de instituições diferentes quando possível);
  # CTFB-10: os próprios espécimes-tipo
  v <- candidatos_voucher(con, registros, universo, snapshot_db, instituicoes)
  if (!is.null(tip)) v <- dplyr::bind_rows(v, tibble::tibble(chave_voucher = paste0("T|", tip$taxonid), occurrenceID = tip$occurrenceID,
                                                             colecao = tip$colecao, instituicao = tip$instituicao,
                                                             institutionCode = tip$institutionCode, collectionCode = tip$collectionCode,
                                                             catalogNumber = tip$catalogNumber, typeStatus = tip$typeStatus,
                                                             uf = tip$uf, dentro = TRUE))
  anexar_vouchers(d, v)
}

# ===========================================================================
# Roteamento por táxon (coordenadores do CTFB podem ser de classe, ordem, superfamília, família ou gênero)
# ===========================================================================

# Tabela opcional dados/sistema/hierarquia_extra.csv (taxon, superior): liga famílias a superfamílias
# e grupos informais (ex.: Coccinellidae -> Coccinelloidea; Araneae -> Arachnida).
hierarquia_tokens <- function(d, extra = ler_csv_sis("hierarquia_extra.csv")) {
  cols <- intersect(c("classe", "ordem", "familia", "genero"), names(d))
  if (!nrow(d)) return(character())
  tok <- lapply(seq_len(nrow(d)), function(i) {
    t <- unique(stats::na.omit(trimws(unlist(d[i, cols, drop = TRUE]))))
    t <- t[nzchar(t)]
    if (!is.null(extra) && nrow(extra)) {
      repeat {                                    # sobe a hierarquia extra até não haver novidade
        novo <- setdiff(extra$superior[extra$taxon %in% t], t)
        if (!length(novo)) break
        t <- c(t, novo)
      }
    }
    t
  })
  vapply(tok, function(t) paste0(";", paste(t, collapse = ";"), ";"), "")
}

taxa_lista <- function(x) {
  t <- trimws(unlist(strsplit(dplyr::coalesce(x, ""), "[,;]")))
  unique(t[nzchar(t)])
}

# TRUE para cada linha cuja hierarquia contém algum dos táxons do coordenador
casa_taxa <- function(hier, taxa) {
  if (!length(taxa)) return(rep(FALSE, length(hier)))
  Reduce(`|`, lapply(taxa, function(t) grepl(paste0(";", t, ";"), hier, fixed = TRUE)))
}

# CTFB-07: discordâncias registradas pelos curadores (respostas "nao_adotada" a COL-01..04)
# A coleção que discordou aparece pelo nome (decisão 7 do Walter, 01/12/2026).
recs_discordancias <- function(col, resp, nomes_colecao = NULL) {
  if (is.null(resp) || !nrow(resp) || is.null(col) || !nrow(col)) return(NULL)
  resp <- resp |> dplyr::arrange(data_resposta) |> dplyr::group_by(chave) |> dplyr::slice_tail(n = 1) |> dplyr::ungroup()
  x <- dplyr::inner_join(dplyr::filter(resp, resposta == "nao_adotada") |> dplyr::select(chave, justificativa),
                         dplyr::filter(col, codigo %in% c("COL-01", "COL-02", "COL-03", "COL-04")), by = "chave")
  if (!nrow(x)) return(NULL)
  nome_col <- if (!is.null(nomes_colecao)) nomes_colecao[x$destino] else NULL
  x$colecao_nome <- dplyr::coalesce(unname(nome_col), x$destino)
  dplyr::transmute(x, chave = chave_rec("CTFB-07", chave), codigo = "CTFB-07", taxon = dplyr::coalesce(nome_ctfb, nome_publicado),
                   classe, ordem, familia = if ("familia" %in% names(x)) familia else NA_character_,
                   genero = sub(" .*", "", dplyr::coalesce(nome_ctfb, nome_publicado)), uf = NA_character_,
                   colecoes = colecao_nome, n_registros = 1,
                   detalhe = paste0(colecao_nome, " não adotou a sugestão (", nome_publicado, " -> ",
                                    dplyr::coalesce(nome_ctfb, "?"), "). Justificativa: ",
                                    dplyr::coalesce(justificativa, "não informada")),
                   confianca_base = "informativa", evidencia = "", destino = "ctfb", tipo_destino = "ctfb")
}

# ===========================================================================
# 10.3 Conferência no GBIF
# ===========================================================================

# Confiança final: base + conferência no GBIF (recomendacoes.md, "Níveis de confiança")
# e atualidade do registro (ainda publicado? o nome já mudou?).
# arquitetura.md: 10.3 Conferência no GBIF
aplicar_gbif <- function(recs, gbif) {
  cols <- c("gbif_consultado", "gbif_publicado", "gbif_id", "gbif_issues", "gbif_nome_publicado",
            "gbif_outros_conjuntos", "gbif_outros_registros", "gbif_backbone", "gbif_voucher_ids")
  recs <- recs[, setdiff(names(recs), cols), drop = FALSE]
  if (!is.null(gbif) && nrow(gbif)) recs <- dplyr::left_join(recs, gbif, by = "chave")
  for (v in cols) if (!v %in% names(recs)) recs[[v]] <- NA
  lg <- function(x) as.logical(x) %in% TRUE
  recs$gbif_conferido <- lg(recs$gbif_consultado)
  iss <- dplyr::coalesce(as.character(recs$gbif_issues), "")
  outros <- dplyr::coalesce(suppressWarnings(as.numeric(recs$gbif_outros_conjuntos)), 0)
  recs$confianca <- dplyr::case_when(
    recs$codigo == "COL-03" & grepl("TAXON_MATCH_FUZZY", iss) ~ "alta",
    recs$codigo == "COL-05" ~ "alta",
    recs$codigo == "COL-06" & grepl("ZERO_COORDINATE|PRESUMED_|COORDINATE_INVALID|COORDINATE_OUT_OF_RANGE", iss) ~ "alta",
    recs$codigo %in% c("COL-04", "COL-07") & outros > 0 ~ "media",
    recs$codigo == "COL-11" & outros > 0 ~ "media",
    recs$codigo %in% c("CTFB-01", "CTFB-02") & outros > 0 ~ "alta",
    recs$codigo == "CTFB-03" & recs$confianca_base == "media" & outros > 0 ~ "alta",
    recs$codigo %in% c("CTFB-08", "CTFB-11") & outros > 0 ~ "alta",
    TRUE ~ recs$confianca_base)
  pub <- as.logical(recs$gbif_publicado)
  nome_mudou <- recs$codigo %in% c("COL-01", "COL-02", "COL-03", "COL-04") & lg(recs$gbif_publicado) &
    !is.na(recs$gbif_nome_publicado) & !is.na(recs$nome_publicado) &
    trimws(recs$gbif_nome_publicado) != trimws(recs$nome_publicado)
  recs$atualidade <- dplyr::case_when(
    recs$gbif_conferido & pub %in% FALSE ~ "registro não encontrado no GBIF (pode ter sido removido ou já corrigido)",
    nome_mudou ~ paste0("o GBIF já mostra outro nome (", recs$gbif_nome_publicado, "); a sugestão pode já ter sido considerada"),
    recs$gbif_conferido ~ "conferido no GBIF",
    TRUE ~ NA_character_)
  recs
}

# Subconjunto que vai à conferência no GBIF: só o que pode chegar a algum destinatário do piloto
# geometrias: parquet (unidade, wkt) de geometrias_gbif(); a conferência de UF pela costa (evidência só marinha) e de
# bacia (CTFB-08) usa a geometria, porque o GBIF não indexa bacias e o GADM (UF) é só terra.
recs_para_gbif <- function(col, ctfb, saida = file.path(INT, "recs_para_gbif.parquet"),
                           dest = ler_csv_sis("destinatarios.csv"), ipts_cand = "dados/ipts_candidatos.csv",
                           geometrias = NULL) {
  alvo_col <- unique(stats::na.omit(dest$tag_ipt[dest$papel %in% c("curador", "tecnico_copia")]))
  taxa <- taxa_lista(dest$taxa[dest$papel == "coordenador_ctfb"])
  chaves <- chaves_gbif(dest, ipts_cand)
  a <- col |> dplyr::filter(destino %in% alvo_col, codigo %in% c("COL-01", "COL-03", "COL-04", "COL-05", "COL-06", "COL-07", "COL-08", "COL-11")) |>
    dplyr::left_join(chaves, by = c("destino" = "tag")) |>
    dplyr::transmute(chave, codigo, gbif_key, occurrenceID, catalogNumber, taxon = dplyr::coalesce(nome_ctfb, nome_publicado), uf,
                     gbif_keys_evidencia = gbif_key)
  b <- ctfb |> dplyr::filter(codigo %in% c("CTFB-01", "CTFB-02", "CTFB-03", "CTFB-08", "CTFB-09", "CTFB-10", "CTFB-11"), confianca_base != "baixa")
  b <- b[casa_taxa(hierarquia_tokens(b), taxa) | colecoes_tem(b$colecoes, alvo_col), , drop = FALSE]
  # chaves GBIF das coleções que já são evidência (para contar só conjuntos independentes)
  b$gbif_keys_evidencia <- vapply(strsplit(dplyr::coalesce(b$colecoes, ""), "; "), function(t)
    paste(stats::na.omit(chaves$gbif_key[match(t, chaves$tag)]), collapse = ";"), "")
  # vouchers: conjunto de dados (datasetKey) de cada um, para achar o registro exato no GBIF
  for (v in c("voucher_occurrenceIDs", "voucher_catalogos", "voucher_colecoes")) if (!v %in% names(b)) b[[v]] <- NA_character_
  b$voucher_gbif_keys <- vapply(strsplit(dplyr::coalesce(b$voucher_colecoes, ""), SEP_VOUCHER, fixed = TRUE), function(t)
    paste(dplyr::coalesce(chaves$gbif_key[match(t, chaves$tag)], ""), collapse = SEP_VOUCHER), "")
  for (v in c("cd_mesorh", "n_registros_mar", "ecorregiao_marinha")) if (!v %in% names(b)) b[[v]] <- NA
  so_mar <- dplyr::coalesce(as.numeric(b$n_registros_mar), 0) > 0 &
    dplyr::coalesce(as.numeric(b$n_registros_mar), 0) >= dplyr::coalesce(as.numeric(b$n_registros), 1)
  unidade <- dplyr::case_when(b$codigo == "CTFB-08" ~ paste0("BACIA|", b$cd_mesorh),
                              b$codigo == "CTFB-11" ~ paste0("MEOW|", b$ecorregiao_marinha),
                              b$codigo %in% c("CTFB-02", "CTFB-03") & so_mar ~ paste0("MAR|", b$uf),
                              TRUE ~ NA_character_)
  geo <- if (!is.null(geometrias) && file.exists(geometrias)) tibble::as_tibble(arrow::read_parquet(geometrias)) else NULL
  b$gbif_wkt <- if (!is.null(geo)) geo$wkt[match(unidade, geo$unidade)] else NA_character_
  b <- dplyr::transmute(b, chave, codigo, gbif_key = NA_character_, occurrenceID = NA_character_, catalogNumber = NA_character_,
                        taxon, uf, gbif_keys_evidencia, voucher_occurrenceIDs, voucher_catalogos, voucher_gbif_keys, gbif_wkt)
  x <- dplyr::bind_rows(a, b)
  dir.create(dirname(saida), showWarnings = FALSE, recursive = TRUE)
  arrow::write_parquet(x, saida)
  saida
}
# Recurso IPT (tag) -> datasetKey do GBIF, de destinatarios.csv e dos IPTs candidatos
chaves_gbif <- function(dest = ler_csv_sis("destinatarios.csv"), ipts_cand = "dados/ipts_candidatos.csv") {
  chaves <- if (!is.null(dest) && all(c("tag_ipt", "gbif_key") %in% names(dest)))
    dplyr::distinct(dplyr::filter(dest, !is.na(tag_ipt), !is.na(gbif_key)), tag = tag_ipt, gbif_key) else
    tibble::tibble(tag = character(), gbif_key = character())
  chaves$gbif_key <- as.character(chaves$gbif_key)
  if (file.exists(ipts_cand)) {
    cand <- readr::read_csv(ipts_cand, show_col_types = FALSE, col_types = readr::cols(.default = "c"))
    if (all(c("tag", "gbif_key") %in% names(cand)))
      chaves <- dplyr::distinct(dplyr::bind_rows(chaves, dplyr::filter(dplyr::select(cand, tag, gbif_key), !is.na(gbif_key))), tag, .keep_all = TRUE)
  }
  chaves
}
colecoes_tem <- function(colecoes, alvo) vapply(strsplit(dplyr::coalesce(colecoes, ""), "; "), function(t) any(t %in% alvo), TRUE)

ler_gbif <- function(arq) if (file.exists(arq)) tibble::as_tibble(arrow::read_parquet(arq)) else NULL

# ===========================================================================
# 10.4 Estado e respostas
# ===========================================================================

# Estado em relação à rodada anterior, com um "livro" cumulativo em dados/sistema/historico/recs_AAAA-MM.rds.
# Itens resolvidos ficam no livro por 12 meses, para que um destinatário trimestral ou semestral
# também veja o que se resolveu desde o último relatório dele.
# arquitetura.md: 10.4 Estado e respostas
aplicar_historico <- function(recs, data_rodada = Sys.Date(), dir_h = file.path(sis_dir(), "historico"),
                              guardar = TRUE, meses_resolvidas = 12) {
  data_rodada <- as.Date(data_rodada)
  dir.create(dir_h, showWarnings = FALSE, recursive = TRUE)
  ant_arq <- sort(list.files(dir_h, pattern = "^recs_\\d{4}-\\d{2}\\.rds$", full.names = TRUE))
  ant_arq <- ant_arq[basename(ant_arq) < sprintf("recs_%s.rds", format(data_rodada, "%Y-%m"))]
  recs$primeira_vez <- as.character(data_rodada)
  recs$resolvida_em <- NA_character_
  recs$estado <- "nova"
  if (length(ant_arq)) {
    ant <- readRDS(utils::tail(ant_arq, 1))
    aberto_ant <- ant[ant$estado != "resolvida", ]
    m <- match(recs$chave, aberto_ant$chave)
    recs$estado[!is.na(m)] <- "persistente"
    recs$primeira_vez[!is.na(m)] <- aberto_ant$primeira_vez[m[!is.na(m)]]
    # resolvidas agora: estavam abertas e sumiram
    res <- aberto_ant[!(aberto_ant$chave %in% recs$chave), ]
    if (nrow(res)) { res$estado <- "resolvida"; res$resolvida_em <- as.character(data_rodada) }
    # resolvidas antes: ficam no livro por `meses_resolvidas`, se não reapareceram
    lim <- seq(data_rodada, by = sprintf("-%d months", meses_resolvidas), length.out = 2)[2]
    velhas <- ant[ant$estado == "resolvida" & !(ant$chave %in% recs$chave) & as.Date(ant$resolvida_em) >= lim, ]
    recs <- dplyr::bind_rows(recs, res, velhas)
  }
  # nova rodada no mesmo mês (reprocessamento): mantém a data da primeira vez já gravada
  atual <- file.path(dir_h, sprintf("recs_%s.rds", format(data_rodada, "%Y-%m")))
  if (file.exists(atual)) {
    a <- readRDS(atual)
    m <- match(recs$chave, a$chave)
    so_agora <- !is.na(m) & recs$estado == "nova"
    recs$primeira_vez[so_agora] <- a$primeira_vez[m[so_agora]]
    agora_res <- !is.na(m) & recs$estado == "resolvida" & a$estado[m] %in% "resolvida"
    recs$resolvida_em[agora_res] <- a$resolvida_em[m[agora_res]]
  }
  if (guardar) saveRDS(recs, file.path(dir_h, sprintf("recs_%s.rds", format(data_rodada, "%Y-%m"))))
  recs
}

# Respostas opcionais (dados/sistema/respostas.csv). "nao_adotada" encerra o item até a evidência mudar;
# "ja_corrigida_base_interna" também sai das pendências. Sem resposta = "sem resposta", nunca "atrasado".
aplicar_respostas <- function(recs, resp) {
  recs$resposta <- NA_character_; recs$justificativa <- NA_character_
  if (is.null(resp) || !nrow(resp)) return(recs)
  resp <- resp |> dplyr::arrange(data_resposta) |> dplyr::group_by(chave) |> dplyr::slice_tail(n = 1) |> dplyr::ungroup()
  m <- match(recs$chave, resp$chave)
  tem <- !is.na(m)
  recs$resposta[tem] <- resp$resposta[m[tem]]
  recs$justificativa[tem] <- resp$justificativa[m[tem]]
  ev_resp <- dplyr::coalesce(resp$evidencia[m], "")
  ev_rec <- dplyr::coalesce(as.character(recs$evidencia), "")
  aberto <- recs$estado != "resolvida"
  encerra <- tem & aberto & recs$resposta %in% c("nao_adotada", "ja_corrigida_base_interna")
  reaberto <- encerra & recs$resposta %in% "nao_adotada" & ev_resp != "" & ev_resp != ev_rec
  recs$estado[encerra & !reaberto] <- recs$resposta[encerra & !reaberto]
  recs$estado[reaberto] <- "reaberta"
  recs
}

# Estado visto por um destinatário: o que mudou desde o último relatório DELE (periodicidade própria).
estado_destinatario <- function(r, ultimo = NA) {
  ultimo <- suppressWarnings(as.Date(ultimo))
  if (is.na(ultimo)) {
    r <- r[r$estado != "resolvida", , drop = FALSE]      # primeiro relatório: só o que está em aberto
    r$estado_dest <- ifelse(r$estado %in% c("persistente", "reaberta"), "nova", r$estado)
    return(r)
  }
  pv <- as.Date(r$primeira_vez); re <- suppressWarnings(as.Date(r$resolvida_em))
  r <- r[!(r$estado == "resolvida" & !(re > ultimo)), , drop = FALSE]
  pv <- as.Date(r$primeira_vez)
  r$estado_dest <- dplyr::case_when(
    r$estado == "resolvida" ~ "resolvida",
    r$estado == "reaberta" ~ "reaberta",
    r$estado %in% c("nova", "persistente") & pv > ultimo ~ "nova",
    r$estado %in% c("nova", "persistente") ~ "persistente",
    TRUE ~ r$estado)
  r
}

# ===========================================================================
# 10.5 Periodicidade por destinatário
# ===========================================================================

MESES_PERIODO <- c(mensal = 1, trimestral = 3, semestral = 6, anual = 12)
# arquitetura.md: 10.5 Periodicidade por destinatário
# "a_definir" vale como mensal até o destinatário escolher; "nunca" não recebe.
destinatarios_devidos <- function(dest, data_rodada = Sys.Date()) {
  data_rodada <- as.Date(data_rodada)
  ult <- suppressWarnings(as.Date(dest$ultimo_relatorio))
  meses <- (as.numeric(format(data_rodada, "%Y")) - as.numeric(format(ult, "%Y"))) * 12 +
    as.numeric(format(data_rodada, "%m")) - as.numeric(format(ult, "%m"))
  per <- dplyr::coalesce(dest$periodicidade, "a_definir")
  per[per == "a_definir"] <- "mensal"
  dest$devido <- dplyr::case_when(
    per == "nunca" ~ FALSE,
    is.na(ult) ~ TRUE,                                   # primeiro relatório
    per %in% names(MESES_PERIODO) ~ meses >= unname(MESES_PERIODO[per]),
    TRUE ~ FALSE)
  dest
}

# ===========================================================================
# Junta tudo
# ===========================================================================

recomendacoes_rodada <- function(col, ctfb, gbif, data_rodada = Sys.Date(), resp = ler_csv_sis("respostas.csv"),
                                 dest = ler_csv_sis("destinatarios.csv"), dir_h = file.path(sis_dir(), "historico"),
                                 resumo_csv = file.path(OUT, "tabelas", "recomendacoes_resumo.csv")) {
  nomes_colecao <- if (!is.null(dest)) { d <- dplyr::distinct(dplyr::filter(dest, !is.na(tag_ipt)), tag_ipt, .keep_all = TRUE)
                                         stats::setNames(d$colecao, d$tag_ipt) }
  recs <- dplyr::bind_rows(col, ctfb, recs_discordancias(col, resp, nomes_colecao))
  recs <- aplicar_gbif(recs, gbif)
  recs <- links_vouchers(recs, chaves_gbif(dest))
  recs <- aplicar_historico(recs, data_rodada, dir_h)
  recs <- aplicar_respostas(recs, resp)
  if (!is.null(resumo_csv)) {
    dir.create(dirname(resumo_csv), showWarnings = FALSE, recursive = TRUE)
    readr::write_csv(dplyr::count(recs, tipo_destino, codigo, estado, confianca), resumo_csv)
  }
  recs
}

# ===========================================================================
# 10.6 Saídas por destinatário
# ===========================================================================

ROTULO <- c(
  "COL-01" = "Nome válido do CTFB", "COL-02" = "Nome ambíguo", "COL-03" = "Grafia do nome",
  "COL-04" = "Nome ausente do CTFB", "COL-05" = "País x coordenada", "COL-06" = "Georreferência",
  "COL-07" = "UF fora do CTFB", "COL-08" = "Coordenadas verbatim", "COL-09" = "Darwin Core",
  "COL-10" = "Publicação no IPT", "COL-11" = "Outlier da espécie", "CTFB-01" = "Inclusão de espécie", "CTFB-02" = "Ampliação de UF",
  "CTFB-03" = "Distribuição ausente", "CTFB-04" = "Sinonímia pouco adotada", "CTFB-05" = "Lacunas de acervo",
  "CTFB-07" = "Discordâncias de curadores", "CTFB-08" = "Bacia hidrográfica", "CTFB-09" = "Hábitat marinho",
  "CTFB-10" = "Material-tipo publicado", "CTFB-11" = "Domínio biogeográfico marinho")

# Agrupa as linhas de destinatarios.csv em pessoas-papel: cada pessoa recebe um conjunto de saídas
# como curador(a) e outro como coordenador(a) do CTFB (ids <pessoa>_curador e <pessoa>_ctfb).
pessoas_papel <- function(dest) {
  dest <- dplyr::filter(dest, (papel == "curador" & !is.na(tag_ipt)) | (papel == "coordenador_ctfb" & !is.na(taxa)))
  dest$id <- paste(slug(dest$nome), ifelse(dest$papel == "curador", "curador", "ctfb"), sep = "_")
  split(dest, dest$id)
}

# Recomendações que cabem a uma pessoa-papel
# arquitetura.md: 10.6 Saídas por destinatário
recs_do_destinatario <- function(recs, p, extra = ler_csv_sis("hierarquia_extra.csv")) {
  fora <- c("nao_adotada", "ja_corrigida_base_interna")
  if (p$papel[1] == "curador") {
    r <- dplyr::filter(recs, tipo_destino == "colecao", destino %in% p$tag_ipt)
  } else {
    r <- dplyr::filter(recs, tipo_destino == "ctfb")
    r <- r[casa_taxa(hierarquia_tokens(r, extra), taxa_lista(p$taxa)), , drop = FALSE]
  }
  r <- r[!(r$estado %in% fora), , drop = FALSE]
  estado_destinatario(r, p$ultimo_relatorio[1])
}

# Números para o texto do e-mail (lidos pela thread de rascunhos: resumo.json)
resumo_destinatario <- function(r, p, snapshot_info = list()) {
  ab <- r[r$estado_dest != "resolvida" & !(r$codigo %in% SO_PLANILHA), , drop = FALSE]
  n <- function(cod) sum(ab$codigo == cod)
  top <- ab[ab$confianca == "alta", , drop = FALSE]
  exemplo <- if (nrow(top)) {
    cod <- names(sort(table(top$codigo), decreasing = TRUE))[1]
    sprintf("%d registros com %s", sum(top$codigo == cod), tolower(ROTULO[[cod]]))
  } else NA_character_
  list(id = p$id[1], nome = p$nome[1], email = stats::na.omit(p$email)[1] %||% NA_character_, papel = p$papel[1],
       colecao = paste(unique(stats::na.omit(p$colecao)), collapse = "; "),
       tags_ipt = unique(stats::na.omit(p$tag_ipt)),
       taxa = taxa_lista(p$taxa),
       n_total = nrow(ab), n_alta = sum(ab$confianca == "alta"), n_media = sum(ab$confianca == "media"),
       n_baixa = sum(ab$confianca == "baixa"), n_informativa = sum(ab$confianca == "informativa"),
       n_so_planilha = sum(r$codigo %in% SO_PLANILHA & r$estado_dest != "resolvida"),
       problemas_carga = if ("impede_carga" %in% names(r))
         r$detalhe[r$impede_carga %in% TRUE & r$estado_dest != "resolvida"] else character(0),
       n_novas = sum(r$estado_dest == "nova"), n_persistentes = sum(r$estado_dest == "persistente"),
       n_resolvidas = sum(r$estado_dest == "resolvida"), n_reabertas = sum(r$estado_dest == "reaberta"),
       exemplo_principal = exemplo,
       n_ctfb01 = n("CTFB-01"), n_ctfb02 = n("CTFB-02"), n_ctfb03 = n("CTFB-03"), n_ctfb04 = n("CTFB-04"),
       n_ctfb05 = n("CTFB-05"), n_ctfb07 = n("CTFB-07"),
       n_ctfb08 = n("CTFB-08"), n_ctfb09 = n("CTFB-09"), n_ctfb10 = n("CTFB-10"), n_ctfb11 = n("CTFB-11"),
       n_prioritarias = min(nrow(ab), max_prioritarias()), max_prioritarias = max_prioritarias(),
       n_especies_lacuna = sum(suppressWarnings(as.numeric(ab$n_especies[ab$codigo == "CTFB-05"])), na.rm = TRUE),
       ctfb_versao = snapshot_info$ctfb_versao %||% NA_character_,
       data_snapshot = snapshot_info$data_snapshot %||% NA_character_)
}

COLS_PLANILHA <- c("chave", "codigo", "confianca", "estado_dest", "primeira_vez", "resolvida_em", "occurrenceID", "catalogNumber",
                   "nome_publicado", "nome_ctfb", "taxon", "classe", "ordem", "familia", "uf", "bacia", "cd_mesorh", "ecorregiao_marinha", "dominios_ctfb", "lat", "lon",
                   "n_registros", "n_registros_mar", "n_colecoes", "n_instituicoes", "n_localidades", "n_especies", "colecoes", "vouchers", "vouchers_gbif",
                   "n_especimes_serie", "n_colecoes_serie", "material_tipo", "serie_especimes",
                   "exemplos", "detalhe", "atualidade",
                   "gbif_issues", "gbif_outros_conjuntos", "gbif_outros_registros", "gbif_backbone", "link_gbif",
                   "resposta", "justificativa")

# Limite de itens prioritários por destinatário (decisão do Walter, 02/12/2026: "cap it"). A planilha mantém a lista
# completa nas abas por código; a aba "Prioritárias" e o texto do relatório trazem só as N mais importantes.
# Configurável por REC_MAX_PRIORITARIAS (padrão 300).
max_prioritarias <- function() as.integer(Sys.getenv("REC_MAX_PRIORITARIAS", "300"))

# Ordem: confiança (alta > média > baixa > informativa), depois novidade (nova > reaberta > persistente),
# alternando os códigos dentro de cada nível para que um código numeroso (ex.: COL-01) não ocupe tudo.
priorizar <- function(r, n = max_prioritarias()) {
  r <- r[r$estado_dest != "resolvida" & !(r$codigo %in% SO_PLANILHA), , drop = FALSE]
  if (!nrow(r)) return(r)
  r$.conf <- match(r$confianca, c("alta", "media", "baixa", "informativa"), nomatch = 5)
  r$.est <- match(r$estado_dest, c("nova", "reaberta", "persistente"), nomatch = 4)
  r <- r[order(r$.conf, r$.est, r$codigo, r$chave), , drop = FALSE]
  r$.k <- stats::ave(seq_len(nrow(r)), r$.conf, r$codigo, FUN = seq_along)
  r <- r[order(r$.conf, r$.k, r$codigo), , drop = FALSE]
  r$prioridade <- seq_len(nrow(r))
  utils::head(r[, setdiff(names(r), c(".conf", ".est", ".k")), drop = FALSE], n)
}

planilha_destinatario <- function(r, arq, titulo) {
  wb <- openxlsx::createWorkbook()
  if (!"gbif_id" %in% names(r)) r$gbif_id <- NA_character_
  r$link_gbif <- ifelse(!is.na(r$gbif_id), paste0("https://www.gbif.org/occurrence/", r$gbif_id), NA_character_)
  openxlsx::addWorksheet(wb, "Resumo")
  openxlsx::writeData(wb, "Resumo", data.frame(x = c(titulo,
    "Estas são sugestões, não exigências: a sua opinião taxonômica pode ser diferente, e isso é legítimo.",
    "Se quiser, preencha as colunas 'resposta' (adotada, nao_adotada, ja_corrigida_base_interna, a_verificar) e 'justificativa'. Não responder também está tudo bem.",
    "Itens marcados nao_adotada deixam de ser reenviados, a menos que a evidência mude.")), colNames = FALSE)
  if (nrow(r)) {
    resumo <- r |> dplyr::count(codigo, estado_dest) |>
      tidyr::pivot_wider(names_from = estado_dest, values_from = n, values_fill = 0)
    resumo$recomendacao <- unname(ROTULO[resumo$codigo])
    openxlsx::writeData(wb, "Resumo", dplyr::relocate(resumo, recomendacao, .after = codigo), startRow = 6)
  } else {
    openxlsx::writeData(wb, "Resumo", "Nenhuma recomendação nesta rodada.", startRow = 6)
  }
  pr <- priorizar(r)
  if (nrow(pr) && nrow(pr) < sum(r$estado_dest != "resolvida" & !(r$codigo %in% SO_PLANILHA))) {
    d <- pr[, intersect(c("prioridade", COLS_PLANILHA), names(pr)), drop = FALSE]
    d <- d[, colSums(!is.na(d)) > 0 | names(d) %in% c("resposta", "justificativa"), drop = FALSE]
    names(d)[names(d) == "estado_dest"] <- "estado"
    openxlsx::addWorksheet(wb, "Prioritarias")
    openxlsx::writeData(wb, "Prioritarias", paste0("As ", nrow(d), " sugestões mais importantes desta rodada (lista completa nas abas por código)."))
    openxlsx::writeDataTable(wb, "Prioritarias", as.data.frame(d), startRow = 3, tableStyle = "TableStyleLight9")
    openxlsx::freezePane(wb, "Prioritarias", firstActiveRow = 4)
    openxlsx::setColWidths(wb, "Prioritarias", cols = seq_along(d), widths = "auto")
  }
  for (cod in sort(unique(r$codigo))) {
    aba <- substr(paste(cod, ROTULO[cod]), 1, 31)
    d <- r[r$codigo == cod, intersect(COLS_PLANILHA, names(r)), drop = FALSE]
    d <- d[, colSums(!is.na(d)) > 0 | names(d) %in% c("resposta", "justificativa"), drop = FALSE]
    names(d)[names(d) == "estado_dest"] <- "estado"
    openxlsx::addWorksheet(wb, aba)
    aba <- length(names(wb))  # índice da aba: o nome com acento falha fora de locale UTF-8
    openxlsx::writeDataTable(wb, aba, as.data.frame(d), tableStyle = "TableStyleLight9")
    ic <- match("resposta", names(d))
    if (!is.na(ic) && nrow(d))
      suppressWarnings(openxlsx::dataValidation(wb, aba, cols = ic, rows = 2:(nrow(d) + 1), type = "list",
                               value = '"adotada,nao_adotada,ja_corrigida_base_interna,a_verificar"'))
    openxlsx::freezePane(wb, aba, firstRow = TRUE)
    openxlsx::setColWidths(wb, aba, cols = seq_along(d), widths = "auto")
  }
  # CTFB-01: série completa de espécimes de cada nome novo (uma linha por espécime)
  sl <- serie_longa(if ("estado_dest" %in% names(r)) r[r$estado_dest != "resolvida", , drop = FALSE] else r)
  if (!is.null(sl) && nrow(sl)) {
    openxlsx::addWorksheet(wb, "Serie de especimes")
    openxlsx::writeData(wb, "Serie de especimes",
      "Série de espécimes que sustenta cada nome novo sugerido (CTFB-01), por coleção. O material-tipo, quando a coleção publica typeStatus, aparece na coluna material_tipo.")
    openxlsx::writeDataTable(wb, "Serie de especimes", as.data.frame(sl), startRow = 3, tableStyle = "TableStyleLight9")
    openxlsx::freezePane(wb, "Serie de especimes", firstActiveRow = 4)
    openxlsx::setColWidths(wb, "Serie de especimes", cols = seq_along(sl), widths = "auto")
  }
  openxlsx::saveWorkbook(wb, arq, overwrite = TRUE)
  arq
}

# Versão do CTFB citada nos relatórios: a do {faunabr} (ex.: 1.58), que é a fonte da distribuição e a versão
# publicada do catálogo. O dwcaVersion do ctfb.duckdb guarda uma data antiga do EML (2015) e não serve como versão.
info_ctfb_relatorio <- function(snapshot_info, ctfb_uf = NULL, dir_faunabr = "dados/ctfb/faunabr") {
  si <- snapshot_info
  v <- NA_character_
  if (!is.null(ctfb_uf) && file.exists(ctfb_uf))
    v <- utils::tail(sort(unique(arrow::read_parquet(ctfb_uf, col_select = "versao_ctfb")$versao_ctfb)), 1)
  if (!is.na(v)) {
    si$ctfb_versao <- v
    pasta <- file.path(dir_faunabr, v)
    si$ctfb_pubdate <- if (dir.exists(pasta)) paste("obtida em", format(file.mtime(pasta), "%d/%m/%Y")) else NA_character_
  }
  si
}

# Uma pasta por pessoa-papel devida: planilha .xlsx + relatório HTML + resumo.json (+ dados .rds)
# Nada é enviado: os rascunhos de e-mail são montados a partir destas pastas e revisados pelo Walter.
# arquitetura.md: 10.6 Saídas por destinatário
saidas_destinatarios <- function(recs, snapshot_info, data_rodada = Sys.Date(), dir = file.path(OUT, "destinatarios"),
                                 qmd = "relatorio_destinatario.qmd", dest = ler_csv_sis("destinatarios.csv"),
                                 renderizar = TRUE) {
  data_rodada <- as.Date(data_rodada)
  dest <- destinatarios_devidos(dest, data_rodada)
  copias <- dplyr::filter(dest, papel == "tecnico_copia", !is.na(email))
  pessoas <- pessoas_papel(dplyr::filter(dest, devido))
  raiz <- file.path(dir, format(data_rodada, "%Y-%m")); dir.create(raiz, showWarnings = FALSE, recursive = TRUE)
  manifesto <- list(); arqs <- character(); n_render <- 0
  for (p in pessoas) {
    r <- recs_do_destinatario(recs, p)
    id <- p$id[1]
    pasta <- file.path(raiz, id); dir.create(pasta, showWarnings = FALSE, recursive = TRUE)
    rotulo_dest <- if (p$papel[1] == "curador") paste(unique(p$colecao), collapse = "; ") else
      paste("CTFB:", paste(taxa_lista(p$taxa), collapse = ", "))
    titulo <- sprintf("Recomendações coleções ↔ CTFB, %s, para %s (%s)", format(data_rodada, "%m/%Y"), p$nome[1], rotulo_dest)
    res <- resumo_destinatario(r, p, snapshot_info)
    res$cc <- if (p$papel[1] == "curador") unique(copias$email[copias$tag_ipt %in% p$tag_ipt]) else character()
    xlsx <- planilha_destinatario(r, file.path(pasta, sprintf("recomendacoes_%s.xlsx", id)), titulo)
    rds <- normalizePath(file.path(pasta, "dados.rds"), mustWork = FALSE)
    saveRDS(list(pessoa = p, recs = r, titulo = titulo, data = data_rodada, snapshot = snapshot_info,
                 rotulo = ROTULO, so_planilha = SO_PLANILHA, resumo = res), rds)
    html <- sprintf("relatorio_%s.html", id)
    falha <- NA_character_
    if (renderizar) {
      # Uma falha não derruba os demais: fica registrada no manifesto e no resumo.json, com o fim do log do Quarto
      falha <- tryCatch({
        renderizar_relatorio(qmd, rds, html, file.path(pasta, "quarto.log"), p$nome[1])
        file.rename(html, file.path(pasta, html))
        arqs <- c(arqs, file.path(pasta, html))
        NA_character_
      }, error = function(e) {
        warning(conditionMessage(e), call. = FALSE)
        conditionMessage(e)
      })
      n_render <- n_render + 1
    }
    res$render_ok <- if (renderizar) is.na(falha) else NA
    jsonlite::write_json(res, file.path(pasta, "resumo.json"), auto_unbox = TRUE, pretty = TRUE, na = "null")
    arqs <- c(arqs, xlsx)
    manifesto[[id]] <- tibble::tibble(id = id, nome = p$nome[1], email = res$email, cc = paste(res$cc, collapse = "; "),
                                      papel = p$papel[1], destino = rotulo_dest, n_total = res$n_total, n_alta = res$n_alta,
                                      pasta = normalizePath(pasta, mustWork = FALSE),
                                      sem_email = is.na(res$email),
                                      falhas_render = if (is.na(falha)) "" else gsub("\\s+", " ", falha))
  }
  man <- dplyr::bind_rows(manifesto)
  readr::write_csv(man, file.path(raiz, "destinatarios_da_rodada.csv"), na = "")
  if (n_render > 0 && all(nzchar(man$falhas_render)))
    stop("Falha ao renderizar todos os relatórios da rodada. Primeira falha:\n", man$falhas_render[1])
  c(arqs, file.path(raiz, "destinatarios_da_rodada.csv"))
}

# Renderiza o relatório de uma pessoa com o Quarto. A saída do Quarto vai para `log` (apagado se deu certo);
# se falhar, o erro traz as últimas linhas do log. Locale UTF-8 explícito: na rodada de 06/12/2026 o processo do R
# chegou a usar US-ASCII, e o relatório de um destinatário falhou sem deixar mensagem.
renderizar_relatorio <- function(qmd, rds, html, log, nome) {
  st <- system2("quarto", c("render", qmd, "--quiet", "-P", paste0("dados:", rds), "--output", html),
                stdout = log, stderr = log, env = c("LANG=en_US.UTF-8", "LC_ALL=en_US.UTF-8"))
  if (!identical(as.integer(st), 0L) || !file.exists(html)) {
    fim <- if (file.exists(log)) paste(utils::tail(readLines(log, warn = FALSE), 15), collapse = "\n") else ""
    stop("Falha ao renderizar o relatório de ", nome, " (status ", st, ")", if (nzchar(fim)) paste0(":\n", fim))
  }
  unlink(log)
  invisible(html)
}

# ===========================================================================
# 10.7 Portal dos curadores e coordenadores (portal/, docs/portal.md)
# ===========================================================================

# Exporta a rodada inteira para o portal: uma linha por recomendação (todas as coleções e todos os grupos do
# CTFB, não só os destinatários "devidos"), porque no portal cada pessoa vê o mais recente quando quiser.
# A coluna `hierarquia` (";classe;ordem;família;...;") deixa o portal filtrar pelos táxons de cada coordenador
# com a mesma regra de casa_taxa(). Formato neutro (CSV + JSON), lido pelo Python sem depender do R.
# arquitetura.md: 10.7 Portal
exportar_portal <- function(recs, snapshot_info = list(), data_rodada = Sys.Date(), dir = file.path(OUT, "portal"),
                            extra = ler_csv_sis("hierarquia_extra.csv")) {
  data_rodada <- as.Date(data_rodada)
  pasta <- file.path(dir, format(data_rodada, "%Y-%m")); dir.create(pasta, showWarnings = FALSE, recursive = TRUE)
  r <- recs
  r$hierarquia <- if (nrow(r)) hierarquia_tokens(r, extra) else character()
  if (!"gbif_id" %in% names(r)) r$gbif_id <- NA_character_
  r$link_gbif <- ifelse(!is.na(r$gbif_id), paste0("https://www.gbif.org/occurrence/", r$gbif_id), NA_character_)
  r$rotulo <- unname(ROTULO[r$codigo])
  r$so_planilha <- r$codigo %in% SO_PLANILHA
  atom <- vapply(r, function(x) is.atomic(x) && !is.matrix(x), TRUE)
  r <- r[, atom, drop = FALSE]
  r[] <- lapply(r, function(x) if (inherits(x, "Date")) format(x, "%Y-%m-%d") else x)
  csv <- file.path(pasta, "recomendacoes.csv")
  data.table::fwrite(r, csv, na = "")  # readr::write_csv aborta o R ("recursive gc invocation") com a rodada real (~550 mil linhas)
  meta <- list(rodada = format(data_rodada, "%Y-%m"), data_rodada = format(data_rodada, "%Y-%m-%d"), n_itens = nrow(r),
               ctfb_versao = snapshot_info$ctfb_versao %||% NA_character_,
               data_snapshot = snapshot_info$data_snapshot %||% NA_character_,
               rotulos = as.list(ROTULO), so_planilha = SO_PLANILHA)
  js <- file.path(pasta, "rodada.json")
  jsonlite::write_json(meta, js, auto_unbox = TRUE, pretty = TRUE, na = "null")
  c(csv, js)
}
