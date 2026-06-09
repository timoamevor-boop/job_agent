"""
state.py — Schéma d'état partagé entre tous les agents LangGraph
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
from pydantic import BaseModel


# ─────────────────────────────────────────────
#  Modèles de données
# ─────────────────────────────────────────────

class JobOffer(BaseModel):
    """Représente une offre d'emploi brute scrappée."""
    id: str
    source: str                    # "linkedin" | "hellowork"
    title: str
    company: str
    location: str
    contract_type: str
    salary: Optional[str] = None
    description: str
    url: str
    posted_date: Optional[str] = None
    raw_html: Optional[str] = None


class FitAnalysis(BaseModel):
    """Résultat de l'analyse de compatibilité profil/offre."""
    offer_id: str
    score: int                     # 0–100
    score_breakdown: dict[str, int] = {}   # ex: {"competences": 30, "logiciels": 20, ...}
    strengths: list[str] = []
    gaps: list[str] = []
    recommendation: str = ""       # "Postuler", "Postuler avec adaptation", "Passer"
    reasoning: str = ""


class AdaptedDocuments(BaseModel):
    """CV + LM adaptés pour une offre spécifique."""
    offer_id: str
    adapted_cv: str
    adapted_cover_letter: str
    key_changes: list[str] = []    # résumé des modifications apportées
    subject_line: str = ""         # objet d'email suggéré


class ApplicationPackage(BaseModel):
    """Package final prêt à candidater."""
    offer: JobOffer
    fit: FitAnalysis
    documents: AdaptedDocuments
    validated: bool = False        # validation humaine requise
    notes: str = ""


# ─────────────────────────────────────────────
#  État global du graphe LangGraph
# ─────────────────────────────────────────────

@dataclass
class AgentState:
    # ── Inputs ───────────────────────────────
    search_queries: list[str] = field(default_factory=list)
    search_criteria: dict[str, Any] = field(default_factory=dict)
    candidate_profile: dict[str, Any] = field(default_factory=dict)
    cv_text: str = ""
    cover_letter_text: str = ""

    # ── Scraping ─────────────────────────────
    raw_offers: list[dict] = field(default_factory=list)
    scraping_errors: list[str] = field(default_factory=list)

    # ── Filtering ────────────────────────────
    filtered_offers: list[dict] = field(default_factory=list)
    rejected_offers: list[dict] = field(default_factory=list)

    # ── Fit analysis ─────────────────────────
    fit_analyses: list[dict] = field(default_factory=list)
    top_offers: list[dict] = field(default_factory=list)   # score >= min_fit_score

    # ── Documents ────────────────────────────
    application_packages: list[dict] = field(default_factory=list)

    # ── Report ───────────────────────────────
    final_report: str = ""
    report_path: str = ""

    # ── Méta ─────────────────────────────────
    current_step: str = "init"
    errors: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
