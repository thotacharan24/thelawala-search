"""Compatibility imports for the packaged search engine."""

from thelawala_search.aliases import normalize_text as norm, tokenize as tokens
from thelawala_search.config import PROJECT_ROOT as ROOT
from thelawala_search.engine import SearchEngine, search
from thelawala_search.query_parser import parse_pack_size

Engine = SearchEngine


def size(value: str):
   """Return a legacy tuple representation of a parsed pack size."""
   parsed = parse_pack_size(value)
   if parsed is None:
       return None
   unit = {"mass": "g", "volume": "ml", "count": "pc"}[parsed.dimension]
   return parsed.amount, unit


__all__ = ["Engine", "SearchEngine", "search", "ROOT", "norm", "tokens", "size"]
