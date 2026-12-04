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
