---
description: Implementa ou readequa a análise de acordo com arquitetura.md
argument-hint: [observações opcionais, ex. "use Poisson na riqueza"]
---

Readeque a análise a `arquitetura.md`, seguindo o CLAUDE.md.

1. Se `.arquitetura/ultima_implementada.md` NÃO existir, é a primeira
   implementação: construa o pipeline completo.
2. Se existir, compare as duas versões (`diff`) e traduza as diferenças
   textuais em mudanças de análise: etapas/saídas adicionadas, removidas ou
   renomeadas; dependências alteradas; métodos ou parâmetros alterados;
   novas restrições. Ignore mudanças só de redação. Mostre a lista antes
   de mudar o código.
3. Altere apenas o código afetado. Não reescreva o que não mudou.
4. Confira se o grafo de targets corresponde às dependências do texto.
5. Execute `Rscript -e 'targets::tar_make()'` e `quarto render relatorio.qmd`.
6. Atualize `.arquitetura/ultima_implementada.md`.
7. Se `ANALISE.md` existir, atualize as seções afetadas (métodos, resultados,
   histórico). Para avaliação crítica completa, use `/avaliar`.
8. Resuma: o que mudou no código, o que foi recalculado, resultados novos.

Observações do usuário: $ARGUMENTS
