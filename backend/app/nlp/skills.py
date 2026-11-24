"""
Taxonomy-driven skill extraction.

Pipeline
  1. spaCy tokenizer + two PhraseMatchers (case-insensitive and exact-case) built
     from skill_taxonomy.json (canonical names + aliases).
  2. Overlap resolution (longest span wins, so "C++" beats "C").
  3. Context-aware filtering for ambiguous terms ("Go", "R", "Spark", "node"...):
     kept only when supporting context words occur nearby or the mention sits in
     a skills list.
  4. Negation filter ("no experience with X").
  5. Evidence typing per mention: 'applied' (inside a descriptive sentence),
     'listed' (skills list / skills section), plus proficiency cues.

The extractor is deterministic and its configuration (taxonomy + rules) is
exported to models/skill_extractor.pkl by the training pipeline.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

import spacy
from spacy.matcher import PhraseMatcher
from spacy.tokens import Span
from spacy.util import filter_spans

TAXONOMY_PATH = Path(__file__).with_name("skill_taxonomy.json")
CONTEXT_WINDOW = 12
_NEGATIONS = {"no", "not", "without", "lack", "lacking", "never"}
_ADVANCED = re.compile(r"\b(expert|advanced|proficient|proficiency|strong|extensive|deep)\b", re.I)
_BASIC = re.compile(r"\b(familiar|familiarity|basic|beginner|exposure|learning|introductory|working knowledge)\b", re.I)
_GLUED_TOKEN = re.compile(r"\S*(?:[a-z][A-Z]|[A-Z]{2}[a-z]|[).,;][A-Za-z])\S*")
_CAMEL_SPLIT = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[).,;])(?=[A-Za-z])|(?<=[A-Za-z])(?=/)|(?<=/)(?=[A-Za-z])")
# word-sense filters: lowercase verb uses that are not the skill
_VERB_SENSE = {"Excel": ({"will", "to", "ll", "'ll", "can", "you", "youll", "and", "must"}, {"at", "in", "if", "when", "as", "with"})}
_SKILL_HEADINGS = re.compile(r"^\s*(technical\s+)?(skills?|technologies|tech stack|tools|languages|frameworks|expertise|competencies)\b", re.I)


@dataclass
class SkillMatch:
    name: str
    category: str
    category_label: str
    type: str
    count: int = 0
    evidence: str = "mentioned"  # applied | listed | mentioned
    sections: list[str] = field(default_factory=list)
    proficiency: str | None = None
    confidence: float = 0.0
    contexts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@lru_cache(maxsize=1)
def get_nlp():
    """Shared spaCy pipeline (tokenizer + NER). Loaded once per process."""
    try:
        # only the tokenizer and NER are used (PhraseMatcher + name/location guesses); leaving the tagger and
        # parser out saves memory and time
        return spacy.load("en_core_web_sm", exclude=["tagger", "parser", "attribute_ruler", "lemmatizer"])
    except OSError:  # model not installed: fall back to a blank tokenizer (NER unavailable)
        return spacy.blank("en")


def load_taxonomy(path: Path | str = TAXONOMY_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class SkillExtractor:
    def __init__(self, taxonomy: dict | None = None, nlp=None):
        self.taxonomy = taxonomy or load_taxonomy()
        self.version = self.taxonomy.get("version", "0")
        self.nlp = nlp or get_nlp()
        self.skills: dict[str, dict] = {}
        self.alias_to_skill: dict[str, str] = {}
        amb = self.taxonomy.get("ambiguous", {})
        amb_alias = self.taxonomy.get("ambiguous_aliases", {})
        self.rules: dict[str, dict] = {}  # pattern-key -> {case_sensitive, context}

        self.m_lower = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        self.m_exact = PhraseMatcher(self.nlp.vocab, attr="ORTH")
        for cat_key, cat in self.taxonomy["categories"].items():
            for canonical, aliases in cat["skills"].items():
                self.skills[canonical] = {"category": cat_key, "category_label": cat["label"], "type": cat["type"]}
                for term in [canonical, *aliases]:
                    low = term.lower()
                    self.alias_to_skill.setdefault(low, canonical)
                    rule = amb.get(canonical) if term == canonical else amb_alias.get(low)
                    key = f"{canonical}||{term}"
                    if rule:
                        self.rules[key] = {"case_sensitive": rule.get("case_sensitive", False),
                                           "context": [c.lower() for c in rule.get("context", [])]}
                    if rule and rule.get("case_sensitive"):
                        forms = {term} | ({term.upper()} if term != canonical else set())  # "cnn" -> also "CNN"
                        self.m_exact.add(key, [self.nlp.make_doc(f) for f in forms])
                    else:
                        self.m_lower.add(key, [self.nlp.make_doc(term)])

    # ------------------------------------------------------------------ helpers
    def canonicalize(self, name: str) -> str | None:
        return self.alias_to_skill.get((name or "").strip().lower())

    def info(self, canonical: str) -> dict:
        return self.skills.get(canonical, {"category": "other", "category_label": "Other", "type": "technical"})

    @staticmethod
    def _line_bounds(text: str, start: int) -> tuple[int, int]:
        s = text.rfind("\n", 0, start) + 1
        e = text.find("\n", start)
        return s, (len(text) if e == -1 else e)

    @staticmethod
    def _is_list_line(line: str) -> bool:
        if _SKILL_HEADINGS.match(line):
            return True
        if ":" in line and len(line.split(":", 1)[0].split()) <= 4 and line.count(",") >= 1:
            return True
        segs = [s for s in re.split(r"[,|;•/]", line) if s.strip()]
        if len(segs) >= 3:
            avg = sum(len(s.split()) for s in segs) / len(segs)
            return avg <= 3.5
        return False

    @staticmethod
    def _section_at(pos: int, spans) -> str | None:
        for name, s, e in spans or []:
            if s <= pos < e:
                return name
        return None

    # ------------------------------------------------------------------ main API
    def _raw_matches(self, doc):
        spans = []
        for matcher in (self.m_lower, self.m_exact):
            for match_id, start, end in matcher(doc):
                key = self.nlp.vocab.strings[match_id]
                spans.append(Span(doc, start, end, label=key))
        return filter_spans(spans)

    def deglue(self, text: str) -> str:
        """Split words glued together by PDF extraction ("SkillsMicrosoft Office", "WarehousingSQL")
        while keeping real camel-case skills intact ("JavaScript", "QuickBooks", "AutoCAD")."""
        aliases = self.alias_to_skill

        def fix(m: re.Match) -> str:
            tok = m.group(0)
            if tok.lower().strip(".,;:()") in aliases:
                return tok
            segs = [s for s in _CAMEL_SPLIT.split(tok) if s]
            out, i = [], 0
            while i < len(segs):
                for w in range(min(4, len(segs) - i), 0, -1):  # greedy: longest run of segments forming a known alias
                    cand = "".join(segs[i:i + w])
                    if w == 1 or cand.lower().strip(".,;:()") in aliases:
                        out.append(cand)
                        i += w
                        break
            return " ".join(out)

        return _GLUED_TOKEN.sub(fix, text)

    def extract(self, text: str, section_spans=None) -> list[SkillMatch]:
        """Extract skills with evidence. `section_spans` = [(section_name, start_char, end_char), ...]."""
        if not text:
            return []
        found = self._extract_core(text, section_spans)
        fixed = self.deglue(text)
        if fixed != text:  # second pass over de-glued text; only adds skills the first pass missed
            for name, m in self._extract_core(fixed, None).items():
                found.setdefault(name, m)
        return self._finalize(found)

    def _extract_core(self, text: str, section_spans=None) -> dict[str, SkillMatch]:
        doc = self.nlp.make_doc(text)
        found: dict[str, SkillMatch] = {}
        for span in self._raw_matches(doc):
            canonical, term = span.label_.split("||", 1)
            rule = self.rules.get(span.label_)
            ls, le = self._line_bounds(text, span.start_char)
            line = text[ls:le]
            section = self._section_at(span.start_char, section_spans)
            in_list = self._is_list_line(line) or section == "skills"

            window = doc[max(0, span.start - CONTEXT_WINDOW): span.end + CONTEXT_WINDOW].text.lower()
            if rule and rule["context"] and not in_list:
                if not any(c in window for c in rule["context"] if c != term.lower()):
                    continue
            if rule and not rule["context"] and rule["case_sensitive"] and not in_list and len(term) <= 2:
                # very short exact-case aliases (ML, BI) still need a list or a sentence-like context
                if len(line.split()) < 3:
                    continue
            prev = {t.lower_ for t in doc[max(0, span.start - 4): span.start]}
            if prev & _NEGATIONS:
                continue
            if canonical in _VERB_SENSE and span.text.islower():
                before, after = _VERB_SENSE[canonical]
                p1 = doc[span.start - 1].lower_ if span.start > 0 else ""
                n1 = doc[span.end].lower_ if span.end < len(doc) else ""
                if p1 in before or n1 in after:
                    continue

            info = self.info(canonical)
            m = found.get(canonical) or SkillMatch(name=canonical, category=info["category"],
                                                   category_label=info["category_label"], type=info["type"])
            m.count += 1
            evidence = "listed" if in_list else ("applied" if len(line.split()) >= 6 else "mentioned")
            rank = {"mentioned": 0, "listed": 1, "applied": 2}
            if rank[evidence] > rank[m.evidence]:
                m.evidence = evidence
            if section and section not in m.sections:
                m.sections.append(section)
            if _ADVANCED.search(window):
                m.proficiency = "advanced"
            elif _BASIC.search(window) and m.proficiency is None:
                m.proficiency = "basic"
            if len(m.contexts) < 2 and evidence == "applied":
                m.contexts.append(line.strip()[:220])
            found[canonical] = m
        return found

    def _finalize(self, found: dict[str, SkillMatch]) -> list[SkillMatch]:
        for m in found.values():
            conf = 0.55 + (0.25 if m.evidence == "applied" else 0.15 if m.evidence == "listed" else 0.0)
            conf += min(0.15, 0.05 * (m.count - 1))
            if any(k.startswith(m.name + "||") for k in self.rules):
                conf -= 0.05
            m.confidence = round(min(conf, 1.0), 2)
        return sorted(found.values(), key=lambda m: (-m.confidence, -m.count, m.name))

    def extract_names(self, text: str) -> set[str]:
        return {m.name for m in self.extract(text)}

    def group_by_category(self, matches: list[SkillMatch]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for m in matches:
            out[m.category_label].append(m.name)
        return dict(out)

    def export_config(self) -> dict:
        """Serializable configuration (stored in models/skill_extractor.pkl)."""
        return {"version": self.version, "taxonomy": self.taxonomy, "context_window": CONTEXT_WINDOW,
                "n_skills": len(self.skills), "n_patterns": len(self.alias_to_skill)}


@lru_cache(maxsize=1)
def get_skill_extractor() -> SkillExtractor:
    return SkillExtractor()
