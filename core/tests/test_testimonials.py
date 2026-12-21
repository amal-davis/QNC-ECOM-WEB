"""What our customers say (S1): the review slider, the sample reviews and the rule that they
never go live (SHOW_SAMPLE_CONTENT), cards in view, controls, keyboard, motion and contrast.
No browser: the markup, CSS and script are checked as text, and widths are worked out."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.template.loader import render_to_string

from core import home_sample
from core.tests.test_contrast import NON_TEXT, TEXT, contrast, read_colours
from core.tests.test_home import get_home, section
from core.tests.test_settings import SERVER_ENV, load_json, load_settings

STATIC = Path(django_settings.BASE_DIR) / "static"
MARKER = 'id="home-reviews"'
NOTE = "Reviews marked Sample are placeholders. Real customer reviews will appear here."


def css():
    return (STATIC / "css" / "home.css").read_text(encoding="utf-8")


def script():
    return (STATIC / "js" / "reviews.js").read_text(encoding="utf-8")


def rule(selector):
    found = re.search(re.escape(selector) + r" \{([^}]*)\}", css())
    assert found, selector
    return found.group(1)


def reviews_html(client):
    html = get_home(client)
    return section(html, MARKER) if MARKER in html else None


def cards_of(html):
    """Each card's HTML, up to the next card or the end of the track."""
    parts = html.split('<div class="reviews__card"')[1:]
    return [
        '<div class="reviews__card"' + part.split('<div class="reviews__controls">')[0]
        for part in parts
    ]


# ---------- The setting ----------


def test_samples_show_in_dev_and_staging_only():
    assert load_json("dev", "s.SHOW_SAMPLE_CONTENT") is True
    assert load_json("staging", "s.SHOW_SAMPLE_CONTENT", **SERVER_ENV) is True
    assert load_json("prod", "s.SHOW_SAMPLE_CONTENT", **SERVER_ENV) is False
    # Staging can turn them off.
    assert (
        load_json("staging", "s.SHOW_SAMPLE_CONTENT", **SERVER_ENV, SHOW_SAMPLE_CONTENT="False")
        is False
    )


def test_production_refuses_to_start_with_samples():
    result = load_settings("prod", **SERVER_ENV, SHOW_SAMPLE_CONTENT="True")
    assert result.returncode != 0
    assert "SHOW_SAMPLE_CONTENT must be False in production" in result.stderr


def test_env_example_and_deployment_name_the_setting():
    base = Path(django_settings.BASE_DIR)
    assert "SHOW_SAMPLE_CONTENT=True" in (base / ".env.example").read_text(encoding="utf-8")
    deployment = (base / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "SHOW_SAMPLE_CONTENT=True" in deployment and "production refuses" in deployment


# ---------- Sample content ----------


def test_six_sample_reviews_all_marked_sample():
    reviews = home_sample.sample_testimonials()
    assert [(r["name"], r["town"], r["rating"]) for r in reviews] == [
        ("Anjali R.", "Thrissur", 5),
        ("Mohammed S.", "Kozhikode", 5),
        ("Divya and Sanjay", "Kochi", 5),
        ("Joseph K.", "Kottayam", 4),
        ("Fathima N.", "Malappuram", 5),
        ("Rajesh P.", "Thiruvananthapuram", 4),
    ]
    assert all(r["is_sample"] for r in reviews)
    assert reviews[3]["stars"] == [True, True, True, True, False]
    assert [r["initial"] for r in reviews] == ["A", "M", "D", "J", "F", "R"]


def test_samples_only_with_the_setting(settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = True
    assert len(home_sample.testimonials()) == 6
    settings.SHOW_SAMPLE_CONTENT = False
    assert home_sample.testimonials() == []
    # Real reviews (S2) still show with the setting False, without samples.
    real = [dict(home_sample.sample_testimonials()[0], is_sample=False)]
    monkeypatch.setattr(home_sample, "real_testimonials", lambda: real)
    assert home_sample.testimonials() == real
    settings.SHOW_SAMPLE_CONTENT = True
    assert [r["is_sample"] for r in home_sample.testimonials()] == [False] + [True] * 6


# ---------- On the home page ----------


@pytest.mark.django_db
def test_section_with_sample_reviews(client, settings):
    settings.SHOW_SAMPLE_CONTENT = True
    html = reviews_html(client)
    assert '<h2 id="home-reviews">What our customers say</h2>' in html
    assert html.count(NOTE) == 1
    assert '<p class="reviews__note"><svg' in html  # The info icon.
    cards = cards_of(html)
    assert len(cards) == 6
    for number, card in enumerate(cards, start=1):
        assert f'role="group" aria-label="{number} of 6"' in card
        assert '<span class="reviews__tag">Sample</span>' in card
        assert '<span class="reviews__quote" aria-hidden="true">&ldquo;</span>' in card
        assert card.count('<svg class="reviews__star') == 5
    first = cards[0]
    assert '<span class="visually-hidden">Rated 5 out of 5</span>' in first
    assert first.count("reviews__star is-full") == 5
    assert '<blockquote class="reviews__text"><p>The sofa looked exactly like' in first
    assert '<span class="reviews__avatar" aria-hidden="true">A</span>' in first
    assert "<b>Anjali R.</b><span>Three seater fabric sofa, Thrissur</span>" in first
    fourth = cards[3]
    assert "Rated 4 out of 5" in fourth and fourth.count("reviews__star is-full") == 4


@pytest.mark.django_db
def test_place_between_showroom_and_help(client, settings, django_capture_on_commit_callbacks):
    from core.tests.test_ui import fill_settings

    settings.SHOW_SAMPLE_CONTENT = True
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(address_line1="1 Main Road", city="Kochi", pincode="682001")
    html = get_home(client)
    assert html.index('id="visit"') < html.index(MARKER) < html.index("Not sure what fits?")


@pytest.mark.django_db
def test_hidden_on_production_settings(client, settings):
    """Production: SHOW_SAMPLE_CONTENT False and, until S2, no real reviews."""
    settings.SHOW_SAMPLE_CONTENT = False
    html = get_home(client)
    assert reviews_html(client) is None
    for word in ("What our customers say", "reviews__tag", NOTE, "reviews.js", "reviews__"):
        assert word not in html, word


@pytest.mark.django_db
def test_real_reviews_have_no_tag_and_no_note(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = False
    real = [dict(r, is_sample=False) for r in home_sample.sample_testimonials()[:2]]
    monkeypatch.setattr(home_sample, "real_testimonials", lambda: real)
    html = reviews_html(client)
    assert len(cards_of(html)) == 2
    assert "Sample" not in html and NOTE not in html


def test_note_shows_once_after_real_reviews():
    real = dict(home_sample.sample_testimonials()[0], is_sample=False)
    html = render_to_string(
        "home/testimonials.html", {"reviews": [real, *home_sample.sample_testimonials()]}
    )
    assert html.count(NOTE) == 1
    assert html.count('<span class="reviews__tag">Sample</span>') == 6


@pytest.mark.django_db
def test_script_loads_only_with_two_or_more_reviews(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = True
    assert '<script src="/static/js/reviews.js" defer></script>' in get_home(client)
    settings.SHOW_SAMPLE_CONTENT = False
    one = [dict(home_sample.sample_testimonials()[0], is_sample=False)]
    monkeypatch.setattr(home_sample, "real_testimonials", lambda: one)
    html = get_home(client)
    assert MARKER in html and "reviews.js" not in html


# ---------- Accessible slider ----------


def test_slider_markup():
    html = render_to_string(
        "home/testimonials.html", {"reviews": home_sample.sample_testimonials()}
    )
    assert (
        '<div class="reviews__slider" role="region" aria-label="Customer reviews" '
        'tabindex="0" data-reviews>'
    ) in html
    # Previous starts disabled; both have names; the count is spoken through a live region.
    assert re.search(r"<button [^>]*data-reviews-prev disabled>", html)
    assert re.search(r"<button [^>]*data-reviews-next>", html)
    assert "Previous reviews</span>" in html and "Next reviews</span>" in html
    assert 'aria-live="polite" data-reviews-status' in html
    assert '<div class="reviews__progress" aria-hidden="true">' in html
    assert "title=" not in html


def test_keyboard_inert_and_announcements():
    js = script()
    assert 'event.key === "ArrowLeft"' in js and 'event.key === "ArrowRight"' in js
    assert 'slider.addEventListener("keydown"' in js
    assert "card.inert = n < index || n >= index + view;" in js
    assert "prev.disabled = index === 0;" in js
    assert "next.disabled = index >= last();" in js
    # No automatic movement.
    for word in ("setInterval", "setTimeout", "autoplay"):
        assert word not in js, word


def test_count_wording():
    js = script()
    assert 'var range = view === 1 ? String(first) : first + "\\u2013" + end;' in js
    assert 'count.textContent = range + " / " + cards.length;' in js


@pytest.mark.parametrize(
    ("screen", "cards", "count"),
    [
        (1440, 3, "1–3 / 6"),
        (1100, 3, "1–3 / 6"),
        (900, 2, "1–2 / 6"),
        (700, 2, "1–2 / 6"),
        (699, 1, "1 / 6"),
        (360, 1, "1 / 6"),
    ],
)
def test_cards_in_view(screen, cards, count):
    # The container is narrower than the screen; the media queries go by the screen.
    gutter = 16 if screen < 901 else 32
    width = min(screen, 1280) - 2 * gutter
    n = 3 if screen >= 1100 else 2 if screen >= 700 else 1
    peek = 1 if n == 1 else 0
    card = (width - 24 * (n - 1 + peek)) / (n + 0.12 * peek)
    fit = int((width + 24 + 1) // (card + 24))
    assert fit == cards
    shown = f"1–{cards} / 6" if cards > 1 else "1 / 6"
    assert shown == count
    if peek:
        # About 12% of the next card shows.
        assert round((width - card - 24) / card, 2) == 0.12


def test_cards_in_view_css():
    rules = css()
    assert "--per-view: 1; --peek-on: 1; --gap: 24px;" in rules
    assert (
        "@media (min-width: 43.75em) { /* 700 px: two cards, no peek */\n"
        "  .reviews__slider { --per-view: 2; --peek-on: 0; }"
    ) in rules
    assert (
        "@media (min-width: 68.75em) { /* 1100 px: three cards */\n"
        "  .reviews__slider { --per-view: 3; }"
    ) in rules
    assert (
        "grid-auto-columns: calc((100% - var(--gap) * (var(--per-view) - 1 + var(--peek-on))) "
        "/ (var(--per-view) + 0.12 * var(--peek-on)));"
    ) in rules


def test_card_and_control_style():
    card = rule(".reviews__card")
    for part in (
        "padding: 2rem;",
        "border: 1px solid var(--color-line);",
        "background: var(--color-panel);",
    ):
        assert part in card, part
    assert "border-radius" not in card and "box-shadow" not in css().split(".reviews")[1]
    text = rule(".reviews__text p")
    for part in ("font-size: var(--text-base);", "font-style: italic;", "line-clamp: 6;"):
        assert part in text, part
    assert "width: 2.75rem; height: 2.75rem; border-radius: 50%; background: var(--color-navy)" in (
        rule(".reviews__avatar")
    )
    button = rule(".reviews__button")
    for part in ("width: 3rem;", "height: 3rem;", "border-radius: 50%;", "background: none;"):
        assert part in button, part
    assert ".reviews__button:disabled { opacity: 0.35; cursor: default; }" in css()
    assert "border: 1px solid var(--color-navy); background: var(--color-white)" in rule(
        ".reviews__tag"
    )


def test_tokens_used_are_the_agreed_sizes():
    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    assert "--text-base: 1.0625rem;" in tokens  # 17 px review text


def test_movement_drag_and_reduced_motion():
    rules = css()
    track = rule(".reviews.is-slider .reviews__track")
    assert "transition: transform 0.5s" in track and "user-select: none;" in track
    assert "touch-action: pan-y;" in rule(".reviews.is-slider .reviews__slider")
    assert ".reviews.is-dragging .reviews__track { transition: none; }" in rules
    reduced = rules[rules.index("@media (prefers-reduced-motion: reduce) {\n  .reviews") :]
    assert "transition: none;" in reduced.split("}")[0] + reduced.split("}")[1]
    # Without JavaScript: sideways scrolling, controls hidden until reviews.js adds is-slider.
    assert "overflow-x: auto; scroll-snap-type: x mandatory;" in rule(".reviews__slider")
    assert "display: none;" in rule(".reviews__controls")
    assert ".reviews.is-slider .reviews__controls { display: flex; }" in rules
    js = script()
    assert 'section.classList.add("is-slider");' in js
    assert "Math.round(-offset / step())" in js  # Letting go snaps to the nearest card.


def test_motion_sets_cards_down_one_after_another():
    home = (STATIC / "js" / "home.js").read_text(encoding="utf-8")
    assert 'mark(".reviews__slider", "", 0, 1);' in home
    assert "(Math.min(index, 3) * 0.09).toFixed(2)" in home
    assert ".motion .reviews__slider.is-in .reviews__card { opacity: 1; transform: none; }" in css()


# ---------- Contrast ----------


@pytest.mark.parametrize(
    ("foreground", "background", "minimum", "used_for"),
    [
        ("ink", "panel", TEXT, "review text"),
        ("muted", "panel", TEXT, "product and town"),
        ("muted", "white", TEXT, "the note"),
        ("navy", "white", TEXT, "the Sample tag and the count"),
        ("white", "navy", TEXT, "the initial in its circle"),
        ("navy", "panel", NON_TEXT, "star outlines"),
        ("navy", "white", NON_TEXT, "button outlines"),
    ],
)
def test_contrast(foreground, background, minimum, used_for):
    colours = read_colours()
    assert contrast(colours[foreground], colours[background]) >= minimum, used_for


def test_stars_carry_a_navy_outline():
    """Amber fails on the panel, so the navy outline carries the stars' contrast."""
    colours = read_colours()
    assert contrast(colours["amber"], colours["panel"]) < NON_TEXT
    star = rule(".reviews__star")
    assert "stroke: var(--color-navy); stroke-width: 1.5;" in star and "fill: none;" in star
    assert ".reviews__star.is-full { fill: var(--color-amber); }" in css()


# ---------- /ui/ ----------


@pytest.mark.django_db
def test_ui_preview_shows_the_slider(client, settings):
    settings.DEBUG = True
    html = client.get("/ui/").content.decode()
    assert '<a href="#ui-reviews">What our customers say</a>' in html
    slider = section(html, 'id="ui-reviews-slider"')
    assert len(cards_of(slider)) == 6 and NOTE in slider
    assert '<script src="/static/js/reviews.js" defer></script>' in html
