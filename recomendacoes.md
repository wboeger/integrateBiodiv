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
   erros estritos (Zizka et al. 2020): coordenada impossível, fora do Brasil num registro
   declarado do Brasil, nome malformado ou erro de grafia.
3. **Cada recomendação tem uma chave estável** (tipo + identificador do registro ou do par
   táxon–UF). Com ela, o sistema compara uma rodada com a outra e marca cada item como
   `nova`, `persistente` ou `resolvida`. Isso permite que cada destinatário escolha a
   própria periodicidade e receba tudo o que mudou desde o último relatório.
4. **Nada é enviado automaticamente.** O sistema gera rascunhos de e-mail com o relatório
   e a planilha anexos, e o Walter revisa antes do envio.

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
| **COL-01** | Atualizar nome: sinônimo → nome válido do CTFB | Etapa 3: `sinônimo` com um único nome aceito | Registro ainda publicado com o mesmo `scientificName` | Alta |
| **COL-02** | Revisar identificação: nome ambíguo ou homônimo | Etapa 3: `homônimo/ambíguo` ou sinônimo *pro parte* (vários aceitos) | Registro ainda publicado | Média |
| **COL-03** | Corrigir grafia do nome | Etapa 6.3: nome ausente a distância pequena de um nome do CTFB | Issue `TAXON_MATCH_FUZZY` corrobora | Alta |
| **COL-04** | Verificar nome ausente do CTFB (só nesta coleção) | Etapa 6.3: nome bem formado, ausente, em uma só coleção | Ocorrências do nome em outros conjuntos do GBIF (contagem, informativa) | Baixa a média |
| **COL-05** | Corrigir país ou coordenada | Etapa 4.1: país declarado Brasil, coordenada fora de Brasil + mar territorial | Issue `COUNTRY_COORDINATE_MISMATCH` | Alta |
| **COL-06** | Revisar georreferência (erro típico) | Etapa 4.2: zero, equador, centroide de UF/município/país, capital, instituição, sinal invertido, lat/lon trocadas | Issues `ZERO_COORDINATE`, `PRESUMED_NEGATED_*`, `PRESUMED_SWAPPED_COORDINATE`, `COORDINATE_INVALID` | Alta se corroborado; senão média |
| **COL-07** | Verificar ocorrência fora da UF do CTFB ou outlier | Etapas 4.3 e 6.4: `nova_fraca` ou outlier da espécie | Outros espécimes preservados da espécie na mesma UF no GBIF (se houver, o item vira candidato para o CTFB e é dito à coleção) | Baixa a média |
| **COL-08** | Publicar coordenadas recuperáveis em `decimalLatitude/Longitude` | Etapa 8.3 / 4.1: coordenadas só em `verbatim*` ou com vírgula decimal | Registro sem coordenadas interpretadas no GBIF (`hasCoordinate=false`) | Alta |
| **COL-09** | Ajustes de Darwin Core | Etapa 8.1: termos fora do padrão, `basisOfRecord` fora do vocabulário, licença ausente, EML sem contato/criador | Não se aplica (metadado do recurso) | Alta |
| **COL-10** | Atualizar a publicação no IPT | Etapa 8.2: recurso desatualizado ou contagem divergente da do GBIF | Contagem de registros do conjunto no GBIF | Alta |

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

O CTFB **nunca** recebe recomendação de retirar uma UF ou um nome: falta de registro não
é prova de ausência (`ctfb_sem_registro` só aparece como contexto).

## Formato das saídas

- **Planilha** (`.xlsx`), uma por destinatário: aba `Resumo`; uma aba por código de
  recomendação; colunas comuns `chave`, `codigo`, `confianca`, `estado`
  (nova/persistente/resolvida), `primeira_vez` (data da rodada), mais as colunas
  específicas (nome publicado, nome válido do CTFB, UF, coordenadas, link para o
  registro no GBIF e no IPT).
- **Relatório curto** (Quarto → HTML e PDF), um por destinatário: o que mudou desde o
  último relatório, as recomendações de confiança alta e média em texto, gráficos simples
  e uma nota de método com as versões do CTFB e do snapshot.
- **Rascunho de e-mail** com os dois anexos (ver plano, etapa 3).

## Piloto proposto (5 coleções)

Escolhidas para variar grupo, tamanho, região e servidor IPT, e para cobrir cinco grupos
diferentes de coordenadores do CTFB. Contagens de espécimes vêm de `dados/ipts_candidatos.csv`.

| Coleção | Instituição | IPT | Espécimes | Por que entra |
|---|---|---|---|---|
| DZUP – Coleoptera | UFPR | SiBBr | ~181 mil | Inseto megadiverso; maior coleção zoológica da lista; próxima do grupo |
| Ictiologia do MZUSP | MZUSP | SiBBr | ~123 mil | Vertebrado, água doce e marinho; muitas mudanças taxonômicas recentes |
| Mastozoologia do MPEG | MPEG | SiBBr | ~45 mil | Amazônia; grupo com CTFB bem revisado (bom controle) |
| MCTP – Arachnida e Myriapoda | PUCRS | CRIA | ~46 mil | Outro servidor IPT; Sul; grupo com CTFB menos completo |
| COLFLEB – Flebotomíneos | Fiocruz | Fiocruz | ~74 mil | Terceiro servidor IPT; relevância em saúde; táxon restrito (Psychodidae) |

Os coordenadores do CTFB envolvidos seriam os de Coleoptera, Peixes (Actinopterygii),
Mammalia, Arachnida/Myriapoda e Diptera (Psychodidae).

## Pendências para o Walter

1. **Aprovar ou trocar as coleções do piloto.** Se houver curadores que você saiba que vão
   receber bem o experimento, eles valem mais que a diversidade.
2. **Limiares**: manter ≥ 2 coleções independentes (CTFB-01, CTFB-02) e ≥ 3 localidades
   (CTFB-02), como em `arquitetura.md`?
3. **COL-09 e COL-10** (Darwin Core e IPT) entram já no piloto, ou ficam para depois para
   não sobrecarregar o primeiro contato?
4. **Idioma**: relatórios em português para todos? (Coleções brasileiras, coordenadores do CTFB.)
5. **Rascunhos de e-mail**: no seu Gmail (rascunhos) ou como arquivos no projeto?

## Nota técnica

O acesso à API do GBIF (`api.gbif.org`) está bloqueado no contêiner em nuvem desta sessão.
As conferências no GBIF vão rodar no GitHub Actions (que tem acesso) ou no seu computador.
Isso não afeta esta etapa de definição.
