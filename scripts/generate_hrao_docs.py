#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Tuple

from rdflib import Graph, RDF, RDFS, OWL, URIRef, Literal
from jinja2 import Environment, FileSystemLoader


# -----------------------------
# Repo discovery
# -----------------------------

def find_repo_root(start: Path) -> Path:
    """
    Walk up from script location until we find data/hrao_declaration.ttl.
    """
    for p in [start] + list(start.parents):
        if (p / "data" / "hrao_declaration.ttl").exists():
            return p
    raise FileNotFoundError(
        "Could not find repo root containing 'data/hrao_declaration.ttl'."
    )


SCRIPT_PATH = Path(__file__).resolve()
REPO_ROOT = find_repo_root(SCRIPT_PATH.parent)

# -----------------------------
# Paths (UPDATED for templates/)
# -----------------------------

TTL_IN = REPO_ROOT / "data" / "hrao_declaration.ttl"
TEMPLATE_IN = REPO_ROOT / "templates" / "hrao.html.jinja"

INDEX_OUT = REPO_ROOT / "index.html"

DOCS_DIR = REPO_ROOT / "docs"
RDF_OUT = DOCS_DIR / "hrao.rdf"
JSONLD_OUT = DOCS_DIR / "hrao.jsonld"
TTL_COPY_OUT = DOCS_DIR / "hrao_declaration.ttl"


# -----------------------------
# Data structures
# -----------------------------

@dataclass
class PropDoc:
    uri: str
    anchor: str
    label_short: str
    comment_short: str
    comment_full: str
    domain: Optional[str] = None
    range: Optional[str] = None
    inverse: Optional[str] = None
    is_symmetric: bool = False
    is_transitive: bool = False


# -----------------------------
# Helpers
# -----------------------------

def _to_str(v) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, (URIRef, Literal)):
        return str(v)
    return str(v)


def _shorten(text: str, max_len: int = 160) -> str:
    t = " ".join((text or "").split())
    if len(t) <= max_len:
        return t
    return t[: max_len - 1].rstrip() + "…"


def _anchor_from_uri(uri: str) -> str:
    if "#" in uri:
        return uri.split("#", 1)[1]
    return uri.rstrip("/").rsplit("/", 1)[-1]


def _sorted_prefixes_block(g: Graph) -> str:
    pairs: List[Tuple[str, str]] = []
    for pfx, ns in g.namespace_manager.namespaces():
        if not pfx:
            continue
        pairs.append((str(pfx), str(ns)))

    pairs.sort(key=lambda x: x[0].lower())
    return "\n".join(f"{p}: {ns}" for p, ns in pairs) + "\n"


# -----------------------------
# Main
# -----------------------------

def main() -> None:
    if not TTL_IN.exists():
        raise FileNotFoundError(f"TTL not found at: {TTL_IN}")
    if not TEMPLATE_IN.exists():
        raise FileNotFoundError(f"Template not found at: {TEMPLATE_IN}")

    g = Graph()
    g.parse(TTL_IN, format="turtle")

    # Ensure docs exists
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # Serializations (published in docs/)
    g.serialize(destination=str(RDF_OUT), format="xml")
    g.serialize(destination=str(JSONLD_OUT), format="json-ld", indent=2)
    TTL_COPY_OUT.write_text(TTL_IN.read_text(encoding="utf-8"), encoding="utf-8")

    # Ontology metadata
    ontology_nodes = list(g.subjects(RDF.type, OWL.Ontology))
    ontology = ontology_nodes[0] if ontology_nodes else None

    ontology_uri = _to_str(ontology) or ""
    ontology_label = _to_str(g.value(ontology, RDFS.label)) if ontology else None
    ontology_comment = _to_str(g.value(ontology, RDFS.comment)) if ontology else None

    # Properties
    props: List[PropDoc] = []

    for p in g.subjects(RDF.type, OWL.ObjectProperty):
        uri = str(p)
        anchor = _anchor_from_uri(uri)

        label = _to_str(g.value(p, RDFS.label)) or anchor
        comment = _to_str(g.value(p, RDFS.comment)) or ""

        domain = _to_str(g.value(p, RDFS.domain))
        rng = _to_str(g.value(p, RDFS.range))
        inverse = _to_str(g.value(p, OWL.inverseOf))

        props.append(
            PropDoc(
                uri=uri,
                anchor=anchor,
                label_short=label,
                comment_short=_shorten(comment),
                comment_full=comment,
                domain=domain,
                range=rng,
                inverse=inverse,
                is_symmetric=(p, RDF.type, OWL.SymmetricProperty) in g,
                is_transitive=(p, RDF.type, OWL.TransitiveProperty) in g,
            )
        )

    props.sort(key=lambda x: x.label_short.lower())

    # Render HTML from templates/
    env = Environment(
        loader=FileSystemLoader(str(REPO_ROOT / "templates")),
        autoescape=True,
    )
    template = env.get_template("hrao.html.jinja")

    html = template.render(
        title=ontology_label or "HRAO Vocabulary",
        heading=ontology_label or "HRAO Vocabulary",
        ontology_uri=ontology_uri,
        ontology_comment=ontology_comment,
        prefix="hrao",
        prefixes_block=_sorted_prefixes_block(g),
        properties=props,
        docs_rdf_path="docs/hrao.rdf",
        docs_jsonld_path="docs/hrao.jsonld",
        docs_ttl_path="docs/hrao_declaration.ttl",
    )

    INDEX_OUT.write_text(html, encoding="utf-8")

    print("✔ Generated:")
    print(f"  - {INDEX_OUT}")
    print(f"  - {RDF_OUT}")
    print(f"  - {JSONLD_OUT}")
    print(f"  - {TTL_COPY_OUT}")


if __name__ == "__main__":
    main()