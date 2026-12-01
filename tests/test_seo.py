from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.seo import (
    EvidenceItem,
    SEOProposal,
    assess_risks,
    generate_seo_proposals,
    validate_proposal_evidence,
)


def test_generates_extractively_and_cites_valid_transcript_and_scene_evidence():
    transcript = [{
        "ref_id": "transcript:abc:1",
        "text": "Fresh pasta cooks quickly. The chef adds basil.",
        "confidence": 0.91,
    }]
    scenes = [{
        "ref_id": "scene:def:2",
        "visual": {"summary": "A chef adds basil to fresh pasta."},
        "confidence": 0.83,
    }]

    result = generate_seo_proposals(transcript, scenes)

    assert {proposal.kind for proposal in result.proposals} == {
        "title", "description", "keyword", "hashtag", "hook", "cover_text",
    }
    assert set(result.evidence_ids) == {"transcript:abc:1", "scene:def:2"}
    for proposal in result.proposals:
        assert proposal.source_evidence
        assert set(proposal.source_evidence) <= set(result.evidence_ids)
        assert proposal.user_approved is False
        assert 0 <= proposal.confidence <= 1
    title = next(proposal for proposal in result.proposals if proposal.kind == "title")
    assert title.text == "Fresh pasta cooks quickly."
    assert not title.risk_flags
    assert result.to_dict()["proposals"]


def test_emits_up_to_three_distinct_evidence_quoted_title_alternatives():
    result = generate_seo_proposals([{
        "ref_id": "transcript:three:1",
        "text": "The chef roasts tomatoes. The sauce simmers slowly. Fresh herbs finish the dish.",
        "confidence": 0.9,
    }])

    titles = [proposal for proposal in result.proposals if proposal.kind == "title"]
    assert [proposal.text for proposal in titles] == [
        "The chef roasts tomatoes.",
        "The sauce simmers slowly.",
        "Fresh herbs finish the dish.",
    ]
    assert all(proposal.source_evidence == ("transcript:three:1",) for proposal in titles)
    assert all(proposal.user_approved is False for proposal in titles)


def test_missing_or_unknown_evidence_ids_are_rejected():
    with pytest.raises(ValueError, match="missing ref_id"):
        generate_seo_proposals([{"text": "Evidence with no ID."}], [])

    proposal = SEOProposal(
        kind="title",
        text="A source phrase",
        source_evidence=("transcript:missing",),
        confidence=0.5,
        risk_flags=(),
    )
    with pytest.raises(ValueError, match="unknown source evidence"):
        validate_proposal_evidence([proposal], ["transcript:known"])


def test_risk_guard_flags_unsupported_numbers_claims_and_absent_terms():
    flags = assess_risks(
        "Guaranteed 100% cure and earn $500 weekly",
        ["A general wellness story"],
    )
    assert "guaranteed_result" in flags
    assert "unsupported_number" in flags
    assert "medical_claim_signal" in flags
    assert "financial_claim_signal" in flags
    assert "unsupported_term:cure" in flags
    assert "unsupported_term:weekly" in flags


def test_risk_guard_does_not_flag_supported_numbers_or_terms():
    evidence = "The recipe uses 2 cups of flour."
    assert assess_risks("2 cups of flour", [evidence]) == ()


def test_approval_is_always_false_and_cannot_be_constructed_as_approved():
    with pytest.raises(ValueError, match="always unapproved"):
        SEOProposal(
            kind="hook",
            text="A source phrase",
            source_evidence=("transcript:1",),
            confidence=0.8,
            risk_flags=(),
            user_approved=True,
        )
    result = generate_seo_proposals([EvidenceItem("transcript:1", "A source phrase.", "transcript")])
    assert result.proposals
    assert all(proposal.user_approved is False for proposal in result.proposals)
    assert all(row["user_approved"] is False for row in result.to_dict()["proposals"])


def test_empty_evidence_produces_no_unsubstantiated_proposals():
    assert generate_seo_proposals().proposals == ()


def test_schema_requires_citations_and_false_approval():
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "seo.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    proposal_schema = schema["$defs"]["proposal"]
    assert "source_evidence" in proposal_schema["required"]
    assert proposal_schema["properties"]["user_approved"] == {"const": False}
