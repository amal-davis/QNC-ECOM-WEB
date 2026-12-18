import pytest
from django.template import RequestContext, Template
from django.test import RequestFactory
from django.views.defaults import server_error

from core.models import SiteSettings

BLOCKS = ["title", "meta", "extra_head", "content", "extra_scripts"]


def fill_settings(**values):
    row = SiteSettings.load()
    for name, value in values.items():
        setattr(row, name, value)
    row.save()


@pytest.mark.django_db
def test_home_page_works_with_an_empty_settings_row(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.content.decode()
    assert "<h1>Welcome</h1>" in html
    assert "<title>Home</title>" in html
    # Blank values are hidden: no empty links, labels or address block.
    for hidden in ["tel:", "mailto:", "wa.me", "GSTIN", "<address>", "Facebook", "Phone:"]:
        assert hidden not in html


@pytest.mark.django_db
def test_home_page_shows_filled_settings(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        fill_settings(
            business_name="Test Furniture",
            legal_name="Test Furniture Private Limited",
            address_line1="1 Main Road",
            city="Kochi",
            pincode="682001",
            phone="+914840000000",
            whatsapp_number="+91 94000 00000",
            email="shop@example.com",
            instagram_url="https://instagram.com/test",
            gstin="32AABCT1234C1Z5",
        )
    html = client.get("/").content.decode()
    assert "<h1>Test Furniture</h1>" in html
    assert "<title>Test Furniture</title>" in html
    assert 'href="tel:+914840000000"' in html
    assert 'href="https://wa.me/919400000000"' in html
    assert 'href="mailto:shop@example.com"' in html
    assert "Instagram" in html
    assert "Facebook" not in html
    assert "GSTIN: 32AABCT1234C1Z5" in html
    assert "Kochi, 682001" in html


@pytest.mark.django_db
def test_base_has_skip_link_header_and_footer(client):
    html = client.get("/").content.decode()
    assert '<a class="skip-link" href="#main">Skip to main content</a>' in html
    assert '<main id="main"' in html
    assert '<header class="site-header">' in html
    assert '<footer class="site-footer">' in html


@pytest.mark.django_db
def test_no_links_to_pages_that_do_not_exist(client):
    html = client.get("/").content.decode()
    internal = [part.split('"')[0] for part in html.split('href="')[1:]]
    internal = [link for link in internal if link.startswith("/")]
    assert internal == ["/static/core/base.css", "/"]


@pytest.mark.django_db
@pytest.mark.parametrize("base", ["base.html", "base_fullscreen.html"])
def test_base_templates_have_every_contract_block(base, rf):
    source = (
        "{% extends '"
        + base
        + "' %}"
        + "".join(f"{{% block {name} %}}[{name}]{{% endblock %}}" for name in BLOCKS)
    )
    html = Template(source).render(RequestContext(rf.get("/")))
    for name in BLOCKS:
        assert f"[{name}]" in html
    assert '<header class="site-header">' in html
    if base == "base.html":
        assert '<footer class="site-footer">' in html
    else:
        assert "<footer" not in html
        assert 'class="fullscreen"' in html


@pytest.mark.django_db
def test_context_processor_gives_settings_and_planner_flag(client, settings):
    response = client.get("/")
    assert response.context["site_settings"].pk == 1
    assert response.context["PLANNER_ENABLED"] is settings.PLANNER_ENABLED


@pytest.mark.django_db
def test_404_page(client):
    response = client.get("/no-such-page/")
    assert response.status_code == 404
    html = response.content.decode()
    assert "<h1>Page not found</h1>" in html
    assert 'href="/"' in html
    assert '<meta name="robots" content="noindex">' in html


def test_500_page_needs_no_database_and_shows_no_details():
    # Django renders 500.html without context processors, so it must not need the database.
    # This test has no database access, so a query would fail it.
    response = server_error(RequestFactory().get("/"))
    assert response.status_code == 500
    html = response.content.decode()
    assert "<h1>Something went wrong</h1>" in html
    assert "Traceback" not in html


def test_500_template_renders_without_a_request():
    from django.template.loader import get_template

    html = get_template("500.html").render()
    assert "Something went wrong" in html
