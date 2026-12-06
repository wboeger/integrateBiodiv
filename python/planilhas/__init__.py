# arquitetura.md: Entrada por planilha (coleções sem IPT)
# Leitura de planilhas de coleções (xlsx, xls, csv) e mapeamento para o Darwin Core. Usado pelo portal (upload) e
# pela linha de comando (python -m python.planilhas). Detalhes em python/planilhas/README.md e ANALISE.md.
from __future__ import annotations

from .leitura import Aba, PlanilhaInvalida, ler_planilha
from .mapeamento import historico_de, propor
from .normalizar import PerguntasPendentes, aplicar, matriz_aplicabilidade
from .saida import gravar, historico


def mapear_arquivo(aba: Aba, respostas: dict | None = None, dir_saida: str | None = None) -> dict:
    """propor() com o histórico de mapeamentos da mesma coleção, quando a instituição e a coleção são conhecidas."""
    r = respostas or {}
    hist = {}
    if dir_saida and r.get("instituicao") and r.get("colecao"):
        hist = historico_de(historico(dir_saida, r["instituicao"], r["colecao"]))
    return propor(aba, r, hist)


__all__ = ["Aba", "PlanilhaInvalida", "PerguntasPendentes", "ler_planilha", "propor", "aplicar", "gravar",
           "mapear_arquivo", "matriz_aplicabilidade"]
