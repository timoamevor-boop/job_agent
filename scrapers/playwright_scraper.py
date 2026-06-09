"""
scrapers/playwright_scraper.py
Scraping LinkedIn Jobs + Hellowork via Playwright.

IMPORTANT — Respect des CGU :
  • LinkedIn : max 10–15 offres consultées/jour, délais aléatoires entre requêtes.
  • Hellowork : usage raisonnable, pas de scraping massif.
  • Ce script est à usage PERSONNEL uniquement.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import re
import time
from typing import Optional
from urllib.parse import urlencode, quote_plus

from playwright.async_api import async_playwright, Page, Browser
from rich.console import Console

from config import SCRAPING_CONFIG, SEARCH_CRITERIA

console = Console()


def _make_id(source: str, url: str) -> str:
    """Génère un ID unique reproductible pour une offre."""
    return hashlib.md5(f"{source}:{url}".encode()).hexdigest()[:12]


async def _human_delay(min_s: float = 1.5, max_s: float = 4.0) -> None:
    """Pause aléatoire pour simuler un comportement humain."""
    await asyncio.sleep(random.uniform(min_s, max_s))


# ─────────────────────────────────────────────
#  HELLOWORK SCRAPER
# ─────────────────────────────────────────────

async def scrape_hellowork(
    page: Page,
    keywords: str,
    location: str,
    max_results: int = 20,
) -> list[dict]:
    """
    Scrape les offres d'alternance sur Hellowork.
    Retourne une liste de dicts JobOffer-compatibles.
    """
    offers = []
    base = SCRAPING_CONFIG["hellowork"]["base_url"]

    params = {
        "k": keywords,
        "l": location,
        "c": "alternance",          # filtre contrat alternance
        "p": 1,
    }
    url = f"{base}?{urlencode(params)}"

    try:
        console.log(f"[cyan]Hellowork:[/cyan] {url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=SCRAPING_CONFIG["timeout"])
        await _human_delay(2, 3)

        # Attente de la liste des offres
        await page.wait_for_selector("[data-testid='job-card'], .job-card, article", timeout=15_000)

        # Scroll pour charger le lazy-load
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, 600)")
            await asyncio.sleep(0.8)

        # Extraction des offres
        cards = await page.query_selector_all("[data-testid='job-card'], .job-card, article.tw-group")

        for card in cards[:max_results]:
            try:
                title_el = await card.query_selector("h2, h3, [data-testid='job-title']")
                company_el = await card.query_selector("[data-testid='job-company'], .company-name, .tw-text-sm")
                location_el = await card.query_selector("[data-testid='job-location'], .location")
                salary_el = await card.query_selector("[data-testid='job-salary'], .salary")
                link_el = await card.query_selector("a")
                contract_el = await card.query_selector("[data-testid='job-contract'], .contract-type")

                title = await title_el.inner_text() if title_el else "N/A"
                company = await company_el.inner_text() if company_el else "N/A"
                loc = await location_el.inner_text() if location_el else location
                salary = await salary_el.inner_text() if salary_el else None
                contract = await contract_el.inner_text() if contract_el else "Alternance"
                href = await link_el.get_attribute("href") if link_el else ""

                if not href:
                    continue

                full_url = f"https://www.hellowork.com{href}" if href.startswith("/") else href

                # Récupération de la description complète
                description = await _get_hellowork_description(page, full_url)

                offer = {
                    "id": _make_id("hellowork", full_url),
                    "source": "hellowork",
                    "title": title.strip(),
                    "company": company.strip(),
                    "location": loc.strip(),
                    "contract_type": contract.strip(),
                    "salary": salary.strip() if salary else None,
                    "description": description,
                    "url": full_url,
                    "posted_date": None,
                }
                offers.append(offer)
                console.log(f"  ✓ [green]{title.strip()[:50]}[/green] — {company.strip()[:30]}")

                await _human_delay(
                    SCRAPING_CONFIG["hellowork"]["delay_between_scrapes"],
                    SCRAPING_CONFIG["hellowork"]["delay_between_scrapes"] + 2,
                )

            except Exception as e:
                console.log(f"  [yellow]⚠ Erreur carte Hellowork : {e}[/yellow]")
                continue

    except Exception as e:
        console.log(f"[red]Erreur Hellowork scraper : {e}[/red]")

    return offers


async def _get_hellowork_description(page: Page, url: str) -> str:
    """Ouvre une page d'offre Hellowork et extrait la description."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=SCRAPING_CONFIG["timeout"])
        await _human_delay(1.5, 2.5)
        desc_el = await page.query_selector(
            "[data-testid='job-description'], .job-description, .offer-description, main"
        )
        if desc_el:
            text = await desc_el.inner_text()
            return text[:3000]  # limite raisonnable
        return ""
    except Exception:
        return ""


# ─────────────────────────────────────────────
#  LINKEDIN SCRAPER
# ─────────────────────────────────────────────

async def scrape_linkedin(
    page: Page,
    keywords: str,
    location: str,
    max_results: int = 15,
) -> list[dict]:
    """
    Scrape les offres d'alternance sur LinkedIn (version non-connecté).

    Note : LinkedIn sans connexion montre moins de détails.
    Pour les candidatures, utilisez le lien direct et postulez manuellement.
    Max recommandé : 10–15 offres/jour.
    """
    offers = []

    # LinkedIn Jobs public (sans connexion)
    params = {
        "keywords": keywords,
        "location": location,
        "f_JT": "I",            # Internship / Alternance
        "f_TP": "1",            # Moins de 24h
        "sortBy": "DD",         # Date
    }
    url = f"https://www.linkedin.com/jobs/search/?{urlencode(params)}"

    try:
        console.log(f"[cyan]LinkedIn:[/cyan] {url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=SCRAPING_CONFIG["timeout"])
        await _human_delay(3, 5)

        # Scroll progressif
        for i in range(4):
            await page.evaluate(f"window.scrollBy(0, {400 + i * 200})")
            await asyncio.sleep(random.uniform(0.5, 1.2))

        # Sélecteurs LinkedIn (peuvent changer — maintenez à jour)
        cards = await page.query_selector_all(
            ".jobs-search__results-list li, "
            ".base-card, "
            "[data-occludable-job-id]"
        )

        console.log(f"  Trouvé {len(cards)} cartes LinkedIn")

        for card in cards[:max_results]:
            try:
                title_el = await card.query_selector(
                    ".base-search-card__title, h3.base-search-card__title, "
                    "[class*='job-title'], h3"
                )
                company_el = await card.query_selector(
                    ".base-search-card__subtitle, h4, [class*='company-name']"
                )
                location_el = await card.query_selector(
                    ".job-search-card__location, [class*='location']"
                )
                date_el = await card.query_selector("time")
                link_el = await card.query_selector("a.base-card__full-link, a[href*='/jobs/view/']")

                title = await title_el.inner_text() if title_el else "N/A"
                company = await company_el.inner_text() if company_el else "N/A"
                loc = await location_el.inner_text() if location_el else location
                date_str = await date_el.get_attribute("datetime") if date_el else None
                href = await link_el.get_attribute("href") if link_el else ""

                if not href or title == "N/A":
                    continue

                # Description (page détail)
                description = await _get_linkedin_description(page, href)

                offer = {
                    "id": _make_id("linkedin", href),
                    "source": "linkedin",
                    "title": title.strip(),
                    "company": company.strip(),
                    "location": loc.strip(),
                    "contract_type": "Alternance",
                    "salary": None,
                    "description": description,
                    "url": href,
                    "posted_date": date_str,
                }
                offers.append(offer)
                console.log(f"  ✓ [green]{title.strip()[:50]}[/green] — {company.strip()[:30]}")

                # Délai respectueux — important pour LinkedIn
                await _human_delay(
                    SCRAPING_CONFIG["linkedin"]["delay_between_scrapes"] + 1,
                    SCRAPING_CONFIG["linkedin"]["delay_between_scrapes"] + 4,
                )

            except Exception as e:
                console.log(f"  [yellow]⚠ Erreur carte LinkedIn : {e}[/yellow]")
                continue

    except Exception as e:
        console.log(f"[red]Erreur LinkedIn scraper : {e}[/red]")

    return offers


async def _get_linkedin_description(page: Page, url: str) -> str:
    """Récupère la description d'une offre LinkedIn."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=SCRAPING_CONFIG["timeout"])
        await _human_delay(2, 3.5)

        # Cliquer "Voir plus" si présent
        see_more = await page.query_selector(
            ".show-more-less-html__button, [aria-label*='more'], button[data-tracking-control-name*='show_more']"
        )
        if see_more:
            await see_more.click()
            await asyncio.sleep(0.8)

        desc_el = await page.query_selector(
            ".show-more-less-html__markup, "
            ".description__text, "
            ".jobs-description__content, "
            "[class*='job-description']"
        )
        if desc_el:
            text = await desc_el.inner_text()
            return text[:3000]
        return ""
    except Exception:
        return ""


# ─────────────────────────────────────────────
#  ORCHESTRATEUR PRINCIPAL
# ─────────────────────────────────────────────

async def run_scraping(
    keywords_list: list[str],
    location: str = "Paris",
    sources: list[str] = ("linkedin", "hellowork"),
    max_per_source: int = 20,
) -> list[dict]:
    """
    Lance le scraping sur toutes les sources configurées.
    Retourne la liste consolidée des offres brutes.
    """
    all_offers: list[dict] = []
    seen_ids: set[str] = set()

    async with async_playwright() as p:
        browser: Browser = await p.chromium.launch(
            headless=SCRAPING_CONFIG["headless"],
            slow_mo=SCRAPING_CONFIG["slow_mo"],
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )

        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
            locale="fr-FR",
            timezone_id="Europe/Paris",
        )
        page = await context.new_page()

        # Bloquer les ressources lourdes inutiles
        await page.route(
            "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,otf}",
            lambda route: route.abort(),
        )

        for keywords in keywords_list:
            console.rule(f"[bold]Recherche : {keywords!r}")

            if "hellowork" in sources:
                hw_offers = await scrape_hellowork(
                    page, keywords, location, max_results=max_per_source
                )
                for o in hw_offers:
                    if o["id"] not in seen_ids:
                        seen_ids.add(o["id"])
                        all_offers.append(o)

            if "linkedin" in sources:
                li_offers = await scrape_linkedin(
                    page, keywords, location, max_results=min(max_per_source, 15)
                )
                for o in li_offers:
                    if o["id"] not in seen_ids:
                        seen_ids.add(o["id"])
                        all_offers.append(o)

        await browser.close()

    console.log(f"\n[bold green]Total offres scrappées (déduplicées) : {len(all_offers)}[/bold green]")
    return all_offers
