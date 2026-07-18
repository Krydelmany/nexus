"""Testes do linter de design-time (html_lint.lint_html)."""
from html_lint import lint_html


def _joined(html: str) -> str:
    return " | ".join(lint_html(html))


def test_clean_widget_has_no_warnings():
    html = (
        "<style>body{background:var(--bg);color:var(--text-primary)}</style>"
        "<div class='clock'>12:00</div>"
    )
    assert lint_html(html) == []


def test_empty_html_warns():
    assert lint_html("") == ["HTML vazio."]
    assert lint_html("   ") == ["HTML vazio."]


def test_overflow_scroll_is_flagged():
    html = "<style>.list{overflow-y:scroll}</style><div class='list'>itens</div>"
    assert any("overflow" in w for w in lint_html(html))


def test_overflow_auto_is_flagged():
    html = "<div style='overflow: auto'>x</div>"
    assert any("overflow" in w for w in lint_html(html))


def test_fetch_is_flagged():
    html = "<div>x</div><script>fetch('https://api.x/y').then(r=>r.json())</script>"
    assert any("fetch" in w for w in lint_html(html))


def test_localstorage_and_sessionstorage_flagged():
    assert any("localStorage" in w for w in lint_html("<div>x</div><script>localStorage.setItem('a',1)</script>"))
    assert any("sessionStorage" in w for w in lint_html("<div>x</div><script>sessionStorage.getItem('a')</script>"))


def test_external_image_is_flagged():
    html = "<img src='https://example.com/a.png'>"
    assert any("img" in w.lower() for w in lint_html(html))


def test_external_css_url_is_flagged():
    html = "<div>x</div><style>.b{background:url('http://x/y.png')}</style>"
    assert any("url(http" in w for w in lint_html(html))


def test_google_fonts_link_is_not_flagged_as_external():
    # <link> de Google Fonts é permitido (CSS não é bloqueado pelo sandbox) — não deve acusar.
    html = (
        "<link href='https://fonts.googleapis.com/css2?family=Outfit' rel='stylesheet'>"
        "<div>Olá</div>"
    )
    assert lint_html(html) == []


def test_empty_body_with_only_style_warns():
    # Só CSS, sem conteúdo visível: o <style> não deve mascarar o body vazio.
    html = "<style>body{background:var(--bg)} .x{color:red}</style>"
    assert any("conteúdo visível" in w for w in lint_html(html))


def test_svg_only_counts_as_visual_content():
    html = "<style>body{background:var(--bg)}</style><svg width='100' height='100'><circle r='40'/></svg>"
    assert lint_html(html) == []


def test_multiple_problems_accumulate():
    html = (
        "<div style='overflow:scroll'>x</div>"
        "<script>fetch('http://x')</script>"
        "<img src='https://y/z.png'>"
    )
    warnings = lint_html(html)
    assert len(warnings) >= 3
