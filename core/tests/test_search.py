"""The search results page (S1, PRD page 8, docs/DESIGN.md section 8.14): /shop/search/?q=.
Every test runs on both sources of products."""

import re
from html import escape
from pathlib import Path
from urllib.parse import quote_plus

import pytest
from django.conf import settings as django_settings

from catalog import database, sample, search
from catalog.tests.factory import copy_samples
from core.models import SiteSettings

URL = "/shop/search/"
BASE_DIR = Path(django_settings.BASE_DIR)


@pytest.fixture(autouse=True, params=["sample", "database"])
def source(request, db, settings, monkeypatch):
    """Every test here runs twice: on the samples, and on the same products in the database, with
    the sample discounts as their prior prices."""
    settings.CATALOGUE_SOURCE = request.param
    if request.param == "database":
        prior = copy_samples()
        monkeypatch.setattr(database, "prior_prices", lambda: prior)


@pytest.fixture
def samples_on(settings):
    settings.SHOW_SAMPLE_CONTENT = True


def get(client, query="", status=200):
    response = client.get(URL + (f"?{query}" if query else ""))
    assert response.status_code == status, query
    return response.content.decode()


def cards(html):
    return re.findall(r'<a class="product-card__link" href="([^"]+)"', html)


def heading(html):
    found = re.findall(r"<h1>(.*?)</h1>", html, re.S)
    assert len(found) == 1
    return re.sub(r"<[^>]+>", "", found[0])


def count(html):
    return re.search(r'<p class="shop-bar__count">(\d+) products?</p>', html).group(1)


def slugs(query):
    return search.search(search.clean(query)).slugs


def product(slug):
    return sample.get_product(slug)


# ---------- What matches ----------


@pytest.mark.parametrize(
    "query, check",
    [
        ("recliner", lambda p: "recliner" in p.name.lower()),  # name
        ("filing cabinets", lambda p: p.sub == "filing-cabinets"),  # product type
        ("accessories", lambda p: p.category == "accessories"),  # category
        ("sheesham", lambda p: "Sheesham" in p.material or "sheesham" in p.name.lower()),
        ("navy", lambda p: p.colour == "Navy" or "navy" in p.name.lower()),
        ("powder coated", lambda p: p.material == "Steel"),  # finish
        ("queen", lambda p: p.size == "Queen" or "queen" in p.name.lower()),  # size
    ],
)
def test_each_field(query, check):
    found = slugs(query)
    assert found
    assert all(check(product(slug)) for slug in found)


def test_a_variant_size_matches():
    # "King" is only a variant of this bed.
    assert "sheesham-wood-bed-with-headboard" in slugs("king bed")


def test_every_word_must_match_in_any_order():
    found = slugs("navy sofa")
    assert found and found == slugs("Sofa,  NAVY!")
    assert set(found) == set(slugs("navy")) & set(slugs("sofa"))
    assert slugs("navy sofa purple") == []


@pytest.mark.parametrize(
    "one, other",
    [
        ("sofa", "sofas"),
        ("almirah", "almirahs"),
        ("bookshelf", "bookshelves"),
        ("three seater", "3-seater"),
        ("two door almirah", "2 door almirahs"),
        ("150cm", "150 cm"),
        ("table for the study", "study table"),
    ],
)
def test_words_that_are_the_same(one, other):
    assert slugs(one)
    assert slugs(one) == slugs(other)


def test_whole_words_first_then_the_start():
    assert slugs("almi") == slugs("almirah")
    assert not [s for s in slugs("cot") if "cushion" in s or "cotton" in s]
    assert slugs("cotton")
    # A single letter or a number never matches the start of a word.
    assert slugs("s") == []
    assert slugs("15") == []


# ---------- Other names ----------


def test_the_agreed_other_names():
    assert search.OTHER_NAMES == {
        "gray": ["grey"],
        "couch": ["sofa"],
        "settee": ["sofa"],
        "diwan": ["sofa"],
        "divan": ["sofa"],
        "cupboard": ["almirah", "wardrobe"],
        "alamara": ["almirah", "wardrobe"],
        "cot": ["bed"],
        "kattil": ["cot", "bed"],
        "bed": ["cot"],
        "teapoy": ["coffee table"],
        "kasera": ["chair"],
        "mesha": ["table"],
        "dining set": ["dining table"],
        "കട്ടിൽ": ["cot", "bed"],
        "അലമാര": ["almirah", "wardrobe"],
        "കസേര": ["chair"],
        "മേശ": ["table"],
    }


@pytest.mark.parametrize("name, also", search.OTHER_NAMES.items())
def test_every_other_name_finds_products(name, also):
    found = set(slugs(name))
    assert found
    for other in also:
        phrase = search.words(other)
        same = {e.slug for e in search._index() if e.phrase_level(phrase)}
        assert same and same <= found, other


def test_other_names_with_more_words_and_plurals():
    assert slugs("gray sofa") == slugs("grey sofa")
    assert slugs("settees") == slugs("sofa")
    # "dining set" is one name, also inside a longer search.
    assert "six-seater-sheesham-dining-table" in slugs("6 seater dining sets")
    assert slugs("teapoy") == slugs("coffee table")


def test_own_word_comes_before_another_name():
    cots = slugs("cot")
    assert cots[0] == "single-steel-cot-black"
    assert cots.index("kids-cot-with-drawers-white") < cots.index("king-size-teak-bed")
    beds = slugs("bed")
    assert beds.index("king-size-teak-bed") < beds.index("single-steel-cot-black")
    # The closest other name first.
    kattil = slugs("kattil")
    assert kattil.index("single-steel-cot-black") < kattil.index("king-size-teak-bed")


@pytest.mark.parametrize(
    "word, same",
    [("കട്ടിൽ", "kattil"), ("അലമാര", "alamara"), ("കസേര", "kasera"), ("മേശ", "mesha")],
)
def test_malayalam_script(word, same):
    assert search.words(word) == [word]  # its vowel signs stay in the word
    assert slugs(word) and slugs(word) == slugs(same)


def test_malayalam_letters_from_older_keyboards():
    old = "കട്ടിൽ".replace("\u0d7d", "\u0d32\u0d4d\u200d")
    assert old != "കട്ടിൽ"
    assert slugs(search.clean(old)) == slugs("കട്ടിൽ")


@pytest.mark.django_db
def test_malayalam_word_on_the_page(client):
    html = get(client, "q=" + quote_plus("മേശ"))
    assert heading(html) == "Results for “മേശ”"
    assert int(count(html)) == len(slugs("mesha"))


# ---------- SKU, order ----------


@pytest.mark.parametrize("query", ["SOF-0012", "sof-0012", "sof0012", " SOF 0012 "])
def test_sku_of_a_product(query):
    assert slugs(query) == ["carved-wooden-sofa-with-cushions"]


@pytest.mark.django_db
def test_full_variant_sku_opens_that_variant(client):
    page, variant = sample.variants_by_sku(["STL-0017-183"])["STL-0017-183"]
    html = get(client, "q=stl-0017-183")
    assert cards(html) == [f"/product/{page.product.slug}/?variant=STL-0017-183"]
    # The start of a SKU opens the product.
    assert cards(get(client, "q=STL-0017")) == [f"/product/{page.product.slug}/"]


def test_start_of_a_sku_finds_all_of_them():
    assert len(slugs("SOF-001")) > 1
    assert all(product(s).category == "sofas" for s in slugs("SOF-001"))
    assert search.find_sku("SOF") == {}  # letters alone are a word, not a SKU
    assert search.find_sku("0012") == {}


@pytest.mark.parametrize("query", ["table", "tables", "mesha", "മേശ"])
def test_tables_before_table_lamps(query):
    found = [product(s) for s in slugs(query)]
    tables = [i for i, p in enumerate(found) if p.sub.endswith("tables")]
    lamps = [i for i, p in enumerate(found) if p.sub == "table-lamps"]
    assert tables and lamps  # the lamps are still there
    assert {"dining-tables", "study-tables"} <= {p.sub for p in found}
    # Every table comes before everything that only has the word in its name.
    assert tables == list(range(len(tables)))
    assert max(tables) < min(lamps)


def test_what_a_product_type_is():
    assert search._kinds("Table lamps") == [["table", "lamp"]]
    assert search._kinds("Cots and beds") == [["cot"], ["bed"]]
    # "lamp" is what a table lamp is.
    assert {product(s).sub for s in slugs("lamp")} >= {"table-lamps", "floor-lamps"}


def test_best_match_order():
    entries = {e.slug: e for e in search._index()}
    for query in ("teak", "wooden sofa", "navy"):
        found = slugs(query)
        scores = [sum(t.score(entries[s]) for t in search.terms(query)) for s in found]
        assert scores == sorted(scores, reverse=True), query
        assert len(set(scores)) > 1, query
    # Ties keep the Featured order.
    featured = [p.slug for p in sample.sample_products()]
    found = slugs("recliner")
    assert found == sorted(found, key=featured.index)


# ---------- The page: results, filters, sort, pages ----------


@pytest.mark.django_db
def test_results(client):
    html = get(client, "q=navy+sofa")
    assert heading(html) == "Results for “navy sofa”"
    assert int(count(html)) == len(slugs("navy sofa")) == len(cards(html))
    assert cards(html) == [sample.product_url(s) for s in slugs("navy sofa")]
    assert len(re.findall(r"\d+ products?</p>", html)) == 1  # the count shows once
    assert "planner-band" not in html
    # Both search boxes keep the words, with the limit.
    boxes = re.findall(r'<input id="[^"]+" type="search" name="q"[^>]*>', html)
    assert len(boxes) == 2
    for box in boxes:
        assert 'value="navy sofa"' in box
        assert f'maxlength="{search.MAX_LENGTH}"' in box


@pytest.mark.django_db
def test_other_pages_have_an_empty_box(client):
    box = re.search(r'<input id="site-search-input"[^>]*>', client.get("/").content.decode())[0]
    assert "value=" not in box
    assert 'maxlength="100"' in box


@pytest.mark.django_db
def test_twenty_one_a_page_and_links_keep_the_search(client, samples_on):
    first = get(client, "q=sofa&price=5000-75000&sort=price_asc")
    total = int(count(first))
    assert len(cards(first)) == 21 < total
    assert 'href="?q=sofa&amp;price=5000-75000&amp;sort=price_asc&amp;page=2"' in first
    second = get(client, "q=sofa&price=5000-75000&sort=price_asc&page=2")
    assert len(cards(second)) == total - 21
    assert f"Showing 22–{total} of {total} products" in second
    assert not set(cards(first)) & set(cards(second))


@pytest.mark.django_db
def test_filters_keep_the_search(client, samples_on):
    html = get(client, "q=bed&type=steel&price=1000-20000&discount=10&sort=price_asc")
    assert '<form class="filters__form" method="get" action="/shop/search/">' in html
    assert '<input type="hidden" name="q" value="bed">' in html
    # Every chip, "Clear" and sort link stays on the search.
    links = re.findall(
        r'<a class="(?:chip chip--remove|filters__clear|filters__clear-all|sort__option|'
        r'shop-chosen__clear)" href="([^"]+)"',
        html,
    )
    assert len(links) > 8
    assert all(link.startswith("/shop/search/?q=bed") for link in links), links
    assert "/shop/search/?q=bed&amp;sort=price_asc" in links  # Clear all keeps the sort


@pytest.mark.django_db
def test_one_type_stays_on_the_search(client):
    html = get(client, "q=bed&type=steel")
    found = [product(s) for s in slugs("bed")]
    assert int(count(html)) == sum(1 for p in found if p.category == "steel")
    # Only the categories with results are offered.
    offered = set(re.findall(r'type="checkbox" name="type" value="([^"]+)"', html))
    assert offered == {p.category for p in found} != set(sample.CATEGORIES)


@pytest.mark.django_db
def test_sort(client):
    html = get(client, "q=sofa")
    assert '<span class="sort__current">: Best match</span>' in html
    assert ">Featured<" not in html
    prices = [
        product(url.split("/")[2]).price for url in cards(get(client, "q=sofa&sort=price_desc"))
    ]
    assert prices == sorted(prices, reverse=True)
    # An unknown sort is the best match.
    assert cards(get(client, "q=sofa&sort=x")) == cards(html)


@pytest.mark.django_db
def test_price_drop_downs_without_javascript(client):
    response = client.get(URL + "?q=navy+sofa&type=sofas&price_min=5000&price_max=")
    assert response.status_code == 302
    assert response["Location"] == "/shop/search/?q=navy+sofa&type=sofas&price=5000-"


@pytest.mark.django_db
def test_filters_that_leave_nothing(client):
    html = get(client, "q=sofa&price=1-2")
    assert heading(html) == "Results for “sofa”"
    assert "No products match these filters" in html
    assert re.search(r'href="/shop/search/\?q=sofa"[^>]*>Clear filters<', html)


# ---------- Empty, nothing found ----------


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["", "q=", "q=+++", "q=%00", "price=1-2"])
def test_empty_search(client, query):
    html = get(client, query)
    assert heading(html) == "Search our products"
    assert 'class="search-box"' in html
    for slug, label in sample.top_links():
        assert f'<a class="chip" href="/shop/{slug}/">{label}</a>' in html
    assert not cards(html)
    assert "Try one word" not in html


@pytest.mark.django_db
def test_nothing_found_has_next_steps(client):
    html = get(client, "q=purple+Velvet+sofa")
    assert heading(html) == "No products found for “purple Velvet sofa”"
    assert 'class="search-box"' in html  # at every width
    assert "Browse by category" in html
    assert "Not sure what fits?" in html
    words = re.findall(
        r'<a class="chip" href="/shop/search/\?q=([^"]+)">'
        r'<span class="code">([^<]+)</span> \((\d+)',
        html,
    )
    assert words == [
        ("Velvet", "Velvet", str(len(slugs("velvet")))),
        ("sofa", "sofa", str(len(slugs("sofa")))),
    ]
    # Each link shows as many as it says.
    assert count(get(client, "q=Velvet")) == words[0][2]


@pytest.mark.django_db
def test_one_unknown_word_has_no_word_links(client):
    html = get(client, "q=purple")
    assert "Try one word" not in html
    assert "Browse by category" in html


# ---------- What people type ----------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "text",
    [
        "<script>alert(1)</script>",
        '"><img src=x onerror=alert(1)>',
        "' OR 1=1 --",
        "100% _ \\ *",
        "{{ settings.SECRET_KEY }}",
        "സോഫ കട്ടിൽ",
        "🛋️",
        "</script><b>",
    ],
)
def test_special_characters_are_plain_text(client, text):
    html = get(client, "q=" + quote_plus(text))
    assert f'<span class="code">{escape(text)}</span>' in html
    assert f'value="{escape(text)}"' in html
    if escape(text) != text:
        assert text not in html


@pytest.mark.django_db
def test_escaped_with_results_too(client):
    html = get(client, "q=" + quote_plus('sofa ">< &'))
    assert cards(html)
    assert 'Results for “<span class="code">sofa &quot;&gt;&lt; &amp;</span>”' in html
    assert 'sofa ">' not in html
    assert "/shop/search/?q=sofa+%22%3E%3C+%26" in html


@pytest.mark.django_db
def test_very_long_searches(client):
    html = get(client, "q=" + "w" * 5000)
    assert "w" * 101 not in html  # cut before it reaches any link or box
    assert heading(html) == f"No products found for “{'w' * 60}…”"
    assert f'value="{"w" * 100}"' in html
    # Only the first 8 words count.
    assert slugs("sofa " * 8 + "purple")
    assert slugs("sofa " * 7 + "purple") == []
    long = get(client, "q=" + "sofa+" * 2000 + "&page=2")
    assert "sofa " * 21 not in long


def test_clean_and_shown():
    assert search.clean(None) == ""
    assert search.clean("  navy \n\t sofa\x00 ") == "navy sofa"
    assert len(search.clean("ab " * 100)) <= 100
    assert search.shown("x" * 60) == "x" * 60
    assert search.shown("x" * 61) == "x" * 60 + "…"


@pytest.mark.django_db
def test_only_get(client):
    assert client.post(URL, {"q": "sofa"}).status_code == 405


# ---------- Privacy and search engines ----------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query", ["", "q=navy+sofa", "q=sofa&page=2", "q=purple", "q=sofa&price=1-2"]
)
def test_never_indexed_and_no_words_in_the_head(client, query):
    html = get(client, query)
    head = html[: html.index("</head>")]
    assert '<meta name="robots" content="noindex, follow">' in head
    name = SiteSettings.load().business_name or "QNC Interior"
    assert re.findall(r"<title>(.*?)</title>", html) == [f"Search results | {name}"]
    for word in ("navy", "sofa", "purple"):
        assert word not in head.lower(), word
    assert "canonical" not in head
    assert "og:" not in head
    assert "application/ld+json" not in html


@pytest.mark.django_db
def test_search_words_are_never_saved_or_logged(client, caplog):
    client.get(URL + "?q=zebrawood+sofa")
    assert "zebrawood" not in caplog.text
    assert not client.session.items()
    for name in ("views.py", "search.py"):
        source = (BASE_DIR / "catalog" / name).read_text(encoding="utf-8")
        assert "logging" not in source and "request.session" not in source, name


# ---------- Markup ----------


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["", "q=navy+sofa", "q=purple+sofa"])
def test_unique_ids_and_labels(client, query):
    html = get(client, query)
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    assert '<label for="search-again">' in html
    # Two search forms, so this one has its own name.
    assert 'role="search" aria-label="Search again"' in html


@pytest.mark.django_db
def test_own_box_only_on_phones_when_there_are_results(client):
    assert "search-box--small-only" in get(client, "q=sofa")
    assert "search-box--small-only" not in get(client, "q=purple")
    css = (BASE_DIR / "static" / "css" / "shop.css").read_text(encoding="utf-8")
    assert "@media (min-width: 56.3125em) {\n  .search-box--small-only { display: none; }" in css


@pytest.mark.django_db
def test_no_filters_or_scripts_without_results(client):
    html = get(client, "q=purple")
    assert "data-filters" not in html
    assert "js/shop.js" not in html
