# Agent IA — Recherche d'Emploi Comptabilité France

Pipeline LangGraph + Claude + Playwright pour automatiser la recherche d'alternance en comptabilité.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    PIPELINE LANGGRAPH                   │
│                                                         │
│  Scraping  →  Filter  →  Fit  →  Adaptation  →  Report │
│  (Playwright)  Agent    Agent     Agent         Agent   │
│  LinkedIn +    (règles)  (Claude  (Claude        (Claude │
│  Hellowork              /100)    adapte docs)    résumé) │
└─────────────────────────────────────────────────────────┘
```

### Les 4 agents

| Agent | Rôle | Technologie |
|-------|------|------------|
| **FilterAgent** | Filtre par contrat, localisation, mots-clés négatifs | Règles + Python |
| **FitAgent** | Score /100 avec détail (compétences, logiciels, formation…) | Claude (Chain of Thought) |
| **AdaptationAgent** | Adapte CV + LM pour chaque offre top | Claude |
| **ReportAgent** | Rapport final + recommandations stratégiques | Claude |

## Installation

### 1. Cloner & environnement virtuel

```bash
git clone <repo>
cd job_agent
python -m venv .venv
source .venv/bin/activate      # Linux/macOS
# .venv\Scripts\activate       # Windows
```

### 2. Dépendances

```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Variables d'environnement

Créez un fichier `.env` à la racine :

```env
ANTHROPIC_API_KEY=sk-ant-api03-...
```

## Configuration

Éditez `config.py` pour personnaliser :

```python
# Profil candidat
CANDIDATE_PROFILE = {
    "name": "Votre Nom",
    ...
}

# Critères de recherche
SEARCH_CRITERIA = SearchCriteria(
    keywords=["assistant comptable alternance", ...],
    location="Paris",
    min_fit_score=50,       # seuil de sélection /100
    max_offers_per_source=20,
)

# Texte brut de votre CV et LM
CV_TEXT = "..."
COVER_LETTER_TEXT = "..."
```

## Utilisation

### Mode test (sans Playwright)
```bash
python main.py --mock
```

### Scraping réel (LinkedIn + Hellowork)
```bash
python main.py
```

### Options
```bash
python main.py --hellowork-only      # Hellowork uniquement
python main.py --linkedin-only       # LinkedIn uniquement
python main.py --min-score 60        # Score minimum 60/100
python main.py --report-only         # Affiche le dernier rapport
```

## Outputs

Les résultats sont sauvegardés dans `output/` :

| Fichier | Contenu |
|---------|---------|
| `rapport_YYYYMMDD_HHMMSS.txt` | Rapport complet avec scores et recommandations |
| `packages_YYYYMMDD_HHMMSS.json` | CV + LM adaptés pour chaque offre top |
| `offres_YYYYMMDD_HHMMSS.csv` | Tableau de toutes les offres analysées |

### Exemple de package JSON

```json
{
  "offer_title": "Assistant Comptable en Alternance",
  "offer_company": "Cabinet Nexia France",
  "fit_score": 82,
  "recommendation": "Postuler",
  "subject_line": "Candidature alternance Assistant Comptable – BTS CG – Septembre 2026",
  "adapted_cv": "...",
  "adapted_cover_letter": "...",
  "key_changes": [
    "Mise en avant de l'expérience Homeland Syndic (copropriété)",
    "Logiciels Cegid et ICS en premier plan",
    "Accroche LM personnalisée pour Nexia"
  ],
  "validated": false
}
```

## Limites & bonnes pratiques

### LinkedIn
- **Maximum 10–15 candidatures/jour** pour éviter les restrictions de compte
- Le scraping sans connexion donne accès à moins d'informations
- Préférez l'extension LinkedIn Easy Apply pour les candidatures
- Les sélecteurs CSS peuvent changer — mettez à jour `playwright_scraper.py` si besoin

### Hellowork
- Usage raisonnable (< 50 offres/session)
- Délais aléatoires intégrés entre les requêtes

### Général
- **Toujours valider manuellement** les documents adaptés avant de postuler
- L'IA peut faire des erreurs — relisez chaque CV/LM adapté
- Le score /100 est indicatif, pas absolu

## Structure du projet

```
job_agent/
├── main.py                  # CLI principal
├── config.py                # Profil + critères + paramètres
├── state.py                 # Schéma d'état LangGraph
├── graph.py                 # Pipeline LangGraph
├── requirements.txt
├── .env                     # API keys (ne pas commiter)
├── agents/
│   ├── __init__.py
│   └── job_agents.py        # Les 4 agents IA
├── scrapers/
│   ├── __init__.py
│   └── playwright_scraper.py # Scraping LinkedIn + Hellowork
└── output/                  # Rapports et packages générés
```

## Dépannage

**Playwright ne trouve pas les éléments :**
Les sélecteurs CSS changent régulièrement. Lancez en mode visible (`headless: False` dans `config.py`) et inspectez manuellement.

**Erreur ANTHROPIC_API_KEY :**
Vérifiez votre fichier `.env` et que la clé est valide sur console.anthropic.com.

**LinkedIn bloque les requêtes :**
Augmentez `slow_mo` et `delay_between_scrapes` dans `config.py`.
