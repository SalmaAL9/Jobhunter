from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import random
import re
import ssl
import time
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
import truststore
from bs4 import BeautifulSoup

from etl.normalization import dedupe_key, is_duplicate, normalize_offer
from .fallback_data import FALLBACK_OFFERS
from .generate_candidates import generate_candidates
from .site_selectors import get_site_config
from .storage import LocalDataLake

DEFAULT_DELAY = float(os.getenv("JOB_MARKET_REQUEST_DELAY_SEC", "2.5"))
USER_AGENT = os.getenv("JOB_MARKET_USER_AGENT", "JobMarketIntelligence/1.0")
MAX_RETRIES = int(os.getenv("JOB_MARKET_MAX_RETRIES", "3"))
LOGGER = logging.getLogger(__name__)
MAX_OFFERS_PER_SITE = int(os.getenv("JOB_MARKET_MAX_OFFERS_PER_SITE", "50"))
ACTIVE_CATALOG_SOURCES = ("dreamjob", "emploi_public", "emploisco")
MOROCCAN_CITIES = (
    "Casablanca", "Rabat", "Marrakech", "Tanger", "Tangier", "Fès", "Fes",
    "Agadir", "Meknès", "Meknes", "Kénitra", "Kenitra", "Oujda", "Tétouan",
    "Tetouan", "Salé", "Sale", "Mohammedia", "El Jadida", "Béni Mellal",
    "Beni Mellal", "Nador", "Laâyoune", "Laayoune", "Dakhla", "Safi",
)


class _SystemTrustAdapter(requests.adapters.HTTPAdapter):
    def __init__(self, *args: Any, **kwargs: Any):
        self.ssl_context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        super().__init__(*args, **kwargs)

    def init_poolmanager(
        self,
        connections: int,
        maxsize: int,
        block: bool = False,
        **pool_kwargs: Any,
    ) -> None:
        pool_kwargs["ssl_context"] = self.ssl_context
        super().init_poolmanager(connections, maxsize, block=block, **pool_kwargs)

    def proxy_manager_for(self, proxy: str, **proxy_kwargs: Any) -> Any:
        proxy_kwargs.setdefault("ssl_context", self.ssl_context)
        return super().proxy_manager_for(proxy, **proxy_kwargs)


HTTP_SESSION = requests.Session()
HTTP_SESSION.mount("https://", _SystemTrustAdapter())


def safe_sleep() -> None:
    delay = random.uniform(DEFAULT_DELAY, DEFAULT_DELAY + 2.5)
    time.sleep(delay)


def fetch_url(url: str) -> str:
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8"}
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            safe_sleep()
            response = HTTP_SESSION.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:  # pragma: no cover - network failure fallback path
            last_error = exc
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Échec HTTP sur {url}: {last_error}")


def extract_text(node: Any | None) -> str:
    if node is None:
        return ""
    text = node.get_text(" ", strip=True)
    return " ".join(text.split())


def parse_offer_card(card: Any, site_name: str) -> dict[str, Any]:
    selectors = get_site_config(site_name)["list_selectors"]

    def pick(selector: str) -> str:
        element = card.select_one(selector)
        if element is None and isinstance(card, BeautifulSoup):
            element = card.select_one(selector)
        return extract_text(element)

    title = pick(selectors["title"])
    company = pick(selectors["company"])
    location = pick(selectors["location"])
    contract = pick(selectors["contract"])
    salary = pick(selectors["salary"])
    description = pick(selectors["description"])
    link = card.select_one(selectors["url"])
    raw_url = link.get("href") if link and link.has_attr("href") else ""
    url = urljoin(get_site_config(site_name)["base_url"], raw_url) if raw_url else ""
    if not title or not url:
        return {}
    offer_id = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]

    return {
        "id": f"{site_name}-{offer_id}",
        "source": site_name,
        "data_quality": "real",
        "title": title,
        "company": company or "Non précisée",
        "city": location or "Non précisée",
        "region": "",
        "sector": "",
        "contract_type": contract or "Non précisé",
        "salary": salary,
        "experience_required": "",
        "education_level": "Non précisé",
        "description": description,
        "skills": [],
        "languages": [],
        "publication_date": "",
        "url": url,
    }


def parse_offers_from_html(site_name: str, html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    selectors = get_site_config(site_name)["list_selectors"]
    cards = soup.select(selectors["job_cards"]) or soup.find_all("article")
    if not cards:
        return []
    offers = []
    for card in cards[:MAX_OFFERS_PER_SITE]:
        offer = parse_offer_card(card, site_name)
        if offer:
            offers.append(offer)
    return offers


def parse_rekrute_offers(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    offers = []
    cards = [
        card for card in soup.select("li")
        if card.select_one("h2 a[href*='/offre-emploi-']") is not None
    ]
    for card in cards[:MAX_OFFERS_PER_SITE]:
        link = card.select_one("h2 a[href*='/offre-emploi-']")
        if link is None:
            continue
        url = urljoin("https://www.rekrute.com/", str(link.get("href") or ""))
        if urlparse(url).netloc.casefold() not in {"www.rekrute.com", "rekrute.com"}:
            continue
        title = extract_text(link)
        if not title:
            continue

        card_text = extract_text(card)
        description_node = card.select_one(
            ".description, .job-description, .offre-description, p"
        )
        description = extract_text(description_node) or card_text
        company_node = card.select_one("a[href*='-emploi-recrutement-']")
        company = extract_text(company_node) or "Non précisée"
        city = next(
            (
                city for city in MOROCCAN_CITIES
                if re.search(rf"\b{re.escape(city)}\b", title, re.IGNORECASE)
            ),
            "Non précisée",
        )
        contract = next(
            (
                value for value in ("CDI", "CDD", "Freelance", "Stage", "Intérim")
                if re.search(rf"\b{re.escape(value)}\b", card_text, re.IGNORECASE)
            ),
            "Non précisé",
        )
        date_match = re.search(
            r"Publication\s*:\s*du\s*(\d{2}/\d{2}/\d{4})",
            card_text,
            re.IGNORECASE,
        )
        offer_id = "rekrute-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        offers.append({
            "id": offer_id,
            "source": "rekrute",
            "data_quality": "real",
            "title": title,
            "company": company,
            "city": city,
            "region": "",
            "sector": "",
            "contract_type": contract,
            "salary": "",
            "experience_required": "",
            "education_level": "Non précisé",
            "description": description,
            "skills": [],
            "languages": [],
            "publication_date": date_match.group(1) if date_match else "",
            "url": url,
        })
    return offers


def parse_rekrute_apify_item(item: dict[str, Any]) -> dict[str, Any] | None:
    title = str(item.get("title") or "").strip()
    raw_url = str(item.get("url") or "").strip()
    parsed_url = urlparse(raw_url)
    if (
        not title
        or parsed_url.scheme != "https"
        or parsed_url.netloc.casefold() not in {"www.rekrute.com", "rekrute.com"}
    ):
        return None

    location = str(item.get("location") or "").strip()
    city = next(
        (
            candidate for candidate in MOROCCAN_CITIES
            if re.search(rf"\b{re.escape(candidate)}\b", location, re.IGNORECASE)
        ),
        location or "Non précisée",
    )
    offer_id = hashlib.sha256(raw_url.encode("utf-8")).hexdigest()[:16]
    return {
        "id": f"rekrute-{offer_id}",
        "source": "rekrute",
        "data_quality": "real",
        "title": title,
        "company": str(item.get("company") or "Non précisée").strip(),
        "city": city,
        "region": "",
        "sector": "",
        "contract_type": str(item.get("employmentType") or "Non précisé").strip(),
        "salary": "",
        "experience_required": "",
        "education_level": "Non précisé",
        "description": str(item.get("descriptionText") or "").strip(),
        "skills": [],
        "languages": [],
        "publication_date": str(item.get("datePosted") or "").strip(),
        "url": raw_url,
    }


def collect_rekrute_apify(lake: LocalDataLake) -> list[dict[str, Any]]:
    token = os.getenv("APIFY_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "REKRUTE_APIFY_ENABLED est actif, mais APIFY_API_TOKEN n'est pas configuré."
        )

    results_wanted = min(
        max(1, int(os.getenv("REKRUTE_APIFY_RESULTS_WANTED", "20"))),
        MAX_OFFERS_PER_SITE,
    )
    max_pages = max(1, int(os.getenv("REKRUTE_APIFY_MAX_PAGES", "5")))
    max_charge_usd = max(
        0.01,
        float(os.getenv("REKRUTE_APIFY_MAX_TOTAL_CHARGE_USD", "1.0")),
    )
    run_input = {
        "keyword": os.getenv("REKRUTE_APIFY_KEYWORD", "software engineer").strip(),
        "location": os.getenv("REKRUTE_APIFY_LOCATION", "Casablanca").strip(),
        "results_wanted": results_wanted,
        "max_pages": max_pages,
        "proxyConfiguration": {"useApifyProxy": False},
    }
    try:
        response = requests.post(
            "https://api.apify.com/v2/acts/parsebird~rekrute-jobs-scraper/"
            "run-sync-get-dataset-items",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "timeout": 300,
                "maxItems": results_wanted,
                "maxTotalChargeUsd": max_charge_usd,
            },
            json=run_input,
            timeout=330,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError(f"Échec de la collecte Rekrute via Apify: {exc}") from exc

    if not isinstance(payload, list):
        raise RuntimeError("Apify a renvoyé un format de résultats inattendu pour Rekrute.")

    offers = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        offer = parse_rekrute_apify_item(item)
        if offer:
            offers.append(offer)
            lake.write_raw_json("rekrute", offer, kind="offer")
        if len(offers) >= results_wanted:
            break
    return offers


FRENCH_MONTHS = {
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
}


def parse_public_employment_offers(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    offers = []
    cards = soup.select("a.card.card-scale[href*='/fr/concours/details/']")
    for card in cards:
        title_node = card.select_one("h2.card-title")
        title = extract_text(title_node)
        raw_url = card.get("href")
        if not title or not raw_url:
            continue

        url = urljoin("https://www.emploi-public.ma/", str(raw_url))
        if urlparse(url).netloc.casefold() != "www.emploi-public.ma":
            continue
        company_node = card.select_one(".card-text")
        company = extract_text(company_node) or "Administration publique"
        card_text = extract_text(card)
        deadline_match = re.search(
            r"Limite\s+de\s+d[eé]p[oô]t\s*:\s*(\d{1,2})\s+([A-Za-zÀ-ÿ]+)\s+(\d{4})",
            card_text,
            re.IGNORECASE,
        )
        if deadline_match:
            day, month_name, year = deadline_match.groups()
            month = FRENCH_MONTHS.get(month_name.casefold())
            if month is not None:
                try:
                    deadline_date = date(int(year), month, int(day))
                except ValueError:
                    deadline = ""
                else:
                    if deadline_date < date.today():
                        continue
                    deadline = f"{day} {month_name} {year}"
            else:
                deadline = ""
        else:
            deadline = ""

        offer_id = "emploi-public-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        offers.append({
            "id": offer_id,
            "source": "emploi_public",
            "data_quality": "real",
            "title": title,
            "company": company,
            "city": "Maroc",
            "region": "Maroc",
            "sector": "Fonction publique",
            "contract_type": "Concours public",
            "salary": "",
            "experience_required": "",
            "education_level": "Non précisé",
            "description": card_text,
            "skills": [],
            "languages": [],
            "publication_date": "",
            "url": url,
            "application_deadline": deadline,
        })
        if len(offers) >= MAX_OFFERS_PER_SITE:
            break
    return offers


def collect_public_employment(lake: LocalDataLake) -> list[dict[str, Any]]:
    base_url = get_site_config("emploi_public")["base_url"]
    offers: list[dict[str, Any]] = []
    for page in range(1, 11):
        url = base_url if page == 1 else f"{base_url}?page={page}"
        try:
            html = fetch_url(url)
        except RuntimeError as exc:
            if not offers:
                raise
            LOGGER.warning(
                "Pagination Emploi Public interrompue après %s offres: %s",
                len(offers),
                exc,
            )
            break
        page_offers = parse_public_employment_offers(html)
        if not page_offers:
            break
        offers.extend(page_offers)
        if len(offers) >= MAX_OFFERS_PER_SITE:
            break

    unique_offers = list({offer["id"]: offer for offer in offers}.values())
    unique_offers = unique_offers[:MAX_OFFERS_PER_SITE]
    for offer in unique_offers:
        lake.write_raw_json("emploi_public", offer, kind="offer")
    return unique_offers


def parse_emploisco_feed(xml_content: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise RuntimeError("Le flux RSS Emplois.co n'est pas un XML valide.") from exc

    offers = []
    for item in root.iter():
        if item.tag.rsplit("}", 1)[-1] != "item":
            continue

        fields: dict[str, str] = {}
        categories: list[str] = []
        for child in item:
            local_name = child.tag.rsplit("}", 1)[-1]
            value = "".join(child.itertext()).strip()
            if local_name == "category":
                categories.append(value)
            elif local_name in {"title", "link", "pubDate", "description", "encoded"}:
                fields[local_name] = value

        title = fields.get("title", "")
        url = fields.get("link", "")
        parsed_url = urlparse(url)
        if (
            not title
            or parsed_url.scheme != "https"
            or parsed_url.netloc.casefold() not in {"www.emplois.co", "emplois.co"}
        ):
            continue

        content = fields.get("encoded") or fields.get("description", "")
        content_soup = BeautifulSoup(content, "html.parser")
        title_company = title.rsplit(",", 1)[-1].strip() if "," in title else ""
        company = next(
            (
                category for category in categories
                if title_company and category.casefold() == title_company.casefold()
            ),
            "",
        )
        if not company:
            company_heading = next(
                (
                    heading for heading in content_soup.select("h1, h2, h3, h4")
                    if extract_text(heading).casefold() == "entreprise"
                ),
                None,
            )
            company_node = company_heading.find_next("strong") if company_heading else None
            markup_company = extract_text(company_node)
            company = next(
                (
                    category for category in categories
                    if markup_company and category.casefold() == markup_company.casefold()
                ),
                "Non précisée",
            )

        category_city = next(
            (
                category for category in categories
                if any(
                    re.search(rf"\b{re.escape(city)}\b", category, re.IGNORECASE)
                    for city in MOROCCAN_CITIES
                )
            ),
            "",
        )
        city = next(
            (
                known_city for known_city in MOROCCAN_CITIES
                if category_city
                and re.search(rf"\b{re.escape(known_city)}\b", category_city, re.IGNORECASE)
            ),
            "Maroc",
        )
        contract = next(
            (
                contract_type for contract_type in (
                    "CDI", "CDD", "Stage", "Stagiaire", "Alternance",
                    "Freelance", "Intérim",
                )
                if any(contract_type.casefold() in category.casefold() for category in categories)
                or contract_type.casefold() in title.casefold()
            ),
            "Non précisé",
        )
        if contract == "Stagiaire":
            contract = "Stage"

        try:
            publication_date = parsedate_to_datetime(fields.get("pubDate", "")).date().isoformat()
        except (TypeError, ValueError, OverflowError):
            publication_date = ""

        offer_id = "emploisco-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        offers.append({
            "id": offer_id,
            "source": "emploisco",
            "data_quality": "real",
            "title": title,
            "company": company,
            "city": city,
            "region": "",
            "sector": "",
            "contract_type": contract,
            "salary": "",
            "experience_required": "",
            "education_level": "Non précisé",
            "description": extract_text(content_soup),
            "skills": [],
            "languages": [],
            "publication_date": publication_date,
            "url": url,
        })
        if len(offers) >= MAX_OFFERS_PER_SITE:
            break
    return offers


def collect_emploisco(lake: LocalDataLake) -> list[dict[str, Any]]:
    feed_url = str(get_site_config("emploisco")["feed_url"])
    offers: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for page in range(1, 11):
        url = feed_url if page == 1 else f"{feed_url}&paged={page}"
        try:
            feed = fetch_url(url)
        except RuntimeError as exc:
            if not offers:
                raise
            LOGGER.warning(
                "Pagination Emplois.co interrompue après %s offres: %s",
                len(offers),
                exc,
            )
            break

        page_offers = parse_emploisco_feed(feed)
        new_offers = [offer for offer in page_offers if offer["url"] not in seen_urls]
        if not new_offers:
            break
        offers.extend(new_offers)
        seen_urls.update(offer["url"] for offer in new_offers)
        if len(offers) >= MAX_OFFERS_PER_SITE:
            break

    unique_offers = offers[:MAX_OFFERS_PER_SITE]
    for offer in unique_offers:
        lake.write_raw_json("emploisco", offer, kind="offer")
    return unique_offers


def parse_dreamjob_news_sitemap(xml_content: str) -> list[dict[str, str]]:
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise RuntimeError("Le sitemap Dreamjob n'est pas un XML valide.") from exc

    def child_text(element: ET.Element, local_name: str) -> str:
        for child in element.iter():
            if child.tag.rsplit("}", 1)[-1] == local_name and child.text:
                return child.text.strip()
        return ""

    entries = []
    for element in root:
        if element.tag.rsplit("}", 1)[-1] != "url":
            continue
        url = child_text(element, "loc")
        parsed_path = urlparse(url).path.casefold()
        if not url.startswith("https://www.dreamjob.ma/"):
            continue
        if not parsed_path.startswith(("/emploi/", "/emploi-public/", "/stage/")):
            continue
        if "/resultats-concours/" in parsed_path:
            continue
        title = child_text(element, "title")
        if not title:
            continue
        entries.append({
            "url": url,
            "title": title,
            "publication_date": child_text(element, "publication_date"),
        })
    return entries[:MAX_OFFERS_PER_SITE]


def parse_dreamjob_article(
    html: str,
    url: str,
    sitemap_title: str,
    publication_date: str,
) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    article = soup.select_one("article")
    title_element = soup.select_one("h1.entry-title, h1")
    title = extract_text(title_element) or sitemap_title
    content = (
        article.select_one(".entry-content, .td-post-content, .jeg_post_content")
        if article else None
    )
    if content is None:
        content = soup.select_one(".entry-content, .td-post-content, .jeg_post_content")
    description = extract_text(content or article)
    if not description:
        raise RuntimeError(f"Aucune description exploitable sur l'annonce {url}")

    normalized_text = f"{title} {description}"
    city = next(
        (city for city in MOROCCAN_CITIES if re.search(rf"\b{re.escape(city)}\b", normalized_text, re.I)),
        "",
    )
    company_link = soup.select_one('a[href*="emploi-recrutement"]')
    company = extract_text(company_link) or "Non précisée"
    sector_link = soup.select_one('a[href*="/secteur/"]')
    sector = extract_text(sector_link) or "Non précisé"
    contract_type = next(
        (
            value for value in ("CDI", "CDD", "Freelance", "Stage", "Alternance")
            if re.search(rf"\b{re.escape(value)}\b", normalized_text, re.I)
        ),
        "Non précisé",
    )
    offer_id = "dreamjob-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return {
        "id": offer_id,
        "source": "dreamjob",
        "data_quality": "real",
        "title": title,
        "company": company,
        "city": city or "Non précisée",
        "region": "À préciser",
        "sector": sector,
        "contract_type": contract_type,
        "salary": "",
        "experience_required": "",
        "education_level": "Non précisé",
        "description": description,
        "skills": [],
        "languages": [],
        "publication_date": publication_date[:10] if publication_date else "",
        "url": url,
    }


def collect_dreamjob(lake: LocalDataLake) -> list[dict[str, Any]]:
    sitemap = fetch_url(get_site_config("dreamjob")["discovery_url"])
    entries = parse_dreamjob_news_sitemap(sitemap)
    offers = []
    for entry in entries:
        try:
            html = fetch_url(entry["url"])
            offer = parse_dreamjob_article(
                html,
                entry["url"],
                entry["title"],
                entry["publication_date"],
            )
        except (RuntimeError, requests.RequestException) as exc:
            LOGGER.warning("Annonce Dreamjob ignorée (%s): %s", entry["url"], exc)
            continue
        lake.write_raw_json("dreamjob", offer, kind="offer")
        offers.append(offer)
    return offers


def collect_site(
    site_name: str,
    lake: LocalDataLake,
    use_fallback: bool = False,
    allow_fallback: bool = True,
) -> list[dict[str, Any]]:
    site_config = get_site_config(site_name)
    offers: list[dict[str, Any]] = []
    if use_fallback:
        if not allow_fallback:
            return offers
        offers = [
            dict(item, data_quality="fallback")
            for item in FALLBACK_OFFERS
            if item["source"] == site_name
        ]
        for offer in offers:
            lake.write_raw_json(site_name, offer, kind="fallback_offer")
        return offers

    try:
        if site_config.get("discovery_type") == "news_sitemap":
            offers = collect_dreamjob(lake)
        elif site_name == "emploi_public":
            offers = collect_public_employment(lake)
        elif site_name == "emploisco":
            offers = collect_emploisco(lake)
        elif (
            site_name == "rekrute"
            and os.getenv("REKRUTE_APIFY_ENABLED", "").strip().casefold() == "true"
        ):
            offers = collect_rekrute_apify(lake)
        elif site_name == "rekrute":
            for url in site_config["fallback_urls"]:
                html = fetch_url(url)
                offers = parse_rekrute_offers(html)
                if offers:
                    break
        else:
            for url in site_config["fallback_urls"]:
                html = fetch_url(url)
                offers = parse_offers_from_html(site_name, html)
                if offers:
                    break
        if offers:
            for offer in offers:
                if offer.get("data_quality") != "real":
                    offer["data_quality"] = "real"
                    lake.write_raw_json(site_name, offer, kind="offer")
            return offers
    except (RuntimeError, requests.RequestException) as exc:
        LOGGER.warning("Collecte réelle impossible pour %s: %s", site_name, exc)
        if not allow_fallback:
            raise RuntimeError(f"Collecte réelle impossible pour {site_name}: {exc}") from exc

    if not allow_fallback:
        raise RuntimeError(f"Aucune offre réelle exploitable trouvée sur {site_name}.")

    fallback_offers = [dict(item, data_quality="fallback") for item in FALLBACK_OFFERS if item["source"] == site_name]
    for offer in fallback_offers:
        lake.write_raw_json(site_name, offer, kind="fallback_offer")
    return fallback_offers


def refresh_catalog(
    lake_root: str | Path,
    existing_offers: list[dict[str, Any]],
) -> dict[str, Any]:
    lake = LocalDataLake(lake_root)
    site_names = ACTIVE_CATALOG_SOURCES
    site_results: dict[str, dict[str, Any]] = {}
    collected_by_site: dict[str, list[dict[str, Any]]] = {}
    existing_by_site: dict[str, list[dict[str, Any]]] = {name: [] for name in site_names}
    for offer in existing_offers:
        source = str(offer.get("source") or "")
        if (
            source in existing_by_site
            and not offer.get("owner_id")
            and offer.get("data_quality") == "real"
        ):
            existing_by_site[source].append(offer)

    updated_sources = 0
    for site_name in site_names:
        try:
            collected = collect_site(
                site_name,
                lake,
                allow_fallback=False,
            )
        except (RuntimeError, requests.RequestException) as exc:
            LOGGER.warning("Actualisation indisponible pour %s: %s", site_name, exc)
            collected_by_site[site_name] = existing_by_site[site_name]
            site_results[site_name] = {
                "status": "stale" if existing_by_site[site_name] else "unavailable",
                "offers": 0,
                "retained": len(existing_by_site[site_name]),
                "error": str(exc),
            }
            continue

        collected_by_site[site_name] = collected
        updated_sources += 1
        site_results[site_name] = {
            "status": "updated",
            "offers": len(collected),
            "retained": 0,
            "error": None,
        }

    combined = [
        offer
        for site_name in site_names
        for offer in collected_by_site[site_name]
    ]
    cleaned: list[dict[str, Any]] = []
    seen: dict[str, dict[str, Any]] = {}
    for raw_offer in combined:
        normalized = normalize_offer(raw_offer)
        if is_duplicate(normalized, seen):
            continue
        cleaned.append(normalized)
        seen[dedupe_key(normalized)] = normalized

    return {
        "offers": cleaned,
        "sources": site_results,
        "updated_sources": updated_sources,
        "failed_sources": sum(result["status"] != "updated" for result in site_results.values()),
        "catalog_offer_ids": [str(offer.get("id")) for offer in cleaned],
    }


def run_pipeline(
    site: str | None = None,
    use_fallback: bool = False,
    candidate_count: int = 1000,
    require_real: bool = False,
) -> dict[str, Any]:
    root = os.getenv("JOB_MARKET_LAKE_ROOT", "data_lake")
    lake = LocalDataLake(root)
    all_sites = list(ACTIVE_CATALOG_SOURCES)
    sites = [site] if site else all_sites
    all_offers: list[dict[str, Any]] = []
    source_summary = {}
    try:
        existing_catalog = json.loads(
            (Path(root) / "processed" / "offers_clean.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        existing_catalog = []
    if not isinstance(existing_catalog, list):
        existing_catalog = []
    for current_site in all_sites:
        if current_site in sites:
            continue
        retained = [
            offer for offer in existing_catalog
            if offer.get("source") == current_site
            and offer.get("data_quality") == "real"
            and not offer.get("owner_id")
        ]
        all_offers.extend(retained)
        source_summary[current_site] = {
            "real_offers": len(retained),
            "fallback_offers": 0,
            "status": "stale" if retained else "not_requested",
        }
    for current_site in sites:
        try:
            site_data = collect_site(
                current_site,
                lake,
                use_fallback=use_fallback,
                allow_fallback=not require_real,
            )
        except RuntimeError as exc:
            LOGGER.warning("Source ignorée pendant la collecte (%s): %s", current_site, exc)
            site_data = []
        source_status = "updated" if site_data else "unavailable"
        if not site_data and require_real:
            site_data = [
                offer for offer in existing_catalog
                if offer.get("source") == current_site
                and offer.get("data_quality") == "real"
                and not offer.get("owner_id")
            ]
            if site_data:
                source_status = "stale"
        all_offers.extend(site_data)
        source_summary[current_site] = {
            "real_offers": sum(item.get("data_quality") == "real" for item in site_data),
            "fallback_offers": sum(item.get("data_quality") == "fallback" for item in site_data),
            "status": source_status,
        }

    candidates = generate_candidates(count=candidate_count, output_path=Path(root) / "candidates" / "synthetic_candidates.json")
    summary = {
        "source_count": len(source_summary),
        "offers_count": len(all_offers),
        "real_offers_count": sum(item.get("data_quality") == "real" for item in all_offers),
        "fallback_offers_count": sum(item.get("data_quality") == "fallback" for item in all_offers),
        "sources": source_summary,
        "catalog_offer_ids": [str(offer.get("id")) for offer in all_offers],
        "candidates_count": len(candidates),
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds"),
    }
    lake.write_json("scraping_summary.json", summary)
    if require_real and not summary["real_offers_count"]:
        raise RuntimeError("Aucune offre réelle n'a pu être collectée; aucune donnée de secours n'a été utilisée.")
    return {"offers": all_offers, "candidates": candidates, "summary": summary}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collecte et stockage des offres Marocaines en mode phase 1.")
    parser.add_argument(
        "--site",
        choices=["all", *ACTIVE_CATALOG_SOURCES],
        default="all",
    )
    parser.add_argument("--fallback", action="store_true", help="Utiliser les offres de secours pour valider le pipeline sans dépendre du réseau")
    parser.add_argument("--require-real", action="store_true", help="Exclure les offres de secours et échouer si aucune offre réelle n'est collectée")
    parser.add_argument("--candidates", type=int, default=1000, help="Nombre de profils synthétiques à générer")
    args = parser.parse_args()

    site_name = None if args.site == "all" else args.site
    result = run_pipeline(
        site=site_name,
        use_fallback=args.fallback,
        candidate_count=args.candidates,
        require_real=args.require_real,
    )
    print(
        f"Collectées {result['summary']['real_offers_count']} offres réelles et "
        f"{result['summary']['fallback_offers_count']} offres de secours; "
        f"{len(result['candidates'])} profils synthétiques."
    )
