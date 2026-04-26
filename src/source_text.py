from markdownify import markdownify


def html_to_markdown(html: str) -> str:
    """Convert HTML to Markdown, stripping anchor and image tags."""
    return markdownify(html, strip=["a", "img"])
