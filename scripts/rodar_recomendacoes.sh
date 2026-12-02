#!/usr/bin/env bash
# arquitetura.md: 10. Rodada do sistema de recomendações (rede: api.gbif.org; rodar no computador do Walter).
# Pré-requisito: o pipeline da análise já rodou ao menos uma vez (snapshot, registros, etapas 6 e 8).
# Uso (na raiz do projeto):
#   scripts/rodar_recomendacoes.sh            # rodada normal (só refaz o que mudou)
#   scripts/rodar_recomendacoes.sh --testes   # só os testes automáticos (sem rede, sem dados reais)
# Saídas: output/destinatarios/AAAA-MM/<pessoa>_<curador|ctfb>/ (planilha, relatório, resumo.json)
#         e output/destinatarios/AAAA-MM/destinatarios_da_rodada.csv. Nada é enviado.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/quarto/bin:$PATH"
export LANG="${LANG:-en_US.UTF-8}" LC_ALL="${LC_ALL:-${LANG:-en_US.UTF-8}}"  # openxlsx e Quarto precisam de UTF-8

testes() {
  Rscript -e 'testthat::test_dir("tests/testthat", reporter = "summary", stop_on_failure = TRUE)'
  .venv/bin/python -m pytest -q tests/python
}

if [[ "${1:-}" == "--testes" ]]; then testes; exit 0; fi

testes
Rscript -e 'targets::tar_make(names = c("saidas_dest"))'
mes=$(date +%Y-%m)
echo
echo "Rodada $mes pronta. Destinatários desta rodada:"
column -s, -t < "output/destinatarios/$mes/destinatarios_da_rodada.csv" | cut -c1-160
echo
echo "Depois de enviar os e-mails: Rscript scripts/marcar_enviados.R $mes"
