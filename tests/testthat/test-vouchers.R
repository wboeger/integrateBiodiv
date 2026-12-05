# Vouchers nas sugestões de espécie nova (CTFB-01) e de UF nova (CTFB-02, CTFB-03): decisão do Walter, 05/12/2026

test_that("texto do voucher não repete a sigla e avisa quando falta catalogNumber", {
  expect_equal(texto_voucher("UFPR", "DZUP", "1234", "u1"), "UFPR DZUP 1234")
  expect_equal(texto_voucher("MZSP", "Coleoptera", "MZSP 5555", "u2"), "MZSP 5555")
  expect_equal(texto_voucher("MCN", "MCN", "77", "u3"), "MCN 77")
  expect_equal(texto_voucher("UFPR", "DZUP", "DZUP 30", "u4"), "UFPR DZUP 30")
  expect_match(texto_voucher("MCN", NA, NA, "urn:x"), "^MCN sem catalogNumber publicado \\(occurrenceID urn:x\\)$")
})

test_that("escolhe até 3 vouchers por condição, de instituições diferentes e com catalogNumber primeiro", {
  v <- escolher_vouchers(fx_vouchers())
  nb <- v[v$chave_voucher == "N|Novogenus bonus", ]
  expect_equal(nb$n_vouchers, 3)
  partes <- strsplit(nb$vouchers, SEP_VOUCHER, fixed = TRUE)[[1]]
  # material-tipo primeiro; depois um por instituição antes do segundo da mesma; com número antes do sem número
  expect_equal(partes, c("UFPR DZUP CAT-20 (Paratype)", "MZSP 5555", "UFPR DZUP CAT-04"))
  expect_equal(strsplit(nb$voucher_occurrenceIDs, SEP_VOUCHER, fixed = TRUE)[[1]], c("urn:occ:20", "urn:occ:22", "urn:occ:04"))
  sc <- v[v$chave_voucher == "U|1|SC", ]
  expect_equal(sc$n_vouchers, 2)
  expect_match(sc$vouchers, "sem catalogNumber publicado", fixed = TRUE)
})

test_that("CTFB-01/02/03 recebem vouchers por condição; os demais códigos não", {
  i <- fx_ctfb_in()
  d <- anexar_vouchers(regras_ctfb(i$aus, i$dist, i$sin, i$cob), fx_vouchers())
  c1 <- d[d$codigo == "CTFB-01", ]
  expect_equal(c1$taxon, "Novogenus bonus"); expect_match(c1$vouchers, "MZSP 5555", fixed = TRUE)
  expect_match(c1$detalhe, "citar no CTFB", fixed = TRUE)
  c2 <- d[d$codigo == "CTFB-02", ]
  expect_equal(c2$uf, "SC"); expect_match(c2$vouchers, "^UFPR DZUP 30 \\| ")
  # condição sem nenhum candidato: n_vouchers = 0 (fica visível que falta voucher)
  c3 <- d[d$codigo == "CTFB-03", ]
  expect_true(all(c3$n_vouchers == 0)); expect_true(all(is.na(c3$vouchers)))
  expect_true(all(is.na(d$vouchers[d$codigo %in% c("CTFB-04", "CTFB-05")])))
})

test_that("links dos vouchers: registro exato quando o GBIF achou; senão busca no conjunto da coleção", {
  i <- fx_ctfb_in()
  d <- anexar_vouchers(regras_ctfb(i$aus, i$dist, i$sin, i$cob), fx_vouchers())
  d$gbif_voucher_ids <- ifelse(d$codigo == "CTFB-01", " | 999 | ", NA)
  ch <- tibble::tibble(tag = "ufpr_dzup_coleoptera_01", gbif_key = "k-dzup")
  l <- links_vouchers(d, ch)
  p1 <- strsplit(l$vouchers_gbif[l$codigo == "CTFB-01"], SEP_VOUCHER, fixed = TRUE)[[1]]
  expect_equal(p1[1], "https://www.gbif.org/occurrence/search?dataset_key=k-dzup&catalog_number=CAT-20")
  expect_equal(p1[2], "https://www.gbif.org/occurrence/999")
  expect_equal(p1[3], "https://www.gbif.org/occurrence/search?dataset_key=k-dzup&catalog_number=CAT-04")
  p2 <- strsplit(l$vouchers_gbif[l$codigo == "CTFB-02"], SEP_VOUCHER, fixed = TRUE)[[1]]
  expect_equal(p2[1], "https://www.gbif.org/occurrence/search?dataset_key=k-dzup&catalog_number=DZUP%2030")
  expect_match(p2[2], "occurrence_id=urn%3Aocc%3A31$")
  expect_true(is.na(l$vouchers_gbif[l$codigo == "CTFB-04"]))
})

test_that("candidatos a voucher vêm da evidência de cada regra (SQL no DuckDB)", {
  skip_if_not_installed("duckdb")
  d <- file.path(tempdir(), "vouchers_sql"); dir.create(d, showWarnings = FALSE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  q <- function(sql, arq) DBI::dbExecute(con, sprintf("COPY (%s) TO '%s' (FORMAT PARQUET)", sql, file.path(d, arq)))
  q("SELECT * FROM (VALUES ('o1','colA','ausente_ctfb',NULL,'PR',true,'terra',false,false,false),
       ('o2','colB','ausente_ctfb',NULL,'SP',true,'terra',false,false,true),
       ('o3','colA','valido',1,'SC',true,'terra',false,false,false),
       ('o4','colA','valido',1,'SC',true,'mar',false,false,false),
       ('o5','colB','sinonimo',1,'SC',true,'terra',false,true,false))
     t(\"occurrenceID\",colecao,categoria_taxonomica,taxonid_ctfb,uf,tem_coord,geo_classe,erro_tipico,outlier_f,fora_jurisdicao)", "reg.parquet")
  q("SELECT * FROM (VALUES ('o1','colA','Novogenus','Bonus','UFPR','DZUP'),('o2','colB','Novogenus','bonus','MZSP','Col'),
       ('o3','colA','Calosoma','granulatum','UFPR','DZUP'),('o4','colA','Calosoma','granulatum','UFPR','DZUP'),
       ('o5','colB','Calosoma','granulatum','MZSP','Col'))
     t(\"occurrenceID\",colecao,genus,\"specificEpithet\",\"institutionCode\",\"collectionCode\")", "uni.parquet")
  q("SELECT * FROM (VALUES ('colA','UFPR'),('colB','MZSP')) t(colecao,instituicao)", "inst.parquet")
  snap <- file.path(d, "snap.duckdb"); unlink(snap)
  cs <- DBI::dbConnect(duckdb::duckdb(), snap)
  DBI::dbExecute(cs, "CREATE TABLE occurrence AS SELECT * FROM (VALUES ('o1','DZUP 1','Holotype'),('o3','DZUP 3',NULL),('o2','MZSP 2',NULL)) t(\"occurrenceID\",\"catalogNumber\",\"typeStatus\")")
  DBI::dbDisconnect(cs, shutdown = TRUE)
  v <- candidatos_voucher(con, file.path(d, "reg.parquet"), file.path(d, "uni.parquet"), snap, file.path(d, "inst.parquet"))
  expect_setequal(v$occurrenceID, c("o1", "o2", "o3"))                    # o4 no mar e o5 outlier não são evidência
  expect_equal(v$chave_voucher[v$occurrenceID == "o1"], "N|Novogenus bonus")
  expect_equal(v$chave_voucher[v$occurrenceID == "o3"], "U|1|SC")
  expect_false(v$dentro[v$occurrenceID == "o2"])                         # fora da jurisdição: só se faltar outro
  expect_equal(v$catalogNumber[v$occurrenceID == "o3"], "DZUP 3")
  expect_equal(v$instituicao[v$occurrenceID == "o2"], "MZSP")
  expect_equal(v$typeStatus[v$occurrenceID == "o1"], "Holotype")
  expect_equal(v$uf[v$occurrenceID == "o3"], "SC")
})

test_that("material-tipo é reconhecido pelo typeStatus", {
  expect_equal(eh_tipo(c("Holotype", "paratipo", "Syntype; Paratype", "not a type", "Não tipo", "", NA, "NONTYPE")),
               c(TRUE, TRUE, TRUE, FALSE, FALSE, FALSE, FALSE, FALSE))
})

test_that("CTFB-01 lista a série completa de espécimes do nome novo, por coleção, com o material-tipo", {
  i <- fx_ctfb_in()
  d <- anexar_vouchers(regras_ctfb(i$aus, i$dist, i$sin, i$cob), fx_vouchers())
  c1 <- d[d$codigo == "CTFB-01", ]
  expect_equal(c1$n_especimes_serie, 4); expect_equal(c1$n_colecoes_serie, 2)
  expect_equal(c1$material_tipo, "UFPR DZUP CAT-20 (Paratype)")
  expect_equal(c1$serie_especimes, "UFPR DZUP: CAT-20 (Paratype), CAT-04; MZSP Coleoptera: MZSP 5555, [sem catalogNumber; urn:occ:21]")
  # UF nova não ganha série (só vouchers)
  expect_true(all(is.na(d$serie_especimes[d$codigo != "CTFB-01"])))
  sl <- serie_longa(c1, tibble::tibble(tag = "ufpr_dzup_coleoptera_01", gbif_key = "k-dzup"))
  expect_equal(nrow(sl), 4)
  expect_equal(sl$material_tipo[sl$catalogNumber %in% "CAT-20"], "Paratype")
  expect_equal(sl$link_gbif[sl$catalogNumber %in% "CAT-04"], "https://www.gbif.org/occurrence/search?dataset_key=k-dzup&catalog_number=CAT-04")
  expect_match(sl$link_gbif[is.na(sl$catalogNumber)], "occurrence_id=urn%3Aocc%3A21$")
})

test_that("série com mais espécimes que o limite do texto avisa quantos faltam", {
  v <- tibble::tibble(chave_voucher = "N|Aus bus", occurrenceID = sprintf("u%03d", 1:70), colecao = "c1",
                      institutionCode = "INST", collectionCode = "C", catalogNumber = sprintf("%03d", 1:70))
  s <- serie_especimes(v)
  expect_equal(s$n_especimes_serie, 70)
  expect_match(s$serie_especimes, "e mais 10 \\(lista completa na planilha\\)$")
  expect_equal(nrow(jsonlite::fromJSON(s$serie_json)), 70)
})
