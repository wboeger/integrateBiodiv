# arquitetura.md: Entrada por planilha (coleções sem IPT) -> linha de comando
# Uso (na raiz do projeto, com o .venv):
#   python -m python.planilhas mapear  <arquivo> [--aba X] [--respostas respostas.json] [--json]
#   python -m python.planilhas aplicar <arquivo> --aba X --respostas respostas.json [--saida dados/planilhas] [--aprovado]
# `mapear` mostra o mapeamento proposto e as perguntas que faltam; `aplicar` grava as saídas quando não há mais
# perguntas. As respostas ficam num JSON (ver python/planilhas/README.md).
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import mapear_arquivo
from .leitura import PlanilhaInvalida, ler_planilha
from .normalizar import PerguntasPendentes, aplicar
from .saida import gravar, historico


def _resp(p):
    return json.loads(Path(p).read_text(encoding="utf-8")) if p else {}


def _imprimir(prop: dict) -> None:
    print(f"\n== Aba '{prop['aba']}' (cabeçalho na linha {prop['linha_cabecalho']}, {prop['n_linhas']} linhas)"
          f"{'  [já em Darwin Core]' if prop['e_dwc'] else ''}")
    for c in prop["colunas"]:
        alt = f"  alternativas: {', '.join(c['alternativas'])}" if c["alternativas"] else ""
        print(f"  [{c['indice']:>2}] {c['nome'][:38]:<38} -> {str(c['termo'] or '-'):<28} {c['situacao']:<10} "
              f"{c['score']:.2f} {c['metodo']:<16} {c['motivo'][:70]}{alt}")
    if prop["erros"]:
        print("\nErros nas respostas:\n  " + "\n  ".join(prop["erros"]))
    print(f"\nPerguntas pendentes ({len(prop['perguntas'])}):")
    for p in prop["perguntas"]:
        print(f"  - {p['id']}: {p['texto']}")
        if p["tipo"] == "nomes":
            for c in p["candidatos"][:60]:
                ab = " (possível abreviação)" if c["possivel_abreviacao"] else ""
                print(f"        {c['nome']:<32} {c['n']:>5}x{ab}  ex.: {' | '.join(c['exemplos'][:2])[:70]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m python.planilhas", description="Planilha de coleção -> Darwin Core")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("mapear", "aplicar"):
        s = sub.add_parser(nome)
        s.add_argument("arquivo")
        s.add_argument("--aba")
        s.add_argument("--respostas")
        s.add_argument("--saida", default="dados/planilhas")
        s.add_argument("--json", action="store_true", help="saída em JSON (para o portal ou scripts)")
        if nome == "aplicar":
            s.add_argument("--aprovado", action="store_true", help="marca como aprovada (só o administrador)")
    a = ap.parse_args(argv)
    resp = _resp(a.respostas)
    try:
        abas, vazias = ler_planilha(a.arquivo)
    except PlanilhaInvalida as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 2
    if a.aba:
        abas = [x for x in abas if x.nome == a.aba]
        if not abas:
            print(f"Erro: aba {a.aba!r} não encontrada ou vazia.", file=sys.stderr)
            return 2
    if a.cmd == "mapear":
        props = [mapear_arquivo(x, resp, a.saida) for x in abas]
        if a.json:
            print(json.dumps({"abas": props, "abas_vazias": vazias}, ensure_ascii=False, indent=1, default=str))
        else:
            if vazias:
                print("Abas vazias (ignoradas): " + ", ".join(vazias))
            for p in props:
                _imprimir(p)
        return 0
    if len(abas) != 1:
        print("Erro: em `aplicar`, escolha uma aba com --aba (cada aba é um conjunto de dados).", file=sys.stderr)
        return 2
    prop = mapear_arquivo(abas[0], resp, a.saida)
    try:
        regs, rel = aplicar(abas[0], prop, resp, Path(a.arquivo).name)
    except PerguntasPendentes as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 3
    d = gravar(a.saida, regs, prop, rel, resp, arquivo=a.arquivo, aprovado=a.aprovado)
    print(f"{rel['n_registros']} registros de {rel['n_linhas_aceitas']} linhas aceitas ({rel['n_linhas_rejeitadas']} recusadas); "
          f"coordenadas lidas: {rel['coordenadas']['n_lidas']} de {rel['coordenadas']['n_com_valor']}. Saída: {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
