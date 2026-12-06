#!/usr/bin/env bash
# arquitetura.md: 10.7 Portal. Ciclo mensal com o portal (no computador do Walter ou no servidor):
#   1. respostas dadas no portal -> dados/sistema/respostas.csv (o pipeline as usa: "Discordo" não volta)
#   2. rodada de recomendações (pipeline R) -> output/portal/AAAA-MM/
#   3. o painel passa a mostrar a rodada nova
#   4. resumos por e-mail só para quem escolheu, quando a periodicidade de cada um vence
# Uso: scripts/ciclo_portal.sh            (ciclo completo)
#      scripts/ciclo_portal.sh --sem-pipeline   (só importa a rodada já exportada e gera os resumos)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
$PY -m portal exportar-respostas
if [[ "${1:-}" != "--sem-pipeline" ]]; then
  scripts/rodar_recomendacoes.sh
  Rscript -e 'targets::tar_make(names = c("portal_rodada"))'
fi
$PY -m portal importar-rodada
$PY -m portal enviar-resumos
$PY -m portal exportar-fontes
$PY -m portal estatisticas
