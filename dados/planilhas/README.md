# dados/planilhas/

Planilhas de coleções sem IPT, já convertidas para o Darwin Core (`python/planilhas/`, `python -m python.planilhas aplicar`
ou aprovação no portal). Uma pasta por coleção (`<instituicao>-<colecao>/`):

- `registros.parquet`: os registros da versão mais recente (a anterior é substituída);
- `mapeamento.json`: coluna -> termo, método e pontuação, com o histórico dos envios anteriores;
- `relatorio_mapeamento.json`: linhas lidas, aceitas e recusadas (com o motivo), colunas ignoradas, coordenadas não
  lidas, duplicados, transformações e a matriz de aplicabilidade;
- `metadados.json`: instituição, consentimento ("autorizo que estes dados não publicados gerem sugestões ao CTFB") e
  aprovação pelo administrador.

O pipeline (`R/planilhas.R`, target `planilhas_dir`) só lê as pastas com `"aprovado": true`. Tudo aqui fica fora do git
(dados não publicados), exceto este README.
