"""Tests for src/source_text.py — pure unit tests, no model calls."""

from src.source_text import html_to_markdown


def test_paragraph():
    result = html_to_markdown("<p>Hello world</p>")
    assert "Hello world" in result


def test_unordered_list_items_preserved():
    result = html_to_markdown("<ul><li>Alpha</li><li>Beta</li></ul>")
    assert "Alpha" in result
    assert "Beta" in result
    # Items should be on separate lines
    assert result.index("Alpha") < result.index("Beta")


def test_nested_list_preserved():
    result = html_to_markdown("<ul><li>Outer<ul><li>Inner</li></ul></li></ul>")
    assert "Outer" in result
    assert "Inner" in result


def test_strong_tag_becomes_bold():
    result = html_to_markdown("<strong>bold text</strong>")
    assert "**bold text**" in result


def test_em_tag_becomes_italic():
    result = html_to_markdown("<em>italic text</em>")
    assert "*italic text*" in result


def test_anchor_tag_stripped_content_kept():
    result = html_to_markdown('<a href="https://example.com">link text</a>')
    assert "link text" in result
    assert "href" not in result
    assert "https://" not in result


def test_img_tag_stripped():
    result = html_to_markdown('<img src="photo.jpg" alt="A house">')
    assert "photo.jpg" not in result
    assert "<img" not in result


def test_empty_string():
    assert html_to_markdown("") == ""


def test_plain_text_unchanged():
    text = "No HTML here at all"
    result = html_to_markdown(text)
    assert text in result
    assert "<" not in result


def test_heading_preserved():
    result = html_to_markdown("<h2>Section Title</h2>")
    assert "Section Title" in result
    assert "<h2" not in result


def test_mixed_content():
    html = "<p>Nice place.</p><ul><li>Pool</li><li>Wifi</li></ul>"
    result = html_to_markdown(html)
    assert "Nice place" in result
    assert "Pool" in result
    assert "Wifi" in result
    assert "<" not in result
