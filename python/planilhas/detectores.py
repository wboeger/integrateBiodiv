# arquitetura.md: Entrada por planilha (coleções sem IPT) -> detectores de valor
# Cada detector diz que fração dos valores preenchidos (sem marcadores de vazio) tem a forma esperada. O perfil de
# uma coluna sustenta ou veta o palpite feito pelo cabeçalho (ex.: "Espécie" com binômios completos é scientificName).
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from . import coordenadas as co
from .leitura import texto_celula
from .vocabulario import AUSENCIA, FALSO, MARCADORES, PAISES, TIPOS, UF_POR_NOME, UFS, VERDADEIRO, normaliza

BINOMIO = re.compile(r"^[A-Z][a-zë]+(\s+\([A-Z][a-z]+\))?\s+(cf\.?\s*|aff\.?\s*)?([a-zë-]{2,}|sp\.?|spp\.?|sp\.\s*n\.?)(\s+[a-zë-]{3,})?(\s.*)?$")
GENERO = re.compile(r"^[A-Z][a-zë]{2,}$")
EPITETO = re.compile(r"^(cf\.?\s*|aff\.?\s*)?[a-zë-]{3,}$")
AUTORIA = re.compile(r"^\(?[A-ZÀ-Ý][^\d()]*?,?\s*\d{4}[a-z]?\)?$")
NOME_AUTOR = re.compile(r"^\(?[A-ZÀ-Ý][A-Za-zÀ-ÿ'.\- ]+(\s*(&|e|and|et)\s*[A-ZÀ-Ý][A-Za-zÀ-ÿ'.\- ]+)*\)?$")


def eh_marcador(v) -> bool:
    return normaliza(texto_celula(v)) in MARCADORES


def eh_ausencia(v) -> bool:
    return normaliza(texto_celula(v)) in AUSENCIA


def booleano(v) -> bool | None:
    if isinstance(v, bool):
        return v
    t = normaliza(texto_celula(v))
    return True if t in VERDADEIRO else False if t in FALSO else None


# --------------------------------------------------------------------------- datas
SERIAL_MIN, SERIAL_MAX = 1, 73050   # 1900-01-01 a 2099-12-31 no calendário do Excel


def serial_excel(n: float) -> date:
    return (datetime(1899, 12, 30) + timedelta(days=float(n))).date()


_DMY = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})$")
_MY = re.compile(r"^(\d{1,2})[/.\-](\d{4})$")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?(?:[ T].*)?$")
_ANO = re.compile(r"^(1[6-9]\d\d|20\d\d)$")


def ler_data(v, ordem: str = "dmy", aceita_serial: bool = False) -> tuple[str | None, int | None, str | None]:
    """(eventDate ISO, ano, aviso). ordem 'dmy' (padrão brasileiro) ou 'mdy'. Datas impossíveis voltam None."""
    if v is None or isinstance(v, bool):
        return None, None, None
    if isinstance(v, datetime):
        return v.date().isoformat(), v.year, None
    if isinstance(v, date):
        return v.isoformat(), v.year, None
    if isinstance(v, (int, float)):
        if float(v).is_integer() and _ANO.match(str(int(v))):
            return str(int(v)), int(v), None
        if aceita_serial and SERIAL_MIN <= v <= SERIAL_MAX:
            d = serial_excel(v)
            return d.isoformat(), d.year, "número de série do Excel convertido em data"
        return None, None, None
    s = texto_celula(v)
    if m := _ISO.match(s):
        a, me, d = int(m[1]), int(m[2]), int(m[3]) if m[3] else None
        try:
            date(a, me, d or 1)
        except ValueError:
            return None, None, None
        return (f"{a:04d}-{me:02d}" + (f"-{d:02d}" if d else "")), a, None
    if m := _DMY.match(s):
        x, y, a = int(m[1]), int(m[2]), m[3]
        d, me = (x, y) if ordem == "dmy" else (y, x)
        aviso = None
        if len(a) == 2:
            a4 = 2000 + int(a) if int(a) <= (date.today().year % 100) else 1900 + int(a)
            aviso = f"ano com dois dígitos ({a} -> {a4})"
            a = a4
        a = int(a)
        try:
            date(a, me, d)
        except ValueError:
            return None, None, None
        if x <= 12 and y <= 12 and x != y:
            aviso = "; ".join(filter(None, [aviso, "dia e mês ambíguos"]))
        return f"{a:04d}-{me:02d}-{d:02d}", a, aviso
    if m := _MY.match(s):
        me, a = int(m[1]), int(m[2])
        if 1 <= me <= 12:
            return f"{a:04d}-{me:02d}", a, None
        return None, None, None
    if _ANO.match(s):
        return s, int(s), None
    return None, None, None


def ordem_datas(valores) -> tuple[str, bool]:
    """Ordem dia/mês da coluna: 'dmy' se algum primeiro número > 12, 'mdy' se algum segundo > 12.
    Devolve (ordem, inconsistente). Sem evidência, fica 'dmy' (padrão brasileiro) e as datas são marcadas ambíguas."""
    pri = seg = False
    for v in valores:
        if isinstance(v, str) and (m := _DMY.match(v.strip())):
            pri |= int(m[1]) > 12
            seg |= int(m[2]) > 12
    if pri and seg:
        return "dmy", True
    return ("mdy" if seg else "dmy"), False


# --------------------------------------------------------------------------- perfil
def _frac(valores, f) -> float:
    return sum(1 for v in valores if f(v)) / len(valores) if valores else 0.0


def perfil(valores: list) -> dict[str, float]:
    """Frações de cada forma entre os valores preenchidos (sem marcadores nem ausências)."""
    vs = [v for v in valores if v is not None and not eh_marcador(v) and not eh_ausencia(v)]
    txt = [texto_celula(v) for v in vs]
    n = len(vs)
    if not n:
        return {"n": 0}
    nums = [v for v in vs if isinstance(v, (int, float)) and not isinstance(v, bool)]
    inteiros = [t for t in txt if re.fullmatch(r"\d+", t)]
    p = {
        "n": n,
        "unicos": len(set(txt)) / n,
        "booleano": _frac(vs, lambda v: booleano(v) is not None),
        "data": _frac(vs, lambda v: isinstance(v, (date, datetime)) or ler_data(v)[0] is not None and not _ANO.match(texto_celula(v))),
        "ano": _frac(txt, lambda t: bool(_ANO.match(t))),
        "inteiro": len(inteiros) / n,
        "numero": len(nums) / n,
        "lat": _frac(vs, lambda v: co.ler_componente(v, "lat", "SW") is not None and not _ANO.match(texto_celula(v))),
        "lon": _frac(vs, lambda v: co.ler_componente(v, "lon", "SW") is not None and not _ANO.match(texto_celula(v))),
        "lat_hemi": _frac(txt, lambda t: any(c.eixo == "lat" for c in co.componentes(t))),
        "lon_hemi": _frac(txt, lambda t: any(c.eixo == "lon" for c in co.componentes(t))),
        "par": _frac(vs, lambda v: co.ler_par(v, "SW") is not None),
        "utm": _frac(txt, co.parece_utm),
        "uf": _frac(txt, lambda t: t.upper() in UFS or normaliza(t) in UF_POR_NOME),
        "pais": _frac(txt, lambda t: normaliza(t) in PAISES),
        "binomio": _frac(txt, lambda t: bool(BINOMIO.match(t))),
        "genero": _frac(txt, lambda t: bool(GENERO.match(t))),
        "epiteto": _frac(txt, lambda t: bool(EPITETO.match(t))),
        "autoria": _frac(txt, lambda t: bool(AUTORIA.match(t))),
        "nome_autor": _frac(txt, lambda t: bool(NOME_AUTOR.match(t)) and not GENERO.match(t) and not BINOMIO.match(t)),
        "tipo": _frac(txt, lambda t: any(w in TIPOS for w in normaliza(t).split())),
        "texto_longo": _frac(txt, lambda t: len(t) > 30),
    }
    return p


# termo -> (chave do perfil que o sustenta, fração mínima)
SUSTENTA = {
    "decimalLatitude": ("lat", 0.8), "decimalLongitude": ("lon", 0.8), "verbatimLatitude": ("lat", 0.6),
    "verbatimLongitude": ("lon", 0.6), "verbatimCoordinates": ("par", 0.5), "eventDate": ("data", 0.6),
    "year": ("ano", 0.8), "stateProvince": ("uf", 0.8), "country": ("pais", 0.8), "countryCode": ("pais", 0.5),
    "scientificName": ("binomio", 0.6), "genus": ("genero", 0.8), "specificEpithet": ("epiteto", 0.8),
    "scientificNameAuthorship": ("autoria", 0.6), "namePublishedInYear": ("ano", 0.8), "typeStatus": ("tipo", 0.5),
    "catalogNumber": ("unicos", 0.9), "individualCount": ("inteiro", 0.8), "dateIdentified": ("data", 0.6),
    "family": ("genero", 0.8), "order": ("genero", 0.8), "class": ("genero", 0.8), "phylum": ("genero", 0.8),
}
# termo -> chaves de perfil que, altas, contradizem o termo
CONTRADIZ = {
    "eventDate": ("texto_longo", "binomio"), "decimalLatitude": ("binomio",), "decimalLongitude": ("binomio",),
    "verbatimLatitude": ("binomio",), "verbatimLongitude": ("binomio",),
    "scientificName": ("data", "lat", "booleano", "nome_autor"), "genus": ("data", "booleano"), "year": ("texto_longo",),
}


def compatibilidade(termo: str, p: dict) -> tuple[int, str | None, str]:
    """(+1 sustenta, 0 neutro, -1 contradiz; termo substituto (veto); motivo)."""
    base = termo.split(":", 1)[-1]
    if not p.get("n"):
        return 0, None, ""
    # veto: epíteto/gênero que na verdade traz o binômio completo
    if base in ("specificEpithet", "genus") and p["binomio"] >= 0.6:
        alvo = "hospedeiro:scientificName" if termo.startswith("hospedeiro:") else "scientificName"
        return 0, alvo, f"{p['binomio']:.0%} dos valores são nomes completos (Gênero epíteto)"
    if base == "scientificNameAuthorship" and p["autoria"] < 0.3 and p["nome_autor"] >= 0.6:
        return 0, None, "só o nome do autor (o ano pode estar em outra coluna)"
    if base == "scientificName" and p["binomio"] < 0.2 and p["nome_autor"] >= 0.5:
        return -1, None, "os valores parecem nomes de pessoas ou siglas, não nomes científicos"
    for k in CONTRADIZ.get(base, ()):
        if p.get(k, 0) >= 0.5:
            return -1, None, f"{p[k]:.0%} dos valores têm a forma '{k}'"
    if base in SUSTENTA:
        k, lim = SUSTENTA[base]
        if p.get(k, 0) >= lim:
            return 1, None, f"{p[k]:.0%} dos valores confirmam"
        if base in ("decimalLatitude", "decimalLongitude", "verbatimLatitude", "verbatimLongitude", "eventDate", "year",
                    "stateProvince", "verbatimCoordinates") and p.get(k, 0) < 0.2:
            return -1, None, f"só {p.get(k, 0):.0%} dos valores têm a forma esperada"
    return 0, None, ""


def termo_pelos_valores(p: dict, cabecalho_norm: str = "") -> tuple[str | None, float, str]:
    """Palpite só pelos valores (no máximo 0,85: nunca aceito sem confirmação)."""
    if not p.get("n"):
        return None, 0.0, ""
    regras = [
        ("par", 0.7, "verbatimCoordinates", 0.85, "coordenadas (latitude e longitude na mesma célula)"),
        ("utm", 0.7, "verbatimCoordinates", 0.6, "coordenadas UTM"),
        ("uf", 0.9, "stateProvince", 0.8, "siglas ou nomes de UF"),
        ("pais", 0.9, "country", 0.8, "nomes de países"),
        ("binomio", 0.7, "scientificName", 0.8, "nomes científicos completos"),
        ("autoria", 0.7, "scientificNameAuthorship", 0.75, "autoria (Autor, ano)"),
        ("tipo", 0.6, "typeStatus", 0.75, "categorias de tipo nomenclatural"),
        ("lat_hemi", 0.7, "verbatimLatitude", 0.8, "latitudes com hemisfério"),
        ("lon_hemi", 0.7, "verbatimLongitude", 0.8, "longitudes com hemisfério"),
    ]
    for k, lim, termo, sc, motivo in regras:
        if p.get(k, 0) >= lim:
            return termo, sc, f"{p[k]:.0%} dos valores são {motivo}"
    if p.get("data", 0) >= 0.8 and p.get("ano", 0) < 0.5:
        return "eventDate", 0.7, f"{p['data']:.0%} dos valores são datas"
    if p.get("inteiro", 0) >= 0.95 and p.get("unicos", 0) >= 0.98 and p["n"] >= 10:
        return "catalogNumber", 0.65, "números inteiros sem repetição (possível número de tombo)"
    return None, 0.0, ""
