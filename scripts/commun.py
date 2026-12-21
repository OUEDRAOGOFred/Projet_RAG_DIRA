"""Constantes et règles communes aux outils de la bibliothèque."""

import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = {
    "01": "01_Comptabilite_Audit",
    "02": "02_Fiscalite",
    "03": "03_Gestion_Actifs_Marches_Financiers",
    "04": "04_Gestion_Risques_Financiers",
    "05": "05_Structuration_Produits_Financiers",
    "06": "06_Banque_Institutions_Financieres",
    "07": "07_Assurance_Actuariat",
    "08": "08_Droit_Affaires",
    "09": "09_Finances_Publiques",
    "10": "10_Conformite_Financiere",
    "11": "11_Textes_Transversaux",
}
LABELS = {
    "01": "Comptabilité et audit",
    "02": "Fiscalité",
    "03": "Gestion d’actifs et marchés financiers",
    "04": "Gestion des risques financiers",
    "05": "Structuration des produits financiers",
    "06": "Banque et institutions financières",
    "07": "Assurance et actuariat",
    "08": "Droit des affaires",
    "09": "Finances publiques",
    "10": "Conformité financière",
    "11": "Textes transversaux",
}
THEMES = {
    "01": r"comptab|audit|controleurs? legaux|ohada.*financiere|syscohada|sycebnl|commissair.*comptes|etats financiers|information financiere|syndic.*compt",
    "02": r"fiscal|imp[ôo]ts?|imposition|plus.value|taxes?|tva|prelevement|accise",
    "03": r"marche[s]? financier|marche[s]? monetaire|cotation|bourse|titres? publics?|depositaire|titrisation|organismes? de placement|opcvm|fcp|sicav|gestion de portefeuille|negociation|depositaire|tenue de compte|carnet d.ordres",
    "04": r"prudentiel|fonds propres|risques?|liquidite|stress test|solvabilite|controle interne|gouvernance|supervision",
    "05": r"titrisation|derives?|emission.*obligat|appel public|couverture|islamiqu|sukuk|obligations|bons du (tresor|gouvernement)",
    "06": r"banca(ir|ri)|banqu|credit|microfinance|systemes? financiers? decentralise|paiement|monnaie electronique|fintech|changes?|relations financieres exter|cambiste|intermediaires? agrees",
    "07": r"assurance|actuari|provisions? (technique|mathematique)|cima|mortalite|reassur|actifs des assureurs|assur[ée]",
    "08": r"acte uniforme|societes commerciales|droit des affaires|droit commercial|suretes?|procedures collectives|arbitrage|mediation|recouvrement|code des investissements|contrats? commerciaux",
    "09": r"finances publiques|lois? (de|des) finances|budget|budg[eé]taire|dette publique|marches? publics?|tresor|tresorerie publique|partenariat public|comptabilite publique|commande publique|patrimoine de l.etat|compte[s]? (de l.etat|publics?)",
    "10": r"blanchiment|terrorisme|proliferation|vigilance|avoir[s]? gel[eé]|gel des avoirs|lbc.?ft|beneficiaires? effectifs?|kyc|sanctions? financieres",
    "11": r"constitution|journal officiel|code (civil|p[eé]nal)|promulgation",
}
LEGAL = re.compile(r"\b(loi|lois|decret|arrete|ordonnance|reglement|directive|instruction|circulaire|decision|code|convention|acte uniforme|annexe|cadre juridique|dispositif|note de service|guide|norme|doctrine|legal|legislation|reglementation|textes?|avis)\b")
NAV = re.compile(r"(?:[?&](?:page|paged|pagination|offset|p)=[0-9]+|/(?:page|pagination)/[0-9]+)")
EXCLUDED = re.compile(r"(?i)(?:/(?:wp-admin|wp-login|admin|user/login|connexion|login|logout|register|cart|checkout|donate)(?:/|[?#.]|$)|\bmailto:|\btel:)")
FORMAT_SUFFIXES = {"pdf", "docx", "doc", "xlsx", "xls", "ods", "odt", "csv"}

UMOA = ("Bénin", "Burkina Faso", "Côte d’Ivoire", "Guinée-Bissau", "Mali", "Niger", "Sénégal", "Togo")
OHADA = ("Bénin", "Burkina Faso", "Cameroun", "Centrafrique", "Comores", "Congo", "Côte d’Ivoire", "Gabon", "Guinée", "Guinée-Bissau", "Guinée équatoriale", "Mali", "Niger", "République démocratique du Congo", "Sénégal", "Tchad", "Togo")
CIMA = ("Bénin", "Burkina Faso", "Cameroun", "Centrafrique", "Congo", "Côte d’Ivoire", "Gabon", "Guinée-Bissau", "Guinée équatoriale", "Mali", "Niger", "Sénégal", "Tchad", "Togo")
STATUSES = {"en_vigueur", "modifie", "abroge", "partiellement_abroge", "non_encore_en_vigueur", "non_verifie"}
GENERIC_LINK = re.compile(r"^(?:telecharger|download|lire|lire la suite|lire le document|voir|details?|consulter|cliquer ici|en savoir plus|afficher|ouvrir|pdf|document|icone)(?:\b.{0,17})?$")


def now():
    return datetime.now(ZoneInfo("Africa/Casablanca")).isoformat(timespec="seconds")


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", str(text).lower()) if not unicodedata.combining(c))


def clean(text):
    return " ".join(str(text or "").split())


def slug(value, length=120):
    return re.sub(r"[^A-Za-z0-9]+", "_", fold(value)).strip("_")[:length]


def text_title(value):
    value = clean(value)
    return value if value and not GENERIC_LINK.fullmatch(fold(value)) else ""


def source_title(url):
    name = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    suffix = Path(name).suffix.lower().lstrip(".")
    if suffix in FORMAT_SUFFIXES:
        name = name[: -(len(suffix) + 1)]
    return clean(re.sub(r"[_-]+", " ", name))


def domain_matches(label):
    label = fold(label)
    return [code for code, pattern in THEMES.items() if re.search(pattern, label)]


def classify(label, default):
    matches = domain_matches(label)
    if default in matches or not matches:
        return default, [code for code in matches if code != default]
    preferred = ("10", "07", "02", "01", "05", "04", "03", "06", "09", "08", "11")
    primary = next(code for code in preferred if code in matches)
    return primary, [code for code in matches if code != primary]
