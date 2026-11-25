"""Normalisation des adresses et des libellés (fonctions pures, sans accès base)."""

import re
from dataclasses import dataclass, field

# Abréviations rencontrées dans les données, développées pour faciliter le géocodage.
ABBREVIATIONS = {
    "Av.": "Avenue",
    "Bd": "Boulevard",
    "Bd.": "Boulevard",
    "Pl.": "Place",
    "Ctre": "Centre",
    "Chem.": "Chemin",
    "Imp.": "Impasse",
    "All.": "Allée",
}

# Format attendu : [numéro] rue, [code postal] ville. On coupe d'abord au code postal (5 chiffres),
# à défaut à la dernière virgule ; le numéro est ensuite extrait du début de la partie « rue ».
_WITH_POSTCODE = re.compile(r"^(?P<rue>.+?)[,\s]+(?P<cp>\d{5})\s+(?P<ville>.+)$")
_WITH_COMMA = re.compile(r"^(?P<rue>.+),\s*(?P<ville>[^,]+)$")
_NUMBER = re.compile(r"^(?P<numero>\d+(?:\s*-\s*\d+)?\s*(?:bis|ter)?)\s+(?P<rue>.+)$", re.IGNORECASE)

# Anomalies qui rendent le géocodage approximatif (distance à confirmer).
APPROXIMATIVE = {"numero_manquant", "code_postal_manquant", "numero_suspect", "nom_rue_suspect"}


@dataclass
class Address:
    normalisee: str
    anomalies: list[str] = field(default_factory=list)

    @property
    def approximative(self) -> bool:
        return any(a in APPROXIMATIVE for a in self.anomalies)


def _expand(text: str) -> str:
    return " ".join(ABBREVIATIONS.get(token, token) for token in text.split())


def _numero_suspect(numero: str) -> bool:
    """Un intervalle « 199-97 » dont la seconde borne est inférieure à la première est ambigu."""
    parts = re.findall(r"\d+", numero)
    return len(parts) == 2 and int(parts[1]) < int(parts[0])


def normalize_address(raw: str) -> Address:
    """Met l'adresse au format « n° rue, CP ville » et liste les anomalies détectées."""
    text = re.sub(r"\s+", " ", (raw or "").strip())
    match = _WITH_POSTCODE.match(text) or _WITH_COMMA.match(text)
    if not match:
        return Address(normalisee=text, anomalies=["format_non_reconnu"])

    cp = match.groupdict().get("cp")
    ville = match["ville"].strip()
    street_part = match["rue"].strip()
    number_match = _NUMBER.match(street_part)
    numero = number_match["numero"].strip() if number_match else ""
    rue = _expand(number_match["rue"] if number_match else street_part)
    anomalies: list[str] = []

    if not numero:
        anomalies.append("numero_manquant")
    elif _numero_suspect(numero):
        anomalies.append("numero_suspect")
        numero = ""  # on géocode au niveau de la rue plutôt que sur un numéro douteux
    if not cp:
        anomalies.append("code_postal_manquant")
    if "," not in text:
        anomalies.append("virgule_absente")
    if re.search(r"\s\w$", rue):  # nom de rue tronqué, par exemple « Rue du N »
        anomalies.append("nom_rue_suspect")

    street = f"{numero} {rue}".strip()
    locality = f"{cp} {ville}" if cp else ville
    return Address(normalisee=f"{street}, {locality}", anomalies=anomalies)