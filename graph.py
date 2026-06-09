"""
graph.py — Pipeline LangGraph orchestrant les 4 agents
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from langgraph.graph import StateGraph, END
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from agents.job_agents import (
    filter_agent,
    fit_agent,
    adaptation_agent,
    report_agent,
)
from config import (
    CANDIDATE_PROFILE,
    COVER_LETTER_TEXT,
    CV_TEXT,
    OUTPUT_DIR,
    SEARCH_CRITERIA,
)
from scrapers.playwright_scraper import run_scraping
from state import AgentState

console = Console()


# ─────────────────────────────────────────────
#  Nodes du graphe (wrappers synchrones)
# ─────────────────────────────────────────────

def node_filter(state: dict) -> dict:
    agent_state = AgentState(**state)
    result = filter_agent(agent_state)
    return asdict(result)


def node_fit(state: dict) -> dict:
    agent_state = AgentState(**state)
    result = fit_agent(agent_state)
    return asdict(result)


def node_adapt(state: dict) -> dict:
    agent_state = AgentState(**state)
    result = adaptation_agent(agent_state)
    return asdict(result)


def node_report(state: dict) -> dict:
    agent_state = AgentState(**state)
    result = report_agent(agent_state)
    return asdict(result)


def should_continue_after_fit(state: dict) -> str:
    """Condition : si aucune offre top, skip l'adaptation."""
    top = state.get("top_offers", [])
    if not top:
        console.log("[yellow]Aucune offre au-dessus du score minimum. Passage au rapport.[/yellow]")
        return "report"
    return "adapt"


# ─────────────────────────────────────────────
#  Construction du graphe LangGraph
# ─────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(dict)

    graph.add_node("filter", node_filter)
    graph.add_node("fit", node_fit)
    graph.add_node("adapt", node_adapt)
    graph.add_node("report", node_report)

    graph.set_entry_point("filter")

    graph.add_edge("filter", "fit")
    graph.add_conditional_edges(
        "fit",
        should_continue_after_fit,
        {"adapt": "adapt", "report": "report"},
    )
    graph.add_edge("adapt", "report")
    graph.add_edge("report", END)

    return graph.compile()


# ─────────────────────────────────────────────
#  Sauvegarde des outputs
# ─────────────────────────────────────────────

def save_outputs(state: AgentState) -> Path:
    """Sauvegarde le rapport + les packages dans output/."""
    out_dir = Path(OUTPUT_DIR)
    out_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Rapport principal
    report_path = out_dir / f"rapport_{timestamp}.txt"
    report_path.write_text(state.final_report, encoding="utf-8")
    console.log(f"  Rapport : [cyan]{report_path}[/cyan]")

    # Packages JSON (CV + LM adaptés)
    packages_path = out_dir / f"packages_{timestamp}.json"
    packages_data = []
    for pkg in state.application_packages:
        packages_data.append({
            "offer_title": pkg["offer"]["title"],
            "offer_company": pkg["offer"]["company"],
            "offer_url": pkg["offer"]["url"],
            "fit_score": pkg["fit"].get("score"),
            "recommendation": pkg["fit"].get("recommendation"),
            "subject_line": pkg["documents"].get("subject_line"),
            "adapted_cv": pkg["documents"].get("adapted_cv"),
            "adapted_cover_letter": pkg["documents"].get("adapted_cover_letter"),
            "key_changes": pkg["documents"].get("key_changes", []),
            "validated": pkg.get("validated", False),
        })
    packages_path.write_text(
        json.dumps(packages_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    console.log(f"  Packages : [cyan]{packages_path}[/cyan]")

    # CSV des offres analysées
    try:
        import pandas as pd
        rows = []
        fit_index = {a["offer_id"]: a for a in state.fit_analyses}
        for offer in state.filtered_offers:
            fit = fit_index.get(offer["id"], {})
            rows.append({
                "source": offer["source"],
                "title": offer["title"],
                "company": offer["company"],
                "location": offer["location"],
                "score": fit.get("score", 0),
                "recommendation": fit.get("recommendation", ""),
                "url": offer["url"],
                "strengths": " | ".join(fit.get("strengths", [])[:2]),
                "gaps": " | ".join(fit.get("gaps", [])[:2]),
            })
        if rows:
            csv_path = out_dir / f"offres_{timestamp}.csv"
            pd.DataFrame(rows).sort_values("score", ascending=False).to_csv(
                csv_path, index=False, encoding="utf-8-sig"
            )
            console.log(f"  CSV offres : [cyan]{csv_path}[/cyan]")
    except ImportError:
        pass

    return report_path


# ─────────────────────────────────────────────
#  RUNNER PRINCIPAL
# ─────────────────────────────────────────────

async def run_job_agent(
    use_mock_data: bool = False,
    sources: list[str] = ("linkedin", "hellowork"),
) -> AgentState:
    """
    Point d'entrée principal du pipeline.

    Args:
        use_mock_data : si True, utilise des données fictives (test sans Playwright)
        sources       : liste des sources à scraper
    """
    console.print(
        Panel.fit(
            "[bold]Agent de Recherche d'Emploi — Comptabilité France[/bold]\n"
            "Propulsé par LangGraph + Claude",
            border_style="blue",
        )
    )

    # ── Étape 1 : Scraping ──
    if use_mock_data:
        console.log("[yellow]Mode mock — données de test[/yellow]")
        raw_offers = _get_mock_offers()
    else:
        console.rule("[bold]Étape 1 — Scraping des offres")
        raw_offers = await run_scraping(
            keywords_list=SEARCH_CRITERIA.keywords,
            location=SEARCH_CRITERIA.location,
            sources=list(sources),
            max_per_source=SEARCH_CRITERIA.max_offers_per_source,
        )

    if not raw_offers:
        console.log("[red]Aucune offre scrappée. Vérifiez votre connexion et les sélecteurs.[/red]")

    # ── Étape 2 : Construction de l'état initial ──
    initial_state = asdict(AgentState(
        search_queries=SEARCH_CRITERIA.keywords,
        search_criteria={
            "exclude_keywords": SEARCH_CRITERIA.exclude_keywords,
            "contract_types": SEARCH_CRITERIA.contract_types,
            "location": SEARCH_CRITERIA.location,
            "salary_min": SEARCH_CRITERIA.salary_min,
            "min_fit_score": SEARCH_CRITERIA.min_fit_score,
        },
        candidate_profile=CANDIDATE_PROFILE,
        cv_text=CV_TEXT,
        cover_letter_text=COVER_LETTER_TEXT,
        raw_offers=raw_offers,
        stats={"total_raw": len(raw_offers)},
    ))

    # ── Étape 3 : Exécution du graphe LangGraph ──
    console.rule("[bold]Étape 2 — Pipeline LangGraph (4 agents)")
    app = build_graph()

    final_state_dict = await asyncio.to_thread(app.invoke, initial_state)
    final_state = AgentState(**final_state_dict)

    # ── Étape 4 : Sauvegarde ──
    console.rule("[bold]Étape 3 — Sauvegarde des résultats")
    report_path = save_outputs(final_state)
    final_state.report_path = str(report_path)

    # ── Affichage final ──
    console.print(Panel.fit(
        f"[bold green]Pipeline terminé ![/bold green]\n\n"
        f"Offres analysées : {final_state.stats.get('total_filtered', 0)}\n"
        f"Top offres        : {final_state.stats.get('total_top', 0)}\n"
        f"Packages générés  : {len(final_state.application_packages)}\n\n"
        f"Rapport : [cyan]{report_path}[/cyan]\n\n"
        f"[yellow]⚠ Validation humaine requise avant toute postulation.[/yellow]",
        border_style="green",
    ))

    return final_state


# ─────────────────────────────────────────────
#  Données mock pour les tests
# ─────────────────────────────────────────────

def _get_mock_offers() -> list[dict]:
    """Données fictives pour tester le pipeline sans Playwright."""
    return [
        {
            "id": "mock001",
            "source": "hellowork",
            "title": "Assistant Comptable en Alternance",
            "company": "Cabinet Nexia France",
            "location": "Paris 8e",
            "contract_type": "Alternance",
            "salary": "900 €/mois",
            "description": (
                "Dans le cadre du développement de notre activité, nous recherchons un assistant "
                "comptable en alternance pour rejoindre notre équipe. Missions : saisie comptable, "
                "rapprochements bancaires, lettrage des comptes fournisseurs, assistance aux "
                "déclarations de TVA, classement et archivage. Profil : BTS ou DUT Comptabilité, "
                "maîtrise d'Excel requise, connaissance de Cegid appréciée. Rythme : 2j/3j. "
                "Contrat d'apprentissage – Septembre 2026."
            ),
            "url": "https://www.hellowork.com/offre-mock-001",
            "posted_date": "2026-06-01",
        },
        {
            "id": "mock002",
            "source": "linkedin",
            "title": "Alternant Comptabilité & Finance",
            "company": "L'Oréal France",
            "location": "Clichy (92)",
            "contract_type": "Alternance",
            "salary": None,
            "description": (
                "Vous intégrerez la Direction Finance de L'Oréal. Missions : participation à la "
                "clôture mensuelle, suivi des comptes fournisseurs, analyse des écarts, reporting "
                "financier. Profil attendu : BTS CG ou Licence Comptabilité, Excel avancé, Power BI "
                "un plus, anglais B2 souhaité. Rythme alternance 3/2."
            ),
            "url": "https://www.linkedin.com/jobs/view/mock-002",
            "posted_date": "2026-06-03",
        },
        {
            "id": "mock003",
            "source": "hellowork",
            "title": "Comptable Junior en CDI",
            "company": "Fiduciaire Dupont",
            "location": "Paris 15e",
            "contract_type": "CDI",   # sera rejeté par le FilterAgent
            "salary": "2200 €/mois",
            "description": "Poste en CDI pour comptable avec 3 ans d'expérience minimum.",
            "url": "https://www.hellowork.com/offre-mock-003",
            "posted_date": "2026-06-02",
        },
        {
            "id": "mock004",
            "source": "hellowork",
            "title": "Assistant Comptable Alternance – Syndic",
            "company": "Foncia Groupe",
            "location": "Paris 12e",
            "contract_type": "Alternance",
            "salary": "750 €/mois",
            "description": (
                "Foncia Groupe recrute un assistant comptable en alternance pour son service "
                "syndic de copropriété. Missions : saisie des factures fournisseurs, "
                "rapprochements bancaires, suivi des encaissements de charges de copropriété, "
                "utilisation du logiciel ICS et Excel. BTS CG 1e ou 2e année. Disponibilité : "
                "septembre 2026. Rythme : 2 jours formation / 3 jours entreprise."
            ),
            "url": "https://www.hellowork.com/offre-mock-004",
            "posted_date": "2026-06-05",
        },
    ]
