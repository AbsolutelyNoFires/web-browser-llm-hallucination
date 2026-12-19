from figment import journey, navigation, prompts
from figment.htmlutil import extract_html, stylesheet_of, text_excerpt, title_of
from figment.journey import Journey, Node


def page(title, body="", style=""):
    return f"<!DOCTYPE html><html><head><title>{title}</title><style>{style}</style></head><body>{body}</body></html>"


# ----------------------------------------------------------------- htmlutil

def test_extract_html_strips_fences_reasoning_and_chatter():
    raw = "<think>hmm</think>Sure! Here you go:\n```html\n<!DOCTYPE html><html><body>hi</body></html>\n```\nEnjoy!"
    assert extract_html(raw) == "<!DOCTYPE html><html><body>hi</body></html>"


def test_extract_html_keeps_truncated_documents():
    assert extract_html("<html><body><p>cut off mid") == "<html><body><p>cut off mid"


def test_extract_html_wraps_bare_markup_and_rejects_prose():
    assert "<body>\n<div>x</div>" in extract_html("<div>x</div>")
    assert extract_html("I cannot make web pages.") is None
    assert extract_html("<think>still thinking when the tokens ran out") is None


def test_page_summaries():
    html = page("Shop &amp; Co", "<script>x()</script><h1>Hello</h1> <p>World</p>", "body{color:red}")
    assert title_of(html) == "Shop & Co"
    assert text_excerpt(html) == "Shop & Co Hello World"
    assert "color:red" in stylesheet_of(html)


# --------------------------------------------------------------- navigation

def test_interpret_address():
    assert navigation.interpret_address("baking") == ("search", "baking")
    assert navigation.interpret_address("how to bake bread.com") == ("search", "how to bake bread.com")
    assert navigation.interpret_address("autumnal-ingredients.com/about") == ("url", "https://autumnal-ingredients.com/about")
    assert navigation.interpret_address("http://x.org") == ("url", "http://x.org")
    assert navigation.interpret_address("   ") is None


def test_address_starts_fresh_context():
    node = navigation.from_address("www.pumpkins.com")
    assert node.kind == journey.TYPED and node.parent is None
    search = navigation.from_address("pumpkin bread")
    assert search.kind == journey.SEARCH and search.url == "https://www.google.com/search?q=pumpkin+bread"


def test_search_from_home_and_lucky():
    home = navigation.home_node()
    node = navigation.from_page("https://www.google.com/search?q=baking&btnK=Google+Search", {"kind": "form"}, home)
    assert node.kind == journey.SEARCH and node.parent is None
    assert node.url == "https://www.google.com/search?q=baking"
    lucky = navigation.from_page("https://www.google.com/search?q=Pumpkin+Flour!&btnI=x", None, home)
    assert lucky.kind == journey.LUCKY and lucky.url == "https://www.pumpkinflour.com/"


def test_link_and_form_descriptions_mask_passwords():
    parent = Node("https://shop.com/", journey.LINK, "x", title="Shop")
    link = navigation.from_page("https://shop.com/about", {"kind": "link", "text": "About  us", "href": "https://shop.com/about"}, parent)
    assert link.parent is parent
    assert link.description == 'On "Shop", clicked the link "About us" (https://shop.com/about).'

    info = {"kind": "form", "method": "get", "submitter": "Log in",
            "fields": [["user", "jo", "text"], ["pw", "hunter2", "password"]]}
    form = navigation.from_page("https://shop.com/login?user=jo&pw=hunter2", info, parent)
    assert "hunter2" not in form.description and "hunter2" not in form.url
    assert 'user="jo"' in form.description and '"Log in" button' in form.description


# ------------------------------------------------------------------ journey

def test_history_and_discard():
    j = Journey()
    a, b, c = (Node(u, journey.LINK, u) for u in "abc")
    j.push(a); j.push(b)
    assert j.back() is a and j.can_forward()
    j.push(c)  # navigating from the middle drops the forward list
    assert j.history == [a, c] and not j.can_forward()
    j.discard_current()
    assert j.current is a


# ------------------------------------------------------------------ prompts

def test_prompt_contains_journey_parent_text_and_site_style():
    search = Node("https://www.google.com/search?q=baking", journey.SEARCH, 'Searched Google for "baking".',
                  html=page("baking - Google Search", "Autumnal Ingredients"), title="baking - Google Search")
    site = navigation.from_page("https://www.autumnal-ingredients.com/",
                                {"kind": "link", "text": "Autumnal Ingredients", "href": "https://www.autumnal-ingredients.com/"}, search)
    site.html, site.title = page("Autumnal Ingredients", "Pumpkin flour £4", ".brand{color:orange}"), "Autumnal Ingredients"
    about = navigation.from_page("https://www.autumnal-ingredients.com/about-us",
                                 {"kind": "link", "text": "About us", "href": "https://www.autumnal-ingredients.com/about-us"}, site)

    system, user = prompts.build_messages(about)
    assert system["role"] == "system"
    text = user["content"]
    assert "URL: https://www.autumnal-ingredients.com/about-us" in text
    assert '1. Searched Google for "baking".' in text
    assert '3. On "Autumnal Ingredients", clicked the link "About us"' in text
    assert "Pumpkin flour £4" in text
    assert ".brand{color:orange}" in text


def test_search_prompt_has_results_instructions():
    node = navigation.from_address("baking")
    assert 'search results page for the query "baking"' in prompts.build_messages(node)[1]["content"]
