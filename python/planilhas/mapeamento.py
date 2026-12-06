# arquitetura.md: Entrada por planilha (coleções sem IPT) -> mapeamento de colunas para o Darwin Core
# Para cada coluna: palpite pelo cabeçalho (termo exato do DwC, sinônimo, sinônimo contido no cabeçalho ou
# semelhança de texto) e pelos valores (detectores). Os valores podem confirmar, contradizer ou vetar o palpite.
# Pontuação: >= 0,90 sem conflito -> automático; 0,60 a 0,90 -> sugerido (o curador confirma); < 0,60 ou empate
# -> pergunta. A semelhança de texto só sugere (nunca passa de 0,85). A primeira pergunta é sempre "o que cada
# linha representa?" (decisão do Walter, 06/12/2026).
from __future__ import annotations

import difflib
from functools import lru_cache
from dataclasses import asdict, dataclass, field

from . import coordenadas as co
from . import detectores as dt
from .leitura import Aba, texto_celula
from .parasitas import extrair_candidatos
from .vocabulario import (EXCLUIDOS, HOSPEDEIRO, PARASITO, PRESERVACAO, TERMOS_MULTIPLOS, TERMOS_TAXON, definicao,
                          normaliza, sinonimos, termos, termos_normalizados)

AUTO, SUGERIDO = 0.90, 0.60
LIMITE_SIMILARIDADE = 0.85
MODOS = {"especime": "Cada linha é um espécime (ou lote) da coleção",
         "hospedeiro": "Cada linha é um hospedeiro ou uma amostra, de onde vieram os espécimes (ex.: parasitos)"}
PSEUDO = {"ignorar", "parasitas"}


@dataclass
class Coluna:
    indice: int
    nome: str
    termo: str | None = None
    metodo: str = ""             # exato | sinonimo | sinonimo_parcial | similaridade | valor | regra | historico | curador | excluido
    score: float = 0.0
    situacao: str = "perguntar"  # auto | sugerido | perguntar | confirmado | ignorado | excluido
    motivo: str = ""
    alternativas: list[str] = field(default_factory=list)
    exemplos: list[str] = field(default_factory=list)
    n_preenchidos: int = 0
    definicao_pt: str = ""


def termo_valido(t: str) -> bool:
    if t in PSEUDO:
        return True
    if t.startswith("hospedeiro:"):
        return t.split(":", 1)[1] in termos()
    return t in termos()


@lru_cache(maxsize=1)
def _frases():
    """Sinônimos e termos normalizados (para busca de frase contida no cabeçalho), do mais longo ao mais curto."""
    d = {k: set(v) for k, v in sinonimos().items()}
    for k, t in termos_normalizados().items():
        d.setdefault(k, set()).add(t)
    return tuple(sorted(d.items(), key=lambda kv: -len(kv[0])))


def palpite_cabecalho(nome: str) -> tuple[str | None, float, str, list[str], str]:
    """(termo, score, método, alternativas, motivo) só pelo texto do cabeçalho."""
    n = normaliza(nome)
    if n in EXCLUIDOS:
        return None, 1.0, "excluido", [], "metadado de digitação (formulário), não é dado do espécime"
    palavras = n.split()
    if set(palavras) & PARASITO:
        return "parasitas", 0.75, "sinonimo_parcial", [], "cabeçalho fala de parasitos"
    hosp = bool(set(palavras) & HOSPEDEIRO)
    if hosp:
        n = " ".join(w for w in palavras if w not in HOSPEDEIRO)
        if not n:
            return "hospedeiro:scientificName", 0.92, "sinonimo", [], "hospedeiro"
    pre = lambda t: f"hospedeiro:{t}" if hosp and t in TERMOS_TAXON else ("hospedeiro:scientificName" if hosp and t == "associatedTaxa" else t)
    tn = termos_normalizados()
    if n in tn:
        return pre(tn[n]), 1.0, "exato", [], "nome do termo Darwin Core"
    sin = sinonimos()
    if n in sin:
        ts = sorted(sin[n])
        if len(ts) == 1:
            return pre(ts[0]), 0.92, "sinonimo", [], f"sinônimo de {ts[0]}"
        return None, 0.5, "sinonimo", [pre(t) for t in ts], "sinônimo de mais de um termo (empate)"
    alvo = f" {n} "
    for k, ts in _frases():
        if len(k) >= 3 and f" {k} " in alvo:
            mesmos = [t for kk, tt in _frases() if len(kk) == len(k) and f" {kk} " in alvo for t in tt]
            mesmos = sorted(set(mesmos))
            if len(mesmos) == 1:
                return pre(mesmos[0]), 0.75, "sinonimo_parcial", [], f"cabeçalho contém '{k}'"
            return None, 0.5, "sinonimo_parcial", [pre(t) for t in mesmos], "cabeçalho contém mais de um sinônimo (empate)"
    chaves = list(sin) + list(tn)
    m = difflib.get_close_matches(n, chaves, n=1, cutoff=0.8)
    if m:
        r = difflib.SequenceMatcher(None, n, m[0]).ratio()
        t = sorted(sin.get(m[0], set()) | ({tn[m[0]]} if m[0] in tn else set()))
        if len(t) == 1:
            return pre(t[0]), min(r, 0.7), "similaridade", [], f"texto parecido com '{m[0]}' (só sugestão)"
    return None, 0.0, "", [], ""


def _bool_preservacao(nome: str, p: dict) -> str | None:
    if p.get("booleano", 0) >= 0.9:
        for w in normaliza(nome).split():
            if w in PRESERVACAO:
                return PRESERVACAO[w]
    return None


def avaliar_coluna(aba: Aba, j: int, modo: str | None, historico: dict | None) -> Coluna:
    nome = aba.cabecalho[j]
    vals = [l[j] for l in aba.linhas]
    preench = [v for v in vals if v is not None and texto_celula(v) != ""]
    ex = []
    for v in preench:
        t = texto_celula(v)
        if t not in ex and not dt.eh_marcador(v):
            ex.append(t[:60])
        if len(ex) >= 5:
            break
    c = Coluna(indice=j, nome=nome, exemplos=ex, n_preenchidos=len(preench))
    if not preench:
        c.situacao, c.metodo, c.motivo = "ignorado", "vazia", "coluna sem valores"
        return c
    termo, score, metodo, alt, motivo = palpite_cabecalho(nome)
    if metodo == "excluido":
        c.situacao, c.metodo, c.score, c.motivo = "excluido", "excluido", 1.0, motivo
        return c
    if historico and normaliza(nome) in historico:
        termo, score, metodo, motivo = historico[normaliza(nome)], 0.95, "historico", "decisão do curador no envio anterior"
    p = dt.perfil(vals)
    if metodo != "historico":
        pres = _bool_preservacao(nome, p)
        if pres:
            termo, score, metodo, motivo = "preparations", 0.9, "regra", f"coluna verdadeiro/falso de preparação ({pres})"
        elif termo and termo not in PSEUDO:
            comp, veto, mot = dt.compatibilidade(termo, p)
            if veto:
                termo, score, metodo, motivo = veto, 0.88, "valor", f"{motivo}; veto pelos valores: {mot}"
            elif comp > 0:
                score = min(score + 0.05, 0.97 if metodo != "similaridade" else LIMITE_SIMILARIDADE)
                motivo = f"{motivo}; {mot}"
            elif comp < 0:
                score = min(score, 0.5)
                vt, vs, vm = dt.termo_pelos_valores(p)
                if vt and vt != termo:
                    alt = [vt] + alt
                motivo = f"{motivo}; os valores não confirmam: {mot}"
        elif not termo and not alt:
            vt, vs, vm = dt.termo_pelos_valores(p)
            if vt:
                termo, score, metodo, motivo = vt, vs, "valor", vm
            elif p.get("booleano", 0) >= 0.9:
                motivo = "coluna verdadeiro/falso sem termo Darwin Core correspondente"
    if metodo == "similaridade":
        score = min(score, LIMITE_SIMILARIDADE)
    # coordenadas: a mesma coluna com latitude e longitude vira verbatimCoordinates (separada na aplicação)
    if termo in ("verbatimLatitude", "verbatimLongitude", "decimalLatitude", "decimalLongitude") and p.get("par", 0) >= 0.5:
        termo, motivo = "verbatimCoordinates", f"{motivo}; latitude e longitude na mesma célula (serão separadas)"
    # modo hospedeiro-amostra: os termos taxonômicos descrevem o hospedeiro
    if modo == "hospedeiro" and termo in TERMOS_TAXON:
        termo, motivo = f"hospedeiro:{termo}", f"{motivo}; no modo hospedeiro-amostra, o táxon da linha é o hospedeiro"
        alt = [f"hospedeiro:{a}" if a in TERMOS_TAXON else a for a in alt]
    if modo != "hospedeiro" and termo == "parasitas":
        termo, motivo = "associatedTaxa", f"{motivo}; com cada linha sendo um espécime, os parasitos são táxons associados"
    if modo == "hospedeiro" and not termo and not alt and _tem_nomes(vals):
        termo, score, metodo, motivo = "parasitas", 0.65, "valor", "texto com nomes latinos (possíveis parasitos)"
    c.termo, c.score, c.metodo, c.alternativas = termo, round(score, 3), metodo, alt
    c.motivo = motivo.strip("; ")
    c.definicao_pt = definicao(termo) if termo else ""
    c.situacao = "auto" if termo and score >= AUTO else "sugerido" if termo and score >= SUGERIDO else "perguntar"
    return c


def _tem_nomes(vals) -> bool:
    from .parasitas import candidatos_celula
    cheios = [v for v in vals if v is not None and texto_celula(v) and not dt.eh_marcador(v)]
    if not cheios:
        return False
    com = sum(1 for v in cheios if candidatos_celula(v))
    return com / len(cheios) >= 0.2 and dt.perfil(vals).get("binomio", 0) < 0.6


def _resolver_conflitos(cols: list[Coluna]) -> None:
    por: dict[str, list[Coluna]] = {}
    for c in cols:
        if c.termo and c.situacao in ("auto", "sugerido", "confirmado") and c.termo not in TERMOS_MULTIPLOS | PSEUDO \
                and c.termo != "hospedeiro:scientificName":
            por.setdefault(c.termo, []).append(c)
    for t, cs in por.items():
        if len(cs) < 2:
            continue
        cs = sorted(cs, key=lambda c: (c.situacao != "confirmado", -c.score))
        fica = cs[0] if (cs[0].situacao == "confirmado" or cs[0].score > cs[1].score) and cs[1].situacao != "confirmado" else None
        for c in cs:
            if c is fica:
                continue
            if c.situacao == "confirmado":
                continue
            outras = ", ".join(f"'{o.nome}' [{o.indice}]" for o in cs if o is not c)
            c.situacao = "perguntar"
            c.alternativas = list(dict.fromkeys([t] + c.alternativas))
            c.motivo = f"{c.motivo}; conflito: {t} também proposto para {outras}".strip("; ")


def propor(aba: Aba, respostas: dict | None = None, historico: dict | None = None) -> dict:
    """Mapeamento proposto + perguntas pendentes (estrutura serializável em JSON)."""
    r = respostas or {}
    modo = r.get("representa")
    cols = [avaliar_coluna(aba, j, modo, historico) for j in range(len(aba.cabecalho))]
    resp_col = {str(k): v for k, v in (r.get("colunas") or {}).items()}
    erros = []
    for c in cols:
        if str(c.indice) in resp_col:
            t = resp_col[str(c.indice)]
            if t == "ignorar":
                c.termo, c.situacao, c.metodo, c.score = None, "ignorado", "curador", 1.0
            elif t and termo_valido(t):
                c.termo, c.situacao, c.metodo, c.score = t, "confirmado", "curador", 1.0
                c.definicao_pt = definicao(t)
            else:
                erros.append(f"coluna {c.indice} ('{c.nome}'): termo desconhecido {t!r}")
        elif c.situacao == "sugerido" and r.get("aceitar_sugestoes"):
            c.situacao = "confirmado"
        elif c.situacao == "perguntar" and not c.termo and not c.alternativas and r.get("ignorar_sem_termo"):
            c.situacao, c.metodo = "ignorado", "curador"
    _resolver_conflitos(cols)
    perguntas = []
    if modo not in MODOS:
        perguntas.append({"id": "representa", "tipo": "escolha", "texto": "O que cada linha da planilha representa?",
                          "opcoes": MODOS})
    for c in cols:
        if c.situacao in ("perguntar", "sugerido"):
            perguntas.append({"id": f"coluna:{c.indice}", "tipo": "coluna", "coluna": c.nome, "indice": c.indice,
                              "sugestao": c.termo, "score": c.score, "alternativas": c.alternativas,
                              "motivo": c.motivo, "exemplos": c.exemplos,
                              "texto": (f"Confirma '{c.nome}' -> {c.termo}?" if c.situacao == "sugerido"
                                        else f"A que termo Darwin Core corresponde a coluna '{c.nome}'? (ou 'ignorar')")})
    usados = {c.indice: c.termo for c in cols if c.situacao in ("auto", "confirmado") and c.termo}
    # hemisfério padrão: graus-minutos sem hemisfério nem sinal
    coord_cols = [j for j, t in usados.items() if t in ("verbatimLatitude", "verbatimLongitude", "verbatimCoordinates",
                                                         "decimalLatitude", "decimalLongitude")]
    sem_h = sum(1 for l in aba.linhas for j in coord_cols if co.sem_hemisferio(l[j]))
    if sem_h and "hemisferio" not in r:
        perguntas.append({"id": "hemisferio", "tipo": "escolha", "opcoes": {"SW": "Sul e Oeste (todo o Brasil)", "nao": "Não assumir"},
                          "texto": f"{sem_h} coordenadas em graus e minutos não têm hemisfério (S/N, W/E) nem sinal. "
                                   "Posso considerá-las do hemisfério sul e a oeste de Greenwich?"})
    for j, t in usados.items():
        if t == "verbatimCoordinates" and dt.perfil([l[j] for l in aba.linhas]).get("utm", 0) >= 0.5 and "utm" not in r:
            perguntas.append({"id": "utm", "tipo": "texto", "coluna": aba.cabecalho[j], "indice": j,
                              "texto": "A coluna parece ter coordenadas UTM. Informe a zona (ex.: 22J) e o datum "
                                       "(ex.: SIRGAS2000). Elas ficam em verbatimCoordinates; não são convertidas."})
    # país/UF dentro do texto da localidade: só com confirmação
    loc = [j for j, t in usados.items() if t in ("locality", "verbatimLocality", "higherGeography")]
    falta = not {"country", "stateProvince"} <= set(usados.values())
    if loc and falta and "pais_uf_da_localidade" not in r:
        from .normalizar import pais_uf_no_texto
        n_ach = sum(1 for l in aba.linhas if any(pais_uf_no_texto(l[j]) != (None, None) for j in loc))
        if n_ach:
            perguntas.append({"id": "pais_uf_da_localidade", "tipo": "sim_nao",
                              "texto": f"Em {n_ach} linhas o texto da localidade cita um país ou uma UF. Posso usar isso "
                                       "para preencher country/stateProvince quando a coluna própria estiver vazia?"})
    # modo hospedeiro: nomes de parasitos (candidatos) para confirmar
    candidatos = []
    par_cols = [j for j, t in usados.items() if t == "parasitas"]
    if modo == "hospedeiro":
        if par_cols:
            candidatos = extrair_candidatos(aba.linhas, par_cols)
            if "nomes_parasitas" not in r and candidatos:
                perguntas.append({"id": "nomes_parasitas", "tipo": "nomes", "candidatos": candidatos,
                                  "texto": "Estes nomes foram achados nas colunas de parasitos. Confirme cada um, corrija "
                                           "a grafia ou recuse (abreviações e anotações não são nomes)."})
        elif not any(p["id"].startswith("coluna:") and p.get("sugestao") == "parasitas" for p in perguntas):
            perguntas.append({"id": "colunas_parasitas", "tipo": "texto",
                              "texto": "Em que colunas estão os nomes dos parasitos? Responda marcando essas colunas como 'parasitas'."})
    for k, txt in (("instituicao", "Sigla da instituição que guarda o acervo (vem do cadastro, não da planilha)."),
                   ("colecao", "Nome ou sigla da coleção.")):
        if not (r.get(k) or "").strip():
            perguntas.append({"id": k, "tipo": "texto", "texto": txt})
    n_exato = sum(1 for c in cols if c.metodo == "exato")
    n_cols = sum(1 for c in cols if c.situacao != "excluido" and c.n_preenchidos)
    termos_usados = set(usados.values())
    minimo = bool({"catalogNumber", "occurrenceID"} & termos_usados) and bool({"scientificName", "genus"} & termos_usados)
    return {
        "aba": aba.nome, "linha_cabecalho": aba.linha_cabecalho, "n_linhas": aba.n_linhas, "modo": modo,
        "e_dwc": bool(n_cols) and n_exato / n_cols >= 0.8 and minimo, "fracao_termos_exatos": round(n_exato / n_cols, 3) if n_cols else 0,
        "colunas": [asdict(c) for c in cols], "perguntas": perguntas, "candidatos_parasitas": candidatos,
        "erros": erros, "avisos": list(aba.avisos),
    }


def historico_de(mapeamentos_anteriores: list[dict]) -> dict:
    """cabeçalho normalizado -> termo decidido pelo curador (o mais recente vale)."""
    h = {}
    for m in mapeamentos_anteriores:
        for c in m.get("colunas", []):
            if c.get("metodo") in ("curador", "historico") and c.get("termo") and c.get("situacao") in ("confirmado", "auto"):
                h[normaliza(c["nome"])] = c["termo"]
    return h
