"""Teste local (não roda no repositório público): planilha real do LEMPE em dados/teste/planilhas/LEMPE_exemplo.xlsx.

O arquivo é dado não publicado do Walter (fica fora do git). Sem ele, o teste é pulado. Um "curador simulado" responde
de forma genérica (aceita as sugestões, usa cada termo uma vez só, ignora o que não tem termo, considera cada linha um
hospedeiro, hemisfério S/W, aceita os nomes de parasitos que não parecem abreviação) e o teste imprime um resumo.
Rodar com: .venv/bin/python -m pytest tests/python/test_planilhas_lempe.py -s
"""
import os
from pathlib import Path

import pytest

from python.planilhas import aplicar, ler_planilha, propor

ARQ = Path(os.environ.get("LEMPE_XLSX", Path(__file__).resolve().parents[2] / "dados" / "teste" / "planilhas" / "LEMPE_exemplo.xlsx"))


def curador_simulado(aba, instituicao, colecao):
    r = {"representa": "hospedeiro", "instituicao": instituicao, "colecao": colecao, "consentimento": True,
         "hemisferio": "SW", "pais_uf_da_localidade": True, "colunas": {}}
    contagem = None
    for _ in range(6):
        p = propor(aba, r)
        if contagem is None:
            contagem = {s: sum(1 for c in p["colunas"] if c["situacao"] == s) for s in ("auto", "sugerido", "perguntar", "excluido")}
        if not p["perguntas"]:
            return r, p, contagem
        usados = {c["termo"] for c in p["colunas"] if c["situacao"] in ("auto", "confirmado") and c["termo"]}
        for q in p["perguntas"]:
            if q["id"].startswith("coluna:"):
                t = q.get("sugestao")
                multiplo = t in ("parasitas", "preparations", "occurrenceRemarks", "associatedTaxa")
                ok = t and (multiplo or t not in usados)
                r["colunas"][str(q["indice"])] = t if ok else "ignorar"
                if ok:
                    usados.add(t)
            elif q["id"] == "nomes_parasitas":
                r["nomes_parasitas"] = {c["nome"]: (None if c["possivel_abreviacao"] else c["nome"]) for c in q["candidatos"]}
            elif q["id"] == "utm":
                r["utm"] = "desconhecido"
    raise AssertionError(f"perguntas sem fim: {[q['id'] for q in p['perguntas']]}")


@pytest.mark.skipif(not ARQ.exists(), reason="planilha local do LEMPE ausente")
def test_lempe_resumo():
    abas, vazias = ler_planilha(ARQ)
    print(f"\nAbas vazias: {vazias}")
    assert abas
    for aba in abas:
        r, p, cont = curador_simulado(aba, "UFPR", f"LEMPE {aba.nome.split()[-1]}")
        regs, rel = aplicar(aba, p, r, ARQ.name)
        cands = p["candidatos_parasitas"]
        print(f"\n== {aba.nome}: {rel['n_linhas_lidas']} linhas lidas")
        print(f"   mapeamento inicial: {cont['auto']} automáticas, {cont['sugerido']} sugeridas, {cont['perguntar']} perguntas, "
              f"{cont['excluido']} excluídas (metadados)")
        print(f"   coordenadas lidas: {rel['coordenadas']['n_lidas']} de {rel['coordenadas']['n_com_valor']} com valor")
        print(f"   nomes candidatos de parasitos: {len(cands)} ({sum(not c['possivel_abreviacao'] for c in cands)} aceitos pelo curador simulado)")
        print(f"   linhas aceitas: {rel['n_linhas_aceitas']}; recusadas: {rel['n_linhas_rejeitadas']} {rel['rejeitadas_por_motivo']}")
        print(f"   registros (ocorrências de parasitos): {rel['n_registros']}; catalogNumber duplicados: {len(rel['duplicados'])}")
        print(f"   avisos de data: {len(rel['datas_avisos'])}; transformações: {rel['transformacoes']}")
        assert rel["n_registros"] > 0
        assert all(x["occurrenceID"].startswith("urn:planilha:ufpr:") for x in regs)
        assert len({x["occurrenceID"] for x in regs}) == len(regs)
        assert all("host:" in (x.get("associatedTaxa") or "host:") for x in regs)
