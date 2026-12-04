# Testes do sistema de recomendações (arquitetura.md, etapa 10; regras em recomendacoes.md)

test_that("regras das coleções: cada gatilho gera o código certo (COL-01 a COL-08)", {
  col <- regras_colecoes(fx_registros(), fx_ausentes(), fx_ufw())
  por_id <- split(col$codigo, col$occurrenceID)
  expect_equal(por_id[["urn:occ:01"]], "COL-01")
  expect_equal(col$nome_ctfb[col$codigo == "COL-01"], "Cycloneda sanguinea")
  expect_equal(cap1(c("cycloneda sanguinea", NA)), c("Cycloneda sanguinea", NA))
  expect_equal(slug(c("André Netto-Ferreira", "LÚCIA Massutti")), c("andre_netto_ferreira", "lucia_massutti"))
  expect_equal(por_id[["urn:occ:08"]], "COL-02")
  expect_equal(por_id[["urn:occ:03"]], "COL-03")
  expect_equal(col$nome_ctfb[col$codigo == "COL-03"], "Eriopis connexa")
  expect_equal(por_id[["urn:occ:04"]], "COL-04")
  expect_equal(por_id[["urn:occ:05"]], "COL-05")
  expect_equal(por_id[["urn:occ:06"]], "COL-06")
  expect_match(col$detalhe[col$codigo == "COL-06"], "coordenada zero")
  expect_equal(col$occurrenceID[col$codigo == "COL-07"], "urn:occ:02")      # UF fora do CTFB (fraca)
  expect_equal(col$occurrenceID[col$codigo == "COL-11"], "urn:occ:10")      # outlier: código próprio
  expect_equal(col$confianca_base[col$codigo == "COL-11"], "media")
  expect_match(col$detalhe[col$codigo == "COL-11"], "pode ser nova ocorrência")
  expect_match(col$detalhe[col$codigo == "COL-05"], "mar territorial")      # sem ZEE nem recorte: 12 mn
  expect_equal(por_id[["urn:occ:07"]], "COL-08")
  expect_null(por_id[["urn:occ:09"]])                  # registro sem problema: nada
  expect_false(any(duplicated(col$chave)))
  expect_true(all(col$confianca_base[col$codigo %in% c("COL-01", "COL-03", "COL-05", "COL-08")] == "alta"))
  expect_true(all(col$confianca_base[col$codigo %in% c("COL-04", "COL-07")] == "baixa"))
})

test_that("COL-05 usa o recorte territorial; sem ele, a ZEE; sem ela, o mar territorial", {
  r <- fx_registros()
  r$fora_zee <- FALSE                                   # o registro 5 está na ZEE: deixa de ser COL-05
  c1 <- regras_colecoes(r, fx_ausentes(), fx_ufw())
  expect_false("COL-05" %in% c1$codigo)
  r$fora_recorte <- c(rep(FALSE, 8), TRUE, FALSE)       # o recorte manda: registro 9 fora
  c2 <- regras_colecoes(r, fx_ausentes(), fx_ufw())
  expect_equal(c2$occurrenceID[c2$codigo == "COL-05"], "urn:occ:09")
  expect_match(c2$detalhe[c2$codigo == "COL-05"], "plataforma continental estendida")
  col <- c2
  # a linguagem é de sugestão, nunca de ordem
  expect_false(any(grepl("\\b(corrija|corrigir|atualize|errado)\\b", col$detalhe, ignore.case = TRUE)))
})

test_that("regras do CTFB respeitam os limiares e nunca sugerem retirar UF", {
  i <- fx_ctfb_in()
  d <- regras_ctfb(i$aus, i$dist, i$sin, i$cob)
  expect_equal(d$taxon[d$codigo == "CTFB-01"], "Novogenus bonus")          # só o candidato forte (>= 2 coleções)
  expect_equal(d$chave[d$codigo == "CTFB-02"], "CTFB-02|1|SC")             # nova_forte em espécie com UF no CTFB
  c3 <- d[d$codigo == "CTFB-03", ]
  expect_setequal(c3$chave, c("CTFB-03|2|RS", "CTFB-03|3|RS", "CTFB-03|4|PR"))
  expect_equal(c3$confianca_base[c3$chave == "CTFB-03|2|RS"], "media")    # forte -> média
  expect_true(all(c3$confianca_base[c3$chave != "CTFB-03|2|RS"] == "baixa"))  # 1 coleção -> só planilha
  expect_equal(d$codigo[d$ordem %in% "Opiliones"], "CTFB-05")
  expect_match(d$exemplos[d$codigo == "CTFB-05"], "Opilio raro")
  expect_equal(sum(d$codigo == "CTFB-04"), 1)
  expect_false(any(grepl("retirar|remover|excluir", d$detalhe, ignore.case = TRUE)))
  expect_false(any(d$chave %in% "CTFB-02|1|PR"))                           # UF confirmada não vira recomendação
})

test_that("conferência no GBIF sobe a confiança só quando corrobora e marca a atualidade", {
  b <- fx_recs_brutas()
  recs <- dplyr::bind_rows(b$col, b$ctfb)
  ch <- function(cod) recs$chave[recs$codigo == cod][1]
  g <- tibble::tibble(
    chave = c(ch("COL-06"), ch("COL-04"), ch("CTFB-02"), ch("CTFB-01"), ch("COL-01"), ch("COL-08")),
    gbif_consultado = TRUE,
    gbif_publicado = c(TRUE, TRUE, NA, NA, TRUE, FALSE),
    gbif_issues = c("ZERO_COORDINATE", "", NA, NA, "", NA),
    gbif_nome_publicado = c(NA, NA, NA, NA, "Cycloneda sanguinea", NA),
    gbif_outros_conjuntos = c(NA, 3, 2, 0, NA, NA))
  r <- aplicar_gbif(recs, g)
  conf <- function(cod) r$confianca[r$codigo == cod][1]
  expect_equal(conf("COL-06"), "alta")
  expect_equal(conf("COL-04"), "media")
  expect_equal(conf("CTFB-02"), "alta")
  expect_equal(conf("CTFB-01"), "media")          # sem conjunto independente: fica média
  expect_equal(r$confianca[r$codigo == "COL-07"], "baixa")  # não consultado: base
  expect_match(r$atualidade[r$codigo == "COL-01"], "outro nome")
  expect_match(r$atualidade[r$codigo == "COL-08"], "não encontrado")
  # sem GBIF nenhum, nada muda
  r0 <- aplicar_gbif(recs, NULL)
  expect_equal(r0$confianca, recs$confianca_base)
})

test_that("histórico: nova -> persistente -> resolvida, e resolvidas ficam no livro por 12 meses", {
  dir_h <- file.path(tempdir(), paste0("hist_", as.integer(runif(1, 1, 1e8))))
  b <- fx_recs_brutas()
  recs <- aplicar_gbif(dplyr::bind_rows(b$col, b$ctfb), NULL)
  r1 <- aplicar_historico(recs, as.Date("2026-12-05"), dir_h)
  expect_true(all(r1$estado == "nova"))
  # rodar de novo no mesmo mês não muda nada (idempotente)
  r1b <- aplicar_historico(recs, as.Date("2026-12-20"), dir_h)
  expect_true(all(r1b$estado == "nova"))
  some <- recs$chave[recs$codigo == "COL-05"]
  r2 <- aplicar_historico(recs[recs$chave != some, ], as.Date("2027-01-05"), dir_h)
  expect_equal(r2$estado[r2$chave == some], "resolvida")
  expect_equal(r2$resolvida_em[r2$chave == some], "2027-01-05")
  expect_true(all(r2$estado[r2$chave != some] == "persistente"))
  expect_true(all(r2$primeira_vez[r2$chave != some] == "2026-12-05"))
  r3 <- aplicar_historico(recs[recs$chave != some, ], as.Date("2027-02-05"), dir_h)
  expect_equal(r3$estado[r3$chave == some], "resolvida")                  # ainda no livro
  expect_equal(r3$resolvida_em[r3$chave == some], "2027-01-05")
  r4 <- aplicar_historico(recs, as.Date("2027-03-05"), dir_h)              # reapareceu
  expect_equal(r4$estado[r4$chave == some], "nova")
  expect_equal(r4$primeira_vez[r4$chave == some], "2027-03-05")
})

test_that("respostas: não adotada encerra; muda a evidência, reabre; CTFB-07 mostra a coleção", {
  b <- fx_recs_brutas()
  k1 <- b$col$chave[b$col$codigo == "COL-01"]
  k3 <- b$col$chave[b$col$codigo == "COL-03"]
  resp <- tibble::tibble(chave = c(k1, k3), resposta = c("nao_adotada", "nao_adotada"),
                         justificativa = c("Sigo a revisão de Fulano (2020)", NA), data_resposta = "2026-12-10",
                         evidencia = c("Cycloneda sanguinea", "Eriopis outra"), fonte = "teste")
  recs <- aplicar_gbif(b$col, NULL); recs$estado <- "persistente"
  r <- aplicar_respostas(recs, resp)
  expect_equal(r$estado[r$chave == k1], "nao_adotada")
  expect_equal(r$estado[r$chave == k3], "reaberta")                     # o CTFB passou a sugerir outro nome
  expect_true(all(is.na(r$resposta[!r$chave %in% c(k1, k3)])))         # sem resposta não é "atrasado"
  d <- recs_discordancias(b$col, resp, c(ufpr_dzup_coleoptera_01 = "DZUP – Coleoptera"))
  expect_equal(nrow(d), 2)
  expect_true(all(d$codigo == "CTFB-07"))
  expect_true(all(d$colecoes == "DZUP – Coleoptera"))
  expect_match(d$detalhe[1], "^DZUP – Coleoptera não adotou")
  expect_match(d$detalhe[d$taxon == "Cycloneda sanguinea"], "Fulano")
})

test_that("estado por destinatário segue o último relatório dele", {
  r <- tibble::tibble(chave = c("a", "b", "c", "d"), estado = c("persistente", "nova", "resolvida", "resolvida"),
                      primeira_vez = c("2026-10-01", "2027-01-05", "2026-09-01", "2026-09-01"),
                      resolvida_em = c(NA, NA, "2026-12-05", "2026-10-05"))
  # trimestral, último relatório em 2026-11-01
  e <- estado_destinatario(r, "2026-11-01")
  expect_equal(e$estado_dest, c("persistente", "nova", "resolvida"))   # "d" resolvida antes do último relatório: some
  # primeiro relatório: só o que está aberto, tudo como novo
  e0 <- estado_destinatario(r, NA)
  expect_equal(e0$chave, c("a", "b")); expect_true(all(e0$estado_dest == "nova"))
})

test_that("periodicidade: a_definir = mensal, nunca = nada, trimestral espera 3 meses", {
  d <- tibble::tibble(periodicidade = c("a_definir", "trimestral", "trimestral", "nunca", "semestral", "mensal"),
                      ultimo_relatorio = c("2026-11-03", "2026-11-03", "2026-09-03", NA, NA, "2026-12-01"))
  x <- destinatarios_devidos(d, as.Date("2026-12-05"))
  expect_equal(x$devido, c(TRUE, FALSE, TRUE, FALSE, TRUE, FALSE))
})

test_that("roteamento: cada coordenador recebe só os seus táxons, em qualquer nível", {
  b <- fx_recs_brutas()
  recs <- aplicar_historico(aplicar_gbif(dplyr::bind_rows(b$col, b$ctfb), NULL), as.Date("2026-12-05"),
                            file.path(tempdir(), "hist_rot"), guardar = FALSE)
  recs <- aplicar_respostas(recs, NULL)
  pp <- pessoas_papel(fx_dest())
  expect_setequal(names(pp), c("ana_curadora_curador", "ana_curadora_ctfb", "bia_coleop_ctfb", "caio_aranha_ctfb", "dani_opilio_ctfb"))
  ana_ctfb <- recs_do_destinatario(recs, pp$ana_curadora_ctfb, fx_extra())
  expect_true(nrow(ana_ctfb) > 0)
  expect_true(all(ana_ctfb$familia == "Coccinellidae"))               # Coccinelloidea via família
  bia <- recs_do_destinatario(recs, pp$bia_coleop_ctfb, fx_extra())
  expect_true(all(bia$ordem == "Coleoptera")); expect_true("CTFB-01" %in% bia$codigo)
  caio <- recs_do_destinatario(recs, pp$caio_aranha_ctfb, fx_extra())
  expect_equal(unique(caio$ordem), "Araneae")
  dani <- recs_do_destinatario(recs, pp$dani_opilio_ctfb, fx_extra())
  expect_equal(dani$codigo, "CTFB-05"); expect_match(dani$exemplos, "Opilio raro")
  cur <- recs_do_destinatario(recs, pp$ana_curadora_curador, fx_extra())
  expect_true(all(cur$tipo_destino == "colecao")); expect_true(all(cur$destino == "ufpr_dzup_coleoptera_01"))
  expect_false(any(grepl("^CTFB", cur$codigo)))
})

test_that("a lista real de destinatários do piloto é lida corretamente", {
  dest <- ler_csv_sis("destinatarios.csv", dir = file.path(raiz, "dados", "sistema"))
  expect_true(all(c("nome", "email", "papel", "tag_ipt", "taxa", "periodicidade", "ultimo_relatorio") %in% names(dest)))
  expect_true(all(dest$papel %in% c("curador", "tecnico_copia", "coordenador_ctfb")))
  pp <- pessoas_papel(dest)
  expect_true(all(c("ana_lucia_da_costa_prudente_curador", "ana_lucia_da_costa_prudente_ctfb") %in% names(pp)))
  expect_setequal(pp$ana_lucia_da_costa_prudente_curador$tag_ipt,
                  c("museu_paraense_emilio_goeldi_ophidia_collection", "museu_paraense_emilio_goeldi-lacertilia_collection"))
  # as cinco coleções do piloto têm curador
  expect_setequal(unique(dest$tag_ipt[dest$papel == "curador"]),
                  c("colecao_ictio_ufrgs_01", "museu_paraense_emilio_goeldi_ophidia_collection",
                    "museu_paraense_emilio_goeldi-lacertilia_collection", "ufpr_dzup_coleoptera_01", "mctp-aranhas"))
  expect_equal(sum(dest$tag_ipt == "ufpr_dzup_coleoptera_01" & dest$papel == "curador", na.rm = TRUE), 2)  # Lattke e Lúcia
  extra <- ler_csv_sis("hierarquia_extra.csv", dir = file.path(raiz, "dados", "sistema"))
  expect_true(all(c("taxon", "superior") %in% names(extra)))
})

test_that("CTFB-05 vem resumido por família", {
  cob <- tibble::tibble(taxonid = as.character(1:5), especie = c("A a", "A b", "B c", "C d", "D e"), classe = "Insecta",
                        ordem = "Coleoptera", familia = c("Carabidae", "Carabidae", "Carabidae", "Staphylinidae", NA),
                        coberta = c(FALSE, FALSE, FALSE, FALSE, TRUE))
  d <- regras_ctfb(cob = cob)
  expect_equal(nrow(d), 2)
  expect_equal(d$n_especies[d$familia == "Carabidae"], 3)
  expect_equal(d$chave[d$familia == "Carabidae"], "CTFB-05|Carabidae")
  expect_match(d$exemplos[d$familia == "Carabidae"], "A a; A b; B c")
  expect_true(all(is.na(d$genero)))
  # roteado pela família/ordem
  expect_true(all(casa_taxa(hierarquia_tokens(d), "Coleoptera")))
})

test_that("prioritárias: limite configurável, confiança primeiro, códigos alternados, resolvidas e COL-09/10 fora", {
  r <- tibble::tibble(chave = sprintf("k%03d", 1:40),
                      codigo = c(rep("COL-01", 20), rep("COL-05", 5), rep("COL-07", 10), rep("COL-09", 3), "COL-01", "COL-11"),
                      confianca = c(rep("alta", 25), rep("baixa", 10), rep("alta", 3), "alta", "media"),
                      estado_dest = c(rep("nova", 38), "resolvida", "persistente"))
  Sys.setenv(REC_MAX_PRIORITARIAS = "10"); on.exit(Sys.unsetenv("REC_MAX_PRIORITARIAS"))
  p <- priorizar(r)
  expect_equal(nrow(p), 10)
  expect_true(all(p$confianca == "alta"))
  expect_true(all(c("COL-01", "COL-05") %in% p$codigo))           # alterna, não só COL-01
  expect_false(any(p$codigo == "COL-09")); expect_false(any(p$estado_dest == "resolvida"))
  expect_equal(p$prioridade, 1:10)
  expect_equal(nrow(priorizar(r, 1000)), 36)
})
