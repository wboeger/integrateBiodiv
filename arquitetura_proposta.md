# Sugestões de mudança em arquitetura.md (03/12/2026, recorte territorial)

> Não apliquei estas mudanças em `arquitetura.md`; ficam para o Walter decidir. Abaixo, a proposta
> intermediária de 21/11/2026, mantida como estava.

1. **Etapa 9.1**: acrescentar que as camadas do Marine Regions são baixadas com `sovereign1 = 'Brazil'`
   (inclui as feições de Trindade e Martim Vaz, `territory1 = 'Trindade'`) e que o recorte para se o
   teste das ilhas oceânicas falhar (pontos a 20 km e 100 mn de Noronha, Rocas, São Pedro e São Paulo,
   Trindade e Martim Vaz na ZEE; pontos em terra das ilhas na terra do IBGE ou no MT).
2. **Etapa 9.3**: trocar "Registros sem coordenada formam um conjunto à parte, aceito pelo país declarado
   (estado confirmado ou só país)" por: "Registros sem coordenada entram só se forem Brasil sem
   ambiguidade, em dois conjuntos (estado confirmado: stateProvince é UF; só país: estado vazio e
   localidade sem outro país). Os ambíguos (estado que não é UF, outro país citado em locality,
   stateProvince ou county, ou país conflitante) ficam fora das métricas e são reportados."
3. **Etapa 4.1** (análise principal): as camadas `mt12_br.json` e `eez_br.json` foram baixadas com
   `territory1 = 'Brazil'` e não cobrem Trindade e Martim Vaz. A correção (`sovereign1 = 'Brazil'`) foi
   aprovada pelo Walter em 03/12/2026 e vai num commit separado.
4. **Decisões**: há dois itens numerados 16 (24/11 e 01/12); sugiro renumerar a partir do item do recorte.

---

# Arquitetura da análise — Status taxonômico e geográfico de coleções zoológicas brasileiras

> Proposta intermediária de 21/11/2026, substituída pela nova `arquitetura.md` (22/11/2026).
> Mudanças marcadas com **[NOVO]**. Gerada em 21/11/2026.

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

### 0. Ambiente **[NOVO]**
0.1. Clonar `edalcin/BiodiversidadeDB` localmente em `vendor/BiodiversidadeDB`
     (sem fork no GitHub). Só `ipt_sources.csv` é alterado.
0.2. Clonar `wboeger/validator` em `vendor/` e usar `ctfb_validator` como biblioteca.
0.3. Instalar o que falta: Quarto; pacotes R `targets`, `tarchetypes`, `renv`,
     `glmmTMB`, `duckdb`, `arrow`, `gt`; `.venv` Python com `requirements.txt`.
0.4. Os dados são gerados localmente com o BiodiversidadeDB e a planilha de IPTs
     dele (nada vem pronto em `dados/`).

### 1. Atualizar fontes e obter os dados
1.1. **Descobrir IPTs novos** de coleções zoológicas que não estejam em
     `ipt_sources.csv`: consultar o registro do GBIF (instalações do tipo IPT e
     datasets de ocorrência com país publicador = BR) e o inventário
     (`inventory/v2/dataset?type=dwca`) de cada IPT encontrado.
     Saída: `ipts_candidatos.csv` para revisão manual antes de entrar no CSV
     (nome, instituição, URL, nº de registros, indício de ser zoológica).
     Os aprovados entram no `ipt_sources.csv` do clone local.
1.2. Rodar `-update-sources` e depois a ingestão do BiodiversidadeDB →
     `biodiversidade.duckdb` (registrar data e versão do snapshot).

### 2. Filtrar o universo de análise
2.1. **Somente zoologia**: `kingdom = Animalia`. Atenção: 296 das 782 fontes de
     ocorrência estão sem `kingdom` em `ipt_sources.csv` → classificar pelo campo
     `kingdom` dos próprios registros; na falta, pela classificação superior do
     nome (CTFB/GBIF).
2.2. **Somente espécimes depositados**: `basisOfRecord = PreservedSpecimen`.
     MaterialSample e FossilSpecimen ficam excluídos e são contados.
2.3. **Somente supostamente coletados no Brasil**, segundo o próprio registro
     (`country`/`countryCode`; harmonizar Brasil/Brazil/BR/BRA).
     **[NOVO]** Registros sem `country` mas com coordenadas no Brasil ficam fora
     do universo principal e são reportados à parte.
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
4.1. **Dentro do Brasil?** Classificar em terra / mar territorial (12 mn) /
     ZEE (200 mn) / fora / sem coordenadas. Polígonos: IBGE (território terrestre
     e ilhas oceânicas: Fernando de Noronha, Rocas, Trindade e Martim Vaz, São
     Pedro e São Paulo) e Marine Regions/VLIZ (12 mn e ZEE).
     **[NOVO]** O desfecho principal "dentro do Brasil" = terra + 12 mn; o limite
     da ZEE é análise de sensibilidade.
     Considerar `coordinateUncertaintyInMeters` (pontos costeiros).
4.2. **Testes de erro típico** (CoordinateCleaner): coordenadas zeradas,
     lat = lon, centroides de país/UF/município, coordenadas da instituição,
     sinal invertido ou lat/lon trocadas (testar se a correção cai no Brasil).
4.3. **Outlier geográfico** por espécie, usando todos os espécimes da espécie
     (todas as coleções juntas). Mínimo de N registros por espécie (proposto: 7).
     Método de distância (p. ex. `cc_outl`, quantil/MAD das distâncias).
     **[NOVO]** Usa o **nome validado** (sinônimo → válido), da etapa 3, e roda
     só em registros dentro do Brasil e sem erro típico (4.1 e 4.2).
4.4. **Coerência com a distribuição do CTFB** (`taxon_distribution`, por UF):
     o registro está numa UF onde o CTFB registra a espécie?
     Resultado esperado: indício de erro OU de nova ocorrência (não decidir qual).
     **[NOVO]** Mesma restrição do 4.3: só registros dentro do Brasil e sem erro
     típico, com nome validado.

### 5. Análise por coleção (independente e comparativa)
5.1. Para cada coleção: nº de registros, espécies, % por categoria taxonômica,
     % com coordenadas, % fora do Brasil, % com erro típico, % outliers,
     % fora da distribuição do CTFB.
5.2. **[NOVO]** Definição de "problema" (três desfechos binários):
     - **Taxonômico**: sinônimo, variante ortográfica, duvidoso, mal-aplicado,
       homônimo/ambíguo ou ausente no CTFB. Registros identificados só até gênero
       ou acima não entram no numerador; são reportados à parte.
     - **Geográfico**: fora do Brasil, erro típico, outlier ou fora da UF do CTFB.
       Registros sem coordenadas ficam fora do denominador geográfico.
     - **Combinado**: qualquer um dos dois.
5.3. **[NOVO]** Comparação entre coleções: GLMM binomial
     `P(problema) ~ grupo taxonômico + década de coleta (+ região) + log(n da coleção) + (1 | coleção)`.
     O efeito aleatório dá estimativas por coleção com encolhimento (coleções
     pequenas não produzem extremos falsos). O forest plot usa os BLUPs com IC 95%.
     Sensibilidade: GLM com coleção como efeito fixo, só para coleções com n
     suficiente. Análise secundária: agregação por instituição.
5.4. Por grupo taxonômico (ordem/classe) e por década de coleta.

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
- Não alterar o repositório do Eduardo Dalcin diretamente; só o clone local, e só
  o `ipt_sources.csv`. Um fork no GitHub só se for pedido, para um PR futuro.

## Decisões tomadas
1. Limite marinho: classificar em terra / 12 mn / ZEE / fora e comparar os dois
   limites; 12 mn é o principal, ZEE é sensibilidade. (21/11/2026)
2. "Espécie brasileira" = registro com `country` = Brasil. A presença do nome no
   CTFB é um **resultado**, não um filtro. (21/11/2026)
3. Linguagem: Python para descoberta de IPTs e validação taxonômica; R para
   geografia, estatística, mapas e relatório. Interface: DuckDB/Parquet. (21/11/2026)
4. Descoberta de IPTs: módulo próprio gera `ipts_candidatos.csv`; o usuário
   aprova; os aprovados entram no `ipt_sources.csv` do clone local. (21/11/2026)
5. **[NOVO]** `basisOfRecord`: só PreservedSpecimen; MaterialSample e
   FossilSpecimen excluídos e contados. (21/11/2026)
6. **[NOVO]** Registros sem `country` mas com coordenadas no Brasil: fora do
   universo principal, reportados à parte. (21/11/2026)
7. **[NOVO]** Unidade de comparação: coleção (recurso IPT), modelada com GLMM
   (coleção como efeito aleatório); instituição como análise secundária. (21/11/2026)
8. **[NOVO]** Identificação das coleções no artigo: pelo nome (dados públicos);
   decidir antes da submissão. (21/11/2026)
9. **[NOVO]** Outlier e UF-CTFB usam nome validado e só registros dentro do Brasil
   e sem erro típico. (21/11/2026)
10. **[NOVO]** "Problema" tem três desfechos: taxonômico, geográfico e combinado
    (definições na etapa 5.2). (21/11/2026)
11. **[NOVO]** Ambiente: instalar pacotes R, Quarto e `.venv` como etapa 0. (21/11/2026)

## Decisões em aberto
Nenhuma.
