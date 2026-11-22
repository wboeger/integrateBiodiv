# Análise guiada por arquitetura em texto

Este projeto implementa uma análise descrita em `arquitetura.md`, que o usuário
escreve e edita manualmente em texto livre.
**O texto é a fonte da verdade sobre O QUE fazer; o código decide COMO.**

## Como interpretar `arquitetura.md`

- Identifique: questão científica, dados de entrada, etapas, saídas
  (figura / tabela / texto) e observações/restrições.
- Dependências: "a partir de X", "→", "usando o resultado de X", ou a ordem
  lógica. Se a dependência não for clara, pergunte.
- Métodos, pacotes e parâmetros citados são obrigatórios; o que não for citado
  fica a seu critério, mas registre a escolha e a justificativa em `ANALISE.md`.
- Não reescreva nem "corrija" `arquitetura.md` sem pedir. Sugestões de mudança
  vão em texto na resposta ou em `arquitetura_proposta.md`.

## Mapeamento para código

| Elemento no texto | Vira no código |
|---|---|
| Dado de entrada | `tar_target(..., format = "file")` |
| Etapa | função em `R/` + um `tar_target` |
| Figura | `ggplot` (ou gráfico do pacote indicado) em `output/figuras/` |
| Tabela | `.csv` em `output/tabelas/` + tabela no relatório |
| Texto | seção interpretativa no `relatorio.qmd` |

## Stack

- Python (`python/`, ambiente em `.venv`, `requirements.txt`): descoberta de
  IPTs e validação taxonômica (reaproveitar o `ctfb_validator` de
  https://github.com/wboeger/validator como biblioteca, clonado em `vendor/`).
- R (`R/`, `{renv}`): geografia, estatística, mapas; pipeline com `{targets}`
  (`_targets.R`), que também chama os scripts Python como targets.
- Interface entre linguagens: `biodiversidade.duckdb` e arquivos Parquet em `dados/intermediarios/`.
- Relatório final em Quarto: `relatorio.qmd` → HTML (lê resultados com `tar_read()`).
- BiodiversidadeDB (Go) em `vendor/BiodiversidadeDB` (fork local); não é alterado
  fora do `ipt_sources.csv` sem pedir.

## Regras de implementação

1. Antes de escrever código, mostre um resumo do que entendeu:
   lista de etapas → targets e dependências, em Mermaid (`flowchart LR`).
   Em caso de ambiguidade científica relevante, **pergunte**, não invente.
2. Cada etapa é rastreável: comente no topo de cada função
   `# arquitetura.md: <nome da etapa>`.
3. Depois de implementar, rode `Rscript -e 'targets::tar_make()'` e
   `quarto render relatorio.qmd`; corrija até rodar limpo.
4. Ao terminar, copie `arquitetura.md` para
   `.arquitetura/ultima_implementada.md` (base da próxima comparação).
5. Seeds fixos para tudo que for estocástico; `sessionInfo()` no relatório.
