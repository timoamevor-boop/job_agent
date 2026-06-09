"""
config.py — Profil candidat + critères de recherche
Modifiez cette section selon vos préférences.
"""

from dataclasses import dataclass, field
from typing import Optional


# ─────────────────────────────────────────────
#  PROFIL CANDIDAT
# ─────────────────────────────────────────────
CANDIDATE_PROFILE = {
    "name": "Timothé AMEVOR KUMA",
    "email": "timoamevor@gmail.com",
    "phone": "07 82 50 45 13",
    "address": "39 Bd Arago, Paris 13",
    "linkedin": "linkedin.com/in/timothe-amevor",
    "target_title": "Assistant Comptable en Alternance",
    "formation": "BTS Comptabilité et Gestion – 2e année (MBS ÉDUCATION, Paris)",
    "rythme": "2 jours formation / 3 jours entreprise",
    "disponibilite": "Septembre 2026",
    "experiences": [
        {
            "titre": "Stagiaire gestion administrative et comptable",
            "entreprise": "iad Group",
            "periode": "03/2026 – 05/2026",
            "missions": [
                "Saisie comptable et imputation des écritures",
                "Gestion des factures fournisseurs",
                "Rapprochements bancaires",
                "Analyse des soldes syndic de copropriété",
                "Logiciels : ICS, RIVAGE, Altaix, Excel",
            ],
        },
        {
            "titre": "Assistant Comptable (Stage)",
            "entreprise": "Homeland Syndic",
            "periode": "03/2025 – 06/2025",
            "missions": [
                "Traitement de +200 factures fournisseurs de copropriétés",
                "Imputation comptable des écritures fournisseurs",
                "Rapprochements bancaires (auto et manuels)",
                "Vérification des pièces justificatives",
                "Logiciels : ICS, RIVAGE, Altaix, Excel",
            ],
        },
    ],
    "competences_techniques": [
        "Saisie comptable",
        "Rapprochements bancaires",
        "Lettrage",
        "Facturation",
        "Suivi des règlements",
        "Analyse des comptes",
        "Travaux de clôture",
        "TVA",
    ],
    "logiciels": [
        "Excel (TCD, formules avancées)",
        "Power BI",
        "Cegid",
        "ICS",
        "Altaix",
        "Vilogi",
        "HBO",
        "Ciel Compta Évolution",
    ],
    "langues": {"Français": "Natif", "Anglais": "A1"},
    "permis": "B",
    "benevolat": "Association Humanitaire Togovi Sourire (coordination logistique, soutien scolaire)",
}

# Texte brut du CV (utilisé pour l'adaptation)
CV_TEXT = """
Timothé AMEVOR KUMA
Assistant Comptable en Alternance – Comptabilité et Gestion – Septembre 2026
Rythme : 2 jours en formation / 3 jours en entreprise

PROFIL
Étudiant en 2e année de BTS Comptabilité et Gestion, je recherche une alternance pour
septembre 2026. Compétent en saisie comptable, rapprochements bancaires et gestion du
cycle fournisseur, je maîtrise les outils Excel et logiciels comptables. Rigoureux et
organisé, je souhaite contribuer efficacement aux missions de comptabilité générale.

EXPÉRIENCES PROFESSIONNELLES
Stagiaire en gestion administrative et comptable – iad Group, Paris (03/2026 – 05/2026)
• Saisie comptable et imputation des écritures
• Gestion des factures fournisseurs (comptabilité auxiliaire fournisseurs)
• Enregistrement des encaissements et virements bancaires
• Participation aux rapprochements bancaires
• Analyse et justification des soldes syndic de copropriété
• Logiciels : ICS, RIVAGE, Altaix, Excel

Assistant Comptable (Stage) – Homeland Syndic, Paris (03/2025 – 06/2025)
• Saisie et traitement de +200 factures fournisseurs
• Imputation comptable des écritures fournisseurs
• Rapprochements bancaires (automatiques et manuels)
• Vérification des pièces justificatives
• Application des clés de répartition des charges de copropriété

FORMATION
BTS Comptabilité et Gestion – 2e année – MBS ÉDUCATION, Paris (2024 – en cours)
Baccalauréat général – série Scientifique – École ALPHA, Lomé, Togo (2023-2024)

COMPÉTENCES
Comptabilité : saisie, rapprochements bancaires, lettrage, facturation, suivi règlements
Logiciels : Excel, Power BI, Cegid, ICS, Altaix, Vilogi, HBO, Ciel Compta Évolution
"""

COVER_LETTER_TEXT = """
Madame, Monsieur,

Actuellement étudiant en deuxième année de BTS Comptabilité et Gestion, je recherche une
alternance à partir de la rentrée afin de mettre en pratique mes compétences et de renforcer
mon expérience en comptabilité générale au sein de votre service comptable.

Au cours de mon parcours, j'ai développé des compétences opérationnelles en saisie
comptable, traitement des factures fournisseurs, rapprochements bancaires et suivi des
opérations comptables. Lors de mon expérience en syndic de copropriété, j'ai participé à
l'enregistrement et au contrôle des écritures comptables, à la gestion des pièces
justificatives ainsi qu'au suivi des règlements clients et fournisseurs.

Ces expériences m'ont permis de renforcer ma rigueur, mon sens de l'organisation et ma
capacité à m'adapter rapidement à différents outils et environnements de travail.

Je me tiens à votre disposition pour un entretien.
Je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.

Timothé AMEVOR KUMA
"""


# ─────────────────────────────────────────────
#  CRITÈRES DE RECHERCHE
# ─────────────────────────────────────────────
@dataclass
class SearchCriteria:
    keywords: list[str] = field(default_factory=lambda: [
        "assistant comptable alternance",
        "alternance comptabilité gestion",
        "BTS comptabilité alternance",
        "comptable junior alternance",
    ])
    location: str = "Paris"
    radius_km: int = 30                     # rayon autour de Paris
    contract_types: list[str] = field(default_factory=lambda: ["alternance", "apprentissage"])
    salary_min: Optional[int] = None        # en €/mois (alternance souvent sans salaire affiché)
    start_date: str = "septembre 2026"
    exclude_keywords: list[str] = field(default_factory=lambda: [
        "CDI", "CDD", "stage", "expert-comptable confirmé", "5 ans d'expérience"
    ])
    max_offers_per_source: int = 20         # limite par source
    min_fit_score: int = 50                 # score minimum pour retenir une offre (sur 100)


SEARCH_CRITERIA = SearchCriteria()

# ─────────────────────────────────────────────
#  PARAMÈTRES SCRAPING
# ─────────────────────────────────────────────
SCRAPING_CONFIG = {
    "headless": True,           # False pour voir le navigateur
    "slow_mo": 800,             # délai entre actions (ms) — important pour LinkedIn
    "timeout": 30_000,
    "linkedin": {
        "base_url": "https://www.linkedin.com/jobs/search/",
        "daily_limit": 10,      # Ne PAS dépasser 10–15 candidatures/jour
        "delay_between_scrapes": 3,  # secondes entre chaque page
    },
    "hellowork": {
        "base_url": "https://www.hellowork.com/fr-fr/emploi/recherche.html",
        "delay_between_scrapes": 2,
    },
}

# ─────────────────────────────────────────────
#  ANTHROPIC / LANGGRAPH
# ─────────────────────────────────────────────
LLM_CONFIG = {
    "model": "claude-opus-4-5",
    "max_tokens": 4096,
    "temperature": 0.3,
}

OUTPUT_DIR = "output"
