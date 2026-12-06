# Escolhas de análise e justificativas

Este arquivo registra o que a `arquitetura.md` deixou em aberto e como o código resolveu.
O CTFB é a única referência em todas as etapas.

```mermaid
flowchart LR
  A[ipt_sources.csv local] --> B[BiodiversidadeDB: biodiversidade.duckdb]
  C[CTFB fauna: ctfb.duckdb] --> D
  B --> E[universo: Animalia, espécime preservado, Brasil]
  E --> D[taxonomia contra o CTFB]
  E --> F[geografia: terra, 12 mn, ZEE]
  F --> G[erros típicos]
  G --> H[outlier por espécie]
  D --> I[registros: três desfechos]
  H --> I
  I --> J[GLMM por coleção]
  I --> K[distribuição corrigida do CTFB]
  I --> L[cobertura, discordância, nomes ausentes, identificação recente]
  J --> M[relatorio.qmd]
  K --> M
  L --> M
  P[planilhas aprovadas: coleções sem IPT] -.->|"universo_todos, origem = planilha"| D
```

## Dados
- **Coleção** = recurso IPT (`ingest_runs.source`). A instituição fica como análise secundária.
- **CTFB em banco próprio** (`dados/ctfb/ctfb.duckdb`). Os `taxonID` da fauna colidem com os da
  Flora no banco principal e a carga do catálogo falhava por chave estrangeira. Só espécie e
  abaixo são carregados (regra do BiodiversidadeDB); a tabela de tipos do CTFB veio vazia.
- **Fontes**: 21 mortas e 215 só de plantas/fungos saíram do `ipt_sources.csv` local; 170 endereços
  foram corrigidos para `/colecoes-cientificas/`. Os logs estão em `dados/intermediarios/`.
- **71 IPTs candidatos aprovados** em 22/11/2026 (zoológicos, ainda não listados; 1,25 milhão de
  registros declarados) foram adicionados ao CSV local e ingeridos à parte (`ipt_sources_aprovados.csv`):
  63 com sucesso, 8 com erro de fonte malformada (três herbários REFLORA entre eles). O universo
  passou de 282 para 325 coleções e de 2,70 para 3,13 milhões de registros.
- **Linhas malformadas** (arquivos do INPA têm colunas deslocadas na origem): a ingestão rejeita e
  conta; uma fonte com dois lotes 100% rejeitados é abandonada.

- **SiBBr como nó de infraestrutura** (02/12/2026, `arquitetura.md`, decisão 18): o IPT do SiBBr é
  lido como qualquer outro IPT; registros vistos no SiBBr e no GBIF são os mesmos da coleção e não
  contam como evidência independente. Coleções de outros IPTs entram igualmente; a coluna
  `repositorio` de `ipts_candidatos.csv` registra a origem. Nenhuma mudança no código.

## Taxonomia
- Epítetos abertos (sp., cf., aff., indet.) contam como gênero e saem do numerador de problema.
- "Ausente no CTFB" mistura grafia errada, espécie que falta na lista e morfoespécie; a etapa 6.3
  separa os casos (variante de grafia, epíteto em outro gênero, gênero fora do CTFB, candidato a
  omissão).

## Geografia
- Quatro zonas (04/12/2026): terra e águas interiores / mar territorial / ZEE e plataforma continental /
  fora da jurisdição. Círculo de incerteza que toca a área válida não conta como fora.
- Desfecho geográfico = país declarado Brasil × coordenadas fora da jurisdição (anfíbios: fora da terra e
  águas interiores); só isso é erro estrito. Terra + 12 mn e terra + ZEE são sensibilidade (ver seção de 04/12/2026).
- Erros típicos (diagnóstico separado): CoordinateCleaner e centroides de UF e município a 1 km.
- **Outlier**: unidade = localidade única da espécie a 0,01° (evita pseudorreplicação por lotes),
  mínimo de 7 localidades, `cc_outl` por quantil com múltiplo 5, só registros dentro do Brasil e sem
  erro típico, com nome validado.

## Comparação entre coleções
- GLMM binomial `P(problema) ~ grupo + década + região + log(n) + (1 | coleção)`. Termos com menos
  de dois níveis saem. O efeito aleatório encolhe coleções pequenas. Sensibilidade: GLM com coleção
  fixa (n ≥ 200) e correlação de Spearman com os BLUPs.

## Retroalimentação
- **Distribuição corrigida**: só registros validados (coordenadas, terra, sem erro típico, sem
  outlier, nome válido ou sinônimo). `nova_forte` = ≥2 coleções e ≥3 localidades. O CTFB nunca perde UF.
- **Discordância**: espécie com ≥2 coleções em que uma usa o válido e outra, sinônimo.
- **Identificação recente**: ano de `dateIdentified` entre 1900 e 2026; só ~330 mil registros têm data.

## Artigo
- **{faunabr} 1.1.2** (CRAN) fornece a distribuição por UF e a versão do CTFB (1.58) para o passo 4.4; a
  `taxon_distribution` do BiodiversidadeDB só confere (99,2% dos pares do arquivo estão no {faunabr}).
- **Erro estrito x inadequado** (Zizka et al. 2020): ver `R/artigo.R`. Estrito: coordenada inválida, zero,
  lat = lon, ou fora do Brasil em registro declarado do Brasil; nome malformado ou variante de grafia.
  Inadequado: estrito mais centroides, capitais, instituição, outlier, fora da UF do CTFB, nome desatualizado
  ou sem resolução.
- **Repatriados**: três IPTs reúnem espécimes brasileiros de coleções estrangeiras; resultados gerais mudam
  pouco sem eles (`sensibilidade_repatriados`).
- **Categorias por nome distinto** para comparar com Zermoglio et al. (2016), que contam cadeias de nome.

## Limites
Dados publicados no IPT, não o acervo físico. Um snapshot não mede a velocidade da
retroalimentação. Outlier e "fora da UF" são sinais, não prova de erro. 153 IPTs candidatos
(71 zoológicos) em `dados/ipts_candidatos.csv` aguardam aprovação.

## Correções após revisão (22/11/2026)

- **Autoria divergente não é homonímia.** O validator devolve "Divergência de autoria / homonímia" quando a string de autor da coleção difere da do CTFB (formato, codificação ou autor diferente). Esses nomes são reavaliados sem autoria; se resta um único conceito no CTFB, valem a categoria válido ou sinônimo e a coluna `autoria_divergente`. "Homônimo/ambíguo" ficou só para homonímia real (9.254 registros, antes 90.777).
- **Prefixo de família no gênero.** A `mzusp_ornitologia_01` traz "Família Gênero" em `genus` e `scientificName` (76.784 registros). O prefixo é removido antes da validação. Aves passaram de 45% para 87,8% de nomes válidos; a coleção, de quase 0% para 96,2%.
- **Reino inválido.** Lagartos do MZUSP (`kingdom` com lixo de deslocamento de coluna) e Hemiptera da UFPR (`Animallia`) ficavam fora do universo. O reino agora é normalizado e, se inválido, vem do nome ou do gênero no CTFB (só quando o gênero tem um único reino).
- **Categorias zeradas.** Variante ortográfica, duvidoso e mal-aplicado não ocorrem porque o CTFB só traz `accepted` e `synonym`.
- **C1.** Spearman entre cobertura e alinhamento: -0,23 (P = 0,46, 13 classes). Resultado exploratório.

## Conformidade com o Darwin Core e saúde dos IPTs (23/11/2026)

- **Referência.** Skills de https://github.com/edalcin/biodiversityDataSkills (clone em `vendor/biodiversityDataSkills`). A lista de termos vem de `darwin-core/references/term_versions.csv` (457 termos, incluindo `dcterms`); a do `all_dwc_vertical.csv` omitiria o termo `type`. O vocabulário de `basisOfRecord` é o recomendado nessa tabela.
- **Pacote.** Re-download do DwC-A de cada coleção do universo para avaliar o que o banco não guarda (`meta.xml`, termos fora do padrão, EML). Arquivo apagado após a avaliação.
- **Valores.** Avaliados no arquivo bruto, não no banco, porque a carga normaliza e rejeita linhas. Critérios: preenchimento e validade de `occurrenceID`, `basisOfRecord`, `scientificName`, autoria, `eventDate` (ISO 8601), `countryCode` (ISO alfa-2), coordenadas (numéricas e no intervalo) e campos de coleta.
- **Autoria.** Verificação de formato ("Autor, ano" ou "(Autor, ano)"), não de correção nomenclatural; não substitui um parecer do ICZN.
- **Proveniência.** Lida no EML (criador, contato, data de publicação, métodos, citação, identificador de versão), no sentido de quem, quando e como do W3C PROV. Não gera PROV.
- **IPT.** `ipt_health.py check`, só leitura, sem credenciais, em cada servidor que publica uma coleção do universo. A ação `publish` da skill nunca é usada.
- **Associação com os problemas.** Spearman entre a pontuação de validade e os problemas por coleção (≥1.000 registros). Exploratório.

## Desfecho geográfico só como presença no Brasil (23/11/2026)

O desfecho geográfico compara apenas o país declarado (BR, BRA, Brasil, Brazil) com as coordenadas: o registro é problema geográfico se as coordenadas caem fora do Brasil e do mar territorial de 12 mn (e fora do raio de incerteza). Coordenadas fora do intervalo válido não entram. Erro típico, outlier por espécie e UF fora do CTFB continuam calculados, mas como diagnósticos separados: a distribuição por UF do CTFB é incompleta ou ausente, então registro em UF não listada indica lacuna do CTFB, não erro do registro.

As coordenadas passaram a ler `verbatimLatitude/Longitude` quando o par decimal falta (número simples, vírgula decimal ou graus-minutos-segundos com S/W/O). No universo, 32.364 registros ganharam coordenadas assim. UTM e formatos sem símbolo de grau não são lidos.

Resultado após a reexecução: 7,7% dos 1.718.289 registros com coordenadas avaliáveis têm problema geográfico (4,2% se a ZEE for incluída). Registros com UF avaliada: 645.870 dentro e 101.280 fora das UFs do CTFB.

## Recorte pelo território brasileiro inteiro (24/11/2026)

Rodado em paralelo à análise principal (`scripts/recorte_territorial.R`, saídas em `output/recorte/`). O polígono reúne a malha do país do IBGE (2025, com águas interiores) e, do Marine Regions, o mar territorial, a zona contígua, a ZEE (que inclui as ilhas oceânicas) e a plataforma continental estendida, mais um buffer de 5 km ao longo da costa. A camada traz dois limites da plataforma estendida, o recomendado pela CLCS (PCE) e o pleito brasileiro (PCE_pleito); mantive os dois como zonas separadas. Áreas calculadas: terra 8,54 milhões de km², ZEE 3,22 milhões, plataforma estendida 2,09 milhões (pleito incluído). A versão exata da World EEZ não é exposta pelo serviço WFS; o arquivo `recorte_versoes_camadas.csv` registra a data do download e o md5 de cada camada.

Escolhas: (1) o buffer só vale na costa (trechos da borda da terra a até 2 km do mar), para não ampliar as fronteiras terrestres; (2) "costeiro" é o registro resgatado só pelo buffer, fora da terra e das zonas marinhas; (3) a limpeza segue a lista pedida (sem capitais nem centroides de município); (4) o polígono único é montado no plano porque o s2 rejeita a união, e a classificação usa as camadas por zona; (5) a camada de águas interiores do Marine Regions não respondeu, e vale a do IBGE.

Resultado. Dos 1.733.160 registros com coordenada, 1.643.685 ficaram (89.475 saíram, 5,2%). Remoções por etapa: coordenada inválida 14.871; 0,0 41.660 (quase tudo da `mzusp_ornitologia_01`); latitude igual à longitude 281; centroide de país ou estado 2.460; sede de instituição 10.442; lat/long invertidas 14.210 (corrigíveis); fora do território 5.551. Dos mantidos, 1.553.002 são terrestres, 9.941 costeiros e 80.742 marinhos (MT 17.677; ZC 6.234; ZEE 56.493; PCE 18; PCE_pleito 320). Sem coordenada há 1.571.711 registros, dos quais 1.270.450 com estado confirmado e 301.261 só com o país.

Comparação com a análise anterior: o universo passa de 3.304.871 para 3.215.396 registros (-2,7%) e os táxons do CTFB representados (válidos ou sinônimos) de 41.773 para 41.422 (-351). Dos 147.071 registros antes sinalizados como fora do Brasil (terra + 12 mn), 70.955 passam a estar dentro do território. Os grupos que mais ganham registros reclassificados são os marinhos (Polychaeta 18.667, Actinopterygii 10.999, Gastropoda 8.783, Malacostraca 6.715); a maior perda é de Aves (43.750 registros, quase todos 0,0). Tabelas: `recorte_log_limpeza.csv`, `recorte_por_zona.csv`, `recorte_por_grupo.csv`, `recorte_grupo_por_zona.csv`, `recorte_comparacao_por_grupo.csv`, `recorte_exclusoes_por_motivo.csv`; mapa em `figuras/mapa_recorte_territorial.png`.

Limites: a limpeza remove em bloco, sem tentar corrigir (as invertidas seriam recuperáveis); `sede de instituição` pode retirar coletas feitas no próprio campus; os registros sem coordenada não passam por teste espacial; o PCE tem só 18 registros, então não sustenta conclusões.

## Recorte territorial refeito (03/12/2026)

**Falha da rodada de 24/11.** Trindade e Martim Vaz ficaram fora do território. `baixar_camadas_recorte()` reaproveitava `dados/poligonos/eez_br.json` e `mt12_br.json` da análise principal. Esses dois arquivos foram baixados com o filtro `territory1='Brazil'`, que perde as feições com `territory1='Trindade'` (ZEE MRGID 8381; mar territorial 49103). A zona contígua, baixada à parte com `sovereign1='Brazil'`, tinha Trindade, por isso a falha passou despercebida. Agora todas as camadas do Marine Regions são baixadas de novo com `sovereign1='Brazil'`, sem reaproveitar arquivos, e o código para se faltar algum MRGID obrigatório.

**Teste das ilhas.** `testar_ilhas()` roda antes da classificação e para a execução se falhar. Ele usa 40 pontos de mar, a 20 km e a 100 mn de Fernando de Noronha, Atol das Rocas, São Pedro e São Paulo, Trindade e Martim Vaz, nos quatro rumos, e todos devem cair na ZEE. Usa também 2 pontos em terra (Noronha e Trindade), que devem cair na terra do IBGE ou no mar territorial. Resultado: 42 de 42 aprovados (`recorte_teste_ilhas.csv`). Com o polígono de 24/11, o mesmo teste reprova os 16 pontos de mar de Trindade e Martim Vaz.

**Versões das camadas** (`recorte_versoes_camadas.csv`). O GetCapabilities do WFS publica a versão no título de cada camada: World EEZ v12 (2023), Territorial Seas 12 NM v4 (2023), Contiguous Zones 24 NM v4 (2023), Extended Continental Shelves v02 (2024). O serviço não expõe data de publicação nem DOI por camada. A malha do IBGE é `BR_Pais_2025.zip` (URL e md5 do zip no arquivo). Data de download: 03/12/2026. A plataforma estendida continua em duas zonas (PCE, recomendação da CLCS; PCE_pleito, só o pleito).

**Registros sem coordenada: "Brasil sem ambiguidade".** Antes entravam todos. Agora são três conjuntos:
- *estado confirmado*: stateProvince é UF. A comparação ignora acentos, "Estado de" e "State", corrige dois mojibakes frequentes e aceita até 1 erro de grafia (2 em nomes com 9 ou mais letras). Também aceita listas de UFs ("MT/MS") e nomes históricos (Guanabara, Guaporé, Brasília).
- *só país*: estado vazio ou sem informação ("#n/d", "Não informado"), ou só uma região do Brasil.
- *ambíguo*: país conflitante, outro país sul-americano (ou México, Panamá, Costa Rica, EUA) citado em locality, verbatimLocality, stateProvince ou county, ou estado que não é UF. Os rios Paraguai e Uruguai não contam como menção a outro país.

Os ambíguos ficam fora das métricas e são reportados: `recorte_sem_coordenada_ambiguo*.csv` traz a contagem, os valores mais comuns e 30 exemplos por motivo. A regra de menção a país é conservadora: um registro de Mato Grosso do Sul com "fronteira com o Paraguai" sai, por exemplo.

**Números novos.**
- *Limpeza* (registros com coordenada; mesmas etapas de 24/11): 1.733.160 com coordenada. Removidos: coordenada inválida 14.871; 0,0 41.660; latitude igual à longitude 281; centroide de país ou estado 2.460; sede de instituição 10.442; lat/long invertidas 14.252; fora do território 5.069. Ficam 1.644.125 (antes 1.643.685).
- *Conjuntos*: com coordenada dentro do território 1.644.125; sem coordenada com estado confirmado 1.393.213; só país 173.226; ambíguos 5.272 (estado que não é UF 3.193; menciona outro país 2.069; país conflitante 10), fora das métricas; excluídos pela limpeza 89.035.
- *Por zona* (com coordenada): terrestre 1.553.002; costeiro 9.156; MT 18.475; ZC 6.234; ZEE 56.920; PCE 18; PCE_pleito 320.
- *Táxons do CTFB representados* (válidos ou sinônimos): 41.773 na análise principal; 41.422 no recorte de 24/11; 41.396 agora. Só com coordenada são 25.943; só sem coordenada, 31.075. Cobertura de espécies aceitas do CTFB: 31,70% na análise principal, 31,43% em 24/11, 31,41% agora (41.349 de 131.639).

**Comparação com a análise principal (terra + 12 mn).** O universo passa de 3.304.871 para 3.210.564 registros (-94.307; -2,9%). Dos 147.071 registros antes sinalizados como fora do Brasil, 71.388 estão dentro do território. Os grupos que mais ganham registros reclassificados são Polychaeta (18.675), Actinopterygii (11.005), Gastropoda (8.800) e Malacostraca (6.750). As maiores perdas são de Aves (43.892 registros, quase todos 0,0), Actinopterygii (16.148) e Insecta (12.974). Em táxons, a maior perda é de Insecta (-193). Os táxons ganhos só pelas zonas novas somam 1.797 (soma por grupo).

**Comparação com o recorte de 24/11** (`recorte_comparacao_24nov.csv`). Saldo de -4.832 registros, com duas causas e nenhuma outra diferença:
- *Trindade e Martim Vaz*: +440 registros (ZEE +427, MT +13), quase todos sem classe atribuída (338), além de Malacostraca (35) e Gastropoda (17). São +30 táxons do CTFB.
- *Novo critério dos registros sem coordenada*: -5.272 registros (só país -3.367; estado confirmado -1.905). As maiores perdas são de Insecta (-1.896), Actinopterygii (-987) e Chromadorea (-567). São -56 táxons, 22 deles de Insecta e 17 de Chromadorea.

As métricas do CTFB mudam pouco em relação a 24/11: coleções com discordância 141 nos dois; candidatos fortes a omissão 881 contra 1.571. Esta última diferença vem quase toda da troca de "coleções" por "instituições" independentes (decisão de 02/12), não do recorte.

**COL-05.** `executar_recorte()` grava `dados/intermediarios/recorte_registros.parquet`, com uma linha por registro do universo (3.304.871) e as colunas occurrenceID, colecao, dentro_recorte, zona_recorte, classe_recorte e status_recorte. `dentro_recorte` é espacial: TRUE se a coordenada cai no território, mesmo que a limpeza a tenha removido (centroide, sede); FALSE se cai fora; NA sem coordenada, com coordenada inválida ou com 0,0. O COL-05 já lê esse arquivo.

**Execução.** O recorte rodou com `scripts/recorte_territorial.R` sobre os parquet existentes, sem `tar_make`. `tar_outdated()` mostra o `universo` desatualizado: a função `construir_universo` mudou depois de 23/11, e um `tar_make` refaria tudo a partir dele. O target `recorte` (etapa 9) foi adicionado ao `_targets.R`, e `recorte_md5` depende dele. Os testes `testthat` passam com locale UTF-8; no locale C, cinco testes antigos falham só por acentuação. O script precisa de `LC_ALL=en_US.UTF-8`.

## Trindade e Martim Vaz na análise principal (03/12/2026; código corrigido, pipeline não reexecutado)

As camadas da análise principal (`dados/poligonos/mt12_br.json` e `eez_br.json`) tinham a mesma lacuna do recorte (filtro `territory1='Brazil'`). `baixar_poligonos()` agora usa `sovereign1='Brazil'`, exige os MRGIDs de Trindade e do continente e roda o mesmo teste das ilhas (42/42 aprovados, `output/tabelas/teste_ilhas_poligonos.csv`). As camadas antigas foram guardadas com sufixo `_2026-11-21`.

O pipeline **não** foi reexecutado: `tar_outdated()` mostra o `universo` desatualizado (mudança no código de `construir_universo` depois de 23/11), e um `tar_make()` refaria o universo e todo o resto. Estimativa direta sobre `registros.parquet`, com os registros fora do Brasil cuja coordenada cai nas feições de Trindade, sem refazer o raio de incerteza:
- desfecho geográfico (terra + 12 mn): de 132.200 para 131.416 dos 1.718.289 avaliáveis, ou 7,69% para 7,65% (-784);
- com a ZEE: de 71.325 para 70.095, ou 4,15% para 4,08% (-1.230).

As coleções mais afetadas são `mzusp_carcinologia_01` (-486 no desfecho com 12 mn), `mnrj_mollusca` (-105), `mzusp_ictiologia` (-50), `repatriados_brasil_ccby_01` (-33) e `zuec-pis` (-32); tabela em `output/tabelas/estimativa_trindade_por_colecao.csv`. Os números do artigo continuam os de 23/11 até a reexecução.

## Sistema de recomendações, piloto (etapa 10; 02/12/2026)

```mermaid
flowchart LR
  REG[registros 4.4] --> RC[recs_col: COL-01..10]
  AUS[nomes_ausentes 6.3] --> RC
  DIST[distribuicao 6.4] --> RC
  CONF[conformidade e IPT, etapa 8] --> RC
  REG --> RT[recs_ctf: CTFB-01..05]
  AUS --> RT
  DIST --> RT
  COB[cobertura 6.1] --> RT
  RC --> GIN[recs_para_gbif] --> GB[conferencia_gbif.py: rede]
  RT --> GIN
  RC --> R[recs: confiança, estado, CTFB-07]
  RT --> R
  GB --> R
  RESP[respostas.csv] --> R
  DR[data_rodada] --> R
  R --> S[saidas_dest: xlsx + HTML + resumo.json por pessoa e papel]
  DEST[destinatarios.csv + hierarquia_extra.csv] --> S
```

Regras e textos em `recomendacoes.md` (projeto). Escolhas do código:

- **Limiares.** Vêm prontos das etapas 6.3 (`candidato_omissao_forte`: ≥ 2 instituições) e 6.4 (`nova_forte`: ≥ 2 instituições
  e ≥ 3 localidades, só registros validados). CTFB-04 usa o mesmo critério (sinônimo usado por coleções de ≥ 2 instituições).
- **Coleções independentes = instituições distintas** (decisão do Walter, 02/12/2026). Dois recursos IPT da mesma instituição
  (ex.: MPEG Ophidia e MPEG Lacertilia) não são evidências independentes: compartilham curadoria, práticas de identificação e,
  às vezes, duplicatas. A instituição de cada recurso (`R/instituicoes.R`) vem de `dados/instituicoes_correcoes.csv`, senão do
  `institutionCode` majoritário (> 50% dos registros, normalizado), senão da organização publicadora no GBIF, senão o próprio
  recurso conta como instituição. A tabela `output/tabelas/instituicoes_colecoes.csv` mostra a escolha e a fonte, para revisão.
  Isso muda os resultados das etapas 6.3 e 6.4 no artigo (texto ajustado); a unidade de análise do GLMM continua o recurso.
- **CTFB-03 com evidência fraca** (uma coleção ou poucas localidades) entra com confiança **baixa**, ou seja, só na planilha.
  O catálogo não diz isso explicitamente; assim o limiar combinado vale também para espécies sem UF no CTFB.
- **Roteamento aos coordenadores do CTFB por táxon, em qualquer nível** (decisão do Walter, 02/12/2026: cada coordenador recebe
  só os seus táxons). `destinatarios.csv` tem a coluna `taxa`; cada recomendação tem classe, ordem, família e gênero, e
  `dados/sistema/hierarquia_extra.csv` liga famílias a superfamílias (Coccinelloidea, Staphylinoidea) e ordens a grupos
  informais (Acari, Myriapoda, Reptilia). Família vem do CTFB pelo `taxonID` quando há; senão, da família mais frequente do
  gênero no universo.
- **Uma saída por pessoa e papel** (`<pessoa>_curador`, `<pessoa>_ctfb`): quem é curador e coordenador recebe os dois
  conjuntos. O técnico da coleção vai em cópia (`cc` no manifesto). Coordenadores sem e-mail têm saídas geradas, marcadas
  `sem_email`.
- **Estado por destinatário.** O livro `dados/sistema/historico/recs_AAAA-MM.rds` guarda a rodada e mantém itens resolvidos por 12
  meses. Cada destinatário vê o que mudou desde o **seu** último relatório (`ultimo_relatorio`, atualizado por
  `scripts/marcar_enviados.R` depois do envio). Reprocessar no mesmo mês não muda as datas.
- **COL-05 e COL-11** (decisões do Walter, 02/12/2026). COL-05 usa o recorte territorial (terra, mar, ZEE e plataforma
  continental estendida) lido de `dados/intermediarios/recorte_registros.parquet` (`dentro_recorte` por registro); enquanto
  o recorte não estiver no pipeline, usa terra + ZEE (`fora_zee`), que já reduz os falsos positivos de registros marinhos.
  *Atualização de 04/12/2026:* COL-05 passa a usar `fora_jurisdicao` da análise principal (mesmo limite, com a regra dos
  anfíbios e o raio de incerteza); o recorte e terra + ZEE ficam como reserva para `registros.parquet` antigos.
  O texto da recomendação diz qual limite foi usado. Outliers saíram do COL-07 e viraram COL-11, em confiança média
  ("verificar; pode ser nova ocorrência"); COL-07 ficou só para UF não listada com evidência fraca (baixa).
- **CTFB-05 por família** (decisão do Walter, 02/12/2026): uma linha por família com o número de espécies válidas sem
  espécime e até 10 exemplos (eram ~90 mil linhas de espécie; Coleoptera sozinho tinha ~30 mil).
- **Limite de prioritárias** (decisão do Walter, 02/12/2026): a aba `Prioritarias` da planilha e o texto do relatório trazem
  no máximo 300 sugestões por destinatário (`REC_MAX_PRIORITARIAS`). Ordem: confiança, depois novidade, alternando os
  códigos dentro de cada nível para que um código numeroso (ex.: COL-01 na UFRGS) não ocupe tudo. A lista completa fica nas
  abas por código; respostas dadas em qualquer aba são importadas. 300 é o que um curador consegue rever numa rodada;
  com a periodicidade escolhida por ele, o restante aparece nas rodadas seguintes como persistente.
- **Periodicidade.** `a_definir` vale como mensal até o destinatário escolher; `nunca` não recebe.
- **Respostas.** `nao_adotada` e `ja_corrigida_base_interna` saem das pendências. `nao_adotada` volta como `reaberta` se a
  evidência mudar (para COL-01 a COL-03, o nome sugerido pelo CTFB; para COL-04 e CTFB-01..03, o número de coleções e
  localidades). `scripts/importar_respostas.R` lê as planilhas devolvidas.
- **GBIF.** Sobe a confiança só quando corrobora: COL-03 com `TAXON_MATCH_FUZZY`; COL-06 com issue de coordenada; COL-04/07
  e CTFB-01/02/03 com espécimes preservados de conjuntos que não são a evidência. Registro que sumiu do GBIF ou cujo nome já
  mudou é marcado na coluna `atualidade` ("pode já ter sido resolvido"), sem mudar a recomendação.
- **Testes.** `tests/testthat` (regras, limiares, estado, respostas, periodicidade, roteamento, saídas) e `tests/python`
  (conferência no GBIF com a API simulada) rodam sem rede e sem dados reais; o GitHub Actions roda os dois a cada push.
- **Ainda não rodado com os dados reais**: o contêiner em nuvem não alcança IPTs nem o GBIF; a rodada real é
  `scripts/rodar_recomendacoes.sh` no computador do Walter.

### Problemas de publicação que impedem a carga (02/12/2026)

Na rodada real, DZUP Coleoptera (coordenadas com vírgula decimal) e MPEG Ophidia (sem occurrenceID/id; aspas soltas na
linha 18.349) não carregaram. Walter decidiu **não** tornar o carregador do BiodiversidadeDB tolerante: o curador corrige
na fonte. Os diagnósticos ficam em `dados/sistema/problemas_publicacao.csv` (tag_ipt, problema, como_corrigir,
detectado_em) e viram itens COL-10 (alta, `impede_carga = TRUE`). Exceção à regra "DwC/IPT só na planilha": quando há
um problema que impede a carga, o relatório do curador abre com uma seção curta explicando o que corrigir, porque sem isso
as demais sugestões ficam incompletas. Os itens somem sozinhos quando a fonte volta a carregar sem falha (a tag deixa de
aparecer em `prob_ipt$falhas`). `resumo.json` ganha `problemas_carga` para a thread dos rascunhos.

### Atualização do banco (03/12/2026)

`-update-sources` do BiodiversidadeDB trocou a lista curada (620 fontes) por tudo o que os 10 hosts publicam
(1.576, 1.150 sem kingdom). `scripts/atualizar_dados.sh` passa a rodar só a ingestão; `ATUALIZAR_FONTES=1` roda o
update e depois restaura `patches/ipt_sources_local.csv`. A ingestão falhou com "Operation timed out" ao ler o .duckdb;
a causa provável é o iCloud ("Otimizar armazenamento" em ~/Documents) ter removido o arquivo do disco. `BIODIV_DB`
permite guardar o banco fora do iCloud, com um link em `dados/`.

## Desfecho geográfico em quatro zonas (04/12/2026; código pronto, pipeline a reexecutar)

Pedido do Walter: separar terra / mar territorial / ZEE e plataforma / fora da jurisdição e tratar como erro estrito
só a última categoria. O IBGE (2026) usa a Amazônia Azul para todos os grupos animais, exceto anfíbios; para anfíbios
vale terra e águas interiores (resposta do Walter, 04/12/2026). Com a ZEE, a fração fora do Brasil já caía de 7,7% para
4,2% (rodada de 23/11), e as coleções marinhas (p. ex. `annelida_colbio_iousp_01`, `colbio_ip`, `zuec-pol`) dominavam
o problema geográfico bruto da Figura 1 (ranking das coleções).

**Camadas.** `baixar_poligonos()` agora traz, além da malha de UFs do IBGE (2022, que já cobre as águas continentais), o
mar territorial (12 NM v4) e a ZEE (v12) do Marine Regions, a plataforma continental estendida (ECS v02: recomendação da
CLCS e pleito, juntos, como no recorte) e as águas interiores (Internal Waters v4), todas com `sovereign1='Brazil'`.
As águas interiores são opcionais: em 24/11 o servidor travou nessa camada; se não responder em 5 min, segue-se só com o
IBGE e `versoes_poligonos.csv` registra 0 feições.

**Zonas por coordenada** (`classificar_geo()`), em ordem de prioridade: terra (IBGE, com UF) → águas interiores → mar
territorial → ZEE (inclui a zona contígua) → plataforma estendida → fora. As quatro zonas: `terra_aguas_interiores`,
`mar_territorial`, `zee_plataforma`, `fora_jurisdicao`. Colunas novas: `zona_jur`, `dentro_terra`, `dentro_jur`,
`toca_terra`, `toca_jur` (círculo de incerteza que toca a área).

**Erro estrito** (`registros_finais()`, `sql_fora_jurisdicao()`): `fora_jurisdicao` = tem coordenada e, para Amphibia,
fora da terra e águas interiores e fora do raio de incerteza; para os demais animais, fora da jurisdição e fora do raio.
`prob_geo` passa a ser `fora_jurisdicao`; `prob_geo_12mn` (critério anterior) e `prob_geo_zee` são sensibilidade, com os
modelos `sens_12mn` e `sens_zee`. Escolhas confirmadas pelo Walter em 04/12/2026 (exceto a referência do IBGE, que ele vai enviar):
- registros sem classe atribuída seguem a regra geral (Amazônia Azul);
- a plataforma estendida entra inteira (recomendação da CLCS + pleito), como no recorte e na definição de Amazônia Azul;
- o teste de sinal invertido / lat-lon trocadas roda para todo ponto fora da terra e águas interiores, mas no registro só
  conta (`inversao_corrigivel`) quando ele é erro estrito;
- outlier (4.3) e UF do CTFB (4.4) continuam restritos a terra + 12 mn: precisam da UF e da distribuição terrestre.

**Onde muda.** Tabela `zonas_jurisdicao.csv` (quatro zonas em anfíbios e demais, com os três critérios lado a lado) e
`zonas_jurisdicao_colecoes.csv` (coleções que mais pesam em cada critério); `estado_geografico_por_colecao.csv` ganha as
quatro zonas; Tabela 2 do artigo (erro estrito × inadequado), Figura 1 (ranking das coleções, desfecho geográfico),
mapa por categoria (agora com a plataforma), Resumo. No recorte (etapa 9), anfíbios no mar saem do território
("anfibio no mar") e `dentro_recorte` segue a mesma regra. COL-05 usa `fora_jurisdicao`.

Testes: `tests/testthat/test-jurisdicao.R` (polígonos fictícios: zonas, incerteza, inversão, regra dos anfíbios, COL-05).


### Lista curada só com animais (04/12/2026)

A lista curada (620 fontes) tinha 281 fontes sem `kingdom` e cerca de 50 de plantas e fungos (herbários do JABOT,
Reflora, SiBBr, inventários florestais). Classificação pelos registros do banco de 22/11 (reino resolvido como em
`universo.R`): ≥ 95% Animalia → Animalia; < 5% Animalia → removida. Saíram 56 fontes (Plantae, Fungi, algas, e 8
herbários/inventários florestais sem registros); a lista em `dados/ipt_sources_removidas_nao_animais.csv`.
Ficaram: a Flora e Funga do Brasil (referência taxonômica para reconhecer nomes de plantas), os agregadores mistos
(iNaturalist, repatriados; `universo.R` filtra os registros não animais) e dois conjuntos da UnB com plantas
hospedeiras de joaninhas e pólen de abelha. 143 fontes ganharam `kingdom = Animalia`; 82 seguem sem kingdom (mistas ou
sem registros). Decisão do Walter: aplicar na próxima rodada (a de 03-04/12 já estava rodando com a lista antiga).

## IPTs do exterior como etapa repetível (1.3; 03-04/12/2026)

Pedido do Walter: buscar IPTs de coleções animais do exterior e incluí-los no CSV do BiodiversidadeDB, como etapa
repetível do pipeline mensal. Decisões dele: entram **só** coleções com espécimes do Brasil, e entram
**automaticamente** se têm espécimes coletados em território brasileiro, marcadas como novas para veto.

Implementação: `python/descobrir_ipts_internacionais.py`, chamado por `scripts/atualizar_dados.sh` antes da ingestão.
Escolhas e justificativas:
- *Território brasileiro* = `country` = BR interpretado pelo GBIF. É o único filtro de jurisdição que a API aceita em
  contagens por dataset; o GBIF usa o país declarado e, na falta dele, as coordenadas, atribuindo também mar
  territorial e ZEE ao país. A classificação exata por registro nas quatro zonas (com a regra dos anfíbios) continua na
  etapa 4. Um dataset que só teria registros do Brasil por coordenadas na ZEE sem país declarado entra; um com país
  declarado Brasil e coordenadas fora da jurisdição também entra, e o registro vira erro estrito na etapa 4.
- *Mínimo de 1 espécime* (`--min-br`), seguindo a regra do Walter ao pé da letra. Custo: um registro do Brasil
  com país errado traz o dataset inteiro para o download; a análise usa só os registros do Brasil.
- *Só animais*: a regra da lista curada (PR 16): Animalia < 5% dos espécimes preservados → fora; ≥ 95% →
  `kingdom = Animalia`; entre os dois → misto, sem kingdom.
- *Datasets > 2 milhões de registros* (ex.: NMNH, 9,5 milhões, 76 mil do Brasil) ficam como `grande_revisar`,
  porque o BiodiversidadeDB baixa o DwC-A inteiro.
- O `-update-sources` do BiodiversidadeDB reescreve o CSV só com as 6 colunas dele; por isso a marca
  "do exterior" fica no registro `dados/sistema/ipts_internacionais.csv` (junta pela tag), não no CSV.
- A etapa escreve na lista curada (`patches/ipt_sources_local.csv`) e na cópia em `vendor/`, e não toca no banco.

Exploração inicial no GBIF (03/12/2026, navegador): 956 datasets publicados fora do Brasil têm espécimes preservados de
animais com `country` = BR; 612 são servidos por IPT. Primeira rodada completa do script: pendente (a API do GBIF
não é acessível da nuvem; roda no Mac do Walter).
Testes: `tests/python/test_ipts_internacionais.py` (GBIF simulado, sem rede).

- **Candidatos = a própria evidência da regra** (`candidatos_voucher()`): para CTFB-01, os registros do nome ausente do
  CTFB (`ausente_ctfb`), preferindo os dentro da jurisdição (`fora_jurisdicao` falso); para CTFB-02/03, os registros
  validados da etapa 6.4 na UF (mesmo filtro de `distribuicao_corrigida()`). Assim o voucher citado é sempre um dos
  espécimes que sustentam a sugestão. `catalogNumber` vem do snapshot pelo `occurrenceID`, como nas sugestões às coleções.
- **Até 3 por condição, de instituições diferentes** (`escolher_vouchers()`): um voucher de cada instituição antes do
  segundo da mesma, primeiro os que têm `catalogNumber`. Três dão ao coordenador escolha (e mostram a independência
  exigida pelo limiar de ≥ 2 instituições) sem encher a planilha. Constante `MAX_VOUCHERS`.
- **Texto** `INSTITUIÇÃO COLEÇÃO catalogNumber`, sem repetir a sigla quando o número já a traz (`texto_voucher()`). Sem
  `catalogNumber`, o texto diz "sem catalogNumber publicado" e mostra o `occurrenceID` (sinal para o curador publicar o
  número); condição sem nenhum candidato fica com `n_vouchers = 0` e "sem voucher publicado".
- **Link no GBIF**: a conferência (`conferencia_gbif.py`, `conferir_vouchers()`) procura cada voucher pelo `occurrenceID` no
  conjunto de dados da coleção, depois pelo `catalogNumber`, e devolve a chave do registro (`gbif_voucher_ids`). Quando não
  acha (ou o item não passou pela conferência, como CTFB-03 de confiança baixa), o link é a busca no GBIF pelo conjunto e
  pelo número (`links_vouchers()`), que não depende de rede na hora de gerar o relatório.
- **Fora da `evidencia`**: trocar de voucher entre rodadas não reabre uma sugestão marcada como não adotada.
- **Onde aparece**: planilha (colunas `vouchers`, `vouchers_gbif`), relatório do coordenador (seção "Vouchers para citar no
  CTFB" e coluna nas tabelas de CTFB-01/02/03) e portal (cada item, relatório e planilha gerados na hora). O modelo
  `portal/templates/relatorio.html`, que o `.gitignore` excluía por engano (por isso o CI do portal falhava), foi refeito
  e versionado.
- **Testes**: `tests/testthat/test-vouchers.R`, asserções novas em `test-saidas.R`, `tests/python` (chave GBIF de cada
  voucher) e `tests/portal` (painel, relatório e planilha do coordenador).

### Série de espécimes dos nomes novos e material-tipo (05/12/2026)

Pedido do Walter: nomes novos também se apoiam em espécimes depositados, então a sugestão de inclusão (CTFB-01) lista a
série de espécimes que usa o nome, com as coleções. Escolhas:

- **Série = todos os registros do nome ausente do CTFB** (os mesmos candidatos de `candidatos_voucher()`), agrupados por
  coleção (`serie_especimes()`). No texto (relatório, portal) até 60 espécimes, com o aviso de quantos faltam; na planilha,
  um por linha, até 500 por nome (`MAX_SERIE_JSON`), em formato JSON na coluna `serie_json`. Os limites evitam células e
  arquivos gigantes para nomes muito usados; o total exato fica em `n_especimes_serie`.
- **Só CTFB-01.** Para UF nova (CTFB-02/03) os vouchers bastam: a pergunta é a presença na UF, não a validade do nome.
- **Material-tipo** (`typeStatus` do snapshot, quando existe): reconhecido por `eh_tipo()` (contém "typ"/"tipo" e não é
  "not a type"/"não tipo"), vem primeiro na série e na escolha dos vouchers, e aparece entre parênteses e na coluna
  `material_tipo`. Se o snapshot não tiver a coluna, tudo funciona sem ela.
- Testes novos em `tests/testthat/test-vouchers.R`, `test-saidas.R` e `tests/portal`.
- **typeStatus no snapshot (06/12/2026).** O snapshot de 04/12 não tinha `typeStatus` em `occurrence` (só a tabela
  `taxon_types_and_specimen`, do CTFB), por isso a rodada de 06/12 saiu sem material-tipo (0 em CTFB-01 e CTFB-10).
  O fork local do BiodiversidadeDB (`vendor/BiodiversidadeDB`, mudança local, sem push) passou a importar o termo
  `dwc:typeStatus` na tabela `occurrence`, com migração (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`) para bancos
  existentes, e ganhou a opção `-force`, que reingere as fontes com `packageId` inalterado (normalmente puladas).
  Testado num banco temporário com a coleção de Acari do INPA: 20 holótipos, 22 parátipos e 1 alótipo. Uma reingestão
  com `-force` preenche a coluna nos registros existentes; depois disso, o pipeline (`tar_make()`) destaca o material-tipo
  sem nenhuma mudança no R. Como o BiodiversidadeDB é de outro autor, as mudanças ficam como patches em
  `patches/biodiversidadedb-typestatus/` (ver o LEIAME.md de lá para aplicar).

## Regiões marinhas, bacias e os demais campos do CTFB (05/12/2026; código pronto, pipeline a reexecutar)

Pedido do Walter: além da UF, avaliar as regiões marinhas ("como no CTFB") e as bacias hidrográficas a partir das
coordenadas, e considerar sempre todos os campos do CTFB que os dados das coleções podem alimentar.

**O que o CTFB tem.** Conferido no snapshot usado (`{faunabr}` 1.58, IPT do JBRJ) e na busca pública do site: a
distribuição é só por UF (`distribution.txt`: `locationID` BR-UF, `countryCode`, `establishmentMeans`); o perfil traz
`lifeForm` e `habitat` (MARINHO, AGUA_DOCE, TERRESTRE…); a busca acrescenta região (derivada da UF), endemismo e origem.
**Não há campo de região marinha nem de bacia.** As espécies marinhas estão nas UFs costeiras: 9.756 das 11.265 espécies
válidas com hábitat só marinho têm UF; 1.509 não têm nenhuma. Até aqui a etapa 6.4 usava só registros em terra, então
os espécimes marinhos nunca geravam sugestão de UF.

**Escolhas (registradas como manda o CLAUDE.md):**
- *UF costeira no mar* (mantida além da MEOW, porque as espécies marinhas do CTFB também têm UF): setores marinhos pela UF mais próxima da costa (Voronoi de pontos da costa a cada 5 km, em
  EPSG:5880, recortado por águas interiores + mar territorial + ZEE + plataforma estendida). Justificativa: é como o CTFB
  já codifica a distribuição marinha, e permite usar os registros marinhos nas mesmas regras de UF nova. Alternativa: as
  linhas de projeção dos limites estaduais no mar do IBGE (royalties), que diferem do critério de proximidade longe da
  costa.
- *Domínio biogeográfico marinho*: o Walter mostrou (print) que o workspace do CTFB tem o campo "Marine Biogeographic
  Domain" com as províncias MEOW (Northern Brazil Continental Shelf, Tropical e Warm Temperate Southwestern Atlantic),
  as ecorregiões do Brasil e "Oceanic islands"; o campo não sai no IPT nem na busca pública. Usamos a camada
  `Ecoregions:ecoregions` do Marine Regions (VLIZ; Spalding et al. 2007), com a província por tabela fixa
  (`MEOW_BR`); ponto no mar brasileiro fora dos polígonos recebe a ecorregião mais próxima (`meow_por_proximidade`).
  Sem exportação do campo, o CTFB-11 pede "conferir e marcar" em vez de afirmar que falta.
- *Bacia*: IBGE, Bacias e Divisões Hidrográficas do Brasil (DHN250, 2021): macrorregião (as 12 regiões hidrográficas da
  Resolução CNRH 32/2003, também as da ANA) e mesorregião hidrográfica. Sugestões (CTFB-08) por espécie × mesorregião,
  só para espécies de água doce no CTFB (hábitat), porque a bacia não descreve espécies terrestres. Alternativa não usada:
  ecorregiões de água doce (FEOW, Abell et al. 2008), mais biogeográficas porém não oficiais no Brasil.
- *Substrato marinho* (CTFB-09): só registros no mar aberto (≥ 5 km da terra, mesmo buffer de costa do recorte), para não
  tomar ponto costeiro impreciso de espécie terrestre ou de água doce como evidência marinha.
- *Material-tipo* (CTFB-10): informativo; a tabela de tipos do CTFB veio vazia, então não há comparação, só a lista do que
  as coleções publicam como tipo para o coordenador registrar.
- *Limiares e vouchers*: os da UF nova (≥ 2 instituições, ≥ 3 localidades; voucher por condição, até 3, de instituições
  diferentes, tipo primeiro).
- *GBIF*: o GADM do GBIF é só terra e o GBIF não indexa bacias; a conferência de UF pelo mar (evidência só marinha) e de
  bacia usa a geometria simplificada (≤ 250 vértices, anti-horária) do setor ou da bacia, sem exigir `country`.
- *Outlier*: o teste da 4.3 cobre terra + 12 mn; registros na ZEE e na plataforma entram na 6.4 sem ele (limitação).
- *Países e endemismo*: não implementados; exigem validar os registros de espécies do CTFB fora do Brasil, que o universo
  da análise exclui (filtro 2.3).

**Efeito esperado nos números:** mais pares espécie-UF avaliados na 4.4 e na 6.4 (os marinhos), logo mais `confirmada` e
`nova_*`; a Tabela de lacunas (7.3) também muda. Os números do artigo dependem da próxima rodada do pipeline.

## Entrada por planilha: coleções sem IPT (etapa 11; 06/12/2026; código pronto, pipeline a reexecutar)

Pedido e desenho do Walter (06/12/2026). Implementação em `python/planilhas/` (leitura e mapeamento), `portal/planilhas.py`
(envio, consentimento, aprovação) e `R/planilhas.R` (pipeline).

```mermaid
flowchart LR
  U["curador(a) envia .xlsx/.xls/.csv<br/>+ consentimento"] --> M["mapeamento DwC<br/>(perguntas no portal)"]
  M --> A{"aprovação do<br/>administrador"}
  A -->|aprovada| D["dados/planilhas/slug/<br/>registros.parquet"]
  D --> UT["universo_todos<br/>(IPT + planilhas, origem)"]
  IPT["universo dos IPTs"] --> UT
  IPT --> ART["artigo: só origem = ipt"]
  UT --> R["registros"]
  R --> RI["registros_ipt"] --> ART
  R --> RC["recs_col<br/>(COL da planilha)"]
  R --> RCT["registros_ctfb<br/>(IPT + planilhas com consentimento)"] --> CP["recs_ctf_pla"]
  RI --> CI["recs_ctf_ipt"]
  CI --> CB["combinar_ctfb: só-planilha =<br/>evidência não publicada, máx. média"]
  CP --> CB
```

Escolhas (conservadoras quando o texto não decide):

- **Quem envia**: qualquer pessoa com conta no portal; cada envio fica pendente até o administrador aprovar (como o
  cadastro de IPT sem EML). A aprovação cria o vínculo de curador(a) com a coleção `planilha:<slug>`. Exigir um
  vínculo de curador já aprovado antes do envio fica como decisão em aberto.
- **Lista de termos**: termos recomendados do Simple Darwin Core (TDWG, versão 2025-06-12; 198 termos), gerada do
  `term_versions.csv` das biodiversityDataSkills, com definição em português escrita aqui e a definição oficial em inglês.
- **Pontuação**: exato 1,0; sinônimo 0,92; sinônimo contido no cabeçalho 0,75; semelhança de texto no máximo 0,70
  (só sugere); pelos valores no máximo 0,85. Valores incompatíveis vetam o palpite do cabeçalho (ex.: "Data" com
  nomes de espécies). Empate entre termos vira pergunta. Cabeçalhos repetidos são avaliados um a um.
- **Modo hospedeiro**: candidatos a nome de parasito saem das colunas marcadas como `parasitas`; siglas em
  maiúsculas, palavras comuns, números e células de ausência ou negação ("Negativo", "não foram coletados") não são
  candidatos. Abreviações curtas (ex.: "Gyro") vêm desmarcadas: o curador decide.
- **Coordenadas**: graus decimais, graus-minutos(-segundos) com ou sem símbolo, vírgula decimal; hemisfério padrão
  sul/oeste só com confirmação; UTM não é convertido (fica em `verbatimCoordinates`, com zona e datum informados).
  O relatório conta as coordenadas lidas e as não lidas.
- **País e UF**: nenhum país é presumido. País ou UF citados no texto da localidade só preenchem `country` e
  `stateProvince` com confirmação. Sem país, o registro só entra no universo "sem país" (se tiver coordenada).
- **Datas**: dia/mês ambíguo é decidido pela ordem predominante na coluna e sinalizado no relatório.
- **Duplicados com o IPT**: chave = instituição (correção manual ou `institutionCode`, normalizados) + número de
  catálogo sem a sigla da instituição na frente, sem pontuação e sem zeros à esquerda. Na dúvida, não é duplicado.
  Os espécimes que ainda não estão no IPT vão para `dados/planilhas/<slug>/fora_do_ipt.csv` (fora do git).
- **Artigo**: `universo.parquet` continua só com IPT; os alvos do artigo usam `registros_ipt` (`origem = 'ipt'`).
  Sem planilha aprovada, os resultados são idênticos aos de antes.
- **Outlier da espécie**: calculado só com o IPT; registros de planilha não recebem a marca (COL-11 não feito).
- **CTFB**: duas rodadas de `recs_ctfb()`, uma só com IPT e outra com IPT + planilhas com consentimento
  (distribuição por UF e por bacia recalculadas em `dados/intermediarios/ctfb_com_planilhas/`; hábitat marinho,
  material-tipo e domínio marinho só com IPT nesta versão). Vale a versão do IPT de cada item; o que só existe por
  causa das planilhas entra marcado "evidência não publicada (planilha)", com confiança no máximo média, sem
  conferência no GBIF e sem link de voucher. Os nomes ausentes do CTFB também são recalculados com as planilhas
  (uma vez para as coleções, outra só com as que autorizam o CTFB); sem planilha, nada roda de novo.
- **UF sem coordenada**: não gera CTFB-02 (a UF da evidência vem da coordenada); listada em
  `uf_sem_coordenada.csv`. Nenhum centroide de município.
- **Testes**: `tests/python/test_planilhas.py` (34, sintéticos), `tests/python/test_planilhas_lempe.py` (só local,
  com a planilha real do LEMPE fora do git; caminho em `LEMPE_XLSX`), `tests/portal/test_planilhas_portal.py` (3) e
  `tests/testthat/test-planilhas.R` (7 blocos). O pipeline não foi reexecutado: havia um `tar_make` em andamento.
