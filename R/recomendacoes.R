# arquitetura.md: 10. Sistema de recomendações coleções <-> CTFB (detalhes em recomendacoes.md).
# Transforma os resultados da análise (etapas 3, 4, 6 e 8 de arquitetura.md) em
# recomendações com chave estável, conferidas no GBIF, com estado (nova/persistente/
# resolvida) e resposta opcional do destinatário. As recomendações são sugestões:
# uma resposta "nao_adotada" encerra o item até a evidência mudar.

SIS <- Sys.getenv("SISTEMA_DIR", "dados/sistema")

ler_csv_sis <- function(nome, ...) {
  p <- file.path(SIS, nome)
  if (!file.exists(p)) return(NULL)
  readr::read_csv(p, show_col_types = FALSE, col_types = readr::cols(.default = "c"), ...)
}

# chave estável: código + identificador (registro ou táxon-UF)
chave_rec <- function(codigo, ...) paste(codigo, ..., sep = "|")

# recomendacoes.md: A. Recomendações para as coleções (COL-01 a COL-10)
# arquitetura.md: 10.1 Recomendações para as coleções
recs_colecoes <- function(registros, universo, nomes_ausentes, distribuicao, snapshot_db, conf = NULL, prob_ipt = NULL) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  DBI::dbExecute(con, sprintf("ATTACH '%s' AS snap (READ_ONLY)", snapshot_db))
  # catalogNumber não está no universo: vem do snapshot, pelo occurrenceID (normalmente um URN único)
  DBI::dbExecute(con, sprintf("
    CREATE TEMP TABLE cat AS SELECT o.\"occurrenceID\", any_value(o.\"catalogNumber\") AS \"catalogNumber\"
    FROM snap.occurrence o SEMI JOIN read_parquet('%s') u ON u.\"occurrenceID\" = o.\"occurrenceID\" GROUP BY 1", universo))
  r <- DBI::dbGetQuery(con, sprintf("
    SELECT r.\"occurrenceID\", r.colecao, r.classe, r.ordem, r.categoria_taxonomica, r.nome_validado,
           CAST(r.taxonid_ctfb AS VARCHAR) AS taxonid, r.uf, r.lat, r.lon, r.tem_coord, r.dentro_br, r.toca_br,
           r.fora_brasil, r.erro_tipico, r.zero, r.lat_igual_lon, r.centroide_pais_uf, r.capital, r.instituicao,
           r.centroide_uf_mun, r.invalida, r.inversao, r.outlier_f, r.uf_ctfb_status,
           u.\"scientificName\" AS nome_publicado, c.\"catalogNumber\" AS catalogNumber, u.\"collectionCode\" AS collectionCode,
           u.genus, lower(trim(u.\"specificEpithet\")) AS epiteto, u.coord_origem
    FROM read_parquet('%s') r LEFT JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao)
    LEFT JOIN cat c ON c.\"occurrenceID\" = r.\"occurrenceID\"",
    registros, universo))
  r <- tibble::as_tibble(r)
  base <- function(d, codigo, detalhe, confianca, evidencia = "") {
    if (!nrow(d)) return(NULL)
    dplyr::transmute(d, chave = chave_rec(codigo, colecao, occurrenceID), codigo = codigo, destino = colecao,
                     occurrenceID, catalogNumber, nome_publicado, nome_ctfb = nome_validado, classe, ordem, uf,
                     lat, lon, detalhe = detalhe, confianca_base = confianca, evidencia = evidencia)
  }
  aus <- readr::read_csv(nomes_ausentes, show_col_types = FALSE)
  aus <- dplyr::transmute(aus, genus = genero, epiteto, cat_ausente = categoria, sugestao_ctfb, n_colecoes_nome = n_colecoes)
  ra <- dplyr::inner_join(dplyr::filter(r, categoria_taxonomica == "ausente_ctfb"), aus, by = c("genus", "epiteto"))
  ufw <- dplyr::filter(distribuicao$flag, status_uf == "nova_fraca") |> dplyr::distinct(occurrenceID, colecao)
  geo_det <- function(d) {
    tipos <- c(zero = "coordenada zero", lat_igual_lon = "latitude = longitude", centroide_pais_uf = "centroide de país/UF",
               capital = "capital", instituicao = "sede de instituição", centroide_uf_mun = "centroide de município",
               invalida = "coordenada inválida")
    apply(as.data.frame(d[, names(tipos)]), 1, function(x) paste(tipos[which(x %in% TRUE)], collapse = "; "))
  }
  out <- list(
    base(dplyr::filter(r, categoria_taxonomica == "sinonimo"), "COL-01",
         "Nome publicado é sinônimo no CTFB; considerar o nome válido indicado", "alta"),
    base(dplyr::filter(r, categoria_taxonomica == "homonimo_ambiguo"), "COL-02",
         "Nome ambíguo ou homônimo no CTFB; verificar a identificação", "media"),
    if (nrow(ra)) base(dplyr::filter(ra, cat_ausente %in% c("variante_grafia", "genero_variante")) |>
                         dplyr::mutate(nome_validado = sugestao_ctfb), "COL-03",
                       "Grafia próxima de um nome do CTFB; verificar a grafia", "alta"),
    if (nrow(ra)) base(dplyr::filter(ra, cat_ausente %in% c("candidato_omissao_fraco", "epiteto_em_outro_genero", "genero_fora_ctfb")),
                       "COL-04", "Nome ausente do CTFB (nem como sinônimo); verificar a identificação ou informar o CTFB", "baixa"),
    base(dplyr::filter(r, fora_brasil %in% TRUE, !(invalida %in% TRUE)), "COL-05",
         "País declarado Brasil, mas a coordenada cai fora do Brasil e do mar territorial; verificar país ou coordenada", "alta"),
    {
      d <- dplyr::filter(r, erro_tipico %in% TRUE | inversao %in% TRUE)
      if (nrow(d)) {
        det <- geo_det(d)
        det <- ifelse(d$inversao %in% TRUE, paste0(det, ifelse(det == "", "", "; "), "sinal invertido ou lat/lon trocadas"), det)
        base(d, "COL-06", paste("Possível erro típico de georreferência:", det), "media")
      }
    },
    base(dplyr::filter(r, outlier_f %in% TRUE |
                         paste(occurrenceID, colecao) %in% paste(ufw$occurrenceID, ufw$colecao)), "COL-07",
         "Ocorrência fora da distribuição conhecida (outlier ou UF não listada no CTFB, sem evidência consistente); verificar. Pode ser nova ocorrência",
         "baixa"),
    base(dplyr::filter(r, coord_origem %in% "verbatim"), "COL-08",
         "Coordenadas só em verbatimLatitude/Longitude; considerar publicá-las em decimalLatitude/Longitude", "alta")
  )
  col <- dplyr::bind_rows(out)
  # COL-09 / COL-10: uma linha por coleção e critério não atendido (só planilha)
  col <- dplyr::bind_rows(col, recs_dwc_ipt(conf, prob_ipt))
  col$tipo_destino <- "colecao"
  col
}

recs_dwc_ipt <- function(conf, prob_ipt) {
  out <- list()
  arq <- file.path(OUT, "tabelas", "conformidade_dwc_colecoes.csv")
  if (file.exists(arq)) {
    d <- readr::read_csv(arq, show_col_types = FALSE)
    lg <- names(d)[vapply(d, is.logical, TRUE)]
    if (length(lg)) {
      l <- tidyr::pivot_longer(d[, c("colecao", lg)], -colecao, names_to = "criterio", values_to = "ok") |>
        dplyr::filter(ok %in% FALSE)
      out$dwc <- dplyr::transmute(l, chave = chave_rec("COL-09", colecao, criterio), codigo = "COL-09", destino = colecao,
                                  detalhe = paste("Darwin Core / EML: critério não atendido:", criterio),
                                  confianca_base = "alta", evidencia = "")
    }
  }
  # prob_ipt (etapa 1) é uma lista; as falhas por coleção estão em $falhas
  if (is.list(prob_ipt) && !is.data.frame(prob_ipt)) prob_ipt <- prob_ipt$falhas
  if (is.data.frame(prob_ipt) && nrow(prob_ipt)) {
    out$ipt <- dplyr::transmute(prob_ipt, chave = chave_rec("COL-10", colecao, problema), codigo = "COL-10", destino = colecao,
                                detalhe = paste("Publicação no IPT:", problema), confianca_base = "alta", evidencia = "")
  }
  arq_s <- file.path(OUT, "tabelas", "ipt_saude_achados.csv")
  if (file.exists(arq_s)) {
    a <- readr::read_csv(arq_s, show_col_types = FALSE) |> dplyr::filter(!is.na(colecao))
    if (all(c("id", "severidade") %in% names(a)))
      out$saude <- dplyr::transmute(a, chave = chave_rec("COL-10", colecao, id), codigo = "COL-10", destino = colecao,
                                    detalhe = paste0("Saúde do recurso IPT (", severidade, "): ", id),
                                    confianca_base = "alta", evidencia = "")
  }
  dplyr::bind_rows(out)
}

# Grupo do CTFB de cada táxon, pela tabela dados/sistema/grupos_ctfb.csv (grupo, nivel, valor)
atribuir_grupo <- function(d) {
  g <- ler_csv_sis("grupos_ctfb.csv")
  d$grupo <- NA_character_
  if (is.null(g)) return(d)
  for (i in seq_len(nrow(g))) {
    alvo <- if (g$nivel[i] == "classe") d$classe else d$ordem
    d$grupo[is.na(d$grupo) & alvo %in% g$valor[i]] <- g$grupo[i]
  }
  d
}

# recomendacoes.md: B. Recomendações para o CTFB (CTFB-01 a CTFB-05, CTFB-07)
# arquitetura.md: 10.2 Recomendações para o CTFB
recs_ctfb <- function(registros, universo, nomes_ausentes, distribuicao, cobertura_arq = file.path(OUT, "tabelas", "cobertura_especies_ctfb.csv")) {
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  gen <- DBI::dbGetQuery(con, sprintf("SELECT trim(genus) AS genero, any_value(class) AS classe, any_value(\"order\") AS ordem
                                       FROM read_parquet('%s') WHERE genus IS NOT NULL GROUP BY 1", universo))
  cols_nome <- DBI::dbGetQuery(con, sprintf("
    SELECT trim(u.genus) || ' ' || lower(trim(u.\"specificEpithet\")) AS nome, string_agg(DISTINCT r.colecao, '; ') AS colecoes
    FROM read_parquet('%s') r JOIN read_parquet('%s') u USING (\"occurrenceID\", colecao)
    WHERE r.categoria_taxonomica = 'ausente_ctfb' GROUP BY 1", registros, universo))
  aus <- readr::read_csv(nomes_ausentes, show_col_types = FALSE) |>
    dplyr::filter(categoria == "candidato_omissao_forte") |>
    dplyr::left_join(gen, by = "genero") |> dplyr::left_join(cols_nome, by = "nome")
  c1 <- dplyr::transmute(aus, chave = chave_rec("CTFB-01", nome), codigo = "CTFB-01", taxon = nome, classe, ordem, uf = NA_character_,
                         n_registros, n_colecoes, n_localidades, colecoes,
                         detalhe = "Nome bem formado, ausente do CTFB, usado por coleções independentes; avaliar inclusão",
                         confianca_base = "media", evidencia = paste(n_colecoes, n_localidades))
  dist <- distribuicao$tabela
  cols_uf <- DBI::dbGetQuery(con, sprintf("
    SELECT CAST(taxonid_ctfb AS VARCHAR) AS taxonid, uf, string_agg(DISTINCT colecao, '; ') AS colecoes
    FROM read_parquet('%s') WHERE uf IS NOT NULL AND taxonid_ctfb IS NOT NULL GROUP BY 1, 2", registros))
  dist <- dplyr::left_join(dist, cols_uf, by = c("taxonid", "uf"))
  sem_uf <- dist |> dplyr::group_by(taxonid) |> dplyr::summarise(tem_uf_ctfb = any(status %in% c("confirmada", "ctfb_sem_registro")))
  dist <- dplyr::left_join(dist, sem_uf, by = "taxonid")
  c2 <- dist |> dplyr::filter(status == "nova_forte", tem_uf_ctfb) |>
    dplyr::transmute(chave = chave_rec("CTFB-02", taxonid, uf), codigo = "CTFB-02", taxon = especie, classe, ordem, uf,
                     n_registros, n_colecoes, n_localidades, colecoes,
                     detalhe = "UF não listada no CTFB com evidência consistente (registros validados); avaliar ampliação da distribuição",
                     confianca_base = "media", evidencia = paste(n_colecoes, n_localidades))
  c3 <- dist |> dplyr::filter(status %in% c("nova_forte", "nova_fraca"), !tem_uf_ctfb) |>
    dplyr::transmute(chave = chave_rec("CTFB-03", taxonid, uf), codigo = "CTFB-03", taxon = especie, classe, ordem, uf,
                     n_registros, n_colecoes, n_localidades, colecoes,
                     detalhe = "Espécie sem distribuição por UF no CTFB; registros validados sugerem esta UF",
                     confianca_base = "media", evidencia = paste(n_colecoes, n_localidades))
  c4 <- DBI::dbGetQuery(con, sprintf("
    SELECT CAST(taxonid_ctfb AS VARCHAR) AS taxonid, any_value(nome_validado) AS taxon, any_value(classe) AS classe,
           any_value(ordem) AS ordem, count(*) AS n_registros, count(DISTINCT colecao) AS n_colecoes,
           string_agg(DISTINCT colecao, '; ') AS colecoes,
           bool_or(categoria_taxonomica = 'valido') AS algum_valido
    FROM read_parquet('%s') WHERE categoria_taxonomica = 'sinonimo' OR categoria_taxonomica = 'valido'
    GROUP BY 1 HAVING count(DISTINCT colecao) FILTER (WHERE categoria_taxonomica = 'sinonimo') >= 2", registros)) |>
    tibble::as_tibble() |>
    dplyr::transmute(chave = chave_rec("CTFB-04", taxonid), codigo = "CTFB-04", taxon, classe, ordem, uf = NA_character_,
                     n_registros, n_colecoes, n_localidades = NA_real_, colecoes,
                     detalhe = ifelse(algum_valido, "Sinônimo ainda usado por duas ou mais coleções; avaliar a divulgação da sinonímia",
                                      "Espécie visível nas coleções só por sinônimo; avaliar a divulgação da sinonímia"),
                     confianca_base = "informativa", evidencia = as.character(n_colecoes))
  c5 <- NULL
  if (file.exists(cobertura_arq)) {
    cob <- readr::read_csv(cobertura_arq, show_col_types = FALSE, col_types = readr::cols(taxonid = "c"))
    c5 <- cob |> dplyr::filter(!coberta) |>
      dplyr::transmute(chave = chave_rec("CTFB-05", taxonid), codigo = "CTFB-05", taxon = especie, classe, ordem, uf = NA_character_,
                       n_registros = 0, n_colecoes = 0, n_localidades = 0, colecoes = NA_character_,
                       detalhe = "Espécie válida sem nenhum espécime nas coleções publicadas (lacuna de acervo)",
                       confianca_base = "informativa", evidencia = "")
  }
  d <- dplyr::bind_rows(c1, c2, c3, c4, c5)
  d <- atribuir_grupo(d)
  d$destino <- d$grupo
  d$tipo_destino <- "ctfb"
  d
}

# CTFB-07: discordâncias registradas pelos curadores (respostas "nao_adotada" a COL-01..04)
recs_discordancias <- function(col, resp) {
  if (is.null(resp) || !nrow(resp)) return(NULL)
  x <- dplyr::inner_join(dplyr::filter(resp, resposta == "nao_adotada"),
                         dplyr::filter(col, codigo %in% c("COL-01", "COL-02", "COL-03", "COL-04")), by = "chave")
  if (!nrow(x)) return(NULL)
  x <- atribuir_grupo(x)
  dplyr::transmute(x, chave = chave_rec("CTFB-07", chave), codigo = "CTFB-07", taxon = nome_ctfb, classe, ordem, uf = NA_character_,
                   colecoes = destino, n_registros = 1,
                   detalhe = paste0("A coleção não adotou a sugestão (", nome_publicado, " -> ", nome_ctfb, "). Justificativa: ",
                                    dplyr::coalesce(justificativa, "não informada")),
                   confianca_base = "informativa", evidencia = "", grupo, destino = grupo, tipo_destino = "ctfb")
}

`%||%` <- function(a, b) if (is.null(a)) b else a

# Confiança final: base + conferência no GBIF (recomendacoes.md, "Níveis de confiança")
# arquitetura.md: 10.3 Conferência no GBIF
aplicar_gbif <- function(recs, gbif) {
  if (is.null(gbif) || !nrow(gbif)) {
    recs$gbif_conferido <- FALSE
    recs$confianca <- recs$confianca_base
    return(recs)
  }
  recs <- dplyr::left_join(recs, gbif, by = "chave")
  recs$gbif_conferido <- !is.na(recs$gbif_consultado)
  iss <- dplyr::coalesce(recs$gbif_issues, "")
  outros <- dplyr::coalesce(as.numeric(recs$gbif_outros_conjuntos), 0)
  recs$confianca <- dplyr::case_when(
    recs$codigo == "COL-06" & grepl("ZERO_COORDINATE|PRESUMED_|COORDINATE_INVALID|COORDINATE_OUT_OF_RANGE", iss) ~ "alta",
    recs$codigo %in% c("COL-04", "COL-07") & outros > 0 ~ "media",
    recs$codigo %in% c("CTFB-01", "CTFB-02") & outros > 0 ~ "alta",
    TRUE ~ recs$confianca_base)
  recs
}

# Estado (nova / persistente / resolvida) e respostas dos destinatários
# arquitetura.md: 10.4 Estado e respostas
aplicar_historico <- function(recs, data_rodada = Sys.Date()) {
  dir_h <- file.path(SIS, "historico"); dir.create(dir_h, showWarnings = FALSE, recursive = TRUE)
  ant_arq <- sort(list.files(dir_h, pattern = "^recs_.*\\.parquet$", full.names = TRUE))
  ant_arq <- ant_arq[!grepl(format(data_rodada, "%Y-%m"), ant_arq)]
  recs$primeira_vez <- as.character(data_rodada)
  recs$estado <- "nova"
  if (length(ant_arq)) {
    ant <- arrow::read_parquet(tail(ant_arq, 1))
    m <- match(recs$chave, ant$chave)
    recs$estado[!is.na(m)] <- "persistente"
    recs$primeira_vez[!is.na(m)] <- ant$primeira_vez[m[!is.na(m)]]
    res <- ant[!(ant$chave %in% recs$chave) & ant$estado != "resolvida", ]
    if (nrow(res)) {
      res$estado <- "resolvida"
      res$resolvida_em <- as.character(data_rodada)
      recs <- dplyr::bind_rows(recs, res)
    }
  }
  resp <- ler_csv_sis("respostas.csv")
  recs$resposta <- NA_character_; recs$justificativa <- NA_character_
  if (!is.null(resp) && nrow(resp)) {
    resp <- resp |> dplyr::arrange(data_resposta) |> dplyr::group_by(chave) |> dplyr::slice_tail(n = 1) |> dplyr::ungroup()
    m <- match(recs$chave, resp$chave)
    recs$resposta[!is.na(m)] <- resp$resposta[m[!is.na(m)]]
    recs$justificativa[!is.na(m)] <- resp$justificativa[m[!is.na(m)]]
    ev_resp <- resp$evidencia[m]
    # "não adotada" encerra o item, a menos que a evidência tenha mudado desde a resposta
    reaberto <- !is.na(m) & recs$resposta %in% "nao_adotada" & !is.na(ev_resp) & ev_resp != recs$evidencia
    recs$estado[!is.na(m) & recs$resposta %in% "nao_adotada" & !reaberto & recs$estado != "resolvida"] <- "nao_adotada"
    recs$estado[reaberto] <- "reaberta"
  }
  arrow::write_parquet(recs, file.path(dir_h, sprintf("recs_%s.parquet", format(data_rodada, "%Y-%m"))))
  recs
}

# Quem recebe relatório nesta rodada (periodicidade escolhida por cada destinatário)
MESES_PERIODO <- c(mensal = 1, trimestral = 3, semestral = 6, anual = 12)
# arquitetura.md: 10.5 Periodicidade por destinatário
destinatarios_devidos <- function(dest, recs, data_rodada = Sys.Date()) {
  dest <- dplyr::filter(dest, !is.na(email), email != "")
  ult <- suppressWarnings(as.Date(dest$ultimo_relatorio))
  meses <- ifelse(is.na(ult), Inf, (as.numeric(format(data_rodada, "%Y")) - as.numeric(format(ult, "%Y"))) * 12 +
                    as.numeric(format(data_rodada, "%m")) - as.numeric(format(ult, "%m")))
  per <- dplyr::coalesce(dest$periodicidade, "a_definir")
  novidades <- vapply(dest$destino_chave, function(k) any(recs$destino == k & recs$estado %in% c("nova", "reaberta", "resolvida")), TRUE)
  dest$devido <- dplyr::case_when(
    is.na(ult) ~ TRUE,                                   # primeiro relatório (inclui "a_definir")
    per %in% names(MESES_PERIODO) ~ meses >= MESES_PERIODO[per],
    per == "so_novidades" ~ novidades,
    TRUE ~ FALSE)
  dest
}

# Junta tudo: recomendações finais da rodada
recomendacoes_rodada <- function(col, ctfb, gbif, data_rodada = Sys.Date()) {
  resp <- ler_csv_sis("respostas.csv")
  recs <- dplyr::bind_rows(col, ctfb, recs_discordancias(col, resp))
  recs <- aplicar_gbif(recs, gbif)
  recs <- aplicar_historico(recs, data_rodada)
  readr::write_csv(recs |> dplyr::count(tipo_destino, codigo, estado, confianca),
                   file.path(OUT, "tabelas", "recomendacoes_resumo.csv"))
  recs
}

# Subconjunto que vai à conferência no GBIF: só destinos do piloto (limita as consultas)
recs_para_gbif <- function(col, ctfb, saida = file.path(INT, "recs_para_gbif.parquet")) {
  dest <- ler_csv_sis("destinatarios.csv")
  alvo_col <- unique(dest$tag_ipt[dest$papel %in% c("curador", "tecnico_copia")])
  alvo_grp <- unique(dest$destino[dest$papel == "coordenador_ctfb"])
  cand <- ler_csv_sis("../ipts_candidatos.csv")
  chaves <- if (!is.null(cand)) dplyr::distinct(cand, tag, gbif_key) else tibble::tibble(tag = character(), gbif_key = character())
  a <- col |> dplyr::filter(destino %in% alvo_col, codigo %in% c("COL-01", "COL-03", "COL-04", "COL-05", "COL-06", "COL-07", "COL-08")) |>
    dplyr::left_join(chaves, by = c("destino" = "tag")) |>
    dplyr::transmute(chave, codigo, gbif_key, occurrenceID, catalogNumber, taxon = dplyr::coalesce(nome_ctfb, nome_publicado), uf)
  b <- ctfb |> dplyr::filter(grupo %in% alvo_grp | colecoes_tem(colecoes, alvo_col), codigo %in% c("CTFB-01", "CTFB-02", "CTFB-03")) |>
    dplyr::transmute(chave, codigo, gbif_key = NA_character_, occurrenceID = NA_character_, catalogNumber = NA_character_,
                     taxon, uf, colecoes)
  # chaves GBIF das coleções que já são evidência (para contar só conjuntos independentes)
  b$gbif_keys_evidencia <- vapply(strsplit(dplyr::coalesce(b$colecoes, ""), "; "), function(t)
    paste(stats::na.omit(chaves$gbif_key[match(t, chaves$tag)]), collapse = ";"), "")
  a$gbif_keys_evidencia <- a$gbif_key
  x <- dplyr::bind_rows(a, dplyr::select(b, -colecoes))
  arrow::write_parquet(x, saida)
  saida
}
colecoes_tem <- function(colecoes, alvo) vapply(strsplit(dplyr::coalesce(colecoes, ""), "; "), function(t) any(t %in% alvo), TRUE)

ler_gbif <- function(arq) if (file.exists(arq)) tibble::as_tibble(arrow::read_parquet(arq)) else NULL

# ---------------------------------------------------------------------------
# recomendacoes.md: "Formato das saídas" -> planilha + relatório por destinatário
ROTULO <- c(
  "COL-01" = "Nome válido do CTFB", "COL-02" = "Nome ambíguo", "COL-03" = "Grafia do nome",
  "COL-04" = "Nome ausente do CTFB", "COL-05" = "País x coordenada", "COL-06" = "Georreferência",
  "COL-07" = "Fora da distribuição", "COL-08" = "Coordenadas verbatim", "COL-09" = "Darwin Core",
  "COL-10" = "Publicação no IPT", "CTFB-01" = "Inclusão de espécie", "CTFB-02" = "Ampliação de UF",
  "CTFB-03" = "Distribuição ausente", "CTFB-04" = "Sinonímia pouco adotada", "CTFB-05" = "Lacunas de acervo",
  "CTFB-07" = "Discordâncias de curadores")

COLS_PLANILHA <- c("chave", "codigo", "confianca", "estado", "primeira_vez", "occurrenceID", "catalogNumber",
                   "nome_publicado", "nome_ctfb", "taxon", "classe", "ordem", "uf", "lat", "lon",
                   "n_registros", "n_colecoes", "n_localidades", "colecoes", "detalhe",
                   "gbif_publicado", "gbif_issues", "gbif_outros_conjuntos", "gbif_backbone", "link_gbif",
                   "resposta", "justificativa")

planilha_destinatario <- function(r, arq, titulo) {
  wb <- openxlsx::createWorkbook()
  if (!"gbif_id" %in% names(r)) r$gbif_id <- NA_character_
  r$link_gbif <- ifelse(!is.na(r$gbif_id), paste0("https://www.gbif.org/occurrence/", r$gbif_id), NA_character_)
  resumo <- r |> dplyr::count(codigo, estado) |> tidyr::pivot_wider(names_from = estado, values_from = n, values_fill = 0)
  resumo$recomendacao <- ROTULO[resumo$codigo]
  openxlsx::addWorksheet(wb, "Resumo")
  openxlsx::writeData(wb, "Resumo", data.frame(x = c(titulo,
    "Estas são sugestões, não exigências: a sua opinião taxonômica pode ser diferente, e isso é legítimo.",
    "Se quiser, preencha as colunas 'resposta' (adotada, nao_adotada, ja_corrigida_base_interna, a_verificar) e 'justificativa'.",
    "Itens marcados nao_adotada deixam de ser reenviados, a menos que a evidência mude.")), colNames = FALSE)
  openxlsx::writeData(wb, "Resumo", dplyr::relocate(resumo, recomendacao, .after = codigo), startRow = 6)
  for (cod in sort(unique(r$codigo))) {
    aba <- substr(paste(cod, ROTULO[cod]), 1, 31)
    d <- r[r$codigo == cod, intersect(COLS_PLANILHA, names(r))]
    d <- d[, colSums(!is.na(d)) > 0 | names(d) %in% c("resposta", "justificativa"), drop = FALSE]
    openxlsx::addWorksheet(wb, aba)
    aba <- length(names(wb))  # índice da aba: o nome com acento falha fora de locale UTF-8
    openxlsx::writeDataTable(wb, aba, d, tableStyle = "TableStyleLight9")
    ic <- match("resposta", names(d))
    if (!is.na(ic) && nrow(d))
      openxlsx::dataValidation(wb, aba, cols = ic, rows = 2:(nrow(d) + 1), type = "list",
                               value = '"adotada,nao_adotada,ja_corrigida_base_interna,a_verificar"')
    openxlsx::freezePane(wb, aba, firstRow = TRUE)
    openxlsx::setColWidths(wb, aba, cols = seq_along(d), widths = "auto")
  }
  openxlsx::saveWorkbook(wb, arq, overwrite = TRUE)
  arq
}

# Uma pasta por destinatário devido: planilha .xlsx + relatório HTML (+ dados .rds)
# arquitetura.md: 10.6 Saídas por destinatário
saidas_destinatarios <- function(recs, snapshot_info, data_rodada = Sys.Date(), dir = file.path(OUT, "destinatarios"),
                                 qmd = "relatorio_destinatario.qmd") {
  dest <- ler_csv_sis("destinatarios.csv")
  dest$destino_chave <- dplyr::if_else(dest$papel == "coordenador_ctfb", dest$destino, dest$tag_ipt)
  dest <- destinatarios_devidos(dest, recs, data_rodada)
  dest <- dplyr::filter(dest, devido, papel != "tecnico_copia")
  # um relatório por pessoa: junta os destinos da mesma pessoa (ex.: MPEG Ophidia + Lacertilia)
  pessoas <- split(dest, dest$email)
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  arqs <- character()
  for (p in pessoas) {
    r <- dplyr::filter(recs, destino %in% p$destino_chave, !(estado %in% "nao_adotada"))
    id <- gsub("[^a-z0-9]+", "_", gsub("['`^~\"]", "", tolower(iconv(p$nome[1], "UTF-8", "ASCII//TRANSLIT"))))  # macOS: é -> 'e
    pasta <- file.path(dir, format(data_rodada, "%Y-%m"), id); dir.create(pasta, showWarnings = FALSE, recursive = TRUE)
    titulo <- sprintf("Recomendações coleções ↔ CTFB, %s, para %s (%s)", format(data_rodada, "%m/%Y"),
                      p$nome[1], paste(unique(p$destino), collapse = "; "))
    xlsx <- planilha_destinatario(r, file.path(pasta, paste0("recomendacoes_", id, ".xlsx")), titulo)
    rds <- normalizePath(file.path(pasta, "dados.rds"), mustWork = FALSE)
    saveRDS(list(pessoa = p, recs = r, titulo = titulo, data = data_rodada, snapshot = snapshot_info,
                 rotulo = ROTULO), rds)
    html <- paste0("relatorio_", id, ".html")
    st <- system2("quarto", c("render", qmd, "-P", paste0("dados:", rds), "--output", html))
    if (st != 0) stop("Falha ao renderizar o relatório de ", p$nome[1])
    file.rename(html, file.path(pasta, html))
    arqs <- c(arqs, xlsx, file.path(pasta, html))
  }
  readr::write_csv(dplyr::select(dest, nome, email, papel, destino, periodicidade, ultimo_relatorio, devido),
                   file.path(dir, format(data_rodada, "%Y-%m"), "destinatarios_da_rodada.csv"))
  arqs
}
