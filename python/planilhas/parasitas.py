# arquitetura.md: Entrada por planilha (coleções sem IPT) -> modo hospedeiro-amostra (parasitos)
# Quando cada linha é um hospedeiro (ou uma amostra), o espécime da coleção é o PARASITO. Os nomes dos parasitos
# estão em colunas de texto livre, às vezes vários por célula, misturados com números de lote e anotações.
# Aqui só se extraem CANDIDATOS: o curador confirma cada um (ou corrige, ou recusa) antes de virar ocorrência.
# Células de ausência ("Negativo") ou com negação ("não foram coletados", "descartado") não geram nomes.
from __future__ import annotations

import re
from collections import Counter, defaultdict

from .leitura import texto_celula
from .vocabulario import AUSENCIA, MARCADORES, PARASITO, normaliza

PALAVRAS_COMUNS = {normaliza(x) for x in """
nao sim coletado coletados coletada coletadas triado triada triados negativo negativa positivo positiva amostra amostras
peixe peixes frasco vidro foto fotos sem com para por de da do das dos em no na nos nas mas foram foi ser sao uma um
descartado descartada descartados descartadas superficie corporal branquia branquias narina narinas epiderme pele
gills gill skin nostril nostrils epidermis body surface fins nadadeira nadadeiras olho olhos boca intestino estomago
positive negative sample samples not collected sorted discarded unknown with without from and the of in on
ovo ovos juvenil juvenis adulto adultos larva larvas cisto cistos fragmento fragmentos lamina laminas slide slides
alcool etanol ethanol formalina formalin formol dmso preservado preservada preserved
seq strange hook hooks ver obs observacao enviado enviada enviadas sent lote lotes caixa material
viviparos oviparos viviparo oviparo especie especies species genus genero familia family indeterminado
true false verdadeiro falso alguns algumas algum alguma outro outra outros outras novo nova novos novas semelhante
semelhantes separado separados separada separadas esclerotizado esclerotizada provavel possivel talvez muito muitos
""".split()} | {normaliza(x) for x in PARASITO}

NEGACAO = re.compile(r"\bn[aã]o\s+(foram\s+|foi\s+)?(coletad|triad|encontrad)|\bdescartad|\bnegativ|\bnot\s+(collected|found)|\bdiscarded",
                     re.I)
SUFIXOS = ("us", "um", "a", "ae", "idae", "inae", "oidea", "ea", "is", "es", "ys", "on", "ix", "ex", "ax", "ops",
           "oides", "ella", "ina", "ia", "ides", "odes", "ura", "ma", "ata", "ida", "ini")
_PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]+\.?")
_SEP = re.compile(r"[;,\n/+&|()\[\]]|\s-\s|\s–\s|\s+e\s+|\s+and\s+|\?")


def _latina(w: str) -> bool:
    if w.isupper() and len(w) <= 6:   # sigla (DZPC, MNEO), não nome
        return False
    return bool(re.fullmatch(r"[A-Za-zë]{4,}", w)) and normaliza(w) not in PALAVRAS_COMUNS


def candidatos_celula(v) -> list[str]:
    """Nomes candidatos numa célula: 'Gyrodactylus sp.; Polyclithrum' -> ['Gyrodactylus', 'Polyclithrum']."""
    if v is None or isinstance(v, (bool, int, float)):
        return []
    t = texto_celula(v)
    if not t or normaliza(t) in MARCADORES or normaliza(t) in AUSENCIA or NEGACAO.search(t):
        return []
    out = []
    for seg in _SEP.split(t):
        ws = _PALAVRA.findall(seg)
        i = 0
        while i < len(ws):
            w = ws[i].rstrip(".")
            if _latina(w) and (w[0].isupper() or w.lower().endswith(SUFIXOS)):
                nome = w[0].upper() + w[1:].lower()
                prox = ws[i + 1] if i + 1 < len(ws) else ""
                p = prox.rstrip(".")
                if p and p.islower() and _latina(p) and not nome.lower().endswith(("idae", "inae", "oidea")):
                    nome = f"{nome} {p}"
                    i += 1
                out.append(nome)
            i += 1
    return list(dict.fromkeys(out))


def extrair_candidatos(linhas: list[list], indices: list[int], max_exemplos: int = 3) -> list[dict]:
    """Candidatos de todas as colunas de parasitos, com contagem e exemplos de células."""
    cont: Counter = Counter()
    ex: dict[str, list[str]] = defaultdict(list)
    for l in linhas:
        for j in indices:
            v = l[j] if j < len(l) else None
            for c in candidatos_celula(v):
                cont[c] += 1
                t = texto_celula(v)
                if len(ex[c]) < max_exemplos and t not in ex[c]:
                    ex[c].append(t[:80])
    return [{"nome": n, "n": k, "exemplos": ex[n],
             "possivel_abreviacao": len(n) <= 5 and " " not in n and not n.lower().endswith(SUFIXOS)}
            for n, k in cont.most_common()]


def nomes_da_linha(linha: list, indices: list[int], confirmados: dict[str, str | None]) -> list[str]:
    """Nomes aceitos (já corrigidos pelo curador) de uma linha, sem repetição, na ordem em que aparecem."""
    out = []
    for j in indices:
        for c in candidatos_celula(linha[j] if j < len(linha) else None):
            aceito = confirmados.get(c)
            if aceito and aceito.strip():
                out.append(aceito.strip())
    return list(dict.fromkeys(out))
