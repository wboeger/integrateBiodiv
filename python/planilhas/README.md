# python/planilhas: planilhas de coleções -> Darwin Core

Lê planilhas de coleções que não publicam em IPT (`.xlsx`, `.xls`, `.csv`), propõe o mapeamento das colunas para o
Darwin Core, faz as perguntas que faltam ao curador e grava uma tabela Darwin Core com um relatório do que foi feito.
Usado pelo portal (página "Enviar planilha") e pela linha de comando. Etapa "Entrada por planilha (coleções sem IPT)"
de `arquitetura.md`; escolhas e justificativas em `ANALISE.md`.

## Linha de comando

```bash
.venv/bin/python -m python.planilhas mapear arquivo.xlsx                       # mapeamento proposto e perguntas, por aba
.venv/bin/python -m python.planilhas mapear arquivo.xlsx --aba "Peixes" --respostas respostas.json
.venv/bin/python -m python.planilhas aplicar arquivo.xlsx --aba "Peixes" --respostas respostas.json [--aprovado]
```

`aplicar` só grava quando não há mais perguntas. `--aprovado` marca a planilha como aprovada (uso do administrador);
sem ele, o pipeline não a lê. Saídas em `dados/planilhas/<instituicao>-<colecao>/` (ver `dados/planilhas/README.md`).

## Respostas (JSON)

```json
{
  "representa": "hospedeiro",
  "instituicao": "UFPR",
  "colecao": "LEMPE GYRO",
  "consentimento": true,
  "colunas": {"0": "catalogNumber", "5": "hospedeiro:scientificName", "14": "ignorar", "20": "parasitas"},
  "aceitar_sugestoes": true,
  "ignorar_sem_termo": true,
  "hemisferio": "SW",
  "pais_uf_da_localidade": true,
  "utm": "22J SIRGAS2000",
  "nomes_parasitas": {"Gyrodactylus": "Gyrodactylus", "Gyrodatylus": "Gyrodactylus", "Dacty": null}
}
```

- `representa` (primeira pergunta): `especime` (cada linha é um espécime ou lote) ou `hospedeiro` (cada linha é um
  hospedeiro ou uma amostra de onde vieram os espécimes). No modo `hospedeiro`, o PARASITO é o espécime: cada nome
  confirmado numa linha vira uma ocorrência; o táxon do hospedeiro vai só para `associatedTaxa` (`host: Gênero espécie`).
- `colunas`: índice da coluna -> termo do Darwin Core, `hospedeiro:<termo>`, `parasitas` ou `ignorar`.
- `aceitar_sugestoes`: confirma de uma vez as colunas sugeridas (pontuação entre 0,60 e 0,90).
- `ignorar_sem_termo`: ignora as colunas para as quais não há nenhum palpite.
- `hemisferio`: `SW` lê graus-minutos sem hemisfério como sul/oeste; qualquer outro valor não assume nada.
- `pais_uf_da_localidade`: usa o país ou a UF citados no texto da localidade quando a coluna própria está vazia.
- `nomes_parasitas`: candidato -> nome aceito (corrigido, se preciso) ou `null` (recusado).

## Regras principais

- Pontuação: >= 0,90 sem conflito -> automática; 0,60 a 0,90 -> sugerida; < 0,60 ou empate -> pergunta.
  Semelhança de texto só sugere (no máximo 0,85). Os valores confirmam, contradizem ou vetam o palpite do cabeçalho.
- Planilha já em Darwin Core: >= 80% dos cabeçalhos são termos exatos e há identificador e nome.
- Lista de termos: `dados/termos_dwc.csv` (termos recomendados do Simple Darwin Core da TDWG, versão 2025-06-12,
  com definição em português e em inglês). Sinônimos: `dados/sinonimos.csv` (sinonimo, termo_dwc, idioma).
- `basisOfRecord = PreservedSpecimen` e `kingdom = Animalia` por declaração; `occurrenceID` sintético
  `urn:planilha:<instituicao>:<colecao>:<catalogNumber>[:<n do parasito>]`.
- Segurança: nenhuma fórmula é avaliada; arquivos com macro são recusados; limites de 20 MB, 100 mil linhas e 300
  colunas; ao escrever `.xlsx`, textos que começam com `= + - @` ganham um apóstrofo (`celula_segura`).
