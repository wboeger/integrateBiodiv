#!/usr/bin/env bash
# arquitetura.md: 1.2 Gera o snapshot DuckDB a partir da lista curada de IPTs (demorado; rede).
# Uso: scripts/atualizar_dados.sh             (a partir da raiz do projeto; só ingestão)
#      ATUALIZAR_FONTES=1 scripts/atualizar_dados.sh   (também roda -update-sources; ver abaixo)
#      BIODIV_DB=/caminho/fora/do/icloud.duckdb scripts/atualizar_dados.sh
#
# -update-sources NÃO respeita a curadoria: em 03/12/2026 trocou a lista curada (620 fontes) por tudo o que os
# 10 hosts publicam (1.576, inclusive plantas e fontes sem kingdom). Por isso fica desligado por padrão, e a lista
# curada (patches/ipt_sources_local.csv) é restaurada depois dele. Fontes novas entram pela descoberta de IPTs
# (etapa 1.1, com aprovação do Walter; etapa 1.3, automática com veto).
#
# ~/Documents no Mac do Walter é sincronizado pelo iCloud com "Otimizar armazenamento": um .duckdb de 1,8 GB pode
# ser removido do disco e a leitura falha com "Operation timed out" (03/12/2026). Se BIODIV_DB apontar para fora
# do iCloud, dados/biodiversidade.duckdb vira um link para ele, e o resto do pipeline não muda.
set -euo pipefail
cd "$(dirname "$0")/.."
RAIZ="$PWD"
DB_LOCAL="$RAIZ/dados/biodiversidade.duckdb"
if [ -n "${BIODIV_DB:-}" ]; then
  mkdir -p "$(dirname "$BIODIV_DB")"
  if [ -f "$DB_LOCAL" ] && [ ! -L "$DB_LOCAL" ] && [ ! -e "$BIODIV_DB" ]; then mv "$DB_LOCAL" "$BIODIV_DB"; fi
  ln -sfn "$BIODIV_DB" "$DB_LOCAL"
  export DB_PATH="$BIODIV_DB"
else
  export DB_PATH="$DB_LOCAL"
fi
export IPT_SOURCES_CSV="$RAIZ/vendor/BiodiversidadeDB/ipt_sources.csv"
# 1.3 Coleções do exterior com espécimes coletados em território brasileiro (GBIF): atualiza o registro
#     dados/sistema/ipts_internacionais.csv e acrescenta à lista curada (e à cópia do BiodiversidadeDB) as que
#     cumprem os critérios. Entram sem aprovação prévia, marcadas como novas; "excluida" no registro veta.
#     Não toca no banco. PULAR_INTERNACIONAIS=1 pula a etapa (ex.: sem rede para api.gbif.org).
[ "${PULAR_INTERNACIONAIS:-0}" = 1 ] || .venv/bin/python python/descobrir_ipts_internacionais.py \
  patches/ipt_sources_local.csv dados/sistema/ipts_internacionais.csv --aplicar
# A cópia do BiodiversidadeDB passa a ser exatamente a lista curada (com as do exterior). Antes ela só recebia
# as linhas novas, e uma cópia antiga (620 fontes, com plantas) continuava valendo por baixo.
cp patches/ipt_sources_local.csv "$IPT_SOURCES_CSV"
cd vendor/BiodiversidadeDB
[ -x bin/biodiversidade-online ] || go build -trimpath -o bin/ .
if [ "${ATUALIZAR_FONTES:-0}" = "1" ]; then
  cp "$IPT_SOURCES_CSV" "$RAIZ/dados/ipt_sources_antes_update.csv"
  ./bin/biodiversidade-online -update-sources
  cp "$IPT_SOURCES_CSV" "$RAIZ/dados/ipt_sources_depois_update.csv"   # para comparar, se quiser
  cp "$RAIZ/patches/ipt_sources_local.csv" "$IPT_SOURCES_CSV"          # volta à lista curada
fi
echo "Ingestão: $(($(wc -l < "$IPT_SOURCES_CSV") - 1)) fontes; DB em $DB_PATH"
./bin/biodiversidade-online                   # ingestão
