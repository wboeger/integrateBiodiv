# Recomendações coleções ↔ CTFB: catálogo e piloto

> Rascunho de 01/12/2026, etapa 1 do plano do sistema de relatórios. Para aprovação.
> Este documento define **o que** o sistema recomenda, a quem, com que evidência e
> como cada recomendação é conferida no GBIF. As regras vêm dos blocos A, B e D de
> `arquitetura.md` (etapas 3, 4, 6 e 8), que continuam sendo a fonte da verdade da análise.

## Princípios

1. **O CTFB é a única referência taxonômica e de distribuição.** O GBIF nunca decide se um
   nome ou uma UF está certo. Ele serve para duas coisas:
   - **atualidade**: o registro ainda está publicado, e na mesma forma? (Se não estiver,
     a recomendação pode já ter sido resolvida ou estar obsoleta.)
   - **corroboração**: os indicadores de qualidade do próprio GBIF (`issues`) ou registros
     independentes de outros conjuntos de dados apontam na mesma direção?
2. **Sinal não é prova.** Outlier, UF fora do CTFB e nome ausente podem ser erros ou
   descobertas. O texto das recomendações diz "verificar", nunca "está errado", exceto nos
   erros estritos (Zizka et al. 2020): coordenada impossível, fora da jurisdição brasileira num
   registro declarado do Brasil (anfíbios: fora da terra e águas interiores), nome malformado ou erro de grafia.
3. **Cada recomendação tem uma chave estável** (tipo + identificador do registro ou do par
   táxon–UF). Com ela, o sistema compara uma rodada com a outra e marca cada item como
   `nova`, `persistente` ou `resolvida`. Isso permite que cada destinatário escolha a
   própria periodicidade e receba tudo o que mudou desde o último relatório.
4. **Recomendações são sugestões, nunca exigências.** (Pedido do Walter, 01/12/2026.) O
   curador ou o coordenador pode ter outra opinião sobre a taxonomia da espécie ou do grupo,
   e essa opinião é legítima. O CTFB é a referência *de comparação*, não uma autoridade que
   obriga. Por isso:
   - o texto usa "considerar", "avaliar", "verificar", nunca "corrigir" ou "atualizar"
     como ordem;
   - cada item da planilha tem uma coluna de **resposta** com as opções `adotada`,
     `não adotada (opinião taxonômica diferente)`, `já corrigida na base interna`,
     `a verificar` e um campo livre de justificativa, todos opcionais;
   - um item marcado `não adotada` **deixa de ser reenviado** e sai das contagens de
     pendências. Volta só se a evidência mudar (por exemplo, nova versão do CTFB ou nova
     coleção com o mesmo sinal);
   - não responder também é uma resposta aceitável: o item aparece como `sem resposta`,
     nunca como "atrasado" ou "descumprido";
   - as discordâncias de curadores sobre nomes são, elas mesmas, informação útil para o
     CTFB e voltam ao coordenador do grupo como item informativo (CTFB-07), sem juízo de
     quem está certo;
   - no artigo e nos relatórios, uma recomendação não adotada não é contada como erro da
     coleção nem do CTFB.
5. **Nada é enviado sem a escolha da pessoa.** (Revisto em 04/12/2026, decisão 20 de
   `arquitetura.md`.) A entrega é pelo portal (`docs/portal.md`): um único convite e, depois,
   só o que cada curador ou coordenador escolher (painel quando quiser, ou resumo por e-mail na
   periodicidade dele, com o relatório para baixar ou anexado). No portal, as respostas são
   **Aceito** (`adotada`), **Discordo** (`nao_adotada`, com justificativa), **Já corrigido**
   (`ja_corrigida_base_interna`) e **Vou verificar** (`a_verificar`), as mesmas da planilha.

## Níveis de confiança

| Nível | Critério |
|---|---|
| **Alta** | Regra determinística sobre o CTFB (ex.: sinônimo com um único nome aceito) **ou** sinal da análise + indicador do GBIF concordante. |
| **Média** | Sinal da análise sem corroboração do GBIF, mas acima do limiar de evidência. |
| **Baixa** | Sinal isolado (uma coleção, poucas localidades). Entra só na planilha, não no texto do relatório. |

## A. Recomendações para as coleções (curadores)

Uma linha da planilha por **registro** (`occurrenceID`/`catalogNumber`), agrupada por tipo.

| Código | Recomendação | Gatilho (análise) | Conferência no GBIF | Confiança |
|---|---|---|---|---|
| **COL-01** | Considerar o nome válido do CTFB (o nome publicado é sinônimo no CTFB) | Etapa 3: `sinônimo` com um único nome aceito | Registro ainda publicado com o mesmo `scientificName` | Alta |
| **COL-02** | Revisar identificação: nome ambíguo ou homônimo | Etapa 3: `homônimo/ambíguo` ou sinônimo *pro parte* (vários aceitos) | Registro ainda publicado | Média |
| **COL-03** | Verificar a grafia do nome | Etapa 6.3: nome ausente a distância pequena de um nome do CTFB | Issue `TAXON_MATCH_FUZZY` corrobora | Alta |
| **COL-04** | Verificar nome ausente do CTFB (só nesta coleção) | Etapa 6.3: nome bem formado, ausente, em uma só coleção | Ocorrências do nome em outros conjuntos do GBIF (contagem, informativa) | Baixa a média |
| **COL-05** | Verificar país ou coordenada | Etapa 4.1: país declarado Brasil, coordenada fora da jurisdição brasileira (terra e águas interiores + Amazônia Azul: mar territorial, ZEE e plataforma estendida; para anfíbios, só terra e águas interiores), o mesmo erro estrito da análise principal (`fora_jurisdicao`; decisões de 02/12 e 04/12/2026) | Issue `COUNTRY_COORDINATE_MISMATCH` | Alta |
| **COL-06** | Revisar georreferência (erro típico) | Etapa 4.2: zero, equador, centroide de UF/município/país, capital, instituição, sinal invertido, lat/lon trocadas | Issues `ZERO_COORDINATE`, `PRESUMED_NEGATED_*`, `PRESUMED_SWAPPED_COORDINATE`, `COORDINATE_INVALID` | Alta se corroborado; senão média |
| **COL-07** | Verificar ocorrência numa UF que o CTFB não lista | Etapa 6.4: `nova_fraca` | Outros espécimes preservados da espécie na mesma UF no GBIF (se houver, o item vira candidato para o CTFB e é dito à coleção) | Baixa a média |
| **COL-08** | Publicar coordenadas recuperáveis em `decimalLatitude/Longitude` | Etapa 8.3 / 4.1: coordenadas só em `verbatim*` ou com vírgula decimal | Registro sem coordenadas interpretadas no GBIF (`hasCoordinate=false`) | Alta |
| **COL-09** | Ajustes de Darwin Core | Etapa 8.1: termos fora do padrão, `basisOfRecord` fora do vocabulário, licença ausente, EML sem contato/criador | Não se aplica (metadado do recurso) | Alta |
| **COL-10** | Atualizar a publicação no IPT | Etapa 8.2: recurso desatualizado ou contagem divergente da do GBIF | Contagem de registros do conjunto no GBIF | Alta |
| **COL-11** | Verificar outlier da espécie ("verificar; pode ser nova ocorrência") | Etapa 4.3: localidade muito distante das demais da espécie (decisão do Walter, 02/12/2026: código próprio) | Outros espécimes preservados da espécie na mesma UF no GBIF | Média |

Fica de fora das recomendações (só aparece como contexto no relatório): registros
identificados só até gênero ou acima, porque não há ação clara a pedir.

## B. Recomendações para o CTFB (coordenadores de grupo)

Uma linha da planilha por **táxon** ou **par táxon–UF**, separada pelo grupo taxonômico
do CTFB, para que cada coordenador receba só o seu grupo.

| Código | Recomendação | Gatilho (análise) | Conferência no GBIF | Confiança |
|---|---|---|---|---|
| **CTFB-01** | Avaliar inclusão de espécie (candidata a omissão) | Etapa 6.3: nome bem formado, ausente do CTFB (nem como sinônimo), em **≥ 2 coleções independentes** | Nome no backbone do GBIF com autoria; nº de espécimes preservados do Brasil em outros conjuntos | Alta com GBIF concordante; senão média |
| **CTFB-02** | Avaliar ampliação de distribuição (UF nova) | Etapa 6.4: `nova_forte` (≥ 2 coleções e ≥ 3 localidades, só registros validados) | Espécimes preservados independentes (outros conjuntos) na mesma UF | Alta com GBIF concordante; senão média |
| **CTFB-03** | Propor distribuição para espécie sem UF no CTFB | Etapa 6.4: espécie sem nenhuma UF no CTFB e com registros validados | Igual ao CTFB-02 | Média |
| **CTFB-04** | Revisar a divulgação de sinonímia pouco adotada | Etapas 6.1 e 6.2: espécie visível só por sinônimo, ou com sinônimo usado em ≥ 2 coleções | Não se aplica | Média (informativa) |
| **CTFB-05** | Lacunas de acervo (informativo) | Etapa 6.1 / 7.3: espécies válidas sem nenhum espécime publicado, por grupo | Não se aplica | Informativa |
| **CTFB-06** | Tipos citados não localizados | Etapa 6.5 (B3) | Busca por `catalogNumber` + `collectionCode` no GBIF | **Suspenso**: a tabela de tipos do CTFB veio vazia |
| **CTFB-07** | Discordâncias de curadores (informativo) | Respostas `não adotada` dos curadores a COL-01 a COL-04, com a justificativa | Não se aplica | Informativa |
| **CTFB-08** | Distribuição por bacia hidrográfica (campo que o CTFB não tem) | Etapa 6.8: espécie de água doce no CTFB com registros validados de ≥ 2 instituições e ≥ 3 localidades numa mesorregião hidrográfica do IBGE (DHN250) | Espécimes preservados de outros conjuntos dentro da bacia (geometria simplificada) | Alta com GBIF concordante; senão média |
| **CTFB-09** | Avaliar substrato marinho | Etapa 6.9: hábitat no CTFB sem "marinho" e registros validados no mar aberto (≥ 5 km da terra) de ≥ 2 instituições e ≥ 3 localidades | Só os vouchers | Média |
| **CTFB-10** | Material-tipo publicado pelas coleções (informativo) | Etapa 6.10: espécimes de nome válido ou sinônimo com `typeStatus` de material-tipo | Só os vouchers | Informativa |
| **CTFB-11** | Conferir e marcar o domínio biogeográfico marinho | Etapa 6.11: registros validados no mar de ≥ 2 instituições e ≥ 3 localidades numa ecorregião MEOW (campo "Marine Biogeographic Domain" do workspace: ecorregião, província e "Oceanic islands") | Espécimes de outros conjuntos dentro da ecorregião (geometria) | Alta com GBIF concordante; senão média |

**Registros marinhos e UF (05/12/2026).** O CTFB guarda a distribuição marinha pela UF costeira e não
tem campo de região marinha. Registros validados no mar (águas interiores, mar territorial, ZEE e
plataforma; anfíbios não) contam para a UF costeira defronte (setores marinhos da etapa 4.5) e entram
no CTFB-02/03 como os de terra. O item diz quando a evidência é marinha, e a conferência no GBIF usa o
setor marinho da UF (o GADM do GBIF é só terra). O workspace do CTFB também tem o campo "Marine
Biogeographic Domain" (províncias e ecorregiões MEOW e "Oceanic islands"; print do Walter), que não sai no
IPT: o CTFB-11 sugere conferir e marcar a ecorregião com evidência, porque não dá para ver o que já está marcado. Países e endemismo ficam para depois (exigem os registros de fora do Brasil).

O CTFB **nunca** recebe recomendação de retirar uma UF ou um nome: falta de registro não
é prova de ausência (`ctfb_sem_registro` só aparece como contexto).

### Vouchers para citar no CTFB (CTFB-01, CTFB-02, CTFB-03, CTFB-08 a CTFB-11)

Pedido do Walter (05/12/2026): toda sugestão de **espécie nova para o Brasil/CTFB** ou de
**UF nova** indica pelo menos um espécime-testemunho (voucher) **para cada condição**: cada
espécie (CTFB-01) e cada par espécie–UF (CTFB-02, CTFB-03). O CTFB precisa desse dado para
justificar a presença da espécie no Brasil ou na UF, e é o coordenador quem o inclui no CTFB.

- **De onde vêm:** dos mesmos registros que formam a evidência da regra. CTFB-01: registros do
  nome ausente do CTFB, preferindo os dentro da jurisdição brasileira. CTFB-02/03: registros
  validados da etapa 6.4 naquela UF (terra ou mar pela UF costeira, sem erro típico nem outlier, nome
  válido ou sinônimo). CTFB-08: os da espécie naquela bacia. CTFB-09: os da espécie no mar aberto.
  CTFB-11: os da espécie no mar naquela ecorregião. CTFB-10: os próprios espécimes-tipo (com a série completa, como no CTFB-01).
- **Quantos:** até 3 por condição, de instituições diferentes quando possível, primeiro os que
  têm `catalogNumber` publicado.
- **Como aparecem:** `INSTITUIÇÃO COLEÇÃO catalogNumber` (sem repetir a sigla quando o número já a
  traz, ex.: `MZSP 5555`), com o link do registro no GBIF. A conferência no GBIF procura o registro
  pelo `occurrenceID` no conjunto de dados da coleção (ou pelo `catalogNumber`); se não achar, o
  link é a busca no GBIF pelo conjunto e pelo número. Sem `catalogNumber`, o voucher diz
  "sem catalogNumber publicado" e mostra o `occurrenceID`; condição sem nenhum registro
  aproveitável aparece como "sem voucher publicado" (`n_vouchers = 0`).
- **Onde:** colunas `vouchers` e `vouchers_gbif` (separadas por ` | `) da planilha; coluna
  "Voucher(s) a citar no CTFB" nas tabelas do relatório, com uma seção que pede ao coordenador
  citar pelo menos um destes números no CTFB se adotar a sugestão; e no painel do portal, em
  cada item.
- Os vouchers **não** entram na `evidencia` do item: trocar de voucher não reabre uma sugestão
  marcada como não adotada.
- **Material-tipo primeiro:** quando a coleção publica `typeStatus` (holótipo, parátipo, síntipo…),
  o espécime-tipo é escolhido antes dos demais e aparece com o tipo entre parênteses.
  O `typeStatus` vem da coluna homônima da tabela `occurrence` do BiodiversidadeDB, que o fork local
  importa do termo Darwin Core `dwc:typeStatus` desde 06/12/2026 (bancos anteriores precisam de uma
  reingestão com `-force` para preenchê-la). Sem a coluna, nenhum espécime é marcado como tipo.

### Série de espécimes dos nomes novos (CTFB-01)

Pedido do Walter (05/12/2026): como um nome novo também se apoia em espécimes depositados, a
sugestão de inclusão lista a **série de espécimes** que usa o nome, com as respectivas coleções,
para justificar a inclusão. Para cada CTFB-01:

- `n_especimes_serie` e `n_colecoes_serie`: quantos espécimes e em quantas coleções;
- `serie_especimes`: a série agrupada por coleção (`MZSP Coleoptera: MZSP 5555, MZSP 5560; UFPR DZUP: …`),
  com o material-tipo primeiro; no texto, até 60 espécimes e o aviso de quantos faltam;
- `material_tipo`: os espécimes-tipo publicados, se houver;
- aba **Serie de especimes** da planilha: um espécime por linha (instituição, coleção, `catalogNumber`,
  `typeStatus`, UF, `occurrenceID` e link no GBIF), até 500 por nome.

No relatório do coordenador, a seção "Séries de espécimes dos nomes novos" lista as séries; no portal,
cada CTFB-01 tem um quadro "Série de espécimes" que se abre com um clique. Os vouchers (até 3) continuam
sendo o resumo para citar; a série é a documentação completa.

### Coleções sem IPT: dados por planilha (etapa 11; 06/12/2026)

Planilhas enviadas pelo portal e aprovadas pelo administrador entram como coleção `planilha:<slug>`.

- **Às coleções**: COL-01 a COL-06 quando os campos existem (nome; coordenadas e país). COL-07 e COL-11 não são
  feitos nesta versão (UF fora do CTFB com evidência fraca e outlier usam só dados publicados); COL-08 não se aplica
  (as coordenadas já são convertidas); COL-09 é substituído pelo relatório de mapeamento da planilha; COL-10 não se
  aplica. Os espécimes que já estão no IPT da instituição valem pelo IPT; os que não estão são listados ao curador.
- **Ao CTFB**: só planilhas com consentimento. O item que só existe por causa delas leva a marca **evidência não
  publicada (planilha)**, confiança no máximo **média**, não vai à conferência no GBIF e os vouchers de planilha não
  têm link. UF declarada sem coordenada é evidência fraca e nunca gera CTFB-02 sozinha. CTFB-10 (material-tipo) só
  com IPT nesta versão.
- **Matriz de aplicabilidade**: cada planilha tem uma tabela código × feito / parcial / não feito (falta um campo) /
  não se aplica, no relatório do destinatário e no portal (seção "Dados recebidos por planilha").

## Formato das saídas

- **Planilha** (`.xlsx`), uma por destinatário: aba `Resumo`; uma aba por código de
  recomendação; colunas comuns `chave`, `codigo`, `confianca`, `estado`, `resposta`, `justificativa`
  (nova/persistente/resolvida), `primeira_vez` (data da rodada), mais as colunas
  específicas (nome publicado, nome válido do CTFB, UF, coordenadas, link para o
  registro no GBIF e no IPT; para CTFB-01/02/03/08/09/10, os vouchers a citar no CTFB; para
  CTFB-08, a bacia e o código da mesorregião hidrográfica; para CTFB-02/03, `n_registros_mar`).
- **Relatório curto** (Quarto → HTML e PDF), um por destinatário: o que mudou desde o
  último relatório, as recomendações de confiança alta e média em texto, gráficos simples
  e uma nota de método com as versões do CTFB e do snapshot.
- **Rascunho de e-mail** com os dois anexos (ver plano, etapa 3).

## Cadastro pelos curadores (nova coleção e endereço de IPT)

Pedido do Walter (01/12/2026): o curador pode cadastrar uma coleção nova e o endereço do
IPT dela.

- **Formulário único**, com link no rodapé de todo e-mail e relatório. Campos: nome da
  coleção, instituição, URL do IPT (ou do recurso), nome e e-mail do curador,
  periodicidade desejada dos relatórios e observações. O mesmo formulário serve para
  **atualizar** um endereço de IPT que mudou ou trocar o curador responsável.
- **Validação automática** na rodada seguinte (scripts que já existem em
  `descobrir_ipts.py` e `saude_ipt.py`): o IPT responde, o recurso tem DwC-A, o núcleo é
  `Occurrence`, há espécimes preservados de animais com país Brasil, e o conjunto está (ou
  não) no GBIF. O resultado vai para `ipts_candidatos.csv` com a origem `curador`.
- **Aprovação humana**, como já previsto na decisão 4 de `arquitetura.md`: o Walter aprova
  antes de a coleção entrar em `ipt_sources.csv` e em `destinatarios.csv`. O curador recebe
  uma resposta (rascunho) dizendo se a coleção entrou ou o que falta, por exemplo "o
  recurso não tem registros do Brasil".
- **Verificação do e-mail**: o contato informado é comparado com o contato do EML do
  recurso. Se forem diferentes, o item fica marcado para o Walter conferir, para evitar
  que alguém se cadastre como curador de uma coleção que não é sua.
- **Onde fica o formulário** (decidido em 01/12/2026): Google Forms gravando numa planilha
  na pasta "colecoes e ctfb" do Drive. O curador não precisa de conta. O GitHub Actions lê
  a planilha a cada rodada.

## Piloto (escolhido pelo Walter em 01/12/2026)

Curadores conferidos nos metadados (EML) publicados no GBIF em 01/12/2026. Os e-mails
ficam fora deste arquivo, em `dados/sistema/destinatarios.csv`.

| Coleção | IPT | Espécimes | Curador(es) no EML | Situação |
|---|---|---|---|---|
| Coleção de Peixes do Depto. de Zoologia da UFRGS (`colecao_ictio_ufrgs_01`) | SiBBr | 29.943 | Luiz Malabarba e André Netto-Ferreira (curadores); Juliano Ferrer (técnico) | Pronta |
| MPEG – Ophidia (`museu_paraense_emilio_goeldi_ophidia_collection`) | SiBBr | 27.108 | Ana Prudente | Pronta |
| MPEG – Lacertilia (`museu_paraense_emilio_goeldi-lacertilia_collection`) | SiBBr | 32.840 | Ana Prudente | Pronta |
| DZUP – Coleoptera (`ufpr_dzup_coleoptera_01`) | SiBBr | 181.091 | John Lattke (curador geral da DZUP) e Lúcia Massutti de Almeida (professora, a coleopterista) | Pronta; falta definir o destinatário principal |
| MCTP – Aranhas, Arachnida e Myriapoda (`mctp-aranhas`) | CRIA | 46.270 | Renato Augusto Teixeira | Pronta; acrescentada para testar um segundo servidor IPT |
| Arachnida do Instituto Butantan (IBSP; Brescovit) | — | — | — | **Não publicada** no GBIF nem nos IPTs da lista (há ~4,8 mil registros com `institutionCode` IBSP, espalhados em conjuntos de outros publicadores) |

Grupos do CTFB envolvidos: Peixes (Actinopterygii), Serpentes, "Lagartos" (Squamata),
Coleoptera e Arachnida.

Observações:
- MCTP–Aranhas (IPT do CRIA) entrou para testar um segundo servidor IPT e cobrir Arachnida
  enquanto o IBSP não publica. Na DZUP, o relatório vai para os dois curadores.
- O IBSP é um bom primeiro caso para o **cadastro pelo curador**: o Brescovit cadastraria
  a coleção pelo formulário assim que houver um IPT, e o sistema passa a incluí-la.

## Decisões do Walter (01/12/2026)

1. Piloto: tabela acima; na DZUP, os dois curadores; MCTP–Aranhas incluída.
2. Limiares: ≥ 2 coleções independentes (CTFB-01, CTFB-02) e ≥ 3 localidades (CTFB-02).
3. COL-09 e COL-10 (Darwin Core e IPT) só na planilha, fora do texto do e-mail.
4. Idioma: português.
5. Rascunhos de e-mail no Gmail do Walter.
6. Formulário de cadastro e de periodicidade: Google Forms + planilha no Drive.
7. CTFB-07 mostra a coleção que discordou.

## Nota técnica

O acesso à API do GBIF (`api.gbif.org`) está bloqueado no contêiner em nuvem desta sessão.
As conferências no GBIF vão rodar no GitHub Actions (que tem acesso) ou no seu computador.
Isso não afeta esta etapa de definição.
