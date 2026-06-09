"""
main.py — Point d'entrée CLI de l'agent de recherche d'emploi

Usage :
  python main.py                  # scraping réel (LinkedIn + Hellowork)
  python main.py --mock           # mode test avec données fictives
  python main.py --hellowork-only # scraping Hellowork uniquement
  python main.py --report-only    # affiche le dernier rapport généré
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.syntax import Syntax

load_dotenv()

console = Console()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Agent IA de recherche d'emploi en comptabilité — France",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Utilise des données fictives (test sans Playwright)",
    )
    parser.add_argument(
        "--hellowork-only",
        action="store_true",
        help="Scrape uniquement Hellowork",
    )
    parser.add_argument(
        "--linkedin-only",
        action="store_true",
        help="Scrape uniquement LinkedIn",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Affiche le dernier rapport généré dans output/",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=None,
        help="Score minimum pour retenir une offre (0-100, défaut: 50)",
    )
    return parser.parse_args()


def show_last_report() -> None:
    """Affiche le rapport le plus récent dans output/."""
    reports = sorted(Path("output").glob("rapport_*.txt"), reverse=True)
    if not reports:
        console.print("[red]Aucun rapport trouvé dans output/[/red]")
        return
    latest = reports[0]
    console.print(f"[dim]Rapport : {latest}[/dim]\n")
    console.print(latest.read_text(encoding="utf-8"))


def check_env() -> bool:
    """Vérifie que les variables d'environnement nécessaires sont définies."""
    import os
    missing = []
    if not os.environ.get("ANTHROPIC_API_KEY"):
        missing.append("ANTHROPIC_API_KEY")
    if missing:
        console.print(
            f"[red]Variables d'environnement manquantes : {', '.join(missing)}[/red]\n"
            "Créez un fichier .env avec :\n"
            "  ANTHROPIC_API_KEY=sk-ant-..."
        )
        return False
    return True


async def main() -> None:
    args = parse_args()

    # Mode affichage rapport uniquement
    if args.report_only:
        show_last_report()
        return

    # Vérification des dépendances
    if not check_env():
        sys.exit(1)

    # Override du score minimum si spécifié
    if args.min_score is not None:
        from config import SEARCH_CRITERIA
        SEARCH_CRITERIA.min_fit_score = args.min_score
        console.log(f"[yellow]Score minimum : {args.min_score}/100[/yellow]")

    # Sélection des sources
    if args.hellowork_only:
        sources = ["hellowork"]
    elif args.linkedin_only:
        sources = ["linkedin"]
    else:
        sources = ["linkedin", "hellowork"]

    # Lancement du pipeline
    from graph import run_job_agent
    final_state = await run_job_agent(
        use_mock_data=args.mock,
        sources=sources,
    )

    # Affichage du rapport dans la console
    if final_state.final_report:
        console.print("\n")
        console.rule("[bold]RAPPORT FINAL")
        console.print(final_state.final_report)

    # Affichage interactif des packages de candidature
    if final_state.application_packages:
        console.print("\n")
        console.rule("[bold yellow]VALIDATION HUMAINE — Packages de candidature")
        console.print(
            "[yellow]Vérifiez chaque package avant de postuler.[/yellow]\n"
            "Les documents adaptés sont dans [cyan]output/packages_*.json[/cyan]\n"
        )
        for i, pkg in enumerate(final_state.application_packages, 1):
            offer = pkg["offer"]
            fit = pkg["fit"]
            docs = pkg["documents"]
            console.print(
                f"[bold]Package #{i}[/bold] — {offer['title']} @ {offer['company']}\n"
                f"  Score    : {fit.get('score', '?')}/100\n"
                f"  Objet    : {docs.get('subject_line', 'N/A')}\n"
                f"  URL      : {offer['url']}\n"
                f"  Modifs   : {'; '.join(docs.get('key_changes', [])[:3])}\n"
            )


if __name__ == "__main__":
    asyncio.run(main())
