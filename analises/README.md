# Análises — Iluminação Recíproca entre o CTFB e Coleções Zoológicas

Esta pasta documenta **o que foi feito**, **por que cada etapa e decisão metodológica foi adotada** e consolida os **resultados, figuras e scripts** da reanálise completa de **14 de dezembro de 2026** (usando o **CTFB v1.58** como única referência taxonômica e distribucional).

> Para o fluxograma detalhado de decisões e salvaguardas metodológicas (incluindo as correções sugeridas pelos coautores), consulte também [`fluxograma.md`](fluxograma.md).

---

## Fluxograma geral: o que foi feito e por quê

```mermaid
flowchart TD
    S0["1. Descoberta e Ingestao de IPTs (BR + Exterior)\nO que: 1.043 recursos IPT alvo -> 937 ingeridos (855 com registros; 29,78M linhas)\nPor que: Incluir colecoes brasileiras e acervos estrangeiros com especimes do Brasil, mais typeStatus"]
    S1["2. Recorte do Universo de Estudo\nO que: Animalia (26,86M) -> PreservedSpecimen (22,53M) -> Brasil (3,54M)\n683 colecoes (338 BR, 342 IPTs exterior, 3 repatriados) em 260 instituicoes\nPor que: Isolar evidencia fisica verificavel (vouchers) da fauna brasileira"]
    S2["3. Referencia Unica: CTFB v1.58\nO que: 131.639 especies validas + 23.802 sinonimos + 263.273 pares especie-UF\nPor que: Evitar conflito entre multiplas listas; CTFB expressa o consenso dos especialistas"]

    S0 --> S1
    S1 --> T1
    S2 --> T1
    S1 --> G1

    T1["4A. Validacao Taxonomica (ctfb_validator)\nO que: Remocao de prefixo de familia, normalizacao de autoria/reino,\ncategorizacao (valido, sinonimo, ambiguo, ausente, so genero)\nPor que: Separar defeito de formato de erro nomenclatural e quantificar alinhamento"]

    G1["4B. Validacao Geografica (4 zonas + coerencia)\nO que: Terra/aguas interiores, Mar 12 mn, ZEE/Amazonia Azul, Fora\n(anfibios: so terra/aguas interiores); CoordinateCleaner; coerencia UF x coord\nPor que: Evitar falsos erros em fauna marinha e separar erro estrito de uso inadequado"]

    T1 --> C1
    G1 --> C1

    C1["5. Sintese de Qualidade e Comparacao entre Colecoes\nO que: Erro estrito vs inadequado (Zizka 2020); GLMM com regiao_declarada;\ncascata de usabilidade (+8,8%); idade de republicacao IPT\nPor que: Identificar onde o esforco curatorial gera maior ganho sem circularidade estatistica"]

    T1 --> R1
    G1 --> R1
    S2 --> R1

    R1["6A. Direcao CTFB -> Colecoes\nO que: Cobertura do CTFB (33,1%), exclusividade em 1 colecao (46,0%),\ndiscordancia entre colecoes (5,8%), atualizacao automatica de sinonimos\nPor que: Medir o quanto o catalogo ja pode corrigir e unificar os acervos publicados"]

    R2["6B. Direcao Colecoes -> CTFB\nO que: 1.504 nomes ausentes fortes (>=2 inst.) + triagem GBIF Backbone (17.765 nomes);\n4.095 novos pares UF (487 marinhos); piso 17,4% / teto 25,0%;\n9.852 pares bacias DHN250; 1.648 MEOW; 151.374 tipos (232 cand. fortes)\nPor que: Devolver evidencia auditavel e independente (com vouchers) aos coordenadores do CTFB"]

    T1 --> R2
    G1 --> R2
    S2 --> R2

    D1["7. Conformidade Darwin Core e Saude dos IPTs\nO que: Re-download de 666 DwC-A validos + auditoria publica de 60 servidores IPT\nPor que: Testar se conformidade sintatica garante qualidade biologica (nao garante) e medir atraso de republicacao"]

    S1 --> D1

    C1 --> OUT
    R1 --> OUT
    R2 --> OUT
    D1 --> OUT

    OUT["8. Saidas: Artigo (Zoologia) + Portal de Recomendacoes\nO que: Tabelas 1-6, Figuras 1-8, listas por colecao/taxon e ciclo mensal no Portal\nPor que: Transformar o diagnostico em um ciclo continuo de iluminacao reciproca com decisao humana"]
```

---

## O que foi feito e por que foi feito (por etapa)

| Bloco | O que foi feito | Por que foi feito | Código principal | Resultado-chave (14/12/2026) |
|---|---|---|---|---|
| **1. Fontes e ingestão** | Descoberta sistemática de IPTs brasileiros (SiBBr, CRIA, JBRJ, Fiocruz etc.) e estrangeiros (>2 espécimes animais do Brasil, excluindo agregadores/checklists), ingeridos em DuckDB via fork local do `BiodiversidadeDB` incluindo `typeStatus`. | Avaliar o acervo real disponível globalmente sobre a fauna brasileira (e não apenas um agregador), capturando linhas malformadas e material-tipo sem interromper a carga. | `scripts/atualizar_dados.sh`, `python/descobrir_ipts*.py` | **937 / 1.043** fontes ingeridas (**855** com registros; **29.783.140** ocorrências brutas; **770.583** com `typeStatus`). |
| **2. Universo de estudo** | Filtragem sequencial: `Animalia` (normalizando variantes/deslocamentos de coluna) → `PreservedSpecimen` → país declarado Brasil. Agregação secundária por instituição distinta. | Concentrar a análise em espécimes físicos preservados (vouchers verificáveis) e impedir que múltiplos recursos IPT da mesma instituição sejam contados como evidência independente. | `R/universo.R`, `R/instituicoes.R` | **3.541.414** espécimes em **683 coleções** (**338** BR, **342** IPTs estrangeiros diretos, **3** repatriados; **260** instituições). |
| **3. Validação taxonômica** | Matching contra **CTFB v1.58** (`ctfb_validator`) após remover prefixos de família (`Pipridae Chiroxiphia...`) e separar divergência de string de autoria de homonímia real. | Medir o grau real de desatualização nomenclatural sem penalizar registros corretos afetados por defeitos triviais de formatação; reportar tanto por registro quanto por nome distinto. | `python/validar_taxonomia.py`, `R/artigo.R` | **54,2%** válidos, **31,6%** só gênero/acima, **2,0%** sinônimos, **11,8%** ausentes; **20,7%** não válidos entre registros em nível de espécie (**7,6%** erro estrito reconciliado com a Tabela 3). |
| **4. Validação geográfica** | Classificação em 4 zonas (**Amazônia Azul** para animais em geral; **terra e águas interiores** para anfíbios; sensibilidade em 12 mn e ZEE), parsing de `verbatimLatitude/Longitude`, `CoordinateCleaner` + centroides IBGE, outliers por espécie (thinning 0,01°), inversões corrigíveis e coerência interna `stateProvince` × coordenada. | Evitar classificar registros marinhos legítimos como erro estrito, separar erro objetivo de baixa precisão (Zizka et al. 2020) e detectar contradições internas independentemente do CTFB (`[C8]`). | `R/geografia.R`, `R/registros.R`, `analises/scripts/analises_extras_artigo.R` | **4,2%** (`76.888`) fora da jurisdição (**26,9%** recuperáveis por inversão/troca); **5,0%** erro estrito vs **13,3%** inadequado; **1,93%** contradição interna UF×coord; `mzusp_ornitologia_01` (`41.715`) diagnosticada como placeholder `(0,0)` (`[C4]`). |
| **5. Comparação entre coleções (GLMM)** | Modelos mistos binomiais (`glmmTMB`) ajustados por grupo taxonômico, década, região e tamanho da coleção, usando **`regiao_declarada`** (texto de `stateProvince`) no modelo geográfico (`[C2]`). | Comparar coleções de portes diferentes sem extremos artificiais (partial pooling) e **eliminar a circularidade preditor–desfecho** que distorcia coleções marinhas/fora do país (`colbio_ip` caiu de ~94%→~12% para `0,0%` bruto / `0,007%` ajustado). | `R/analise.R` | DP entre coleções (log-odds): **1,57** taxonômico (`426` cols), **4,38** geográfico (`313` cols), **1,71** combinado (`453` cols; ≈5,5× odds). Spearman GLM fixo × BLUP = **0,995**. |
| **6. CTFB → Coleções** | Cobertura de espécies do CTFB, exclusividade em 1 coleção, discordância entre coleções (válido vs sinônimo), recência (`dateIdentified`), correlação cobertura × alinhamento. | Quantificar quanto da fauna catalogada está documentada em acervos digitais e o ganho imediato da atualização automática de sinônimos. | `R/retroalimentacao.R` | **43.627 / 131.639 (33,1%)** espécies cobertas; **46,0%** em coleção única; **5,8%** (`1.357`) com discordância entre coleções; `ρ = -0,21` (`P = 0,49`). |
| **7. Coleções → CTFB + Triagem GBIF** | Classificação dos nomes ausentes (exigindo ≥2 instituições distintas para candidatos fortes), **triagem externa no GBIF Backbone** (`[C7]`, sem substituir o CTFB), distribuição por UF (**piso georreferenciado vs teto com UF declarada**, `[C8]`), setores marinhos costeiros, bacias hidrográficas (**IBGE DHN250**), ecorregiões marinhas (**MEOW**) e substrato marinho. | Fornecer aos coordenadores do CTFB listas priorizadas e auditáveis (sempre com vouchers, nunca removendo táxons/UFs) e separar omissões reais do CTFB de sinônimos não catalogados. | `R/retroalimentacao.R`, `analises/scripts/triagem_gbif_ausentes.py` | **1.504** candidatos fortes de omissão (GBIF: **735** aceitos fora do CTFB, **472** sinônimos de espécies já no CTFB); **17,4%** piso / **25,0%** teto confirmados; **4.095** novos pares UF (`487` marinhos); **9.852** pares em bacias DHN250; **1.648** em MEOW. |
| **8. Análises extras de iluminação recíproca** | (i) Decomposição por origem (BR × Exterior × Repatriados); (ii) material-tipo (`typeStatus`); (iii) cascata cumulativa de usabilidade; (iv) quadrante 2×2 por classe; (v) idade de republicação IPT (`dwcaPubDate`) × taxa de problemas. | Demonstrar empiricamente que o ganho é **bidirecional e global**, que tipos ancoram candidatos de omissão e que republicar no IPT sem o ciclo de retorno do CTFB não mantém os nomes atualizados. | `analises/scripts/analises_extras_artigo.R` | Exterior+repatriados trazem **28,0%** das espécies e **32,6%** dos pares UF exclusivamente (mas têm **28,3%** de problema tax. vs **19,6%** BR); **151.374** tipos ancoram **232** candidatos fortes; cascata recupera **+67.636 (+8,8%)** registros; republicação recente não reduz erro taxonômico (Wilcoxon `P = 0,13`). |
| **9. Conformidade DwC e saúde dos IPTs** | Re-download dos arquivos DwC-A brutos (pacote, EML, valores, defeitos de formato) e auditoria pública somente leitura dos servidores IPT. | Verificar se conformidade estrutural garante qualidade biológica (não garante: `ρ = -0,065`, `P = 0,16`) e mapear gargalos de formato que escondem dados válidos. | `python/conformidade_dwc.py`, `R/conformidade.R`, `python/saude_ipt.py` | **666 / 682** DwC-A válidos (`100%` ZIP/meta/termos DwC), mas autoria em **30,7%**, `208.711` coords com vírgula decimal, `292.671` nomes com prefixo de família, e **42,6%** sem republicar há >1 ano. |

---

## Evolução entre rodadas (`22/11` → `04/12` → `14/12/2026`)

| Métrica | 22/11/2026 (manuscrito inicial) | 04/12/2026 (base intermediária) | 14/12/2026 (reanálise global) | Motivo principal da mudança |
|---|---:|---:|---:|---|
| Registros brutos ingeridos (fontes) | 8.150.990 (539) | 8.164.448 (539) | **29.783.140 (855)** | Inclusão sistemática de IPTs estrangeiros |
| Espécimes preservados do Brasil | 3.304.871 | 3.317.994 | **3.541.414** | +342 coleções estrangeiras diretas |
| Coleções (IPTs estrangeiros diretos) | 343 (0) | 343 (0) | **683 (342)** | Expansão global da etapa 1.3 |
| Nome válido no CTFB (todos) | 54,1% | 54,0% | **54,2%** | Estável apesar de dobrar o nº de coleções |
| Erro estrito taxonômico (nível espécie) | 3,8%\* | 3,8%\* | **7,6%** | Correção do bug `NULL` no `LEFT JOIN` (`[C5]`) |
| Fora da jurisdição brasileira | 7,7% (12 mn) | 4,2% (Amaz. Azul) | **4,2% (Amaz. Azul)** | Reconhecimento da Amazônia Azul para fauna marinha |
| Erro geográfico estrito / inadequado | 8,5% / 16,4% | 4,9% / 12,9% | **5,0% / 13,3%** | Menor falso erro em registros marinhos |
| DP entre coleções (GLMM combinado) | 1,83 | 1,92 | **1,71** | Eliminação de circularidade via `regiao_declarada` (`[C2]`) |
| Espécies do CTFB cobertas | 41.726 (31,7%) | 41.801 (31,8%) | **43.627 (33,1%)** | +1.830 espécies exclusivas dos novos IPTs estrangeiros |
| Espécies em apenas 1 coleção | 50,7% | 50,6% | **46,0%** | Redução de fragilidade com acervos internacionais |
| Candidatos fortes de omissão | 1.608 (por recurso) | 919 (por inst.) | **1.504 (por inst.)** | Critério estrito de ≥2 instituições + novas fontes externas |
| Pares UF confirmados (piso / teto) | 39.226 (14,9%) | 39.248 (14,9%) | **45.796 (17,4% / 25,0%)** | Novas fontes + teto com `stateProvince` (`[C8]`) |
| Novos pares UF fortes (espécies) | 3.548 (1.924) | 3.389 (1.846) | **4.095 (2.240; 487 mar.)** | Setores marinhos costeiros + acervos externos |
| Pares fortes em bacias / MEOW | — | — | **9.852 / 1.648** | Expansão espacial para água doce e mar |
| Espécimes-tipo brasileiros (`typeStatus`) | — | — | **151.374 (232 cand. fortes)** | Ingestão de `typeStatus` no fork do BiodiversidadeDB |
| Registros utilizáveis após cascata | 745.814 (+4,8%) | 779.691 (+4,7%) | **836.345 (+8,8%)** | Verbatim + sinônimos CTFB + inversões corrigíveis |
| DwC-A avaliados / autoria preenchida | 343 / 12,6% | 343 / 12,6% | **666 / 30,7%** | Maior preenchimento em IPTs estrangeiros |

<sub>\* Na rodada inicial, o `LEFT JOIN` descartava registros com `genus`/`specificEpithet` nulos; corrigido em `R/artigo.R` (`IS NOT DISTINCT FROM`).</sub>

---

## Figuras da reanálise (300 DPI, inglês)

### Figura 1 — Probabilidade ajustada de problemas por coleção (GLMM sem circularidade)
![Figure 1 — GLMM collection estimates](figuras/fig1_forest_collections_en.png)

### Figura 2 — Distribuição espacial dos problemas geográficos
![Figure 2 — Geographic validation map](figuras/fig2_map_geographic_en.png)

### Figura 3 — Cobertura das espécies válidas do CTFB por classe
![Figure 3 — CTFB coverage by class](figuras/fig3_ctfb_coverage_class_en.png)

### Figura 4 — Documentação de inventários por unidade da federação (piso georreferenciado)
![Figure 4 — Inventory gaps by state](figuras/fig4_inventory_gaps_state_en.png)

### Figura 5 — Conformidade Darwin Core (preenchimento e validade por coleção)
![Figure 5 — Darwin Core compliance](figuras/fig5_dwc_compliance_en.png)

### Figura 6 — Expansão espacial da iluminação recíproca (bacias DHN250 e ecorregiões MEOW)
![Figure 6 — Spatial expansion marine and river basins](figuras/fig7_marine_and_basins_en.png)

### Figura 7 — Balanço bidirecional da iluminação recíproca por classe zoológica
![Figure 7 — Reciprocal illumination quadrant](figuras/fig6_reciprocal_illumination_quadrant_en.png)

> A **Figura 8** (diagrama conceitual do ciclo contínuo com o portal de recomendações) está em [`docs/img/synthesis_en.png`](../docs/img/synthesis_en.png).

---

## Conteúdo desta pasta

```text
analises/
├── README.md                                  # Este guia (fluxograma geral, tabelas e figuras)
├── fluxograma.md                              # Fluxograma detalhado das decisões e salvaguardas metodológicas
├── figuras/                                   # 7 figuras finais em inglês (300 DPI)
│   ├── fig1_forest_collections_en.png
│   ├── fig2_map_geographic_en.png
│   ├── fig3_ctfb_coverage_class_en.png
│   ├── fig4_inventory_gaps_state_en.png
│   ├── fig5_dwc_compliance_en.png
│   ├── fig6_reciprocal_illumination_quadrant_en.png
│   └── fig7_marine_and_basins_en.png
├── resultados/                                # Tabelas resumo, JSONs de métricas e planilha de demandas
│   ├── metrics_2026-12-14.json
│   ├── baseline_2026-12-04.json
│   ├── resumo_extras_artigo.json
│   ├── demandas_manuscrito_comentarios.xlsx
│   ├── extra_triagem_gbif_ausentes_resumo.csv
│   ├── extra_resumo_por_origem.csv
│   ├── extra_tipos_por_origem.csv
│   ├── extra_tipos_nomes_ausentes.csv
│   ├── extra_cascata_usabilidade.csv
│   ├── extra_quadrante_iluminacao_reciproca.csv
│   ├── extra_coerencia_uf_coord.csv
│   ├── extra_confirmacao_piso_teto.csv
│   ├── extra_top_fora_jurisdicao_diagnostico.csv
│   ├── extra_mzusp_ornitologia_states.csv
│   └── extra_idade_ipt_vs_problemas.csv
└── scripts/                                   # Scripts das análises complementares e triagem externa
    ├── analises_extras_artigo.R
    └── triagem_gbif_ausentes.py
```

---

## Como reproduzir

```bash
# 1. Pipeline principal (ingestão DuckDB + validação + modelos + tabelas/figuras base)
bash scripts/atualizar_dados.sh
Rscript -e 'targets::tar_make()'

# 2. Análises adicionais de iluminação recíproca + diagnósticos C4/C8 + figuras em inglês
Rscript analises/scripts/analises_extras_artigo.R

# 3. Triagem externa dos nomes ausentes no GBIF Backbone (sugestão C7)
.venv/bin/python analises/scripts/triagem_gbif_ausentes.py \
  dados/ctfb/ctfb.duckdb \
  output/tabelas/nomes_ausentes.csv \
  output/tabelas/extra_triagem_gbif_ausentes.csv \
  --workers 12
```
