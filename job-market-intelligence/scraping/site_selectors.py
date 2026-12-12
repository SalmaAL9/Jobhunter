from __future__ import annotations

SITE_CONFIG = {
    "rekrute": {
        "name": "Rekrute",
        "base_url": "https://www.rekrute.com/offres-emploi-maroc.html",
        "discovery_type": "listing",
        "list_selectors": {
            "job_cards": "li",
            "title": "h2 a, h3 a, .job-title a, .title a",
            "company": "a[href*='-emploi-recrutement-']",
            "location": ".location, .ville, .lieu",
            "contract": ".contract, .type-contract, .job-type",
            "salary": ".salary, .remuneration",
            "description": ".description, .job-description, .offre-description, p",
            "url": "h2 a, h3 a, .job-title a, .title a",
        },
        "fallback_urls": [
            "https://www.rekrute.com/offres.html?p=1&s=3&o=1",
        ],
    },
    "novojob": {
        "name": "Novojob",
        "base_url": "https://www.novojob.com/maroc/offres-d-emploi",
        "discovery_type": "listing",
        "list_selectors": {
            "job_cards": "article, .job, .job-offer, .offer-item, .offre-item",
            "title": "h2 a, .title a, .job-title a, .offer-title a",
            "company": ".company, .employer, .company-name",
            "location": ".location, .city, .job-location",
            "contract": ".contract, .job-type, .type",
            "salary": ".salary, .remuneration, .package",
            "description": ".description, .job-description, p",
            "url": "h2 a, .title a, .job-title a, .offer-title a",
        },
        "fallback_urls": [
            "https://www.novojob.com/maroc/offres-d-emploi",
        ],
    },
    "dreamjob": {
        "name": "Dreamjob",
        "base_url": "https://www.dreamjob.ma/emploi/",
        "discovery_type": "news_sitemap",
        "discovery_url": "https://www.dreamjob.ma/news-sitemap.xml",
        "list_selectors": {
            "job_cards": "article, .offer, .job-item",
            "title": "h2 a, .title a, .job-title",
            "company": ".company, .employer, .company-name",
            "location": ".location, .city, .job-location",
            "contract": ".contract, .type, .job-type",
            "salary": ".salary, .remuneration, .package",
            "description": ".description, .job-description, p",
            "url": "h2 a, .title a, .job-title a",
        },
        "fallback_urls": ["https://www.dreamjob.ma/emploi/"],
    },
    "emploi_public": {
        "name": "Emploi Public",
        "base_url": "https://www.emploi-public.ma/fr/concours-liste",
        "discovery_type": "listing",
        "list_selectors": {
            "job_cards": "a.card.card-scale[href*='/fr/concours/details/']",
            "title": "h2.card-title",
            "company": ".card-text",
            "location": "",
            "contract": ".card-type",
            "salary": "",
            "description": ".card-footer",
            "url": "a[href*='/fr/concours/details/']",
        },
        "fallback_urls": ["https://www.emploi-public.ma/fr/concours-liste"],
    },
    "emploisco": {
        "name": "Emplois.co",
        "base_url": "https://www.emplois.co/",
        "discovery_type": "rss_feed",
        "feed_url": "https://www.emplois.co/feed/?post_type=job_listing",
    },
}


def get_site_config(site: str) -> dict:
    if site not in SITE_CONFIG:
        raise ValueError(f"Site inconnu: {site}. Sites supportés: {sorted(SITE_CONFIG)}")
    return SITE_CONFIG[site]
