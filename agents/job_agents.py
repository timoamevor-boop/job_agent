"""
agents/job_agents.py
4 agents LangGraph spécialisés :
  1. FilterAgent      — filtre les offres brutes selon les critères
  2. FitAgent         — score de compatibilité /100 avec raisonnement
  3. AdaptationAgent  — adapte CV + LM pour chaque offre retenue
  4. ReportAgent      — génère le rapport final structuré
"""

from __future__ import annotations

import json
import re
from textwrap import dedent
from typing import Any

from anthropic import Anthropic
from rich.console import Console

from config import LLM_CONFIG, SEARCH_CRITERIA
from state import AgentState

console = Console()
client = Anthropic()


# ─────────────────────────────────────────────
#  Utilitaire LLM
# ─────────────────────────────────────────────

def _call_claude(system: str, user: str, max_tokens: int = 2048) -> str:
    """Appel simple à Claude via l'API Anthropic."""
    response = client.messages.create(
        model=LLM_CONFIG["model"],
        max_tokens=max_tokens,
        temperature=LLM_CONFIG["temperature"],
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return response.content[0].text


def _extract_json(text: str) -> Any:
    """Extrait le premier bloc JSON valide d'une réponse."""
    # Essai 1 : bloc ```json ... ```
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
    if match:
        return json.loads(match.group(1).strip())
    # Essai 2 : JSON brut (objet ou tableau)
    match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
    if match:
        return json.loads(match.group(1).strip())
    raise ValueError(f"Aucun JSON trouvé dans la réponse : {text[:200]}")


# ─────────────────────────────────────────────
#  1. FILTER AGENT
# ─────────────────────────────────────────────

def filter_agent(state: AgentState) -> AgentState:
    """
    Filtre les offres brutes :
    - Exclusion par mots-clés négatifs
    - Vérification type de contrat
    - Vérification localisation
    - Pré-filtre basique sans LLM (rapide)
    """
    console.rule("[bold blue]Agent 1 — Filtrage des offres")
    state.current_step = "filtering"

    criteria = state.search_criteria
    exclude_kw = [k.lower() for k in criteria.get("exclude_keywords", [])]
    contract_types = [c.lower() for c in criteria.get("contract_types", ["alternance"])]

    filtered = []
    rejected = []

    for offer in state.raw_offers:
        reject_reason = None
        text = f"{offer['title']} {offer['description']} {offer['contract_type']}".lower()

        # Filtre mots-clés négatifs
        for kw in exclude_kw:
            if kw in text:
                reject_reason = f"Mot-clé exclu : '{kw}'"
                break

        # Filtre type de contrat (si pas déjà rejeté)
        if not reject_reason:
            if not any(ct in text for ct in contract_types):
                # Tolérance : si le titre contient "alternance" ou "apprentissage"
                title_lower = offer["title"].lower()
                if not any(ct in title_lower for ct in contract_types):
                    reject_reason = "Type de contrat non correspondant"

        # Filtre localisation basique
        if not reject_reason:
            loc = offer["location"].lower()
            if not any(
                city in loc
                for city in ["paris", "île-de-france", "idf", "75", "92", "93", "94", "95", "77", "78", "91"]
            ):
                if criteria.get("location", "paris").lower() not in loc:
                    reject_reason = f"Localisation hors zone : {offer['location']}"

        if reject_reason:
            offer["reject_reason"] = reject_reason
            rejected.append(offer)
            console.log(f"  ✗ [dim]{offer['title'][:45]}[/dim] — {reject_reason}")
        else:
            filtered.append(offer)
            console.log(f"  ✓ [green]{offer['title'][:45]}[/green] — {offer['company'][:30]}")

    state.filtered_offers = filtered
    state.rejected_offers = rejected
    state.stats["total_raw"] = len(state.raw_offers)
    state.stats["total_filtered"] = len(filtered)
    state.stats["total_rejected"] = len(rejected)

    console.log(
        f"\n[bold]Résultat :[/bold] {len(filtered)} offres retenues / {len(rejected)} rejetées"
    )
    return state


# ─────────────────────────────────────────────
#  2. FIT AGENT
# ─────────────────────────────────────────────

FIT_SYSTEM_PROMPT = dedent("""
Tu es un expert en recrutement comptable en France.
Ton rôle : évaluer la compatibilité entre le profil d'un candidat et une offre d'emploi.

Retourne UNIQUEMENT un objet JSON valide avec cette structure exacte :
{
  "score": <entier 0-100>,
  "score_breakdown": {
    "competences_techniques": <0-30>,
    "logiciels": <0-20>,
    "formation": <0-20>,
    "experience": <0-20>,
    "localisation_contrat": <0-10>
  },
  "strengths": ["point fort 1", "point fort 2", ...],
  "gaps": ["manque 1", "manque 2", ...],
  "recommendation": "<Postuler | Postuler avec adaptation | Passer>",
  "reasoning": "<explication courte en 2-3 phrases>"
}

Critères de score :
- 80-100 : Excellent fit — postuler immédiatement
- 60-79  : Bon fit — postuler avec légère adaptation
- 40-59  : Fit moyen — postuler avec adaptation significative
- 0-39   : Mauvais fit — passer

Sois rigoureux et objectif. Le candidat est étudiant en BTS 2e année, niveau junior.
""")


def fit_agent(state: AgentState) -> AgentState:
    """
    Pour chaque offre filtrée, calcule un score de fit /100 avec détail.
    Utilise Chain of Thought via le prompt Claude.
    """
    console.rule("[bold blue]Agent 2 — Analyse de fit (score /100)")
    state.current_step = "fit_analysis"

    profile_summary = _build_profile_summary(state)
    analyses = []
    top_offers = []
    min_score = state.search_criteria.get("min_fit_score", SEARCH_CRITERIA.min_fit_score)

    for offer in state.filtered_offers:
        console.log(f"  Analyse : [cyan]{offer['title'][:50]}[/cyan]")

        user_prompt = dedent(f"""
        ## PROFIL CANDIDAT
        {profile_summary}

        ## OFFRE D'EMPLOI
        Titre : {offer['title']}
        Entreprise : {offer['company']}
        Localisation : {offer['location']}
        Contrat : {offer['contract_type']}
        Salaire : {offer.get('salary') or 'Non précisé'}
        Source : {offer['source']}

        Description complète :
        {offer['description'][:2000]}
        """)

        try:
            raw = _call_claude(FIT_SYSTEM_PROMPT, user_prompt, max_tokens=1000)
            analysis = _extract_json(raw)
            analysis["offer_id"] = offer["id"]

            score = analysis.get("score", 0)
            color = "green" if score >= 70 else "yellow" if score >= 50 else "red"
            console.log(
                f"    Score : [{color}]{score}/100[/{color}] — "
                f"{analysis.get('recommendation', '?')}"
            )

            analyses.append(analysis)

            if score >= min_score:
                offer["fit_score"] = score
                offer["recommendation"] = analysis.get("recommendation", "")
                top_offers.append(offer)

        except Exception as e:
            console.log(f"    [red]Erreur analyse : {e}[/red]")
            analyses.append({
                "offer_id": offer["id"],
                "score": 0,
                "error": str(e),
            })

    # Tri par score décroissant
    analyses.sort(key=lambda x: x.get("score", 0), reverse=True)
    top_offers.sort(key=lambda x: x.get("fit_score", 0), reverse=True)

    state.fit_analyses = analyses
    state.top_offers = top_offers
    state.stats["total_top"] = len(top_offers)

    console.log(f"\n[bold]{len(top_offers)} offres au-dessus du score minimum ({min_score}/100)[/bold]")
    return state


def _build_profile_summary(state: AgentState) -> str:
    """Construit un résumé textuel du profil candidat."""
    p = state.candidate_profile
    skills = ", ".join(p.get("competences_techniques", []))
    tools = ", ".join(p.get("logiciels", []))
    exps = "\n".join(
        f"  • {e['titre']} chez {e['entreprise']} ({e['periode']})"
        for e in p.get("experiences", [])
    )
    return dedent(f"""
    Nom : {p.get('name', 'N/A')}
    Formation : {p.get('formation', 'N/A')}
    Recherche : {p.get('target_title', 'N/A')} — {p.get('disponibilite', 'N/A')}
    Rythme : {p.get('rythme', 'N/A')}

    Compétences techniques : {skills}
    Logiciels : {tools}

    Expériences :
    {exps}

    Langues : {p.get('langues', {})}
    Permis : {p.get('permis', 'N/A')}
    """)


# ─────────────────────────────────────────────
#  3. ADAPTATION AGENT
# ─────────────────────────────────────────────

ADAPTATION_SYSTEM_PROMPT = dedent("""
Tu es un expert en rédaction de CV et lettres de motivation pour la comptabilité en France.
Ton rôle : adapter les documents d'un candidat pour maximiser ses chances sur une offre spécifique.

Instructions :
- Mets en avant les compétences et expériences les plus pertinentes pour l'offre
- Utilise les mots-clés exacts de l'offre quand c'est pertinent et honnête
- Ne mens pas ou n'invente pas de compétences — adapte seulement la mise en valeur
- Pour la LM : personnalise l'accroche avec le nom de l'entreprise et ses spécificités
- Langue : français professionnel, ton direct et dynamique

Retourne UNIQUEMENT un JSON valide :
{
  "adapted_cv": "<texte du CV adapté>",
  "adapted_cover_letter": "<texte de la LM adaptée>",
  "key_changes": ["changement 1", "changement 2", ...],
  "subject_line": "<objet d'email pour candidature>"
}
""")


def adaptation_agent(state: AgentState) -> AgentState:
    """
    Adapte le CV et la lettre de motivation pour chaque offre top.
    Génère aussi un objet d'email.
    """
    console.rule("[bold blue]Agent 3 — Adaptation CV + Lettre de motivation")
    state.current_step = "adaptation"

    # On n'adapte que les 5 meilleures offres (économie de tokens + temps)
    offers_to_adapt = state.top_offers[:5]
    packages = []

    # Construire un index des analyses de fit
    fit_index = {a["offer_id"]: a for a in state.fit_analyses}

    for offer in offers_to_adapt:
        console.log(f"  Adaptation : [cyan]{offer['title'][:50]}[/cyan] ({offer['company'][:30]})")

        fit = fit_index.get(offer["id"], {})
        gaps = fit.get("gaps", [])
        strengths = fit.get("strengths", [])

        user_prompt = dedent(f"""
        ## OFFRE CIBLE
        Titre : {offer['title']}
        Entreprise : {offer['company']}
        Localisation : {offer['location']}
        Description :
        {offer['description'][:2500]}

        ## ANALYSE FIT
        Score : {fit.get('score', '?')}/100
        Points forts à valoriser : {', '.join(strengths[:3])}
        Lacunes à minimiser ou compenser : {', '.join(gaps[:3])}

        ## CV ACTUEL
        {state.cv_text}

        ## LETTRE DE MOTIVATION ACTUELLE
        {state.cover_letter_text}

        Adapte les deux documents pour maximiser les chances sur cette offre spécifique.
        """)

        try:
            raw = _call_claude(ADAPTATION_SYSTEM_PROMPT, user_prompt, max_tokens=3000)
            docs = _extract_json(raw)
            docs["offer_id"] = offer["id"]

            packages.append({
                "offer": offer,
                "fit": fit,
                "documents": docs,
                "validated": False,  # validation humaine requise
            })

            changes = docs.get("key_changes", [])
            console.log(f"    ✓ {len(changes)} modifications apportées")

        except Exception as e:
            console.log(f"    [red]Erreur adaptation : {e}[/red]")

    state.application_packages = packages
    console.log(f"\n[bold]{len(packages)} packages de candidature générés[/bold]")
    return state


# ─────────────────────────────────────────────
#  4. REPORT AGENT
# ─────────────────────────────────────────────

def report_agent(state: AgentState) -> AgentState:
    """
    Génère le rapport final de session :
    - Résumé statistique
    - Top offres avec scores
    - Documents adaptés
    - Recommandations stratégiques
    - Plan d'action
    """
    console.rule("[bold blue]Agent 4 — Génération du rapport final")
    state.current_step = "reporting"

    fit_index = {a["offer_id"]: a for a in state.fit_analyses}

    # ── Section résumé statistique ──
    stats = state.stats
    report_lines = [
        "=" * 70,
        "  RAPPORT DE RECHERCHE D'EMPLOI — AGENT IA COMPTABILITÉ",
        "=" * 70,
        f"\nCandidat       : {state.candidate_profile.get('name', 'N/A')}",
        f"Date           : {_today()}",
        f"Sources        : LinkedIn + Hellowork",
        "",
        "─" * 70,
        "  STATISTIQUES DE SESSION",
        "─" * 70,
        f"  Offres scrappées       : {stats.get('total_raw', 0)}",
        f"  Offres après filtrage  : {stats.get('total_filtered', 0)}",
        f"  Offres top (score ≥ {state.search_criteria.get('min_fit_score', 50)}) : {stats.get('total_top', 0)}",
        f"  Packages générés       : {len(state.application_packages)}",
        "",
    ]

    # ── Top offres ──
    report_lines += [
        "─" * 70,
        "  TOP OFFRES PAR SCORE DE FIT",
        "─" * 70,
        "",
    ]

    for i, offer in enumerate(state.top_offers[:10], 1):
        fit = fit_index.get(offer["id"], {})
        score = fit.get("score", offer.get("fit_score", "?"))
        reco = fit.get("recommendation", offer.get("recommendation", "?"))
        strengths = " | ".join(fit.get("strengths", [])[:2])
        gaps = " | ".join(fit.get("gaps", [])[:2])

        report_lines += [
            f"  #{i}  {offer['title']}",
            f"       Entreprise : {offer['company']}",
            f"       Source     : {offer['source'].upper()} — {offer['url']}",
            f"       Score      : {score}/100 — {reco}",
            f"       Forces     : {strengths or 'N/A'}",
            f"       Lacunes    : {gaps or 'N/A'}",
            "",
        ]

    # ── Score breakdown moyen ──
    if state.fit_analyses:
        valid = [a for a in state.fit_analyses if "score" in a and a["score"] > 0]
        if valid:
            avg = sum(a["score"] for a in valid) / len(valid)
            report_lines += [
                "─" * 70,
                "  ANALYSE GLOBALE",
                "─" * 70,
                f"  Score moyen     : {avg:.1f}/100",
                f"  Offres analysées: {len(valid)}",
                "",
            ]

    # ── Packages de candidature ──
    report_lines += [
        "─" * 70,
        "  PACKAGES DE CANDIDATURE (en attente de validation)",
        "─" * 70,
        "  ⚠  VALIDATION HUMAINE REQUISE avant toute postulation.",
        "  ⚠  LinkedIn : ne dépassez pas 10–15 candidatures par jour.",
        "",
    ]

    for pkg in state.application_packages:
        offer = pkg["offer"]
        docs = pkg["documents"]
        fit = pkg["fit"]
        changes = docs.get("key_changes", [])
        subject = docs.get("subject_line", "N/A")

        report_lines += [
            f"  ► {offer['title']} — {offer['company']}",
            f"    Score    : {fit.get('score', '?')}/100",
            f"    Objet    : {subject}",
            f"    Modifs   : {'; '.join(changes[:3])}",
            f"    URL      : {offer['url']}",
            "",
        ]

    # ── Recommandations stratégiques via Claude ──
    try:
        top3_summary = "\n".join(
            f"- {o['title']} chez {o['company']} (score {o.get('fit_score', '?')}/100)"
            for o in state.top_offers[:3]
        )
        strat_prompt = dedent(f"""
        Tu es un conseiller emploi expert pour la comptabilité en France.
        Voici les 3 meilleures offres identifiées pour ce candidat :
        {top3_summary}

        Profil : {state.candidate_profile.get('name')} — BTS Comptabilité 2e année,
        cherche alternance sept. 2026, Paris.

        En 5 bullet points concis, donne des recommandations stratégiques pour
        maximiser les chances de décrocher une alternance (ordre de postulation,
        préparation entretien, points à travailler, conseil LinkedIn, etc.)
        """)
        strategic_recs = _call_claude(
            "Tu es un conseiller emploi expert. Réponds en français, de manière directe et actionnable.",
            strat_prompt,
            max_tokens=800,
        )
        report_lines += [
            "─" * 70,
            "  RECOMMANDATIONS STRATÉGIQUES",
            "─" * 70,
            strategic_recs,
            "",
        ]
    except Exception as e:
        report_lines.append(f"  (Recommandations non générées : {e})")

    report_lines += [
        "─" * 70,
        "  FIN DU RAPPORT",
        "─" * 70,
    ]

    state.final_report = "\n".join(report_lines)
    console.log("[bold green]Rapport généré ✓[/bold green]")
    return state


def _today() -> str:
    from datetime import date
    return date.today().strftime("%d/%m/%Y")
