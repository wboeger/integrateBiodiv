# Arquitetura da análise — Status taxonômico e geográfico de coleções zoológicas brasileiras

## Questão científica
Qual é o grau de atualização taxonômica (frente ao CTFB) e a frequência de erros de
coordenadas/distribuição nos registros de espécimes zoológicos depositados em
coleções brasileiras e publicados via IPT? Como as coleções diferem entre si?

Destino: artigo sobre o status das coleções zoológicas brasileiras.

## Fontes e ferramentas existentes
- **BiodiversidadeDB** (Eduardo Dalcin; https://github.com/edalcin/BiodiversidadeDB):
  script Go que lê `ipt_sources.csv`, baixa os DwC-A e grava `biodiversidade.duckdb`
  (tabelas `taxon`, `occurrence`, `taxon_distribution`, `ingest_runs`…).
  Já sinaliza `hasSuspectCoordinates`. Tem a flag `-update-sources`, que atualiza
  apenas recursos de IPTs **já listados** (≈10 hosts).
- **validator** (https://github.com/wboeger/validator): Python; valida nomes de uma
  coleção contra o CTFB (sinônimos, variantes ortográficas, nomes duvidosos,
  mal-aplicados, homonímia, ausentes com sugestão fuzzy) + origem via CoL/GBIF.
  Hoje recebe a URL de **uma** coleção IPT e gera Excel.

## Etapas

### 1. Atualizar fontes e obter os dados
1.1. **Descobrir IPTs novos** de coleções zoológicas que não estejam em
     `ipt_sources.csv`: consultar o registro do GBIF (instalações do tipo IPT e
     datasets de ocorrência com país publicador = BR) e o inventário
     (`inventory/v2/dataset?type=dwca`) de cada IPT encontrado.
     Saída: lista de candidatos para revisão manual antes de entrar no CSV
     (com nome, instituição, URL, nº de registros, indício de ser zoológica).
1.2. Rodar `-update-sources` e depois a ingestão do BiodiversidadeDB →
     `biodiversidade.duckdb` (registrar data e versão do snapshot).

### 2. Filtrar o universo de análise
2.1. **Somente zoologia**: `kingdom = Animalia`. Atenção: 296 das 782 fontes de
     ocorrência estão sem `kingdom` em `ipt_sources.csv` → classificar pelo campo
     `kingdom` dos próprios registros; na falta, pela classificação superior do
     nome (CTFB/GBIF).
2.2. **Somente espécimes depositados**: `basisOfRecord = PreservedSpecimen`
     (ver decisão em aberto sobre MaterialSample/FossilSpecimen).
2.3. **Somente supostamente coletados no Brasil**, segundo o próprio registro
     (`country`/`countryCode`; harmonizar Brasil/Brazil/BR/BRA).
2.4. Registrar quantos registros cada filtro removeu, por coleção.

### 3. Validação taxonômica
Aplicar a lógica do **validator** (`build_ctfb_index` + `validate_all`) aos nomes
do universo filtrado, todas as coleções de uma vez, **usando a tabela `taxon`
(CTFB) do mesmo snapshot do DuckDB**. Assim o CTFB tem a mesma versão para todas
as coleções e não é baixado de novo.
Categorias por registro: válido, sinônimo, variante ortográfica, duvidoso,
mal-aplicado, homônimo/ambíguo, ausente no CTFB, identificado só até gênero ou
acima.

### 4. Validação geográfica (registros com coordenadas)
4.1. **Dentro do Brasil?** Testar se as coordenadas caem no território nacional:
     área continental + ilhas oceânicas (Fernando de Noronha, Rocas, Trindade e
     Martim Vaz, São Pedro e São Paulo) + mar territorial (ver decisão em aberto).
     Classificar: dentro / fora / no mar fora do limite / sem coordenadas.
     Considerar `coordinateUncertaintyInMeters` (pontos costeiros).
4.2. **Testes de erro típicos** (CoordinateCleaner ou equivalente): coordenadas
     zeradas, lat = lon, centroides de país/UF/município, coordenadas da
     instituição, sinal invertido ou lat/lon trocadas (testar se a correção cai
     no Brasil).
4.3. **Outlier geográfico** por espécie, usando todos os espécimes da espécie
     (todas as coleções juntas). Mínimo de N registros por espécie (proposto: 7).
     Método de distância (p. ex. `cc_outl`, quantil/MAD das distâncias).
4.4. **Coerência com a distribuição do CTFB** (`taxon_distribution`, por UF):
     o registro está numa UF onde o CTFB registra a espécie?
     Resultado esperado: indício de erro OU de nova ocorrência (não decidir qual).

### 5. Análise por coleção (independente e comparativa)
5.1. Para cada coleção: nº de registros, espécies, % por categoria taxonômica,
     % com coordenadas, % fora do Brasil, % com erro típico, % outliers,
     % fora da distribuição do CTFB.
5.2. Comparação entre coleções: modelos binomiais (GLM/GLMM) de
     P(problema) ~ coleção + grupo taxonômico + década de coleta (+ região),
     com coleção ou grupo como efeito aleatório se necessário; controle por
     tamanho da coleção.
5.3. Por grupo taxonômico (ordem/classe) e por década de coleta.

## Saídas
- **Tabela**: universo de dados — fontes, registros e efeito de cada filtro, por coleção.
- **Tabela**: estado taxonômico por coleção (categorias da etapa 3, n e %).
- **Tabela**: estado geográfico por coleção (categorias da etapa 4, n e %).
- **Figura**: mapa do Brasil (continente + ilhas + mar territorial) com registros
  classificados por categoria geográfica; painel por coleção ou pelas maiores.
- **Figura**: mapa hexbin da proporção de registros problemáticos.
- **Figura**: ranking/forest plot das coleções (proporção de problemas com IC 95%).
- **Figura**: proporção de problemas por grupo taxonômico e por década.
- **Tabela suplementar**: lista de registros sinalizados (occurrenceID,
  coleção, problema), para devolver aos curadores.
- **Texto**: métodos e resultados no formato de artigo (pt e/ou en).

## Observações / restrições
- A análise avalia os **dados publicados no IPT**, não o acervo físico: um
  registro pode estar corrigido na base interna e desatualizado no IPT.
  O artigo deve deixar isso claro.
- Outlier ≠ erro: é um registro sinalizado. Não afirmar erro sem verificação.
- A completude do próprio CTFB limita a validação ("ausente no CTFB" pode ser
  lacuna do catálogo).
- Seed fixo: 2026. Registrar a data do snapshot e as versões do CTFB e das fontes.
- Não alterar o repositório do Eduardo Dalcin diretamente (ver decisão em aberto).

## Decisões tomadas (21/11/2026)
1. Limite marinho: classificar em terra / mar territorial (12 mn) / ZEE (200 mn) /
   fora, e comparar os resultados com os dois limites. Polígonos: Marine Regions
   (VLIZ) para 12 mn e ZEE; IBGE para o território terrestre e as ilhas.
2. "Espécie brasileira" = registro com `country` = Brasil (o que a coleção
   declara). A presença do nome no CTFB é um **resultado**, não um filtro.
3. Linguagem: Python para a descoberta de IPTs e a validação taxonômica
   (reaproveita o validator); R para a geografia, estatística, mapas e o
   relatório (`targets`, `sf`, `CoordinateCleaner`, Quarto). A interface entre
   os dois é o DuckDB/Parquet.
4. Descoberta de IPTs: módulo próprio que gera `ipts_candidatos.csv`; o usuário
   aprova; os aprovados entram no `ipt_sources.csv` de um fork local. Pode virar
   PR ao BiodiversidadeDB depois.

## Decisões em aberto (valem os padrões abaixo até o usuário dizer o contrário)
5. `basisOfRecord`: padrão = só PreservedSpecimen; MaterialSample e
   FossilSpecimen ficam excluídos e são contados.
6. Registros sem `country` mas com coordenadas no Brasil: padrão = excluídos do
   universo principal e reportados à parte.
7. Unidade de comparação: padrão = coleção (recurso IPT), com agregação por
   instituição como análise secundária.
8. Identificação das coleções no artigo: padrão = pelo nome (os dados são
   públicos); decidir antes da submissão.
