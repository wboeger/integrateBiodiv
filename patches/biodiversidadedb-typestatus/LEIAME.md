# Mudanças locais no BiodiversidadeDB (vendor/BiodiversidadeDB)

O BiodiversidadeDB é de outro autor (https://github.com/edalcin/BiodiversidadeDB), por isso estas mudanças
não foram enviadas para lá. Ficam aqui como patches, a aplicar sobre o commit `4e5ecf2` do upstream:

1. `0001-...`: um lote de ocorrências que o DuckDB recusa é dividido ao meio até isolar as linhas malformadas,
   contadas em `recordsRejected` (a fonte não é perdida inteira).
2. `0002-...`: importa o termo `dwc:typeStatus` na tabela `occurrence` (com migração
   `ALTER TABLE occurrence ADD COLUMN IF NOT EXISTS "typeStatus" VARCHAR` para bancos existentes) e acrescenta
   a opção `-force`, que reingere também as fontes cujo `packageId` não mudou.

Aplicar (a partir da raiz do projeto):

```bash
git -C vendor/BiodiversidadeDB am "$PWD"/patches/biodiversidadedb-typestatus/*.patch
(cd vendor/BiodiversidadeDB && go build -trimpath -o bin/ .)
```

Para preencher `typeStatus` num banco já existente, uma reingestão com `-force` (cerca de 4 a 5 h):

```bash
cd vendor/BiodiversidadeDB && DB_PATH=/caminho/biodiversidade.duckdb IPT_SOURCES_CSV="$PWD/ipt_sources.csv" ./bin/biodiversidade-online -force
```

Depois, `targets::tar_make()` refaz a análise; o material-tipo passa a aparecer nos vouchers, nas séries de
espécimes (CTFB-01) e em CTFB-10.
