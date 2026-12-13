"""External paper sources. Each returns papers as plain dicts with the same keys:
source, id, title, authors, summary, published, categories, url, pdf_url."""


class SourceUnavailable(Exception):
    """A source did not answer, or answered with something we cannot use."""
