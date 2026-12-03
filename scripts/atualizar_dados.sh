#!/usr/bin/env bash
# arquitetura.md: 1.2 Atualiza fontes e gera o snapshot DuckDB (demorado; rede).
# Uso: scripts/atualizar_dados.sh        (a partir da raiz do projeto)
set -euo pipefail
cd "$(dirname "$0")/.."
export DB_PATH="$PWD/dados/biodiversidade.duckdb"
export IPT_SOURCES_CSV="$PWD/vendor/BiodiversidadeDB/ipt_sources.csv"
# 1.3 Coleções do exterior com espécimes do Brasil (GBIF): atualiza o registro e acrescenta ao CSV
#     as que cumprem os critérios. "excluida" escrita à mão no registro veta um dataset.
[ "${PULAR_INTERNACIONAIS:-0}" = 1 ] || .venv/bin/python python/descobrir_ipts_internacionais.py \
  "$IPT_SOURCES_CSV" dados/sistema/ipts_internacionais.csv --aplicar
cd vendor/BiodiversidadeDB
[ -x bin/biodiversidade-online ] || go build -trimpath -o bin/ .
./bin/biodiversidade-online -update-sources   # só IPTs já listados
./bin/biodiversidade-online                   # ingestão
