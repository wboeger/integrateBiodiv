# arquitetura.md: Entrada por planilha (coleções sem IPT) -> leitor tolerante de coordenadas
# Aceita graus decimais (ponto ou vírgula), graus-minutos(-segundos) com °, º, ˚ ou a letra "o" como símbolo de grau,
# ' ´ ’ ′ para minutos, " '' ″ para segundos, minutos decimais com vírgula, hemisfério N/S/E/W/O/L antes ou depois
# e sinal negativo. Graus-minutos sem hemisfério nem sinal são ambíguos: só são lidos se o curador disser o
# hemisfério padrão (pergunta "hemisferio"). UTM não é convertido (o curador informa zona e datum; fica em verbatim).
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Componente:
    valor: float
    eixo: str | None        # 'lat', 'lon' ou None (sem hemisfério)
    dms: bool               # tinha graus/minutos (não era decimal puro)
    com_sinal: bool         # hemisfério ou sinal explícito


def _preparar(s: str) -> str:
    s = str(s).replace(" ", " ").replace("\t", " ").strip()
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)                         # vírgula decimal
    s = re.sub(r"(?<=\d)\s*[°º˚]", "°", s)
    s = re.sub(r"(?<=\d)\s*o(?![a-zA-Z])", "°", s)                # 25o 50' -> 25° 50'
    s = re.sub(r"(?<=\d)\s*(''|\"|″|”|“|´´|’’|‘‘)", '"', s)       # segundos antes dos minutos ('' antes de ')
    s = re.sub(r"(?<=\d)\s*['´’′‘`]", "'", s)
    if "°" in s:  # hemisfério em minúscula só quando há graus (evita ler "e" de "rio 2 e 3" como leste)
        s = re.sub(r"(?<=[\d'\"°\s])([nsewol])(?![a-zA-Z])", lambda m: m.group(1).upper(), s)
    return s


_COMP = re.compile(
    r"""(?<![A-Za-z0-9.])(?P<h0>[NSEWOL])?\s*(?P<sinal>[-+])?\s*
        (?P<g>\d{1,3}(?:\.\d+)?)\s*
        (?:(?P<grau>°)\s*(?:(?P<m>\d{1,2}(?:\.\d+)?)\s*'?\s*(?:(?P<s>\d{1,2}(?:\.\d+)?)\s*"?)?)?)?
        \s*(?P<h>[NSEWOL])?(?![A-Za-z])""", re.X)

_HEMI = {"N": ("lat", 1), "S": ("lat", -1), "E": ("lon", 1), "L": ("lon", 1), "W": ("lon", -1), "O": ("lon", -1)}


def componentes(texto) -> list[Componente]:
    s = _preparar(texto)
    out = []
    for m in _COMP.finditer(s):
        h = (m.group("h") or m.group("h0") or "").upper()
        g = float(m.group("g"))
        mi = float(m.group("m")) if m.group("m") else 0.0
        se = float(m.group("s")) if m.group("s") else 0.0
        dms = bool(m.group("grau"))
        if not dms and "." not in m.group("g") and not h and not m.group("sinal"):
            continue  # número inteiro solto (ex.: "Rio Passa 7") não é coordenada
        if mi >= 60 or se >= 60:
            continue
        v = g + mi / 60 + se / 3600
        eixo, sinal = _HEMI.get(h, (None, 1))
        if m.group("sinal") == "-":
            sinal = -1
        out.append(Componente(round(sinal * v, 6), eixo, dms, bool(h) or bool(m.group("sinal"))))
    return out


def _aplica_padrao(c: Componente, eixo: str, hemisferio_padrao: str | None) -> float | None:
    if c.dms and not c.com_sinal:
        if not hemisferio_padrao:
            return None
        neg = (eixo == "lat" and "S" in hemisferio_padrao) or (eixo == "lon" and ("W" in hemisferio_padrao or "O" in hemisferio_padrao))
        return -abs(c.valor) if neg else abs(c.valor)
    return c.valor


def ler_componente(texto, eixo: str, hemisferio_padrao: str | None = None) -> float | None:
    """Latitude (eixo='lat') ou longitude ('lon') de uma célula; None se não der para ler com segurança."""
    if texto is None:
        return None
    if isinstance(texto, (int, float)) and not isinstance(texto, bool):
        v = float(texto)
    else:
        cs = [c for c in componentes(texto) if c.eixo in (None, eixo)]
        if len(cs) != 1:
            return None
        v = _aplica_padrao(cs[0], eixo, hemisferio_padrao)
        if v is None:
            return None
    lim = 90 if eixo == "lat" else 180
    return v if abs(v) <= lim else None


def ler_par(texto, hemisferio_padrao: str | None = None) -> tuple[float, float] | None:
    """(lat, lon) de uma célula com as duas coordenadas."""
    if texto is None:
        return None
    cs = componentes(texto)
    lat = [c for c in cs if c.eixo == "lat"]
    lon = [c for c in cs if c.eixo == "lon"]
    if len(lat) == 1 and len(lon) == 1:
        a, b = lat[0].valor, lon[0].valor
    elif len(cs) == 2 and all(c.eixo is None for c in cs):
        a = _aplica_padrao(cs[0], "lat", hemisferio_padrao)
        b = _aplica_padrao(cs[1], "lon", hemisferio_padrao)
        if a is None or b is None:
            return None
    else:
        return None
    return (a, b) if abs(a) <= 90 and abs(b) <= 180 else None


def sem_hemisferio(texto) -> bool:
    """Graus-minutos sem hemisfério nem sinal (precisa do hemisfério padrão)."""
    cs = componentes(texto) if texto is not None and not isinstance(texto, (int, float)) else []
    return bool(cs) and any(c.dms and not c.com_sinal for c in cs)


_UTM = re.compile(r"^\s*(\d{1,2}\s*[C-HJ-NP-X])?\s*[EN]?\s*\d{6}(\.\d+)?\s*(m\s*)?[EN]?[\s,;/]+[EN]?\s*\d{7}(\.\d+)?\s*(m\s*)?[NS]?\s*$", re.I)


def parece_utm(texto) -> bool:
    return isinstance(texto, str) and bool(_UTM.match(texto))
