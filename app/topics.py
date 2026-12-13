"""Topics the API understands, and how each source expresses them.

arxiv:    arXiv category patterns (https://arxiv.org/category_taxonomy)
openalex: an OpenAlex filter (https://docs.openalex.org/api-entities/works/filter-works);
          field 17 is Computer Science, subfields 17xx/22xx are its parts.
"""

TOPICS = {
    "cs": {
        "label": "All computer science",
        "arxiv": ["cs.*"],
        "openalex": "primary_topic.field.id:17",
    },
    "ai": {
        "label": "AI & machine learning",
        "arxiv": ["cs.AI", "cs.LG"],
        "openalex": "primary_topic.subfield.id:1702",
    },
    "security": {
        "label": "Security",
        "arxiv": ["cs.CR"],
        "openalex": "primary_topic.field.id:17,title_and_abstract.search:security",
    },
    "systems": {
        "label": "Hardware & systems",
        "arxiv": ["cs.AR", "cs.DC", "cs.OS"],
        "openalex": "primary_topic.subfield.id:1708",
    },
    "networks": {
        "label": "Networks",
        "arxiv": ["cs.NI"],
        "openalex": "primary_topic.subfield.id:1705",
    },
    "robotics": {
        "label": "Robotics",
        "arxiv": ["cs.RO"],
        "openalex": "primary_topic.subfield.id:2207,title_and_abstract.search:robot",
    },
    "software": {
        "label": "Software engineering",
        "arxiv": ["cs.SE", "cs.PL"],
        "openalex": "primary_topic.subfield.id:1712",
    },
    "eess": {
        "label": "Electrical engineering",
        "arxiv": ["eess.*"],
        "openalex": "primary_topic.subfield.id:2208",
    },
    "quantum": {
        "label": "Quantum",
        "arxiv": ["quant-ph"],
        "openalex": "title_and_abstract.search:quantum computing",
    },
}


def check(topic: str) -> None:
    """Raise ValueError for an unknown topic name."""
    if topic not in TOPICS:
        raise ValueError(f"Unknown topic '{topic}'. Use one of: {', '.join(TOPICS)}")
