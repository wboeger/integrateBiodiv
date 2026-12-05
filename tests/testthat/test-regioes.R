# arquitetura.md: 4.5 Unidades regionais (UF costeira no mar, ecorregião marinha, bacia) e sugestões CTFB-08/09/10
# Pedido do Walter, 05/12/2026. Polígonos fictícios, sem rede.
source(file.path(raiz, "R", "geografia.R")); source(file.path(raiz, "R", "regioes.R"))

quad <- function(x0, x1, y0, y1)
  sf::st_sfc(sf::st_polygon(list(rbind(c(x0, y0), c(x1, y0), c(x1, y1), c(x0, y1), c(x0, y0)))), crs = 4326)

# duas UFs costeiras, uma ao norte (NN) e outra ao sul (SS), com o mar a leste
ufs_teste <- function() sf::st_sf(SIGLA_UF = c("NN", "SS"), geometry = c(quad(-50, -45, -8, -5), quad(-50, -45, -11, -8)))
mar_teste <- function() list(quad(-45, -40, -12, -4))

test_that("setores marinhos: o mar defronte de cada UF fica com essa UF", {
  set <- construir_setores(ufs_teste(), mar_teste(), passo_km = 50)
  expect_setequal(set$SIGLA_UF, c("NN", "SS"))
  pts <- sf::st_as_sf(data.frame(lon = c(-44, -44, -41), lat = c(-6, -10, -6.5)), coords = c("lon", "lat"), crs = 4326)
  j <- sf::st_intersects(pts, set)
  expect_equal(set$SIGLA_UF[vapply(j, `[`, 1L, FUN.VALUE = 1L)], c("NN", "SS", "NN"))
})

test_that("classificar_regioes: UF costeira e mar aberto no mar; bacia em terra", {
  set <- construir_setores(ufs_teste(), mar_teste(), passo_km = 50)
  names(set) <- tolower(names(set)); sf::st_geometry(set) <- "geometry"
  meso <- sf::st_sf(cd_mesorh = c("M1", "M2"), nm_mesorh = c("Rio Norte", "Rio Sul"), cd_macrorh = c("A", "A"),
                    nm_macrorh = c("Atlântico Teste", "Atlântico Teste"), geometry = c(quad(-50, -45, -8, -5), quad(-50, -45, -11, -8)))
  meow <- sf::st_sf(ecoregion = c("Northeastern Brazil", "Eastern Brazil"), eco_code = 1:2,
                    geometry = c(quad(-45, -43, -8, -4), quad(-45, -43, -12, -8)))
  reg <- list(setores = set, meow = meow, macro = NULL, meso = meso, terra = sf::st_union(ufs_teste()))
  g <- tibble::tibble(lat = c(-6, -10, -6, -6, -9), lon = c(-47, -47, -44.99, -41, -44.5), inc = NA_real_,
                      classe = c("terra", "terra", "mar_territorial", "zee", "aguas_interiores"),
                      uf = c("NN", "SS", NA, NA, NA))
  r <- classificar_regioes(g, reg)
  expect_equal(r$cd_mesorh, c("M1", "M2", NA, NA, NA))
  expect_equal(r$nm_macrorh[1:2], c("Atlântico Teste", "Atlântico Teste"))
  expect_equal(r$uf_mar, c(NA, NA, "NN", "NN", "SS"))
  # fora dos polígonos da MEOW: a ecorregião mais próxima, marcada
  expect_equal(r$ecorregiao_marinha, c(NA, NA, "Northeastern Brazil", "Northeastern Brazil", "Eastern Brazil"))
  expect_equal(r$meow_por_proximidade, c(FALSE, FALSE, FALSE, TRUE, FALSE))
  expect_equal(r$provincia_marinha[3], "Tropical Southwestern Atlantic")
  expect_equal(r$dominio_ctfb[5], "Eastern Brazil")
  # mar aberto = a >= 5 km da terra: o ponto a ~1 km da costa não conta
  expect_equal(r$mar_aberto, c(FALSE, FALSE, FALSE, TRUE, TRUE))
})

test_that("wkt simplificado é um (multi)polígono que o GBIF aceita", {
  w <- wkt_simplificado(quad(-45, -40, -12, -4))
  expect_match(w, "^MULTIPOLYGON")
  expect_lt(nchar(w), 2000)
})

test_that("CTFB-08 (bacia), CTFB-09 (hábitat marinho) e CTFB-10 (material-tipo) com vouchers por condição", {
  bac <- tibble::tibble(taxonid = c("1", "1", "2"), especie = c("Astyanax a", "Astyanax a", "Hypostomus b"),
                        classe = "Actinopterygii", ordem = c("Characiformes", "Characiformes", "Siluriformes"),
                        familia = c("Characidae", "Characidae", "Loricariidae"), cd_mesorh = c("M1", "M2", "M1"),
                        nm_mesorh = c("Rio Norte", "Rio Sul", "Rio Norte"), nm_macrorh = "Atlântico Teste",
                        n_registros = c(10, 2, 5), n_colecoes = c(2, 1, 2), n_instituicoes = c(2, 1, 2), n_localidades = c(4, 2, 3),
                        colecoes = "colA; colB", status = c("forte", "fraca", "forte"))
  hab <- tibble::tibble(taxonid = "3", especie = "Uca c", classe = "Malacostraca", ordem = "Decapoda", familia = "Ocypodidae",
                        habitat_ctfb = "AGUA_DOCE", n_registros = 6, n_colecoes = 2, n_instituicoes = 2, n_localidades = 3,
                        colecoes = "colA; colC", ufs_costeiras = "BA", status = "forte")
  tip <- tibble::tibble(taxonid = c("1", "1"), especie = "Astyanax a", classe = "Actinopterygii", ordem = "Characiformes",
                        familia = "Characidae", occurrenceID = c("t1", "t2"), colecao = "colA", instituicao = "INST A",
                        institutionCode = "IA", collectionCode = "PEIXES", catalogNumber = c("100", "101"),
                        typeStatus = c("Holotype", "Paratype"), nome_publicado = "Astyanax a", uf = "NN")
  d <- regras_ctfb(bac = bac, hab = hab, tip = tip)
  expect_equal(sort(unique(d$codigo)), c("CTFB-08", "CTFB-09", "CTFB-10"))
  c8 <- d[d$codigo == "CTFB-08", ]
  expect_equal(nrow(c8), 2)                       # só as bacias com evidência forte
  expect_setequal(c8$cd_mesorh, "M1")
  expect_match(c8$detalhe[1], "não tem campo de bacia", fixed = TRUE)
  expect_match(d$detalhe[d$codigo == "CTFB-09"], "substrato marinho", fixed = TRUE)
  c10 <- d[d$codigo == "CTFB-10", ]
  expect_equal(c10$n_registros, 2); expect_equal(c10$confianca_base, "informativa")
  v <- tibble::tibble(chave_voucher = c("B|1|M1", "B|1|M1", "H|3", "T|1", "T|1"), occurrenceID = c("a", "b", "c", "t1", "t2"),
                      colecao = c("colA", "colB", "colC", "colA", "colA"), instituicao = c("INST A", "INST B", "INST C", "INST A", "INST A"),
                      institutionCode = c("IA", "IB", "IC", "IA", "IA"), collectionCode = NA, catalogNumber = c("1", "2", "3", "100", "101"),
                      typeStatus = c(NA, NA, NA, "Holotype", "Paratype"), uf = NA, dentro = TRUE)
  a <- anexar_vouchers(d, v)
  expect_equal(a$n_vouchers[a$codigo == "CTFB-08" & a$taxonid == "1"], 2)
  expect_equal(a$n_vouchers[a$codigo == "CTFB-08" & a$taxonid == "2"], 0)   # sem candidato: fica visível
  expect_equal(a$vouchers[a$codigo == "CTFB-09"], "IC 3")
  expect_match(a$vouchers[a$codigo == "CTFB-10"], "^IA 100 \\(Holotype\\)")
  expect_equal(a$n_especimes_serie[a$codigo == "CTFB-10"], 2)               # série completa dos tipos
})

test_that("UF nova sustentada por registros no mar avisa que a UF é a costeira defronte", {
  dist <- tibble::tibble(taxonid = c("5", "5"), especie = "Mar a", classe = "Actinopterygii", ordem = "Perciformes", familia = "X",
                         uf = c("BA", "SE"), status = c("confirmada", "nova_forte"), n_registros = c(3, 4), n_registros_mar = c(0, 4),
                         n_colecoes = 2, n_instituicoes = 2, n_localidades = 3, colecoes = "colA")
  d <- regras_ctfb(dist = dist)
  expect_match(d$detalhe[d$codigo == "CTFB-02"], "UF costeira defronte", fixed = TRUE)
  expect_equal(d$n_registros_mar[d$codigo == "CTFB-02"], 4)
})

test_that("SQL: mar conta para a UF costeira; bacias, substrato marinho, material-tipo e vouchers B|/H|", {
  skip_if_not_installed("duckdb")
  d <- file.path(tempdir(), "regioes_sql"); dir.create(d, showWarnings = FALSE)
  out <- file.path(d, "out"); dir.create(out, showWarnings = FALSE)
  con <- DBI::dbConnect(duckdb::duckdb()); on.exit(DBI::dbDisconnect(con, shutdown = TRUE))
  q <- function(sql, arq) DBI::dbExecute(con, sprintf("COPY (%s) TO '%s' (FORMAT PARQUET)", sql, file.path(d, arq)))
  # sp 1 (peixe de água doce) em terra, bacia M1, três localidades, duas instituições
  # sp 2 (marinha, sem 'marinho' no CTFB) no mar aberto defronte de BA, três localidades, duas instituições
  # sp 3 anfíbio no mar: não conta
  q("SELECT * FROM (VALUES
     ('o1','colA',1,'Astyanax a','Actinopterygii','valido','terra','BA','BA',-12.0,-40.0,false,'M1','Rio Norte','A','Atlântico',NULL),
     ('o2','colB',1,'Astyanax a','Actinopterygii','valido','terra','BA','BA',-12.1,-40.1,false,'M1','Rio Norte','A','Atlântico',NULL),
     ('o3','colB',1,'Astyanax a','Actinopterygii','sinonimo','terra','BA','BA',-12.2,-40.2,false,'M1','Rio Norte','A','Atlântico',NULL),
     ('o4','colA',2,'Mar b','Malacostraca','valido','zee',NULL,'BA',-13.0,-37.0,true,NULL,NULL,NULL,NULL,'Eastern Brazil'),
     ('o5','colB',2,'Mar b','Malacostraca','valido','mar_territorial',NULL,'BA',-13.1,-38.8,true,NULL,NULL,NULL,NULL,'Eastern Brazil'),
     ('o6','colB',2,'Mar b','Malacostraca','valido','zee',NULL,'BA',-13.2,-37.2,true,NULL,NULL,NULL,NULL,'Eastern Brazil'),
     ('o7','colA',3,'Rana c','Amphibia','valido','mar_territorial',NULL,'BA',-13.3,-38.9,true,NULL,NULL,NULL,NULL,'Eastern Brazil'))
   t(\"occurrenceID\",colecao,taxonid_ctfb,nome_validado,classe,categoria_taxonomica,geo_classe,uf,uf_dist,lat,lon,mar_aberto,
     cd_mesorh,nm_mesorh,cd_macrorh,nm_macrorh,ecorregiao_marinha)", "reg0.parquet")
  q(sprintf("SELECT *, CASE WHEN ecorregiao_marinha IS NOT NULL THEN 'Tropical Southwestern Atlantic' END AS provincia_marinha, ecorregiao_marinha AS dominio_ctfb, NULL::VARCHAR AS ordem, true AS tem_coord, false AS erro_tipico, false AS outlier_f, false AS fora_jurisdicao FROM read_parquet('%s')",
            file.path(d, "reg0.parquet")), "reg.parquet")
  q("SELECT * FROM (VALUES ('1','Astyanax a','Actinopterygii','Characiformes','Characidae','AGUA_DOCE',false,true),
                           ('2','Mar b','Malacostraca','Decapoda','X','AGUA_DOCE',false,true),
                           ('3','Rana c','Amphibia','Anura','Ranidae','TERRESTRE',false,false))
     t(taxonid,especie,classe,ordem,familia,habitat_ctfb,marinho,agua_doce)", "atr.parquet")
  q("SELECT * FROM (VALUES ('1','PR','Astyanax a','Actinopterygii','Characiformes','native')) t(taxonid,uf,especie,classe,ordem,origem)", "ctfb_uf.parquet")
  q("SELECT * FROM (VALUES ('colA','INST A'),('colB','INST B')) t(colecao,instituicao)", "inst.parquet")
  reg <- file.path(d, "reg.parquet"); inst <- file.path(d, "inst.parquet")
  dc <- distribuicao_corrigida(reg, file.path(d, "ctfb_uf.parquet"), inst, dir = out)
  t2 <- dc$tabela[dc$tabela$taxonid == "2", ]
  expect_equal(t2$uf, "BA"); expect_equal(t2$status, "nova_forte"); expect_equal(t2$n_registros_mar, 3)
  expect_false("3" %in% dc$tabela$taxonid)                                   # anfíbio no mar não é evidência
  b <- distribuicao_bacias(reg, file.path(d, "atr.parquet"), inst, dir = out)
  expect_equal(nrow(b$tabela), 1); expect_equal(b$tabela$status, "forte"); expect_equal(b$tabela$cd_mesorh, "M1")
  h <- habitat_marinho(reg, file.path(d, "atr.parquet"), inst, dir = out)
  expect_equal(h$tabela$taxonid, "2"); expect_equal(h$tabela$status, "forte"); expect_equal(h$tabela$ufs_costeiras, "BA")
  q("SELECT * FROM (VALUES ('o1','colA','Astyanax','a','IA','P'),('o2','colB','Astyanax','a','IB','P'),('o3','colB','Astyanax','a','IB','P'),
       ('o4','colA','Mar','b','IA','C'),('o5','colB','Mar','b','IB','C'),('o6','colB','Mar','b','IB','C'),('o7','colA','Rana','c','IA','H'))
     t(\"occurrenceID\",colecao,genus,\"specificEpithet\",\"institutionCode\",\"collectionCode\")", "uni.parquet")
  snap <- file.path(d, "snap.duckdb"); unlink(snap)
  cs <- DBI::dbConnect(duckdb::duckdb(), snap)
  DBI::dbExecute(cs, "CREATE TABLE occurrence AS SELECT * FROM (VALUES ('o1','P 1','Holotype','IA','P','Astyanax a'),
                      ('o2','P 2',NULL,'IB','P','Astyanax a'),('o4','C 4',NULL,'IA','C','Mar b')) t(\"occurrenceID\",\"catalogNumber\",\"typeStatus\",\"institutionCode\",\"collectionCode\",\"scientificName\")")
  DBI::dbDisconnect(cs, shutdown = TRUE)
  v <- candidatos_voucher(con, reg, file.path(d, "uni.parquet"), snap, inst)
  expect_setequal(v$chave_voucher[v$occurrenceID == "o1"], c("U|1|BA", "B|1|M1"))
  expect_setequal(v$chave_voucher[v$occurrenceID == "o4"], c("U|2|BA", "H|2", "D|2|Eastern Brazil"))
  expect_false(any(v$occurrenceID == "o7"))
  dm <- dominio_marinho(reg, inst, dir = out)
  expect_equal(dm$tabela$ecorregiao_marinha, "Eastern Brazil"); expect_equal(dm$tabela$status, "forte")
  expect_equal(dm$tabela$dominios_ctfb, "Eastern Brazil; Tropical Southwestern Atlantic")
  expect_true("D|2|Eastern Brazil" %in% v$chave_voucher[v$occurrenceID == "o4"])
  tp <- material_tipo_colecoes(reg, snap, inst, dir = out)
  expect_equal(tp$tabela$occurrenceID, "o1"); expect_equal(tp$tabela$typeStatus, "Holotype")
})

test_that("CTFB-11: domínio biogeográfico marinho (MEOW) com ecorregião, província e ilhas oceânicas", {
  expect_equal(norm_eco(c("Fernando de Noronha and Atol das Rocas", "Trindade and Martim Vaz Islands"))[2],
               norm_eco("Trindade and Martin Vaz Islands"))
  dom <- tibble::tibble(taxonid = c("7", "7"), especie = "Mar d", classe = "Actinopterygii", ordem = "P", familia = "F",
                        ecorregiao_marinha = c("Fernando de Naronha and Atoll das Rocas", "Eastern Brazil"),
                        provincia_marinha = "Tropical Southwestern Atlantic", dominio_ctfb = c("Fernando de Naronha and Atoll das Rocas", "Eastern Brazil"),
                        n_registros = c(5, 1), n_colecoes = c(2, 1), n_instituicoes = c(2, 1), n_localidades = c(3, 1),
                        colecoes = "colA; colB", ufs_costeiras = "PE", status = c("forte", "fraca"),
                        dominios_ctfb = c("Fernando de Naronha and Atoll das Rocas; Tropical Southwestern Atlantic; Oceanic islands",
                                          "Eastern Brazil; Tropical Southwestern Atlantic"))
  d <- regras_ctfb(dom = dom)
  expect_equal(nrow(d), 1); expect_equal(d$codigo, "CTFB-11")
  expect_match(d$detalhe, "Oceanic islands", fixed = TRUE); expect_match(d$detalhe, "pode já estar marcado", fixed = TRUE)
  v <- tibble::tibble(chave_voucher = "D|7|Fernando de Naronha and Atoll das Rocas", occurrenceID = "x", colecao = "colA",
                      instituicao = "A", institutionCode = "IA", collectionCode = NA, catalogNumber = "9", typeStatus = NA, uf = "PE", dentro = TRUE)
  expect_equal(anexar_vouchers(d, v)$vouchers, "IA 9")
})
