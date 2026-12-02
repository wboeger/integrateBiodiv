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
- "Dentro do Brasil" = terra (IBGE) + mar territorial de 12 mn (Marine Regions); a ZEE é
  sensibilidade. Círculo de incerteza que toca o Brasil não conta como fora.
- Desfecho geográfico = país declarado Brasil × coordenadas fora de Brasil + mar territorial (ver seção de 23/11/2026).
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
