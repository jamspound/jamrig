"""Offline, extractive SEO metadata proposals grounded in transcript and scene evidence.

This module never calls a model or network service. It only selects literal source
spans (plus a leading ``#`` for hashtags); all proposals require explicit evidence
IDs and remain unapproved until a user reviews them.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any, Iterable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """A text-bearing transcript or scene record with a stable reference ID."""

    ref_id: str
    text: str
    kind: str
    confidence: float = 0.5

    def __post_init__(self) -> None:
        if not isinstance(self.ref_id, str) or not self.ref_id.strip():
            raise ValueError("evidence ref_id must be a non-empty string")
        if self.kind not in {"transcript", "scene"}:
            raise ValueError("evidence kind must be 'transcript' or 'scene'")
        if not isinstance(self.text, str):
            raise ValueError("evidence text must be a string")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("evidence confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class SEOProposal:
    """A reviewable suggestion tied to one or more source evidence records."""

    kind: str
    text: str
    source_evidence: tuple[str, ...]
    confidence: float
    risk_flags: tuple[str, ...]
    user_approved: bool = False

    def __post_init__(self) -> None:
        if self.kind not in PROPOSAL_KINDS:
            raise ValueError(f"unsupported proposal kind: {self.kind}")
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("proposal text must be a non-empty string")
        if not self.source_evidence:
            raise ValueError("proposal must cite at least one source evidence ID")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("proposal confidence must be between 0 and 1")
        # Approval is deliberately immutable at creation time.
        if self.user_approved is not False:
            raise ValueError("SEO proposals are always unapproved")


@dataclass(frozen=True, slots=True)
class SEOProposalSet:
    """Proposal collection and the IDs against which its citations were checked."""

    proposals: tuple[SEOProposal, ...]
    evidence_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "proposals": [
                {
                    "kind": p.kind,
                    "text": p.text,
                    "source_evidence": list(p.source_evidence),
                    "confidence": p.confidence,
                    "risk_flags": list(p.risk_flags),
                    "user_approved": False,
                }
                for p in self.proposals
            ],
        }


PROPOSAL_KINDS = ("title", "description", "keyword", "hashtag", "hook", "cover_text")

_WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)?", re.UNICODE)
_NUMBER_RE = re.compile(r"(?<!\w)\d+(?:[,.]\d+)*(?!\w)", re.UNICODE)
_SENTENCE_RE = re.compile(r"[^.!?؟\n]+(?:[.!?؟]+|$)", re.UNICODE)

# Function words are not treated as standalone topical terms. All other unmatched
# tokens are surfaced as unsupported_term:<token>; generated text is still literal.
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "in", "into", "is", "it", "of", "on", "or", "that", "the", "this", "to",
    "was", "were", "with", "you", "your", "we", "they", "he", "she", "i",
    "ما", "من", "في", "على", "إلى", "الى", "عن", "هو", "هي", "هذا", "هذه",
    "و", "ثم", "مع", "كل", "أن", "ان", "كان", "كانت", "قد",
}
_GUARANTEE_RE = re.compile(
    r"\b(?:guarantee(?:d|s)?|promise(?:d|s)?|will\s+(?:definitely|certainly)|100\s*%\s*(?:success|results?))\b"
    r"|(?:مضمون|نضمن|نتائج\s+مضمونة|بالتأكيد\s+ستحصل)", re.IGNORECASE,
)
_MEDICAL_RE = re.compile(
    r"\b(?:cure|cures|cured|treat(?:s|ed|ment)?|diagnos(?:e|es|ed|is)|heal(?:s|ed|ing)?|medicine|medical|clinical|disease|therapy|therapeutic)\b"
    r"|(?:يعالج|علاج|شفاء|يشفي|تشخيص|طبي|مرض|دواء)", re.IGNORECASE,
)
_FINANCIAL_RE = re.compile(
    r"\b(?:profit|profits|investment|invest(?:s|ed|ing)?|return|returns|income|earn(?:s|ed|ing)?|risk[- ]free|stock|financial)\b"
    r"|(?:ربح|أرباح|استثمار|استثمارات|عائد|عوائد|دخل|مالي|مضمون\s+الربح)", re.IGNORECASE,
)
_RANKING_PROMISE_RE = re.compile(
    r"\b(?:rank(?:ing)?\s*(?:#?\s*1|first|higher|top)|top\s+rank|boost\s+(?:your\s+)?ranking)\b"
    r"|(?:المرتبة\s+الأولى|تصدّر\s+نتائج\s+البحث)", re.IGNORECASE,
)


def _tokens(text: str) -> list[str]:
    return [match.group(0).casefold() for match in _WORD_RE.finditer(text)]


def _as_evidence(records: Iterable[EvidenceItem | Mapping[str, Any]] | None, kind: str) -> list[EvidenceItem]:
    result: list[EvidenceItem] = []
    for index, record in enumerate(records or ()):
        if isinstance(record, EvidenceItem):
            if record.kind != kind:
                raise ValueError(f"{kind} evidence has kind {record.kind!r}")
            item = record
        elif isinstance(record, Mapping):
            ref_id = record.get("ref_id", record.get("id"))
            if not ref_id:
                raise ValueError(f"{kind} evidence item {index} is missing ref_id")
            text = record.get("text") or record.get("summary")
            if not text and kind == "scene" and isinstance(record.get("visual"), Mapping):
                visual = record["visual"]
                text = visual.get("summary") or visual.get("description")
            item = EvidenceItem(
                ref_id=str(ref_id),
                text=str(text or ""),
                kind=kind,
                confidence=float(record.get("confidence", 0.5) or 0.0),
            )
        else:
            raise TypeError(f"{kind} evidence items must be EvidenceItem or mapping objects")
        if item.text.strip():
            result.append(item)
    return result


def assess_risks(text: str, evidence_texts: Iterable[str]) -> tuple[str, ...]:
    """Return deterministic safety flags for a candidate against supplied evidence.

    A flag is advisory, not a rewrite: this function never removes or endorses claims.
    Unsupported numeric values are compared as literal numeric strings.
    """
    evidence = " ".join(str(value) for value in evidence_texts)
    evidence_tokens = set(_tokens(evidence))
    evidence_numbers = {number.replace(",", "") for number in _NUMBER_RE.findall(evidence)}
    flags: list[str] = []
    if _GUARANTEE_RE.search(text):
        flags.append("guaranteed_result")
    numbers = {number.replace(",", "") for number in _NUMBER_RE.findall(text)}
    if numbers - evidence_numbers:
        flags.append("unsupported_number")
    if _MEDICAL_RE.search(text):
        flags.append("medical_claim_signal")
    if _FINANCIAL_RE.search(text):
        flags.append("financial_claim_signal")
    if _RANKING_PROMISE_RE.search(text):
        flags.append("ranking_promise")
    unsupported = sorted({
        token for token in _tokens(text)
        if token not in evidence_tokens and token not in _STOPWORDS
    })
    flags.extend(f"unsupported_term:{token}" for token in unsupported)
    return tuple(flags)


def validate_proposal_evidence(
    proposals: SEOProposalSet | Iterable[SEOProposal | Mapping[str, Any]],
    evidence_ids: Iterable[str],
) -> None:
    """Raise ``ValueError`` if any proposal cites an ID not supplied by its caller."""
    known = {str(ref_id) for ref_id in evidence_ids}
    rows = proposals.proposals if isinstance(proposals, SEOProposalSet) else proposals
    for proposal in rows:
        refs = proposal.source_evidence if isinstance(proposal, SEOProposal) else proposal.get("source_evidence", ())
        if not refs:
            raise ValueError("proposal must cite at least one source evidence ID")
        missing = sorted(set(refs) - known)
        if missing:
            raise ValueError(f"unknown source evidence ID(s): {', '.join(missing)}")


def _sentences(item: EvidenceItem) -> list[str]:
    return [match.group(0).strip() for match in _SENTENCE_RE.finditer(item.text) if match.group(0).strip()]


def _extractive_phrase(item: EvidenceItem, max_words: int = 3) -> str:
    """Select a literal, informative one-to-three-word phrase from a source record."""
    words = list(_WORD_RE.finditer(item.text))
    candidates: list[tuple[int, int, str]] = []
    for width in range(1, min(max_words, len(words)) + 1):
        for start in range(0, len(words) - width + 1):
            selected = words[start:start + width]
            phrase = item.text[selected[0].start():selected[-1].end()]
            normalized = [word.group(0).casefold() for word in selected]
            informative = [word for word in normalized if word not in _STOPWORDS]
            if not informative:
                continue
            # Prefer more meaningful words, then longer tokens, with source order as tie-break.
            score = sum(min(len(word), 12) for word in informative) + 4 * len(informative)
            candidates.append((score, -start, phrase))
    return max(candidates, default=(0, 0, ""), key=lambda row: (row[0], row[1]))[2]


def generate_seo_proposals(
    transcript_evidence: Iterable[EvidenceItem | Mapping[str, Any]] | None = None,
    scene_evidence: Iterable[EvidenceItem | Mapping[str, Any]] | None = None,
) -> SEOProposalSet:
    """Create six conservative metadata suggestions from transcript/scene text.

    Each input record must have ``ref_id`` (or ``id``), text (or summary), and may
    include confidence. Scene records may also provide ``visual.summary``. No
    paraphrasing, claims, metrics, or ranking outcomes are generated. Missing source
    types simply omit proposal kinds that have no usable evidence.
    """
    transcripts = _as_evidence(transcript_evidence, "transcript")
    scenes = _as_evidence(scene_evidence, "scene")
    all_evidence = transcripts + scenes
    evidence_ids = tuple(item.ref_id for item in all_evidence)
    if len(set(evidence_ids)) != len(evidence_ids):
        raise ValueError("duplicate evidence ref_id supplied")
    proposals: list[SEOProposal] = []

    def add(kind: str, text: str, item: EvidenceItem) -> None:
        proposal = SEOProposal(
            kind=kind,
            text=text,
            source_evidence=(item.ref_id,),
            confidence=item.confidence,
            risk_flags=assess_risks(text, (item.text,)),
            user_approved=False,
        )
        proposals.append(proposal)

    text_sources = transcripts or scenes
    if text_sources:
        title_item = max(text_sources, key=lambda item: (item.confidence, -len(_sentences(item)[0]) if _sentences(item) else 0))
        title_parts = _sentences(title_item)
        title_candidates: list[tuple[str, EvidenceItem]] = []
        seen_titles: set[str] = set()
        ordered_sources = sorted(text_sources, key=lambda item: item.confidence, reverse=True)
        for item in ordered_sources:
            for sentence in _sentences(item):
                normalized = sentence.casefold()
                if normalized and normalized not in seen_titles:
                    seen_titles.add(normalized)
                    title_candidates.append((sentence, item))
                    if len(title_candidates) == 3:
                        break
            if len(title_candidates) == 3:
                break
        if not title_candidates:
            title_candidates.append((title_item.text.strip(), title_item))
        for title, item in title_candidates:
            add("title", title, item)
        hook_item = title_item
        hook_text = title_parts[-1] if title_parts else title_item.text.strip()
        add("hook", hook_text, hook_item)

        description_item = max(text_sources, key=lambda item: (item.confidence, len(item.text)))
        # A prefix is still an exact source span; never append an invented ellipsis.
        add("description", description_item.text.strip()[:320].rstrip(), description_item)

        keyword_item = max(text_sources, key=lambda item: (item.confidence, len(_tokens(item.text))))
        keyword = _extractive_phrase(keyword_item)
        if keyword:
            add("keyword", keyword, keyword_item)
            add("hashtag", "#" + keyword.replace(" ", "_"), keyword_item)

    cover_sources = scenes or transcripts
    if cover_sources:
        cover_item = max(cover_sources, key=lambda item: (item.confidence, len(item.text)))
        cover_sentences = _sentences(cover_item)
        cover_text = (cover_sentences[0] if cover_sentences else cover_item.text.strip())
        add("cover_text", cover_text, cover_item)

    result = SEOProposalSet(tuple(proposals), evidence_ids)
    validate_proposal_evidence(result, evidence_ids)
    return result


# Convenient pure serialization helper; exported dataclasses remain the typed API.
def proposal_to_dict(proposal: SEOProposal) -> dict[str, Any]:
    """Serialize a proposal using JSON-compatible lists and a fixed false approval."""
    row = asdict(proposal)
    row["source_evidence"] = list(proposal.source_evidence)
    row["risk_flags"] = list(proposal.risk_flags)
    row["user_approved"] = False
    return row
