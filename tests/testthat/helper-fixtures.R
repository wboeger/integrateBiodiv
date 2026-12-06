# Dados fictícios para testar o sistema de recomendações (etapa 10) sem rede e sem o snapshot real.
raiz <- normalizePath(file.path(testthat::test_path(), "..", ".."))
OUT <- file.path(tempdir(), "output_teste"); INT <- file.path(tempdir(), "int_teste")
source(file.path(raiz, "R", "recomendacoes.R")); source(file.path(raiz, "R", "instituicoes.R"))
source(file.path(raiz, "R", "geografia.R")); source(file.path(raiz, "R", "distribuicao.R"))  # sql_registros_validados, CLASSES_SO_TERRA

# registros de duas coleções do piloto (um por gatilho)
fx_registros <- function() {
  b <- tibble::tibble(occurrenceID = sprintf("urn:occ:%02d", 1:10),
                      colecao = c(rep("ufpr_dzup_coleoptera_01", 8), "mctp-aranhas", "mctp-aranhas"),
                      classe = c(rep("Insecta", 8), "Arachnida", "Arachnida"),
                      ordem = c(rep("Coleoptera", 8), "Araneae", "Araneae"),
                      familia = c("Coccinellidae", "Carabidae", "Coccinellidae", "Carabidae", "Carabidae", "Carabidae",
                                  "Carabidae", "Carabidae", "Theridiidae", "Theridiidae"),
                      genus = c("Cycloneda", "Calosoma", "Eriopis", "Novogenus", "Calosoma", "Calosoma", "Calosoma",
                                "Calosoma", "Latrodectus", "Latrodectus"),
                      epiteto = c("sanguinea", "granulatum", "conexa", "bonus", rep("granulatum", 4), "geometricus", "curacaviensis"),
                      categoria_taxonomica = c("sinonimo", "valido", "ausente_ctfb", "ausente_ctfb", "valido", "valido",
                                               "valido", "homonimo_ambiguo", "valido", "valido"),
                      nome_publicado = c("Coccinella sanguinea", "Calosoma granulatum", "Eriopis conexxa", "Novogenus bonus",
                                         rep("Calosoma granulatum", 3), "Calosoma sp.", "Latrodectus geometricus", "Latrodectus curacaviensis"),
                      nome_validado = c("Cycloneda sanguinea", "Calosoma granulatum", NA, NA, rep("Calosoma granulatum", 3), NA,
                                        "Latrodectus geometricus", "Latrodectus curacaviensis"),
                      catalogNumber = sprintf("CAT-%02d", 1:10),
                      uf = c("PR", "PR", "PR", "PR", "AM", "PR", "PR", "PR", "RS", "RS"),
                      lat = c(-25.4, -25.4, -25.4, -25.4, 10, 0, -25.4, -25.4, -30, -30),
                      lon = c(-49.2, -49.2, -49.2, -49.2, -60, 0, -49.2, -49.2, -51, -51),
                      fora_brasil = c(FALSE, FALSE, FALSE, FALSE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE),
                      erro_tipico = c(rep(FALSE, 5), TRUE, rep(FALSE, 4)),
                      zero = c(rep(FALSE, 5), TRUE, rep(FALSE, 4)),
                      invalida = FALSE, inversao = FALSE,
                      outlier_f = c(rep(FALSE, 9), TRUE),
                      coord_origem = c(rep("decimal", 6), "verbatim", rep("decimal", 3)))
  b
}
fx_ausentes <- function() tibble::tibble(genus = c("Eriopis", "Novogenus"), epiteto = c("conexa", "bonus"),
                                         cat_ausente = c("variante_grafia", "candidato_omissao_fraco"),
                                         sugestao_ctfb = c("Eriopis connexa", NA), n_colecoes_nome = c(1, 1))
fx_ufw <- function() tibble::tibble(occurrenceID = "urn:occ:02", colecao = "ufpr_dzup_coleoptera_01")

fx_ctfb_in <- function() list(
  aus = tibble::tibble(categoria = c("candidato_omissao_forte", "candidato_omissao_fraco"), nome = c("Novogenus bonus", "Eriopis nova"),
                       n_registros = c(5, 1), n_colecoes = c(2, 1), n_localidades = c(4, 1),
                       colecoes = c("ufpr_dzup_coleoptera_01; outra_col", "ufpr_dzup_coleoptera_01"),
                       classe = "Insecta", ordem = "Coleoptera", familia = c("Carabidae", "Coccinellidae")),
  dist = tibble::tibble(taxonid = c("1", "1", "2", "3", "4"),
                        especie = c("Calosoma granulatum", "Calosoma granulatum", "Cycloneda sanguinea", "Latrodectus geometricus", "Eriopis connexa"),
                        classe = c("Insecta", "Insecta", "Insecta", "Arachnida", "Insecta"),
                        ordem = c("Coleoptera", "Coleoptera", "Coleoptera", "Araneae", "Coleoptera"),
                        familia = c("Carabidae", "Carabidae", "Coccinellidae", "Theridiidae", "Coccinellidae"),
                        uf = c("PR", "SC", "RS", "RS", "PR"),
                        status = c("confirmada", "nova_forte", "nova_forte", "nova_fraca", "nova_fraca"),
                        n_registros = c(10, 6, 5, 1, 1), n_colecoes = c(2, 2, 3, 1, 1), n_localidades = c(5, 3, 4, 1, 1),
                        colecoes = c("a; b", "ufpr_dzup_coleoptera_01; x", "ufpr_dzup_coleoptera_01; x; y", "mctp-aranhas", "ufpr_dzup_coleoptera_01")),
  sin = tibble::tibble(taxonid = "2", taxon = "Cycloneda sanguinea", classe = "Insecta", ordem = "Coleoptera", familia = "Coccinellidae",
                       n_registros = 12, n_colecoes = 3, colecoes = "a; b; c", algum_valido = TRUE),
  cob = tibble::tibble(taxonid = c("9", "1"), especie = c("Opilio raro", "Calosoma granulatum"), classe = "Arachnida",
                       ordem = c("Opiliones", "Coleoptera"), familia = NA, coberta = c(FALSE, TRUE)))

fx_extra <- function() tibble::tibble(taxon = c("Coccinellidae", "Coccinelloidea", "Ixodida"),
                                      superior = c("Coccinelloidea", "Coleoptera", "Acari"))

fx_dest <- function() tibble::tibble(
  nome = c("Ana Curadora", "Ana Curadora", "Téc Cópia", "Bia Coleop", "Caio Aranha", "Dani Opilio"),
  email = c("ana@x.br", "ana@x.br", "tec@x.br", "bia@x.br", NA, "dani@x.br"),
  papel = c("curador", "coordenador_ctfb", "tecnico_copia", "coordenador_ctfb", "coordenador_ctfb", "coordenador_ctfb"),
  colecao = c("DZUP – Coleoptera", "CTFB Coccinelloidea", "DZUP – Coleoptera", "CTFB Coleoptera", "CTFB Araneae", "CTFB Opiliones"),
  tag_ipt = c("ufpr_dzup_coleoptera_01", NA, "ufpr_dzup_coleoptera_01", NA, NA, NA),
  gbif_key = c("k-dzup", NA, "k-dzup", NA, NA, NA),
  taxa = c(NA, "Coccinelloidea", NA, "Coleoptera", "Araneae", "Opiliones"),
  periodicidade = c("a_definir", "trimestral", "a_definir", "mensal", "a_definir", "nunca"),
  ultimo_relatorio = NA_character_)

# recomendações completas da rodada (sem GBIF), no formato de recomendacoes_rodada()
fx_recs_brutas <- function() {
  col <- regras_colecoes(fx_registros(), fx_ausentes(), fx_ufw()); col$tipo_destino <- "colecao"
  i <- fx_ctfb_in()
  list(col = col, ctfb = anexar_vouchers(regras_ctfb(i$aus, i$dist, i$sin, i$cob), fx_vouchers()))
}

# candidatos a voucher (formato de candidatos_voucher()): CTFB-01 Novogenus bonus; CTFB-02 Calosoma granulatum em SC
fx_vouchers <- function() tibble::tibble(
  chave_voucher = c("N|Novogenus bonus", "N|Novogenus bonus", "N|Novogenus bonus", "N|Novogenus bonus", "U|1|SC", "U|1|SC"),
  occurrenceID = c("urn:occ:04", "urn:occ:20", "urn:occ:21", "urn:occ:22", "urn:occ:30", "urn:occ:31"),
  colecao = c("ufpr_dzup_coleoptera_01", "ufpr_dzup_coleoptera_01", "outra_col", "outra_col", "ufpr_dzup_coleoptera_01", "x"),
  instituicao = c("UFPR", "UFPR", "MZSP", "MZSP", "UFPR", NA),
  institutionCode = c("UFPR", "UFPR", "MZSP", "MZSP", "UFPR", "MCN"),
  collectionCode = c("DZUP", "DZUP", "Coleoptera", "Coleoptera", "DZUP", "MCN"),
  catalogNumber = c("CAT-04", "CAT-20", NA, "MZSP 5555", "DZUP 30", NA),
  typeStatus = c(NA, "Paratype", NA, "not a type", NA, NA),
  uf = c("PR", "PR", "SP", "SP", "SC", "SC"),
  dentro = c(TRUE, TRUE, TRUE, TRUE, TRUE, TRUE))
