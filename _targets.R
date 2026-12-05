# arquitetura.md (proposta de 21/11/2026) -> pipeline. Cada etapa = função em R/ (ou script Python) + tar_target.
library(targets)
library(tarchetypes)

Sys.setenv(PATH = paste(path.expand("~/.local/quarto/bin"), Sys.getenv("PATH"), sep = ":"))  # Quarto local
tar_option_set(seed = 2026,  # seed fixo
               packages = c("dplyr", "sf"), format = "rds")
tar_source("R")

DB <- Sys.getenv("ANALISE_DB", "dados/biodiversidade.duckdb")
CTFB <- Sys.getenv("ANALISE_CTFB", "dados/ctfb/ctfb.duckdb")
f <- function(nome) file.path(INT, nome)
dir.create(INT, showWarnings = FALSE, recursive = TRUE)

list(
  # 1. Fontes e dados ---------------------------------------------------------
  # 1.1 descoberta de IPTs (rede; só roda se o arquivo não existir -> tar_invalidate(ipts_candidatos) para refazer)
  tar_target(ipt_sources_csv, "vendor/BiodiversidadeDB/ipt_sources.csv", format = "file"),
  tar_target(ipts_candidatos,
             if (file.exists("dados/ipts_candidatos.csv")) "dados/ipts_candidatos.csv" else
               rodar_python("python/descobrir_ipts.py", "dados/intermediarios/ipt_sources_original.csv", "dados/ipts_candidatos.csv"),
             format = "file", cue = tar_cue(mode = "never")),
  # 1.2 snapshot do DuckDB (gerado por scripts/atualizar_dados.sh: -update-sources + ingestão)
  tar_target(snapshot_duckdb, DB, format = "file"),
  # CTFB (fauna) em banco próprio (dados/ctfb/ctfb.duckdb), gerado com o BiodiversidadeDB e só a fonte do CTFB
  tar_target(ctfb_duckdb, CTFB, format = "file"),
  tar_target(snapshot_info, info_snapshot(snapshot_duckdb, ipt_sources_csv, ctfb_duckdb)),
  tar_target(prob_ipt, problemas_ipt(snapshot_duckdb, ipt_sources_csv)),

  # 2. Universo ---------------------------------------------------------------
  tar_target(universo, construir_universo(snapshot_duckdb, INT, ctfb_duckdb)),

  # 3. Taxonomia (Python, reaproveita ctfb_validator; CTFB = tabela taxon do mesmo snapshot)
  tar_target(taxonomia, rodar_python("python/validacao_taxonomica.py", ctfb_duckdb, universo$universo, f("taxonomia.parquet")),
             format = "file"),

  # 4. Geografia --------------------------------------------------------------
  tar_target(poligonos, baixar_poligonos(), format = "file"),
  tar_target(municipios, baixar_municipios(), format = "file"),
  tar_target(geo, geo_coordenadas(universo$universo, universo$sem_pais, poligonos, snapshot_duckdb, f("geo_coord.parquet")),
             format = "file"),                                                             # 4.1
  tar_target(erros, erros_tipicos(geo, municipios, saida = f("erros_coord.parquet")), format = "file"),  # 4.2
  tar_target(sem_pais, resumo_sem_pais(universo$sem_pais, geo)),
  # 4.5 unidades regionais: UF costeira no mar (setores por UF), ecorregião marinha (MEOW) e bacia (IBGE DHN250)
  tar_target(regioes, baixar_regioes(), format = "file"),
  tar_target(setores_mar, setores_marinhos_uf(poligonos), format = "file"),
  tar_target(regioes_coord, regioes_coordenadas(geo, setores_mar, regioes, poligonos, f("regioes_coord.parquet")), format = "file"),
  tar_target(geom_gbif, geometrias_gbif(setores_mar, regioes, f("geometrias_gbif.parquet")), format = "file"),
  tar_target(base, registros_base(universo$universo, taxonomia, geo, erros, f("registros_base.parquet"), regioes = regioes_coord),
             format = "file"),
  tar_target(outliers, outliers_especie(base, f("outliers.parquet")), format = "file"),      # 4.3
  # 4.4 distribuição do CTFB por UF via {faunabr} (e conferência com a taxon_distribution do BiodiversidadeDB)
  tar_target(ctfb_uf, ctfb_uf_faunabr(), format = "file"),
  tar_target(conf_faunabr, confere_faunabr(ctfb_uf, ctfb_duckdb)),
  tar_target(ctfb_atrib, ctfb_atributos_faunabr(ctfb_uf, saida = f("ctfb_atributos.parquet")), format = "file"),  # hábitat, países
  tar_target(registros, registros_finais(base, outliers, ctfb_uf, f("registros.parquet")), format = "file"),  # 4.4
  tar_target(dados, carregar_registros(registros), format = "parquet"),
  # coleções independentes = instituições distintas (R/instituicoes.R; correções em dados/instituicoes_correcoes.csv)
  tar_target(inst_correcoes, "dados/instituicoes_correcoes.csv", format = "file"),
  tar_target(instituicoes, {inst_correcoes; ipts_candidatos; instituicoes_colecoes(universo$universo)}, format = "file"),
  tar_target(distribuicao, distribuicao_corrigida(registros, ctfb_uf, instituicoes)),     # 6.4 (terra + mar pela UF costeira)
  tar_target(dist_bacias, distribuicao_bacias(registros, ctfb_atrib, instituicoes)),      # 6.8 bacias (água doce)
  tar_target(hab_marinho, habitat_marinho(registros, ctfb_atrib, instituicoes)),          # 6.9 hábitat marinho
  tar_target(tipos_col, material_tipo_colecoes(registros, snapshot_duckdb, instituicoes)), # 6.10 material-tipo
  tar_target(dom_marinho, dominio_marinho(registros, instituicoes)),                      # 6.11 domínio marinho (MEOW)

  # 5. Coleções ---------------------------------------------------------------
  tar_target(tab_universo, tabela_universo(universo$contagem)),
  tar_target(tab_taxonomica, tabela_taxonomica(dados)),
  tar_target(tab_geografica, tabela_geografica(dados)),
  tar_target(tab_jurisdicao, tabela_jurisdicao(dados)),                                      # 4.1 quatro zonas
  tar_target(resumo, resumo_colecao(dados)),                                                 # 5.1
  tar_target(sinalizados, tabela_sinalizados(dados)),
  tar_target(desfechos, c("prob_tax", "prob_geo", "prob_comb")),
  tar_target(modelos, modelo_colecoes(dados, desfechos), pattern = map(desfechos), iteration = "list"),  # 5.2/5.3
  tar_target(sens_zee, modelo_colecoes(dplyr::mutate(dados, prob_geo = prob_geo_zee), "prob_geo")),
  tar_target(sens_12mn, modelo_colecoes(dplyr::mutate(dados, prob_geo = prob_geo_12mn), "prob_geo")),  # critério anterior
  tar_target(grupo_decada, por_grupo_decada(dados)),                                         # 5.4

  # Figuras -------------------------------------------------------------------
  tar_target(fig_mapa, salvar_fig(fig_mapa_brasil(dados, poligonos), "mapa_brasil_categorias", 11, 8), format = "file"),
  tar_target(fig_hex, salvar_fig(fig_hexbin(dados, poligonos), "mapa_hexbin_problemas", 8, 8), format = "file"),
  tar_target(fig_rank, salvar_fig(fig_forest(modelos), "ranking_colecoes_forest", 11, 10), format = "file"),
  tar_target(fig_gd, salvar_fig(fig_grupo_decada(grupo_decada), "problemas_grupo_decada", 11, 5), format = "file"),

  # 6. Retroalimentação lista <-> coleção ---------------------------------------
  tar_target(cobertura, cobertura_ctfb(registros, ctfb_duckdb)),                                # 6.1
  tar_target(discordancia, discordancia_colecoes(registros)),                                   # 6.2
  tar_target(nomes_ausentes, rodar_python("python/nomes_ausentes.py", ctfb_duckdb, registros, universo$universo, instituicoes,
                                          file.path(OUT, "tabelas", "nomes_ausentes.csv")), format = "file"),  # 6.3
  tar_target(resumo_ausentes, resumo_nomes_ausentes(nomes_ausentes)),
  tar_target(ident_recente, ano_identificacao(registros, snapshot_duckdb)),                     # 6.6
  tar_target(cob_alin, cobertura_alinhamento(cobertura, dados)),                                # 6.7
  tar_target(fig_cob, salvar_fig(fig_cobertura(cobertura), "cobertura_ctfb_por_classe", 9, 6), format = "file"),
  tar_target(fig_ident_rec, salvar_fig(fig_ident(ident_recente), "problema_por_decada_identificacao", 7, 5), format = "file"),
  tar_target(fig_ca, salvar_fig(fig_cob_alin(cob_alin), "cobertura_x_alinhamento", 7, 6), format = "file"),

  # 7. Apoio ao artigo ---------------------------------------------------------
  tar_target(nomes_dist, nomes_distintos(registros, universo$universo)),
  tar_target(erro_inadeq, erro_vs_inadequado(registros, nomes_ausentes, universo$universo)),
  tar_target(sens_repat, sensibilidade_repatriados(dados)),
  tar_target(lacunas, lacunas_inventario(distribuicao)),
  tar_target(fig_lac, salvar_fig(fig_lacunas(lacunas, poligonos), "lacunas_inventario_por_uf", 7, 7), format = "file"),
  tar_target(fig_reg, salvar_fig(fig_regioes(distribuicao, dist_bacias, setores_mar, regioes), "novidades_mar_e_bacias", 12, 7),
             format = "file"),                                                                # 4.5 / 6.4 / 6.8

  # 8. Conformidade com o Darwin Core e saúde dos IPTs (skills de edalcin/biodiversityDataSkills) -------------
  # Rede: só baixa de novo se a saída ainda não existe (apague o arquivo para refazer)
  tar_target(conf_dwc_arq, {
    saida <- file.path(OUT, "tabelas", "conformidade_dwc_colecoes.csv")
    if (!file.exists(saida)) rodar_python("python/conformidade_dwc.py", snapshot_duckdb, universo$universo, file.path(OUT, "tabelas"), 4)
    saida}, format = "file"),
  tar_target(conf_dwc_termos, {conf_dwc_arq; file.path(OUT, "tabelas", "conformidade_dwc_termos.csv")}, format = "file"),
  tar_target(ipt_saude, {
    saida <- file.path(OUT, "tabelas", "ipt_saude_achados.csv")
    if (!file.exists(saida)) rodar_python("python/saude_ipt.py", snapshot_duckdb, universo$universo, file.path(OUT, "tabelas"))
    saida}, format = "file"),
  tar_target(conf, conformidade_dwc(conf_dwc_arq, conf_dwc_termos, ipt_saude, resumo)),
  tar_target(fig_conf, salvar_fig(fig_conformidade(conf), "conformidade_dwc", 7, 5), format = "file"),

  # 9. Recorte pelo território brasileiro inteiro (terra, mar, plataforma estendida); saídas em output/recorte/
  # e f("recorte_registros.parquet") para o COL-05. Para se o teste das ilhas oceânicas falhar.
  tar_target(recorte, executar_recorte(universo$universo, registros, ctfb_uf, ctfb_duckdb, instituicoes, snapshot_duckdb),
             format = "file"),

  # 10. Sistema de recomendações coleções <-> CTFB (recomendacoes.md) ---------------------------------
  # data da rodada: reavaliada sempre, para que histórico e periodicidade avancem mês a mês
  tar_target(data_rodada, Sys.Date(), cue = tar_cue(mode = "always")),
  tar_target(sis_destinatarios, file.path(SIS, "destinatarios.csv"), format = "file"),
  tar_target(sis_hierarquia, file.path(SIS, "hierarquia_extra.csv"), format = "file"),
  tar_target(sis_problemas_pub, file.path(SIS, "problemas_publicacao.csv"), format = "file"),
  tar_target(sis_respostas, file.path(SIS, "respostas.csv"), format = "file"),
  # COL-05 usa o erro estrito da análise principal (fora_jurisdicao, decisão de 04/12/2026); o recorte territorial
  # (dados/intermediarios/recorte_registros.parquet; etapa 9) e terra + ZEE ficam como reserva para registros antigos. O md5 faz recs_col rodar de novo quando o arquivo aparece ou muda.
  tar_target(recorte_md5, {recorte; p <- f("recorte_registros.parquet"); if (file.exists(p)) unname(tools::md5sum(p)) else NA_character_},
             cue = tar_cue(mode = "always")),
  tar_target(recs_col, {ipt_saude; conf_dwc_arq; recorte_md5; sis_problemas_pub; recs_colecoes(registros, universo$universo, nomes_ausentes, distribuicao,
                                                               snapshot_duckdb, conf, prob_ipt,
                                                               recorte_registros = f("recorte_registros.parquet"))}),
  tar_target(recs_ctf, {cobertura; recs_ctfb(registros, universo$universo, nomes_ausentes, distribuicao, ctfb_duckdb, instituicoes,
                                                  snapshot_db = snapshot_duckdb, bacias = dist_bacias, habitat = hab_marinho,
                                                  tipos = tipos_col, dominio = dom_marinho)}),  # 10.2 + vouchers (CTFB-01/02/03/08-11)
  tar_target(recs_gbif_in, {sis_destinatarios; sis_hierarquia; recs_para_gbif(recs_col, recs_ctf, geometrias = geom_gbif)}, format = "file"),
  # rede (api.gbif.org): roda no computador do Walter; respostas em cache por 25 dias em dados/sistema/cache_gbif/
  tar_target(recs_gbif, rodar_python("python/conferencia_gbif.py", recs_gbif_in, f("gbif_conferencia.parquet")), format = "file"),
  tar_target(recs, {sis_respostas; sis_destinatarios; recomendacoes_rodada(recs_col, recs_ctf, ler_gbif(recs_gbif), data_rodada)}),
  tar_target(saidas_dest, {sis_destinatarios; sis_hierarquia; saidas_destinatarios(recs, info_ctfb_relatorio(snapshot_info, ctfb_uf), data_rodada)},
             format = "file"),
  # 10.7 Portal (portal/): a rodada inteira em output/portal/AAAA-MM/, importada com `python -m portal importar-rodada`
  tar_target(portal_rodada, {sis_hierarquia; exportar_portal(recs, info_ctfb_relatorio(snapshot_info, ctfb_uf), data_rodada)},
             format = "file"),

  # Relatório -----------------------------------------------------------------
  tar_quarto(relatorio, "relatorio.qmd", quiet = FALSE),
  tar_quarto(artigo, "artigo.qmd", quiet = FALSE)
)
