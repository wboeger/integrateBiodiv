# arquitetura.md: Entrada por planilha (coleções sem IPT)
# Vocabulário: termos do Darwin Core (lista oficial da TDWG, versão em dados/termos_dwc.csv), sinônimos de
# cabeçalho (dados/sinonimos.csv), cabeçalhos de metadados de digitação que são sempre ignorados, marcadores de
# valor vazio e palavras de ausência.
from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

DADOS = Path(__file__).resolve().parent / "dados"


def normaliza(txt) -> str:
    """'Número de Tombo (MZUSP)' -> 'numero de tombo mzusp'. Sem acentos, minúsculas, só letras e números."""
    if txt is None:
        return ""
    t = unicodedata.normalize("NFKD", str(txt))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"([a-z])([A-Z])", r"\1 \2", t)      # catalogNumber -> catalog Number
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


@lru_cache(maxsize=1)
def termos() -> dict[str, dict]:
    """termo -> {classe, definicao_pt, definicao_en, iri, versao}"""
    with open(DADOS / "termos_dwc.csv", newline="", encoding="utf-8") as f:
        return {r["termo"]: r for r in csv.DictReader(f)}


@lru_cache(maxsize=1)
def termos_normalizados() -> dict[str, str]:
    """forma normalizada -> termo. Aceita 'catalognumber' e 'catalog number'."""
    out = {}
    for t in termos():
        out[normaliza(t)] = t
        out[normaliza(t).replace(" ", "")] = t
    return out


@lru_cache(maxsize=1)
def sinonimos() -> dict[str, set[str]]:
    """sinônimo normalizado -> termos (mais de um termo = empate, vira pergunta)."""
    out: dict[str, set[str]] = {}
    with open(DADOS / "sinonimos.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = r["termo_dwc"].strip()
            if t not in termos():
                raise ValueError(f"sinonimos.csv: termo desconhecido {t!r}")
            out.setdefault(normaliza(r["sinonimo"]), set()).add(t)
    return out


def definicao(termo: str, lingua: str = "pt") -> str:
    base = termo.split(":", 1)[-1]
    if termo.startswith("hospedeiro:"):
        d = termos().get(base, {}).get(f"definicao_{lingua}", "")
        return ("Hospedeiro (vai para associatedTaxa como contexto): " if lingua == "pt" else "Host (goes to associatedTaxa): ") + d
    if termo == "parasitas":
        return ("Nomes de parasitos em texto livre; cada nome confirmado vira um registro (ocorrência)." if lingua == "pt"
                else "Free-text parasite names; each confirmed name becomes an occurrence.")
    return termos().get(base, {}).get(f"definicao_{lingua}", "")


# Metadados de digitação (formulários on-line, controle interno): nunca são dados do espécime
EXCLUIDOS = {normaliza(x) for x in [
    "Timestamp", "Carimbo de data/hora", "Carimbo de data e hora", "Data/hora de envio", "Data de envio",
    "Submission time", "Submitted at", "Submission date", "Start time", "Completion time", "Hora de início",
    "Hora de conclusão", "Email", "E-mail", "Endereço de e-mail", "Email address", "Nome do respondente",
    "Respondent", "ID da resposta", "Response ID", "Pergunta sem título", "Untitled question",
]}

# Valores que significam "vazio" (sem informação). Comparados já normalizados.
MARCADORES = {normaliza(x) for x in [
    "-", "--", "---", "?", "??", "Não coletado", "Nao coletado", "Não triado", "Nao triado", "Peixe no frasco",
    "Peixe no vidro", "Foto", "sp", "sp.", "spp", "spp.", "nd", "n.d.", "s/i", "s.i.", "sem informação", "sem info",
    "não informado", "nao informado", "não identificado", "nao identificado", "indeterminado", "indet", "indet.",
    "NA", "N/A", "none", "null", "nan", "sem dados", "desconhecido", "unknown", "not collected", "not sorted",
    "Não catalogado", "Nao catalogado", "Descartado",
]} | {""}

# Ausência: o material foi examinado e não havia o organismo. Nunca vira ocorrência.
AUSENCIA = {normaliza(x) for x in ["Negativo", "Negativa", "neg", "neg.", "ausente", "absent", "negative", "none found"]}

# Palavras de cabeçalho que indicam o hospedeiro (o organismo de onde veio o espécime)
HOSPEDEIRO = {"host", "hosts", "hospedeiro", "hospedeira", "hospedeiros", "hosp"}
# Palavras de cabeçalho de colunas de parasitos
PARASITO = {"parasito", "parasitos", "parasita", "parasitas", "parasite", "parasites", "helminto", "helmintos",
            "monogenoide", "monogenoides", "ectoparasito", "ectoparasitos", "endoparasito", "endoparasitos"}
# Conservantes/preparações (colunas booleanas -> preparations)
PRESERVACAO = {
    "alcool": "álcool", "etanol": "etanol", "ethanol": "etanol", "alcohol": "álcool", "formalina": "formalina",
    "formol": "formalina", "formalin": "formalina", "dmso": "DMSO", "lamina": "lâmina", "laminas": "lâmina",
    "slide": "lâmina", "slides": "lâmina", "seco": "seco", "dry": "seco", "congelado": "congelado", "frozen": "congelado",
    "glicerina": "glicerina", "glycerin": "glicerina", "rnalater": "RNAlater",
}

# Termos taxonômicos: no modo hospedeiro-amostra, vão para o hospedeiro (associatedTaxa)
TERMOS_TAXON = {"scientificName", "genus", "specificEpithet", "infraspecificEpithet", "subgenus", "family", "subfamily",
                "superfamily", "tribe", "order", "class", "phylum", "kingdom", "scientificNameAuthorship",
                "namePublishedInYear", "vernacularName", "taxonRank", "identificationQualifier", "higherClassification"}
# Termos que podem receber mais de uma coluna (os valores são juntados)
TERMOS_MULTIPLOS = {"preparations", "occurrenceRemarks", "associatedTaxa", "otherCatalogNumbers", "associatedMedia",
                    "dynamicProperties", "associatedReferences", "associatedSequences"}

UFS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}
UF_POR_NOME = {normaliza(v): k for k, v in UFS.items()}

# País -> código ISO 3166-1 (nomes comuns em português, inglês e espanhol; lista geral, não exaustiva)
PAISES = {normaliza(k): v for k, v in {
    "Brasil": "BR", "Brazil": "BR", "Argentina": "AR", "Uruguai": "UY", "Uruguay": "UY", "Paraguai": "PY",
    "Paraguay": "PY", "Bolívia": "BO", "Bolivia": "BO", "Peru": "PE", "Perú": "PE", "Equador": "EC", "Ecuador": "EC",
    "Colômbia": "CO", "Colombia": "CO", "Venezuela": "VE", "Guiana": "GY", "Guyana": "GY", "Suriname": "SR",
    "Guiana Francesa": "GF", "French Guiana": "GF", "Chile": "CL", "México": "MX", "Mexico": "MX",
    "Estados Unidos": "US", "EUA": "US", "USA": "US", "United States": "US", "Canadá": "CA", "Canada": "CA",
    "Reino Unido": "GB", "UK": "GB", "United Kingdom": "GB", "Inglaterra": "GB", "England": "GB",
    "Portugal": "PT", "Espanha": "ES", "Spain": "ES", "França": "FR", "France": "FR", "Alemanha": "DE",
    "Germany": "DE", "Itália": "IT", "Italy": "IT", "Noruega": "NO", "Norway": "NO", "Suécia": "SE",
    "Sweden": "SE", "Rússia": "RU", "Russia": "RU", "China": "CN", "Japão": "JP", "Japan": "JP", "Índia": "IN",
    "India": "IN", "Austrália": "AU", "Australia": "AU", "Nova Zelândia": "NZ", "New Zealand": "NZ",
    "África do Sul": "ZA", "South Africa": "ZA", "Angola": "AO", "Moçambique": "MZ", "Mozambique": "MZ",
    "Panamá": "PA", "Panama": "PA", "Costa Rica": "CR", "Cuba": "CU",
}.items()}

TIPOS = {normaliza(x) for x in [
    "holótipo", "holotipo", "holotype", "parátipo", "paratipo", "paratype", "síntipo", "sintipo", "syntype",
    "lectótipo", "lectotipo", "lectotype", "paralectótipo", "paralectotype", "neótipo", "neotipo", "neotype",
    "alótipo", "alotipo", "allotype", "tipo", "type", "topótipo", "topotype", "hapantótipo", "hapantotype",
]}

VERDADEIRO = {"true", "verdadeiro", "sim", "s", "yes", "y", "1", "x"}
FALSO = {"false", "falso", "nao", "n", "no", "0"}
