# Arquitetura da análise — Listas de espécies e coleções zoológicas brasileiras: uma retroalimentação

> Reescrita em 22/11/2026 (o usuário autorizou reescrever `arquitetura.md` e o `README.md`
> sempre que necessário). A versão anterior está em `.arquitetura/arquitetura_original_2026-11-21.md`;
> a proposta intermediária, em `.arquitetura/arquitetura_proposta_2026-11-21.md`.

## Ideia do artigo
Listas de espécies (aqui, o Catálogo Taxonômico da Fauna do Brasil, **CTFB**) e dados de
coleções se retroalimentam. A lista organiza o conhecimento dos especialistas e é usada
para atualizar os nomes nas coleções. As coleções, por sua vez, mostram o que falta na
lista: espécies não listadas, distribuições maiores, tipos depositados. O resultado
esperado é uma lista mais completa e dados de coleção mais corretos, compatíveis com a
opinião atualizada dos taxonomistas, como as listas foram concebidas para permitir.

O artigo mede o estado atual dessa retroalimentação nos dados de espécimes publicados via
IPT por coleções brasileiras. **O CTFB é sempre a referência**: nenhuma outra lista
(CoL, GBIF) decide se um nome ou uma distribuição está certo.

## A rede de dados: nós e papéis
A retroalimentação acontece numa rede com quatro nós. Eles têm papéis diferentes, e a
análise trata cada um de acordo com o papel.

| Nó | Papel na rede | Gera novidade? |
|---|---|---|
| **Coleções zoológicas** (brasileiras e do exterior com espécimes do Brasil) | Guardam os espécimes e publicam os dados (nome, identificação, localidade, coordenadas, tipos) | Sim: ocorrências, identificações, nomes ainda não listados |
| **CTFB** | Registra a opinião atual dos especialistas (nomes válidos, sinonímias, distribuição por UF) | Sim: decisões taxonômicas e de distribuição |
| **SiBBr** (Sistema de Informação sobre a Biodiversidade Brasileira) | Infraestrutura nacional: hospeda o IPT em que publica grande parte das coleções brasileiras (`ipt.sibbr.gov.br`, instância `colecoes-cientificas`), recebe e redistribui os dados e é o nó brasileiro do GBIF | Não: recebe e usa dados, mas não produz informação taxonômica ou de ocorrência nova |
| **GBIF** | Agregador global; indexa os recursos publicados pelos IPTs (inclusive o do SiBBr) | Não; aqui só corrobora (etapa 10.3) |

O **SiBBr** é um nó **de infraestrutura**, não de conhecimento. Ele não decide se um nome ou
uma distribuição está certo (essa referência é sempre o CTFB) e não é fonte independente de
evidência: um registro visto no SiBBr e no GBIF é o mesmo registro da coleção, contado uma vez.
Mas a proposta depende dele: é o canal pelo qual muitas coleções publicam, pelo qual esta
análise lê os dados (etapa 1) e pelo qual as correções feitas pelas coleções voltam a ficar
visíveis. Por isso:
- a disponibilidade, a versão e os endereços do IPT do SiBBr afetam a cobertura da análise; uma
  falha nessa camada é registrada como problema de infraestrutura (bloco D, D4), não da coleção;
- o SiBBr não é o único ponto de entrada: coleções que publicam em outros IPTs (CRIA, JBRJ,
  Fiocruz, Pensoft, IPTs institucionais etc.) entram na análise do mesmo modo (ver "Escopo dos
  dados");
- coleções do **exterior** (museus estrangeiros) também guardam material do Brasil e entram na
  rede como coleções, desde que publiquem espécimes preservados de animais do Brasil; recebem
  recomendações como as coleções brasileiras.

```mermaid
flowchart LR
  COL["Coleções<br/>(geram novidade)"] -- "publicam DwC-A" --> SIB["SiBBr: IPT nacional<br/>(infraestrutura)"]
  COL -. "outros IPTs brasileiros (CRIA, JBRJ...)" .-> GBIF["GBIF<br/>(agregador global)"]
  EXT["Coleções do exterior<br/>com espécimes do Brasil"] -. "IPTs do exterior" .-> GBIF
  GBIF -. "descoberta de IPTs (1.1, 1.3)" .-> AN
  SIB -- "nó nacional; redistribui" --> GBIF
  CTFB["CTFB<br/>(gera novidade; referência)"] -- "IPT do CTFB / faunabr" --> AN["Esta análise e<br/>recomendações (etapa 10)"]
  SIB -- "leitura dos DwC-A (etapa 1)" --> AN
  GBIF -. "só corrobora (10.3)" .-> AN
  AN -- "recomendações às coleções" --> COL
  AN -- "recomendações ao CTFB" --> CTFB
  PLA["Coleções sem IPT<br/>(planilha enviada no portal)"] -. "planilha aprovada (11)" .-> AN
```

## Escopo dos dados
- **Fontes (IPTs)**: entram as coleções publicadas no IPT do SiBBr e também as de **qualquer
  outro IPT** (CRIA, JBRJ, Fiocruz, Pensoft, IPTs institucionais etc.), brasileiro ou do
  exterior. A busca de IPTs é uma etapa do ciclo mensal (etapas 1.1 e 1.3) e explora ativamente
  fontes fora do SiBBr; nenhuma coleção fica de fora por não estar no SiBBr. O repositório de
  origem de cada coleção e se ela é brasileira ou do exterior são registrados.
- **Coleções do exterior** entram só se publicam espécimes preservados de animais coletados em
  território brasileiro (critério obrigatório da etapa 1.3; decisão do Walter, 03-04/12/2026). Delas, como das brasileiras, a análise
  usa só os registros do Brasil.
- **Entrada de fontes novas**: IPTs brasileiros encontrados na busca (1.1) e coleções cadastradas
  pelos curadores no formulário só entram no CSV de fontes depois da aprovação do Walter; IPTs do
  exterior que cumprem os critérios da 1.3 entram automaticamente, marcados como novos, e o
  Walter pode vetar qualquer um (situação `excluida` no registro).
- Só entram **coleções (recursos IPT) que tenham espécimes do Brasil**. Fontes sem nenhum
  espécime preservado de animal com `country` = Brasil ficam fora, e a lista delas é
  reportada.
- Dentro dessas coleções, a análise usa só os **registros de espécimes preservados de
  animais com `country` = Brasil**. Registros de outros países dessas mesmas coleções não
  entram.
- Observações (humanas ou por máquina), amostras de material, fósseis, plantas e fungos
  ficam fora, e cada filtro é contado por coleção.

## Perguntas específicas
Cada pergunta usa o CTFB como referência. Os blocos A a C estão em ordem de dependência.

### Bloco A — Da lista para a coleção: os dados estão atualizados?
- **A1.** Que fração dos registros usa o nome válido do CTFB? Que fração usa sinônimo,
  variante ortográfica, nome duvidoso ou mal-aplicado?
- **A2.** Quantas espécies válidas do CTFB têm ao menos um espécime nas coleções
  (cobertura)? Quantas têm espécimes em uma única coleção? Como isso varia por classe e
  ordem?
- **A3.** Quantas espécies do CTFB só são "visíveis" nas coleções por nomes
  desatualizados (sinônimos)? Isso mede o quanto a lista ainda não chegou ao acervo.
- **A4.** Coleções diferentes usam nomes diferentes para a mesma espécie do CTFB? Quais
  coleções estão mais alinhadas ao CTFB, depois de controlar grupo, década e tamanho?

### Bloco B — Da coleção para a lista: o que as coleções ensinam ao CTFB?
- **B1. Nomes ausentes.** Quantos nomes de espécie de registros do Brasil não existem no
  CTFB, nem como sinônimo? Desses, quantos são provável erro de grafia (variante próxima
  de um nome do CTFB), quantos são morfoespécies ou nomes malformados, e quantos são
  **candidatos a omissão da lista** (nome bem formado, usado por duas ou mais coleções
  independentes)?
- **B2. Distribuição.** A distribuição que as coleções trazem só pode corrigir o CTFB
  depois de ser validada. Um registro entra como evidência de distribuição só se passar
  por todos os testes geográficos: tem coordenadas, está no Brasil (terra), não tem erro
  típico, não é outlier da espécie e o nome é válido ou sinônimo resolvido no CTFB. Com
  os registros validados, a pergunta é: quantas espécies têm UFs com evidência consistente
  que o CTFB não lista? (O CTFB registra a distribuição marinha pela UF costeira; registros no mar
  contam para a UF defronte, etapa 4.5.) "Consistente" = duas ou mais coleções independentes e três ou mais
  localidades. Esses são **candidatos a ampliação de distribuição**. Registros fora da UF
  do CTFB sem evidência consistente são tratados como **sinalizados para a coleção**
  (provável erro, ou ocorrência a verificar).
  Duas saídas: (a) um **flag por registro**, para as coleções; (b) uma **distribuição
  corrigida por espécie**, para o CTFB.
- **B3. Tipos.** Os espécimes-tipo que o CTFB cita (`taxon_types_and_specimen`) são
  localizáveis nos acervos publicados (por `catalogNumber` e `collectionCode`)? Quantos
  tipos citados não aparecem em nenhuma coleção publicada?
- **B4. Outros campos do CTFB.** Além da UF, que campos do CTFB os dados das coleções podem
  alimentar? Hoje: bacia hidrográfica das espécies de água doce (campo que o CTFB não tem;
  proposta de campo novo), domínio biogeográfico marinho (ecorregião e província MEOW, campo do
  workspace do CTFB que não é exportado), substrato marinho (espécies com espécimes no mar aberto que o CTFB não
  dá como marinhas) e material-tipo publicado pelas coleções (`typeStatus`). Países e endemismo
  dependem dos registros de fora do Brasil (etapa futura).

### Bloco C — Compatibilidade com a opinião dos especialistas
- **C1.** Os grupos com CTFB mais completo e mais revisado (maior cobertura em A2) têm
  coleções mais alinhadas (menor proporção de problemas em A1)?
- **C2.** Registros identificados mais recentemente (`dateIdentified`) estão mais
  atualizados que os antigos? Isso indica se a identificação em coleções acompanha a
  lista.
- **C3.** Que coleções e grupos concentram os problemas taxonômicos e geográficos?
  (Comparação entre coleções, com GLMM.)

### Bloco D — Conformidade dos IPTs com o Darwin Core
Usa as skills de https://github.com/edalcin/biodiversityDataSkills (clone local em
`vendor/biodiversityDataSkills`): `darwin-core` (termos e vocabulário recomendado),
`ipt` (saúde de instâncias e recursos), `biohousekeeper` (termos obrigatórios e fora do
padrão), `iczn` (formato de nome e autoria zoológicos) e `DataProvenance` (quem, quando
e como, lidos no EML).
- **D1.** Os pacotes DwC-A das coleções do universo são válidos (ZIP, `meta.xml`, arquivos
  listados, núcleo `Occurrence`) e usam só termos do Darwin Core?
- **D2.** Os valores seguem o padrão: `basisOfRecord` no vocabulário recomendado,
  `eventDate` em ISO 8601, `countryCode` ISO 3166-1 alfa-2, coordenadas numéricas dentro
  do intervalo, nome binomial sem prefixo de família, autoria no formato zoológico?
- **D3.** O EML traz os metadados de proveniência e uso (título, resumo, criador, contato,
  data de publicação, licença, cobertura geográfica e taxonômica, métodos, citação,
  identificador de versão)?
- **D4.** Os servidores IPT e os recursos analisados estão saudáveis (versão, alcance,
  recurso publicado, desatualizado, contagem coerente com o GBIF)?
- **D5.** A conformidade com o padrão acompanha os problemas taxonômicos e geográficos
  por coleção? (Correlação de Spearman; resultado exploratório.)

### Limite do desenho
Um único snapshot não mede a velocidade da retroalimentação (quanto tempo a coleção leva
para adotar uma mudança do CTFB). Para isso seria preciso repetir a análise com versões
sucessivas do CTFB e das fontes. O pipeline registra a data do snapshot e as versões para
permitir essa repetição, mas o artigo não afirma tendência temporal sem ela.

## Fontes e ferramentas
- **biodiversityDataSkills** (Eduardo Dalcin; https://github.com/edalcin/biodiversityDataSkills):
  conjunto de skills de dados de biodiversidade. Usadas só como referência (lista de termos,
  vocabulário, verificador de IPT em modo público e somente leitura, sem credenciais e sem
  a ação `publish`). Clone local em `vendor/biodiversityDataSkills`, não alterado.
- **BiodiversidadeDB** (Eduardo Dalcin; https://github.com/edalcin/BiodiversidadeDB):
  programa em Go que lê `ipt_sources.csv`, baixa os DwC-A e grava `biodiversidade.duckdb`
  (tabelas `taxon`, `occurrence`, `taxon_distribution`, `taxon_types_and_specimen`,
  `ingest_runs`…). Clone local em `vendor/BiodiversidadeDB`, sem fork no GitHub. Só o
  `ipt_sources.csv` e a ingestão tolerante a linhas malformadas foram alterados
  localmente, com permissão do usuário.
- **SiBBr** (https://sibbr.gov.br; IPT em https://ipt.sibbr.gov.br/colecoes-cientificas/): IPT
  nacional que hospeda os recursos de grande parte das coleções do universo; nó brasileiro do GBIF.
  Papel de infraestrutura (ver "A rede de dados"); lido pelo BiodiversidadeDB como qualquer outro IPT.
- **validator** (https://github.com/wboeger/validator): biblioteca Python `ctfb_validator`,
  usada para classificar nomes contra o CTFB. O índice do CTFB vem da tabela `taxon` do
  mesmo snapshot.

## Etapas

### 0. Ambiente (implementada)
Clonar BiodiversidadeDB e validator em `vendor/`; instalar Quarto, pacotes R e `.venv`.
Os dados são gerados localmente com o BiodiversidadeDB e a planilha de IPTs dele.

### 1. Atualizar fontes e obter os dados (implementada)
1.1. **IPTs brasileiros** (a cada rodada mensal): descobrir IPTs novos de coleções zoológicas
     brasileiras, no SiBBr e fora dele (registro do GBIF, publicador com país = BR, + inventário
     de cada IPT) → `ipts_candidatos.csv`, para aprovação manual antes de entrar no CSV local.
     Cadastros pelo formulário dos curadores seguem o mesmo caminho.
1.2. Corrigir endereços mudados, remover fontes mortas e fontes só de plantas/fungos do
     CSV local (com registro em `dados/intermediarios/`), rodar a ingestão e registrar
     data e versão do snapshot.
1.3. **IPTs do exterior** (a cada rodada mensal, dentro de `scripts/atualizar_dados.sh`;
     `python/descobrir_ipts_internacionais.py`): no registro do GBIF, datasets de ocorrência
     publicados por IPT de organização sediada fora do Brasil, com **ao menos um espécime preservado
     de Animalia coletado em território brasileiro**. Território = `country` = BR interpretado pelo
     GBIF (país declarado ou, na falta dele, as coordenadas, que o GBIF atribui ao país também no mar
     territorial e na ZEE). A zona de cada registro (terra e águas interiores / mar territorial / ZEE e
     plataforma / fora da jurisdição; anfíbios só terra e águas interiores) é decidida na etapa 4,
     como para as coleções brasileiras. **Só animais**, com a regra da lista curada (1.2): Animalia
     < 5% dos espécimes preservados → fora; ≥ 95% → `kingdom = Animalia`; entre os dois → misto, sem
     kingdom (o universo filtra os registros não animais). Os que cumprem os critérios **entram
     automaticamente** na lista curada (`patches/ipt_sources_local.csv`) e na cópia do
     BiodiversidadeDB, marcados como novos (`novo = sim`) no registro persistente
     `dados/sistema/ipts_internacionais.csv`, que guarda a primeira e a última vez que cada dataset
     foi visto e a situação. `excluida` escrita à mão veta um dataset para sempre. Datasets com mais de
     2 milhões de registros (o DwC-A é baixado inteiro) ficam como `grande_revisar` até o Walter
     marcar `incluida_manual`. A etapa não toca no banco.

### 2. Filtrar o universo (implementada; escopo acima)
2.1. Só Animalia (reino do registro; na falta, pela classificação do nome no CTFB).
2.2. Só `PreservedSpecimen` (grafias normalizadas).
2.3. Só `country` = Brasil (Brasil/Brazil/BR/BRA). Registros sem país mas com coordenadas
     no Brasil ficam fora do universo principal e são reportados à parte.
2.4. **Só coleções com ao menos um espécime do Brasil** (lista das excluídas reportada).
2.5. Contar o efeito de cada filtro, por coleção.

### 3. Validação taxonômica contra o CTFB (implementada)
Categorias por registro: válido, sinônimo, variante ortográfica, duvidoso, mal-aplicado,
homônimo/ambíguo, ausente no CTFB, identificado só até gênero ou acima. Epítetos abertos
(sp., cf., aff., indet.) contam como gênero.

### 4. Validação geográfica (implementada)
4.1. Dentro do Brasil, em quatro zonas: **terra e águas interiores** (IBGE + águas interiores do
     Marine Regions) / **mar territorial** (12 mn) / **ZEE e plataforma continental** (200 mn +
     plataforma estendida) / **fora da jurisdição**. Mar territorial + ZEE + plataforma = Amazônia
     Azul, que vale para todos os grupos animais exceto anfíbios (IBGE 2026); para anfíbios só
     terra e águas interiores. Incerteza de coordenada considerada.
     **O desfecho geográfico (`prob_geo`) compara só a presença no Brasil**: o registro declara
     o país como Brasil (BR, BRA, Brasil, Brazil) e as coordenadas caem fora da jurisdição
     (anfíbios: fora da terra e águas interiores), e fora do raio de incerteza. **Só essa
     categoria é erro estrito.** Terra + 12 mn (critério anterior) e terra + 12 mn + ZEE ficam
     como análises de sensibilidade. Coordenadas fora do intervalo válido não são
     avaliadas. Coordenadas: `decimalLatitude/Longitude`; na falta do par, `verbatimLatitude/
     Longitude` (número simples, vírgula decimal ou graus-minutos-segundos com S/W/O;
     UTM não é lido). A origem fica em `coord_origem`.
4.2. Erros típicos: CoordinateCleaner (`cc_val`, `cc_zero`, `cc_equ`, `cc_cen`, `cc_cap`,
     `cc_inst`) e centroides de UF/município (IBGE, 1 km); sinal invertido e lat/lon
     trocadas.
4.3. Outlier por espécie (nome validado; só registros dentro do Brasil e sem erro típico;
     localidades únicas a 0,01°; mínimo de 7; `cc_outl`, quantil, múltiplo 5).
     Os itens 4.2 a 4.4 são diagnósticos separados e não entram no desfecho geográfico.
4.4. Coerência com a distribuição do CTFB por UF (mesma restrição do 4.3; no mar, a UF costeira da 4.5). A lista de UFs do
     CTFB é incompleta ou ausente para muitas espécies; um registro numa UF não listada é
     lacuna do CTFB (candidata a inclusão, ver 6.4), não erro do registro. A distribuição e a versão
     do CTFB vêm do pacote `{faunabr}` (CRAN); a `taxon_distribution` do BiodiversidadeDB só confere.

4.5. **Unidades regionais** (05/12/2026; `R/regioes.R`). O CTFB publicado (IPT do JBRJ, `{faunabr}`) guarda
     a distribuição só por UF, também a das espécies marinhas, e não tem campo de região marinha nem de bacia.
     Por coordenada distinta:
     - **UF costeira no mar** (`uf_mar`): setores marinhos por UF, pela UF mais próxima da costa (Voronoi de
       pontos da linha de costa a cada 5 km, recortado por águas interiores + mar territorial + ZEE + plataforma
       estendida). As ilhas oceânicas já estão nas UFs do IBGE. `uf_dist` = UF do IBGE em terra, `uf_mar` no mar;
     - **domínio biogeográfico marinho**: ecorregião e província MEOW (Spalding et al. 2007; Marine
       Regions/VLIZ). É a regionalização do campo "Marine Biogeographic Domain" do workspace do CTFB (províncias,
       ecorregiões do Brasil e "Oceanic islands"), que não sai no IPT nem na busca pública. Ponto no mar
       brasileiro fora dos polígonos da MEOW recebe a ecorregião mais próxima (marcado);
     - **mar aberto**: ponto no mar a ≥ 5 km da terra (para o substrato marinho, 6.9);
     - **bacia hidrográfica** em terra: Divisão Hidrográfica Nacional do IBGE (DHN250, 2021), macrorregião
       (as 12 regiões hidrográficas da Resolução CNRH 32/2003) e mesorregião hidrográfica.
     A conferência no GBIF de UF pelo mar, de bacia e de ecorregião usa a geometria simplificada do setor, da
     bacia ou da ecorregião (o GADM é só terra e o GBIF não indexa bacias nem a MEOW).

### 5. Comparação entre coleções (implementada)
Desfechos: problema taxonômico, geográfico e combinado. GLMM binomial
`P(problema) ~ grupo + década (+ região) + log(n da coleção) + (1 | coleção)`, forest plot
dos BLUPs e sensibilidade com GLM de coleção fixa. Responde A1, A4 (parte) e C3.

### 6. Retroalimentação lista ↔ coleção (implementada, exceto 6.5)
6.1. **Cobertura** (A2, A3): por espécie válida do CTFB, número de registros, de coleções
     e de registros só por nome desatualizado. Tabela por classe e ordem.
6.2. **Discordância entre coleções** (A4): por espécie do CTFB, conjunto de nomes usados
     em cada coleção; índice de alinhamento por coleção.
6.3. **Nomes ausentes** (B1): classificar nomes ausentes em variante de grafia (distância
     pequena de um nome do CTFB), malformado/morfoespécie e candidato a omissão (critério
     de coleções independentes e número mínimo de registros). Lista para os curadores do
     CTFB.
6.4. **Distribuição corrigida** (B2): usar só registros validados (coordenadas, dentro do
     Brasil, sem erro típico, sem outlier, nome válido ou sinônimo). Em terra vale a UF do IBGE; no
     mar (Amazônia Azul; anfíbios não), a UF costeira defronte (4.5), com a parte marinha contada à
     parte (`n_registros_mar`). O teste de outlier (4.3) cobre terra + 12 mn; registros na ZEE e na
     plataforma entram sem ele. Por espécie
     e UF, contar registros, coleções e localidades distintas (0,01°) e classificar:
     - `confirmada`: a UF está no CTFB e tem registro validado;
     - `nova_forte`: a UF não está no CTFB e tem ≥2 instituições e ≥3 localidades (proposta
       de inclusão no CTFB);
     - `nova_fraca`: a UF não está no CTFB e a evidência é menor (só reportada);
     - `ctfb_sem_registro`: a UF está no CTFB sem registro validado (mantida; falta de
       registro não é prova de ausência).
     O CTFB nunca perde UF por esta análise. Saídas: `distribuicao_corrigida.csv` (para o
     CTFB) e `registros_uf_fora_ctfb.csv` (flag por registro, para as coleções, com o
     status da UF).
6.5. **Tipos** (B3; não implementada: a tabela de tipos do CTFB veio vazia): cruzar `taxon_types_and_specimen` com `occurrence`; contar tipos
     localizados e não localizados.
6.6. **Identificação recente** (C2): proporção de problemas taxonômicos por ano de
     identificação (`dateIdentified`); só registros com data válida.
6.7. **Cobertura × alinhamento por grupo** (C1): relação entre A2 e A1 por classe/ordem.
6.8. **Distribuição por bacia** (B4; 05/12/2026): espécies de água doce no CTFB (hábitat), registros
     validados em terra, por espécie e mesorregião hidrográfica (DHN250): `forte` = ≥ 2 instituições e
     ≥ 3 localidades; `fraca` = menos. Saídas `distribuicao_bacias.csv` e `distribuicao_bacias_macro.csv`.
6.9. **Substrato marinho** (B4): espécie válida cujo hábitat no CTFB não inclui "marinho", com registros
     validados no mar aberto (≥ 5 km da terra) de ≥ 2 instituições e ≥ 3 localidades. Anfíbios fora.
     Saída `habitat_marinho_candidatas.csv`.
6.10. **Material-tipo publicado** (B4): registros de nome válido ou sinônimo com `typeStatus` de
     material-tipo, para o campo de tipos do CTFB (que veio vazio, 6.5). Saída `material_tipo_colecoes.csv`.
     Países e endemismo (registros de espécies do CTFB fora do Brasil) ficam para uma etapa futura: o
     universo só tem registros do Brasil.
6.11. **Domínio biogeográfico marinho** (B4): por espécie e ecorregião MEOW, registros validados no mar
     (anfíbios não), `forte` = ≥ 2 instituições e ≥ 3 localidades. Como o campo do CTFB não é exportado, a
     sugestão (CTFB-11) é conferir e, se faltar, marcar a ecorregião, a província e, nas ilhas oceânicas,
     "Oceanic islands". Saída `dominio_marinho.csv`.

### 7. Apoio ao artigo (implementada)
7.1. Categorias por nome distinto e por registro, comparáveis a Goodwin et al. (2015) e Zermoglio et al. (2016).
7.2. **Erro estrito x inadequado ao uso** (Zizka et al. 2020): erro estrito = coordenada impossível, fora do
     Brasil em registro declarado do Brasil, nome malformado ou variante de grafia; inadequado = qualquer sinal
     que possa tornar o registro impróprio para um uso (inclui o erro estrito). Aptidão para análise de
     distribuição com e sem atualização automática dos nomes.
7.3. Lacunas de inventário: pares espécie-UF do CTFB com e sem espécime validado, por UF e classe.
7.4. Sensibilidade sem os três IPTs "repatriados" (espécimes brasileiros de coleções estrangeiras).
7.5. Artigo (`artigo.qmd`, inglês): retroalimentação lista ↔ coleção; integração contínua; saúde, gestão
     ambiental, repartição de benefícios e planejamento de inventários.

### 8. Conformidade com o Darwin Core e saúde dos IPTs (implementada)
8.1. `python/conformidade_dwc.py`: baixa o DwC-A de cada coleção do universo, avalia pacote,
     termos, EML e valores (uma consulta DuckDB por arquivo) e apaga o arquivo.
8.2. `python/saude_ipt.py`: roda `ipt_health.py check` (público) em cada servidor IPT que
     publica uma coleção do universo e guarda os achados dos recursos analisados.
8.3. `R/conformidade.R`: resumo por critério (coleções e registros), licenças, termos fora
     do padrão, coordenadas com vírgula decimal (recuperáveis), pontuações por coleção e
     relação com os problemas de A1 (Spearman). Figura `conformidade_dwc`.

### 9. Recorte pelo território brasileiro inteiro (implementada; análise paralela)
9.1. Território: IBGE (malha mais recente, `BR_Pais_2025`, com águas interiores) + Marine Regions
     (mar territorial 12 mn, zona contígua 24 mn, ZEE de 200 mn com as ilhas oceânicas, plataforma
     continental estendida), reunidos num polígono único. Buffer de 5 km só na linha de costa.
9.2. Limpeza prévia com CoordinateCleaner, em etapas, com log de registros removidos: coordenada
     inválida, 0,0, latitude igual à longitude, centroide de país ou estado, sede de instituição,
     lat/long invertidas.
9.3. Recorte: classe terrestre, costeiro (só o buffer) ou marinho, com zona MT, ZC, ZEE, PCE
     (recomendação da CLCS) e PCE_pleito (só o pleito). Registros sem coordenada formam um conjunto
     à parte, aceito pelo país declarado (estado confirmado ou só país).
9.4. Todas as métricas refeitas sobre o recorte e comparadas com a análise anterior.
     Script: `scripts/recorte_territorial.R`; saídas em `output/recorte/`.

### 10. Sistema de recomendações coleções ↔ CTFB (em implementação; detalhes em `recomendacoes.md`)
Usa os resultados das etapas 3, 4, 6 e 8 para gerar, a cada rodada mensal, recomendações
específicas para cada coleção (COL-01 a COL-10) e para cada grupo do CTFB (CTFB-01 a
CTFB-07). As recomendações são **sugestões, nunca exigências**: o curador ou o coordenador
pode ter outra opinião taxonômica.
10.1. Recomendações para as coleções (sinônimo, nome ambíguo, grafia, nome ausente, país ×
     coordenada, erro típico, fora da distribuição, coordenada verbatim, Darwin Core, IPT).
10.2. Recomendações para o CTFB (inclusão de espécie, ampliação de UF, distribuição ausente,
     sinonímia pouco adotada, lacunas de acervo, discordâncias de curadores; desde 05/12/2026 também
     UF pela costa a partir de registros marinhos, bacia hidrográfica CTFB-08, substrato marinho CTFB-09 e
     material-tipo CTFB-10, domínio biogeográfico marinho CTFB-11). Bacia e substrato seguem as regras da UF nova: ≥ 2 instituições, ≥ 3
     localidades, voucher por condição (cada espécie × bacia; cada espécie no mar) e conferência no GBIF. Toda sugestão de
     espécie nova para o Brasil ou de UF nova (CTFB-01, CTFB-02, CTFB-03) cita pelo menos um voucher
     por condição (cada espécie; cada espécie × UF): instituição, coleção e número de catálogo
     (`catalogNumber`), com o link do registro no GBIF, até 3 por condição e de instituições diferentes
     quando possível, com o material-tipo primeiro quando a coleção publica `typeStatus`. É o número que o
     coordenador cita no CTFB para justificar a presença da espécie no Brasil ou na UF. Para os nomes novos
     (CTFB-01), que também se apoiam em espécimes depositados, a recomendação lista ainda a série completa de
     espécimes que usa o nome, com as respectivas coleções e o material-tipo destacado. Aparece no relatório,
     na planilha (aba "Serie de especimes") e no portal.
10.3. Conferência no GBIF (`python/conferencia_gbif.py`): atualidade do registro, issues do
     GBIF e espécimes de conjuntos independentes. O GBIF corrobora; o CTFB é a referência.
10.4. Estado (nova, persistente, resolvida, reaberta) por chave estável; respostas opcionais
     em `dados/sistema/respostas.csv`; "não adotada" encerra o item até a evidência mudar.
10.5. Periodicidade escolhida por cada destinatário (`dados/sistema/destinatarios.csv`).
10.6. Saídas por destinatário: planilha `.xlsx` e relatório HTML em `output/destinatarios/`.
10.7. Portal dos curadores e coordenadores (`portal/`, detalhes em `docs/portal.md`): cada pessoa
     entra sem senha (link de uso único por e-mail ou ORCID), cadastra os IPTs da sua coleção ou
     os táxons que coordena no CTFB (vínculo conferido pelo EML do recurso ou pela lista do piloto;
     senão, aprovação da coordenação geral), vê as sugestões que lhe cabem e responde a cada uma
     (aceito, discordo com justificativa, já corrigido, vou verificar). Cada pessoa escolhe e muda
     quando quiser: só o painel, a qualquer hora, ou resumo por e-mail na periodicidade dela; relatório
     e planilha para baixar ou anexados. Um único convite por e-mail; nada mais sem adesão. As respostas
     voltam ao pipeline por `respostas.csv` (10.4), e as taxas de resposta e de aceitação viram resultado
     do artigo. Entrada: a rodada inteira exportada pelo target `portal_rodada` (`output/portal/AAAA-MM/`).
     Roda localmente no experimento e está pronto para um servidor (Docker, configuração por ambiente).
     Manual de uso em português e inglês (`docs/manual_usuario.md`, `docs/user_manual.md`), aberto no portal.
Piloto: UFRGS Peixes, MPEG Ophidia e Lacertilia, DZUP Coleoptera, MCTP Aranhas (IBSP
Arachnida aguarda publicação). A entrega é pelo portal (10.7); os rascunhos de e-mail do piloto ficam
suspensos até o portal estar no ar. Rodada mensal no GitHub Actions (etapa futura).

### 11. Entrada por planilha (coleções sem IPT) (implementada; código pronto, pipeline a reexecutar)
Coleções que ainda não publicam em IPT enviam uma planilha (`.xlsx`, `.xls` ou `.csv`) pelo portal (10.7).
Pedido e desenho do Walter (06/12/2026).
11.1. Leitura segura (`python/planilhas`): sem macros, sem avaliar fórmulas, com limites de tamanho e de linhas;
     acha a linha do cabeçalho.
11.2. Mapeamento para o Darwin Core contra a lista de termos da TDWG (`termos_dwc.csv`, com definição em português e
     em inglês) e uma tabela de sinônimos (`sinonimos.csv`). Pontuação ≥ 0,90 = automático; 0,60–0,90 = sugerido,
     o curador confirma; < 0,60 ou empate = pergunta. Semelhança de texto só sugere; os valores podem vetar o palpite
     do cabeçalho. Planilha já em Darwin Core: ≥ 80% dos cabeçalhos são termos exatos e há os campos mínimos.
11.3. Primeira pergunta: o que cada linha representa (espécime ou hospedeiro/amostra). No modo hospedeiro o espécime
     é o parasito; o hospedeiro vai só para `associatedTaxa` ("host: Gênero espécie"); os nomes de parasitos são
     candidatos que o curador confirma; "Negativo" nunca vira ocorrência.
11.4. Normalização: coordenadas (leitor tolerante, com contagem do que foi e não foi lido), datas, UF, número de
     catálogo, `occurrenceID` sintético, `basisOfRecord = PreservedSpecimen`, `kingdom = Animalia`. País e UF tirados
     do texto da localidade só com confirmação.
11.5. Consentimento ("autorizo que estes dados não publicados gerem sugestões ao CTFB") e aprovação do administrador
     para cada envio. Só as planilhas aprovadas entram no pipeline (`dados/planilhas/<slug>/`).
11.6. Pipeline: `universo_todos` = universo dos IPTs + planilhas (coluna `origem`; coleção `planilha:<slug>`); o
     espécime que já está no IPT da mesma instituição (instituição + `catalogNumber` normalizado) vale pelo IPT, e a
     lista dos que ainda não estão no IPT vai ao curador. A instituição declarada no envio tem prioridade máxima.
     A análise principal do artigo usa só `origem = 'ipt'`.
11.7. Recomendações: às coleções, as que os campos permitem (COL-07, COL-08 e COL-11 não se aplicam; COL-09 vira o
     relatório de mapeamento; COL-10 não se aplica). Ao CTFB, só com consentimento, marcadas "evidência não
     publicada (planilha)" e com confiança no máximo média; sem conferência no GBIF e sem link de voucher. UF
     declarada sem coordenada é evidência fraca e nunca gera CTFB-02 sozinha; nada de centroide de município.
11.8. Matriz de aplicabilidade por planilha e seção "Dados recebidos por planilha" no relatório do destinatário e no
     portal: arquivo, data, linhas, mapeamento, colunas ignoradas, matriz e limitações. O relatório cobre só os
     campos reconhecidos como Darwin Core.

## Saídas
- **Tabelas**: universo e filtros por coleção; estado taxonômico e geográfico por coleção;
  coleções excluídas por falta de espécimes do Brasil.
- **Figuras**: mapa do Brasil por categoria geográfica; hexbin da proporção problemática;
  forest plot das coleções; problemas por grupo e por década.
- **Novas (etapa 6)**: cobertura do CTFB por classe; mapa ou tabela de candidatas a
  ampliação de distribuição; gráfico de nomes ausentes por categoria; problemas por ano de
  identificação; cobertura × alinhamento por grupo.
- **Tabelas suplementares para curadores**: registros sinalizados (para as coleções) e
  listas de candidatas a omissão e a ampliação de distribuição (para o CTFB).
- **Unidades regionais e outros campos do CTFB (4.5, 6.8–6.10)**: `distribuicao_bacias.csv`,
  `distribuicao_bacias_macro.csv`, `habitat_marinho_candidatas.csv`, `material_tipo_colecoes.csv`,
  `dominio_marinho.csv`, `versoes_regioes.csv` e a figura `novidades_mar_e_bacias` (UF nova pelo mar por setor costeiro; espécies de
  água doce com evidência consistente por mesorregião hidrográfica).
- **Bloco D**: `conformidade_dwc_colecoes.csv` (uma linha por coleção), `conformidade_dwc_valores.csv`,
  `conformidade_dwc_pacote.csv`, `conformidade_dwc_termos.csv`, `conformidade_dwc_coord_virgula.csv`,
  `conformidade_dwc_relacao_problemas.csv`, `ipt_saude_achados.csv`, `ipt_saude_resumo.csv` e a figura
  `conformidade_dwc`.
- **Texto**: métodos e resultados no formato de artigo (pt e/ou en).

## Observações e restrições
- A análise avalia os **dados publicados no IPT**, não o acervo físico. Um registro pode
  estar corrigido na base interna e desatualizado no IPT.
- Outlier e "fora da UF do CTFB" são sinais, não prova de erro. Podem indicar nova
  ocorrência. Não afirmar erro sem verificação.
- "Ausente no CTFB" pode ser lacuna do CTFB (resultado B1) ou erro da coleção. O artigo
  separa os dois casos pelo critério de coleções independentes.
- O CTFB é a única referência. A completude dele limita a validação e é parte do
  resultado.
- O SiBBr e o GBIF repassam os dados das coleções; não são evidência independente nem
  referência taxonômica. Problemas de disponibilidade do IPT são da infraestrutura, não da
  coleção.
- Seed fixo: 2026. Registrar a data do snapshot e as versões do CTFB e das fontes.
- Não alterar o repositório do Eduardo Dalcin diretamente; só o clone local.

## Decisões
1. Limite marinho: 12 mn principal, ZEE sensibilidade. (Substituída pela decisão 19.)
2. País do registro = `country` Brasil; presença no CTFB é resultado, não filtro.
3. Python para descoberta de IPTs e validação; R para geografia, estatística, mapas e
   relatório; interface em DuckDB/Parquet.
4. Descoberta de IPTs gera `ipts_candidatos.csv`; o usuário aprova antes de entrar no CSV.
5. Só `PreservedSpecimen`.
6. Registros sem país, com coordenadas no Brasil: reportados à parte.
7. Unidade de comparação: coleção (recurso IPT), GLMM; instituição como análise secundária.
8. Coleções identificadas pelo nome no artigo (decidir antes da submissão).
9. Outlier e UF-CTFB: nome validado, só dentro do Brasil e sem erro típico.
10. Três desfechos: taxonômico, geográfico, combinado. (23/11/2026) O geográfico é só
    presença no Brasil (país declarado × coordenadas); erro típico, outlier e UF-CTFB são
    diagnósticos separados, porque a distribuição do CTFB é incompleta.
11. Ambiente instalado como etapa 0.
12. (22/11/2026) O artigo trata a retroalimentação lista ↔ coleção; o CTFB é a única
    referência; só coleções com espécimes do Brasil e só registros de espécimes do
    Brasil entram.
13. (22/11/2026) `arquitetura.md` e `README.md` podem ser reescritos sempre que
    necessário, mantendo cópia da versão anterior em `.arquitetura/`.

14. (23/11/2026) Bloco D acrescentado: conformidade com o Darwin Core e saúde dos IPTs, com as
    skills de edalcin/biodiversityDataSkills como referência. O verificador de IPT roda só
    em modo público; nada é publicado nem alterado nos servidores.
15. (22/11/2026) Correções da validação taxonômica: (a) "divergência de autoria" do validator
    deixa de contar como homonímia; o nome é reavaliado sem autoria e a divergência vira um
    marcador; (b) o prefixo de família colado ao gênero ou ao nome é removido; (c) o reino é
    normalizado e, se inválido, vem do nome ou do gênero no CTFB. O CTFB só traz status
    `accepted` e `synonym`, então variante ortográfica, duvidoso e mal-aplicado não ocorrem
    como categorias.
16. (24/11/2026) O recorte territorial (etapa 9) roda em paralelo e não substitui a análise
    principal, para permitir a comparação. Os registros sem coordenada não são filtrados pelo
    espaço: o país declarado (filtro do universo) é a evidência, e o estado, quando é uma UF do
    IBGE, reforça. A camada de águas interiores do Marine Regions não respondeu (servidor
    travou), então vale a do IBGE.

16. (01/12/2026) Etapa 10 (numerada 9 no primeiro rascunho) acrescentada com autorização do Walter: sistema de recomendações
    para coleções e CTFB (`recomendacoes.md`), com as decisões dele registradas lá.

17. (02/12/2026) Decidido pelo Walter: "coleções independentes" = **instituições distintas**. Dois
    recursos IPT da mesma instituição (ex.: MPEG Ophidia e MPEG Lacertilia) contam como uma só fonte de
    evidência. Critério mínimo para B1 (candidato a omissão forte) e B2 (`nova_forte`): ≥2 instituições;
    B2 também ≥3 localidades. Vale também para as recomendações da etapa 10 (CTFB-01, CTFB-02, CTFB-04).
    A unidade de análise das etapas 5 (comparação entre coleções) continua sendo o recurso IPT.

18. (02/12/2026) Pedido do Walter: o **SiBBr** entra como nó da rede (ver "A rede de dados"). Ele
    hospeda os IPTs das coleções brasileiras e recebe e usa os dados, mas não gera novidade; é
    a camada de infraestrutura da proposta, distinta das coleções e do CTFB, que geram novidade.
    As coleções do IPT do SiBBr são usadas, e as de qualquer outro IPT também são exploradas e
    entram. Mudança conceitual: o pipeline já lê todos esses IPTs e não muda.

19. (03/12/2026) Decidido pelo Walter: a busca de IPTs é uma etapa repetível do ciclo mensal e
    cobre IPTs **brasileiros** (no SiBBr e fora dele; etapa 1.1) e **do exterior** (etapa 1.3).
    Coleções do exterior entram só se têm espécimes do Brasil. IPTs brasileiros novos e cadastros
    pelo formulário dependem da aprovação do Walter; IPTs do exterior que cumprem os critérios
    entram automaticamente, marcados como novos, com veto manual.

19. (04/12/2026) Desfecho geográfico em quatro zonas (terra e águas interiores / mar territorial /
    ZEE e plataforma continental / fora da jurisdição); só a última é erro estrito. Segue o IBGE
    (2026), que usa a Amazônia Azul para todos os grupos animais exceto anfíbios; para anfíbios vale
    só terra e águas interiores. Vale para a etapa 4 (e daí para o artigo, a Tabela 2 e a Figura 1),
    para o recorte da etapa 9 e para o COL-05 da etapa 10. Terra + 12 mn e terra + ZEE ficam como
    sensibilidade.

20. (04/12/2026) Decidido pelo Walter: o envio de e-mail não solicitado sai e entra um sistema
    híbrido, controlado por cada pessoa (etapa 10.7, `docs/portal.md`). Acesso sem senha; o curador
    cadastra os IPTs da coleção e o coordenador do CTFB, os táxons; vínculo conferido pelo EML do
    recurso, senão aprovado pelo Walter; curadores e coordenadores respondem a cada item (aceito,
    discordo, já corrigido), e o recusado não volta; um único convite; no piloto, o portal roda no
    computador do Walter, pronto para ser hospedado. A análise não muda. O artigo apresenta o portal
    como uma solução possível para a iluminação recíproca.

21. (05/12/2026) Pedido do Walter: além da UF, avaliar regiões marinhas e bacias hidrográficas a partir das
    coordenadas, e considerar sempre todos os campos do CTFB que os dados das coleções podem alimentar. Como
    o CTFB publicado não tem campo de região marinha nem de bacia (a distribuição marinha está por UF costeira),
    os registros no mar passam a contar para a UF costeira defronte (4.5, 6.4; CTFB-02/03), a bacia (IBGE DHN250) vira proposta de campo novo para espécies de água doce
    (6.8; CTFB-08), e entram o substrato marinho (6.9; CTFB-09) e o material-tipo publicado (6.10; CTFB-10).
    Países e endemismo ficam para depois. O Walter mostrou (print, 05/12/2026) que o workspace do CTFB tem o
    campo "Marine Biogeographic Domain" com as províncias e ecorregiões MEOW e "Oceanic islands": as regiões
    marinhas seguem a MEOW (6.11; CTFB-11), além da UF costeira.

22. (06/12/2026) Entrada por planilha para coleções sem IPT (etapa 11), com o desenho do Walter: mapeamento para o
    Darwin Core com confirmação do curador, consentimento para sugestões ao CTFB, aprovação de cada envio pelo
    administrador, prioridade do IPT quando o espécime já está publicado, e planilhas fora da análise principal.

## Decisões em aberto
- Etapa 11: quem pode enviar planilha. Nesta versão, qualquer pessoa com conta envia, e a aprovação de cada envio
  pelo administrador é a barreira; a alternativa é exigir curador(a) já aprovado(a).
- Etapa 11: COL-07, COL-11 (UF fora do CTFB e outlier da espécie) e CTFB-10 (material-tipo) com dados de planilha;
  conversão de coordenadas UTM (hoje só guardadas em `verbatimCoordinates`).
- O campo "Marine Biogeographic Domain" do CTFB não é exportado (IPT, busca pública): com uma exportação (API ou
  IPT) o CTFB-11 compararia com o que já está marcado, em vez de pedir conferência.
- UF costeira no mar (decisão 21): setor pela UF mais próxima (implementado) ou as linhas de projeção dos limites
  estaduais no mar do IBGE (royalties).
- Países e endemismo do CTFB a partir dos registros de fora do Brasil (B4): exige validar também esses registros.
- Com a etapa 1.3, o número de coleções do exterior cresce. A análise de sensibilidade 7.4 (hoje
  sem os três IPTs "repatriados") pode passar a excluir todas as coleções do exterior, para
  mostrar o quanto elas mudam os resultados (sugestão, não implementada).
- Portal (10.7): onde hospedar (servidor institucional, serviço gerenciado ou o SiBBr) e qual remetente
  de e-mail usar ficam para depois do experimento local.
- B3 (tipos) não foi feito: a tabela `taxon_types_and_specimen` do CTFB veio vazia na ingestão. Reavaliar se uma nova versão do CTFB trouxer os tipos.
- Sugestões (não implementadas) sobre o SiBBr: (a) reportar a fração das coleções e dos registros
  do universo publicados pelo IPT do SiBBr, para dimensionar a dependência dessa infraestrutura;
  (b) na descoberta de IPTs (1.1), usar o inventário do IPT do SiBBr como fonte primária, ao lado
  do registro do GBIF; (c) separar, no D4, falhas da instância do SiBBr de falhas de recursos
  individuais; (d) incluir o SiBBr como destinatário opcional de um resumo das falhas de
  infraestrutura encontradas (endereços mudados, recursos fora do ar).
