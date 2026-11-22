---
description: Avalia criticamente arquitetura.md, readequa a análise e atualiza ANALISE.md detalhado
argument-hint: [foco opcional, ex. "verifique pseudorreplicação" ou "só avaliar, não implementar"]
---

Siga o CLAUDE.md. Execute em três fases.

## Fase 1 — Avaliação (antes de qualquer código)

Leia `arquitetura.md` (e, se existir, `.arquitetura/ultima_implementada.md`)
e avalie o desenho da análise como um revisor científico rigoroso:

1. **Coerência da arquitetura**: a questão científica é respondida pelas saídas?
   Etapas sem entrada clara, saídas sem origem, dependências circulares, dados
   não usados, etapas que não levam a nenhuma saída, ambiguidades no texto.
2. **Validade estatística**: pressupostos dos métodos indicados, independência
   das observações, pseudorreplicação, viés amostral, tamanho amostral,
   correção para comparações múltiplas, adequação de priors/iterações em
   análises bayesianas, diagnósticos de convergência ausentes.
3. **Lacunas**: etapas implícitas que faltam (limpeza, validação taxonômica,
   tratamento de NA, padronização), controles ou análises de sensibilidade
   recomendáveis, saídas que um revisor certamente pediria.
4. **Reprodutibilidade**: seeds, versões, parâmetros não especificados.

Classifique cada ponto como **crítico** (invalida resultado), **importante**
(enfraquece) ou **sugestão**. Para pontos críticos, PARE e pergunte ao usuário
antes de implementar, a menos que ele tenha dito para seguir.
Nunca altere `arquitetura.md`; se propuser mudanças, grave uma versão revisada em
`arquitetura_proposta.md` (o usuário decide o que incorporar).

## Fase 2 — Readequação

Se o argumento não disser "só avaliar", execute o procedimento de
`.claude/commands/readequar.md` (diff, código afetado, `tar_make()`,
`quarto render`, snapshot).

## Fase 3 — Documentação: `ANALISE.md`

Crie ou atualize `ANALISE.md` com estas seções (mantenha as anteriores
atualizadas; não apague o histórico):

1. **Objetivo e questão científica** (do `arquitetura.md`; marque como
   inferida se o usuário não a declarou).
2. **Visão geral da arquitetura**: diagrama em Mermaid (`flowchart LR`)
   gerado a partir do texto + tabela etapa → target → função → arquivo.
3. **Dados de entrada**: origem, formato, nº de registros, colunas usadas,
   filtros aplicados e quantos registros cada filtro removeu.
4. **Métodos, etapa por etapa**: o que faz, método/pacote (com versão),
   parâmetros, pressupostos e como foram verificados, justificativa.
5. **Resultados**: cada figura e tabela, com caminho do arquivo e uma
   interpretação objetiva (sem extrapolar).
6. **Avaliação crítica**: os pontos da Fase 1 com classificação e o que foi
   feito com cada um (resolvido / pendente / aceito como limitação).
7. **Limitações e próximos passos.**
8. **Reprodutibilidade**: comandos para rodar, seeds, `sessionInfo()` resumido,
   data da execução.
9. **Histórico de versões da arquitetura**: data + mudanças em relação à versão anterior
   (uma entrada por execução).

Ao final, responda no terminal com um resumo curto: pontos críticos,
o que mudou e onde está o `ANALISE.md`.

Foco/observações do usuário: $ARGUMENTS
