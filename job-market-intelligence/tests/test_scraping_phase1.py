from pathlib import Path

from scraping.fallback_data import FALLBACK_OFFERS
from scraping.generate_candidates import generate_candidates
from scraping.runner import (
    parse_dreamjob_article,
    parse_dreamjob_news_sitemap,
    parse_emploisco_feed,
    parse_offer_card,
    parse_public_employment_offers,
    parse_rekrute_apify_item,
    parse_rekrute_offers,
    refresh_catalog,
)
from scraping.storage import LocalDataLake
from etl.pipeline import run_phase2


def test_fallback_offers_are_available():
    assert len(FALLBACK_OFFERS) >= 6
    assert {offer["source"] for offer in FALLBACK_OFFERS} == {"rekrute", "novojob", "dreamjob"}


def test_candidates_generation_creates_file(tmp_path):
    output = tmp_path / "synthetic_candidates.json"
    profiles = generate_candidates(count=100, output_path=output)
    assert len(profiles) == 100
    assert output.exists()
    assert all("skills" in profile for profile in profiles)
    assert all("role" in profile for profile in profiles)


def test_data_lake_writes_raw_json(tmp_path):
    lake = LocalDataLake(tmp_path)
    offer = {"id": "demo-offer", "source": "rekrute", "title": "Data Engineer", "url": "https://example.com/demo-offer"}
    saved = lake.write_raw_json("rekrute", offer, kind="offer")
    assert saved.exists()
    assert saved.parent.exists()
    assert saved.suffix == ".json"


def test_scraper_uses_system_trust_store_for_https():
    import truststore
    import scraping.runner as runner

    adapter = runner.HTTP_SESSION.get_adapter("https://www.emploi-public.ma/")

    assert isinstance(adapter, runner._SystemTrustAdapter)
    assert isinstance(adapter.ssl_context, truststore.SSLContext)


def test_dreamjob_news_sitemap_discovers_real_job_pages():
    sitemap = """<?xml version="1.0"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
            xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
      <url>
        <loc>https://www.dreamjob.ma/emploi/data-engineer-rabat/</loc>
        <news:news>
          <news:publication_date>2026-11-08T15:00:00+00:00</news:publication_date>
          <news:title>Data Engineer à Rabat</news:title>
        </news:news>
      </url>
      <url>
        <loc>https://www.dreamjob.ma/category/offres/</loc>
        <news:news>
          <news:title>Not a job posting</news:title>
        </news:news>
      </url>
    </urlset>"""

    entries = parse_dreamjob_news_sitemap(sitemap)

    assert entries == [{
        "url": "https://www.dreamjob.ma/emploi/data-engineer-rabat/",
        "title": "Data Engineer à Rabat",
        "publication_date": "2026-11-08T15:00:00+00:00",
    }]


def test_dreamjob_sitemap_includes_more_than_ten_job_posts_and_public_jobs():
    urls = [
        f"<url><loc>https://www.dreamjob.ma/emploi/job-{index}/</loc>"
        f"<news:news><news:title>Job {index}</news:title></news:news></url>"
        for index in range(12)
    ]
    urls.extend([
        "<url><loc>https://www.dreamjob.ma/emploi-public/concours-2026/</loc>"
        "<news:news><news:title>Concours de recrutement</news:title></news:news></url>",
        "<url><loc>https://www.dreamjob.ma/emploi-public/resultats-concours/resultats-2026/</loc>"
        "<news:news><news:title>Résultats concours</news:title></news:news></url>",
    ])
    sitemap = (
        '<urlset xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
        + "".join(urls)
        + "</urlset>"
    )

    entries = parse_dreamjob_news_sitemap(sitemap)

    assert len(entries) == 13
    assert any("/emploi-public/concours-2026/" in entry["url"] for entry in entries)
    assert not any("/resultats-concours/" in entry["url"] for entry in entries)


def test_dreamjob_article_uses_observed_content_without_invented_fields():
    article = """<html><article>
      <h1>Recrutement Data Engineer à Rabat en CDI</h1>
      <a href="/emploi/acme-emploi-recrutement/">Acme</a>
      <a href="/secteur/informatique/">Informatique</a>
      <div class="entry-content"><p>Acme recrute un Data Engineer à Rabat.</p>
        <p>Compétences : Python, SQL. Contrat CDI.</p></div>
    </article></html>"""

    offer = parse_dreamjob_article(
        article,
        "https://www.dreamjob.ma/emploi/acme-data-engineer/",
        "Ignored sitemap title",
        "2026-11-08T15:00:00+00:00",
    )

    assert offer["data_quality"] == "real"
    assert offer["title"] == "Recrutement Data Engineer à Rabat en CDI"
    assert offer["company"] == "Acme"
    assert offer["city"] == "Rabat"
    assert offer["sector"] == "Informatique"
    assert offer["salary"] == ""
    assert offer["url"] == "https://www.dreamjob.ma/emploi/acme-data-engineer/"


def test_generic_parser_does_not_invent_missing_offer_data():
    from bs4 import BeautifulSoup
    from scraping.runner import parse_offer_card

    card = BeautifulSoup(
        '<article><h2><a href="/job/data-engineer">Data Engineer</a></h2></article>',
        "html.parser",
    ).article

    offer = parse_offer_card(card, "rekrute")

    assert offer["title"] == "Data Engineer"
    assert offer["url"] == "https://www.rekrute.com/job/data-engineer"
    assert offer["company"] == "Non précisée"
    assert offer["city"] == "Non précisée"
    assert offer["skills"] == []
    assert offer["salary"] == ""


def test_rekrute_parser_extracts_jobs_from_current_listing_markup():
    html = """<ul>
      <li>
        <a href="/acme-emploi-recrutement-123.html">Acme</a>
        <h2><a href="/offre-emploi-data-engineer-recrutement-acme-casablanca-123.html">
          Data Engineer | Casablanca (Maroc)
        </a></h2>
        <p>Acme recherche un Data Engineer confirmé.</p>
        <em>Publication : du 09/11/2026 au 13/12/2026</em>
        <a href="/offres.html?contractType=1">CDI</a>
      </li>
    </ul>"""

    offers = parse_rekrute_offers(html)

    assert len(offers) == 1
    assert offers[0]["source"] == "rekrute"
    assert offers[0]["data_quality"] == "real"
    assert offers[0]["title"] == "Data Engineer | Casablanca (Maroc)"
    assert offers[0]["company"] == "Acme"
    assert offers[0]["city"] == "Casablanca"
    assert offers[0]["contract_type"] == "CDI"
    assert offers[0]["url"] == (
        "https://www.rekrute.com/offre-emploi-data-engineer-recrutement-acme-casablanca-123.html"
    )


def test_rekrute_apify_item_maps_documented_fields_and_rejects_external_urls():
    offer = parse_rekrute_apify_item({
        "jobId": "123",
        "title": "Data Engineer",
        "company": "Acme",
        "location": "Casablanca, Maroc",
        "datePosted": "2026-11-09",
        "descriptionText": "Construire des pipelines de données.",
        "employmentType": "CDI",
        "url": "https://www.rekrute.com/offre-emploi-data-engineer-123.html",
        "scrapedAt": "2026-11-10T12:00:00Z",
    })

    assert offer is not None
    assert offer["source"] == "rekrute"
    assert offer["title"] == "Data Engineer"
    assert offer["company"] == "Acme"
    assert offer["city"] == "Casablanca"
    assert offer["contract_type"] == "CDI"
    assert offer["publication_date"] == "2026-11-09"
    assert parse_rekrute_apify_item({
        "title": "Fake",
        "url": "https://example.com/job",
    }) is None


def test_rekrute_apify_collection_uses_bounded_cost_and_disables_proxy(
    monkeypatch,
    tmp_path,
):
    import scraping.runner as runner

    monkeypatch.setenv("APIFY_API_TOKEN", "test-token")
    monkeypatch.setenv("REKRUTE_APIFY_ENABLED", "true")
    request = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [{
                "title": "Data Engineer",
                "company": "Acme",
                "location": "Rabat",
                "url": "https://www.rekrute.com/jobs/123",
            }]

    def post(url, **kwargs):
        request.update(url=url, **kwargs)
        return FakeResponse()

    monkeypatch.setattr(runner.requests, "post", post)

    offers = runner.collect_site(
        "rekrute",
        LocalDataLake(tmp_path),
        allow_fallback=False,
    )

    assert len(offers) == 1
    assert offers[0]["city"] == "Rabat"
    assert request["json"]["proxyConfiguration"] == {"useApifyProxy": False}
    assert request["params"]["maxItems"] == 20
    assert request["params"]["maxTotalChargeUsd"] == 1.0
    assert request["headers"]["Authorization"] == "Bearer test-token"


def test_public_employment_parser_extracts_real_open_official_notices():
    html = """<a class="card card-scale" href="/fr/concours/details/notice-123">
      <div class="card-body">
        <h2 class="card-title">Technicien de troisième grade</h2>
        <div class="card-text">Ministère de la Santé</div>
      </div>
      <div class="card-footer">
        <div>25 postes</div>
        <div>Limite de dépôt : 31 Décembre 2099 - 16:30</div>
        <div>Date du concours : 10 Janvier 2100</div>
      </div>
    </a>"""

    offers = parse_public_employment_offers(html)

    assert len(offers) == 1
    assert offers[0]["source"] == "emploi_public"
    assert offers[0]["data_quality"] == "real"
    assert offers[0]["title"] == "Technicien de troisième grade"
    assert offers[0]["company"] == "Ministère de la Santé"
    assert offers[0]["city"] == "Maroc"
    assert offers[0]["contract_type"] == "Concours public"
    assert offers[0]["application_deadline"] == "31 Décembre 2099"
    assert offers[0]["url"] == (
        "https://www.emploi-public.ma/fr/concours/details/notice-123"
    )


def test_public_employment_collection_keeps_first_page_if_later_page_times_out(
    monkeypatch,
    tmp_path,
):
    import scraping.runner as runner

    html = """<a class="card card-scale" href="/fr/concours/details/notice-123">
      <h2 class="card-title">Technicien de troisième grade</h2>
      <div class="card-text">Ministère de la Santé</div>
      <div class="card-footer">Limite de dépôt : 31 Décembre 2099</div>
    </a>"""
    calls = 0

    def fetch(url):
        nonlocal calls
        calls += 1
        if calls == 1:
            return html
        raise RuntimeError(f"timeout sur {url}")

    monkeypatch.setattr(runner, "fetch_url", fetch)
    monkeypatch.setattr(runner, "MAX_OFFERS_PER_SITE", 50)

    offers = runner.collect_public_employment(LocalDataLake(tmp_path))

    assert len(offers) == 1
    assert offers[0]["source"] == "emploi_public"


def test_emploisco_rss_parser_extracts_public_job_fields_and_rejects_external_links():
    feed = """<?xml version="1.0"?>
    <rss version="2.0"
      xmlns:content="http://purl.org/rss/1.0/modules/content/">
      <channel>
        <item>
          <title>Développeur Python – Casablanca, Acme</title>
          <link>https://www.emplois.co/developpeur-python-casablanca-acme</link>
          <pubDate>Tue, 10 Nov 2026 15:03:20 +0000</pubDate>
          <category><![CDATA[Acme]]></category>
          <category><![CDATA[Casablanca]]></category>
          <category><![CDATA[CDI]]></category>
          <content:encoded><![CDATA[
            <h3>Entreprise</h3><p><strong>Acme</strong>, entreprise marocaine.</p>
            <h3>Poste</h3><p>Python, SQL et Docker.</p>
          ]]></content:encoded>
        </item>
        <item>
          <title>Offre externe</title>
          <link>https://example.com/job</link>
        </item>
      </channel>
    </rss>"""

    offers = parse_emploisco_feed(feed)

    assert len(offers) == 1
    assert offers[0]["source"] == "emploisco"
    assert offers[0]["title"] == "Développeur Python – Casablanca, Acme"
    assert offers[0]["company"] == "Acme"
    assert offers[0]["city"] == "Casablanca"
    assert offers[0]["contract_type"] == "CDI"
    assert offers[0]["publication_date"] == "2026-11-10"
    assert "Python, SQL et Docker" in offers[0]["description"]


def test_emploisco_collection_reads_rss_pages_and_stops_at_max(monkeypatch, tmp_path):
    import scraping.runner as runner

    def item(index):
        return f"""<item>
          <title>Offre {index}</title>
          <link>https://www.emplois.co/offer-{index}</link>
          <pubDate>Tue, 10 Nov 2026 15:03:20 +0000</pubDate>
          <category><![CDATA[Acme {index}]]></category>
          <category><![CDATA[Rabat]]></category>
          <content:encoded><![CDATA[<h3>Entreprise</h3><p><strong>Acme {index}</strong></p>]]></content:encoded>
        </item>"""

    pages = {
        "https://www.emplois.co/feed/?post_type=job_listing":
            f'<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>{item(1)}</channel></rss>',
        "https://www.emplois.co/feed/?post_type=job_listing&paged=2":
            f'<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>{item(2)}</channel></rss>',
        "https://www.emplois.co/feed/?post_type=job_listing&paged=3":
            '<rss><channel /></rss>',
    }
    calls = []

    def fetch(url):
        calls.append(url)
        return pages[url]

    monkeypatch.setattr(runner, "fetch_url", fetch)
    monkeypatch.setattr(runner, "MAX_OFFERS_PER_SITE", 50)

    offers = runner.collect_emploisco(LocalDataLake(tmp_path))

    assert [offer["id"] for offer in offers] == [
        "emploisco-" + runner.hashlib.sha256(
            "https://www.emplois.co/offer-1".encode("utf-8")
        ).hexdigest()[:16],
        "emploisco-" + runner.hashlib.sha256(
            "https://www.emplois.co/offer-2".encode("utf-8")
        ).hexdigest()[:16],
    ]
    assert len(calls) == 3


def test_refresh_catalog_uses_only_alternative_sources(monkeypatch, tmp_path):
    import scraping.runner as runner

    existing = [
        {
            "id": "old-rekrute",
            "source": "rekrute",
            "data_quality": "real",
            "title": "Ancienne offre",
            "url": "https://www.rekrute.com/old",
        },
        {
            "id": "old-novojob",
            "source": "novojob",
            "data_quality": "real",
            "title": "Offre Novojob",
            "url": "https://www.novojob.com/old",
        },
    ]
    collected_sites = []

    def collect(site_name, _lake, **_kwargs):
        collected_sites.append(site_name)
        if site_name == "emploi_public":
            return [{
                "id": "new-public-notice",
                "source": "emploi_public",
                "data_quality": "real",
                "title": "Concours public",
                "url": "https://www.emploi-public.ma/fr/concours/details/new",
            }]
        if site_name == "emploisco":
            return [{
                "id": "new-emploisco",
                "source": "emploisco",
                "data_quality": "real",
                "title": "Nouvelle offre privée",
                "url": "https://www.emplois.co/new",
            }]
        return [{
            "id": "new-dreamjob",
            "source": "dreamjob",
            "data_quality": "real",
            "title": "Nouvelle offre Dreamjob",
            "url": "https://www.dreamjob.ma/emploi/new/",
        }]

    monkeypatch.setattr(runner, "collect_site", collect)

    result = refresh_catalog(tmp_path, existing)

    assert collected_sites == ["dreamjob", "emploi_public", "emploisco"]
    assert result["updated_sources"] == 3
    assert result["failed_sources"] == 0
    assert set(result["sources"]) == {"dreamjob", "emploi_public", "emploisco"}
    assert result["sources"]["emploi_public"]["status"] == "updated"
    assert {offer["id"] for offer in result["offers"]} == {
        "new-dreamjob",
        "new-public-notice",
        "new-emploisco",
    }


def test_fallback_source_is_preserved_in_normalized_output(tmp_path):
    lake = LocalDataLake(tmp_path)
    lake.write_raw_json(
        "dreamjob",
        {**FALLBACK_OFFERS[0], "data_quality": "fallback"},
        kind="fallback_offer",
    )

    offers = run_phase2(tmp_path, include_non_real=True)

    assert len(offers) == 1
    assert offers[0]["data_quality"] == "fallback"


def test_phase2_excludes_fallback_and_unverified_offers_by_default(tmp_path):
    lake = LocalDataLake(tmp_path)
    lake.write_raw_json(
        "dreamjob",
        {**FALLBACK_OFFERS[0], "data_quality": "fallback"},
        kind="fallback_offer",
    )
    lake.write_raw_json(
        "rekrute",
        {
            "id": "unverified",
            "source": "rekrute",
            "data_quality": "unverified",
            "title": "Example job",
            "url": "https://example.com/demo",
        },
        kind="offer",
    )

    assert run_phase2(tmp_path) == []


def test_etl_uses_only_offer_ids_from_latest_scrape_summary(tmp_path):
    lake = LocalDataLake(tmp_path)
    lake.write_raw_json("dreamjob", {
        "id": "old",
        "source": "dreamjob",
        "data_quality": "real",
        "title": "Ancienne offre",
        "url": "https://www.dreamjob.ma/emploi/old/",
    })
    lake.write_raw_json("dreamjob", {
        "id": "latest",
        "source": "dreamjob",
        "data_quality": "real",
        "title": "Offre actuelle",
        "url": "https://www.dreamjob.ma/emploi/latest/",
    })
    (tmp_path / "scraping_summary.json").write_text(
        '{"catalog_offer_ids":["latest"]}',
        encoding="utf-8",
    )

    offers = run_phase2(tmp_path)

    assert [offer["id"] for offer in offers] == ["latest"]
