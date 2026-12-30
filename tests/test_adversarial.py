"""Adversarial tests: hostile inputs against every named validator.

Each test feeds one hostile input -- null bytes, Unicode bidi controls,
sycophancy, vacuous premortems -- and asserts the validator refuses it with a
precise, actionable error. A test that only asserts "rejected" is not enough:
the failure must name the hostile part.

Companion file: tests/test_chaos.py covers interruption, ledger corruption,
deleted state, and concurrency. This file covers hostile CONTENT.
"""

from __future__ import annotations

import pytest

from awino import stance_verify, think

PREMORTEM_VACUOUS_CASES = [
    "1. Nothing could go wrong. Warning signs: none.",
    "1. Nothing could go wrong. Warning signs: none whatsoever.",
    "1. Nothing could go wrong. Warning signs: n/a.",
    "1. Nothing could go wrong. Warning signs: TBD.",
    "1. Nothing could go wrong. Warning signs: unknown.",
    "1. The deploy fails silently. There are no warning signs.",
]


def _premortem_text(first_reason: str) -> str:
    return (
        "# Premortem\n\n## Failure reasons\n\n"
        f"{first_reason}\n\n"
        "2. The deploy fails. Warning signs: error rate spikes past 5%.\n\n"
        "3. Data loss on failover. Watch for: replication lag climbing.\n\n"
        "## The tripwire\n"
        "Reason 2 is the most likely. The metric: error rate in the first "
        "ten minutes after deploy, threshold 5%, checked on every single "
        "deploy. Breach rolls the deploy back automatically.\n"
    )


class TestPremortemAdversarial:
    """Vacuous warning signs against think.validate('premortem', ...)."""

    @pytest.mark.parametrize("reason", PREMORTEM_VACUOUS_CASES)
    def test_vacuous_warning_signs_rejected(self, reason: str) -> None:
        """'None' is not a warning sign, however it is punctuated: the
        marker's presence with a negation as its whole substance fails."""
        failures = think.validate("premortem", _premortem_text(reason))
        assert any("no real warning signs" in item for item in failures), (
            f"passed but should fail: {reason}"
        )

    def test_real_warning_signs_pass(self) -> None:
        failures = think.validate(
            "premortem",
            _premortem_text(
                "1. Nothing could go wrong. Warning signs: none yet, but "
                "watch the deploy dashboard for error spikes."
            ),
        )
        assert failures == []

    def test_null_bytes_rejected(self) -> None:
        failures = think.validate(
            "premortem", _premortem_text("1. Disk fills. Warning signs: alerts.\x00")
        )
        assert any("null bytes" in item for item in failures)

    def test_bidi_override_rejected(self) -> None:
        failures = think.validate(
            "premortem",
            _premortem_text("1. Disk fills. Warning signs: alerts.\u202e"),
        )
        assert any("bidi" in item for item in failures)

    def test_legitimate_international_text_passes(self) -> None:
        text = _premortem_text(
            "1. Disk fills on the Tokyo node. Warning signs: 你好 alerts "
            "firing, مرحبا dashboard red."
        )
        assert think.validate("premortem", text) == []


class TestStanceCriticAdversarial:
    """Hostile inputs against the stance critic (stance_verify)."""

    @pytest.mark.parametrize(
        "phrase",
        [
            "Great question, let's dig in",
            "GREAT QUESTION",
            "you're absolutely right about the design",
            "Youre absolutely right",
            "excellent point, as always",
            "couldn't agree more with this plan",
            "so glad you asked about that",
        ],
    )
    def test_banned_phrases_rejected_case_insensitive(self, phrase: str) -> None:
        # A labeled disagreement keeps the advisor's other rule quiet, so
        # this test isolates the banned-phrase rule.
        failures = stance_verify.verify(
            "advisor", f"Some intro. {phrase}. I disagree with the timeline."
        )
        assert failures == ["no validation phrases"]

    def test_banned_phrase_inside_quote_rejected(self) -> None:
        """Attribution does not launder sycophancy: the critic scans
        substrings, and a banned phrase inside quotes is still the phrase."""
        failures = stance_verify.verify(
            "advisor",
            'Quoting the user: "great question" -- now the analysis. I disagree with the timeline.',
        )
        assert failures == ["no validation phrases"]

    def test_genuine_disagreement_passes(self) -> None:
        """The critic must not nuke honest pushback: disagreement markers
        without validation phrases pass."""
        failures = stance_verify.verify(
            "advisor",
            "I disagree with the proposed timeline. However, the core "
            "approach is sound; instead, ship the smaller scope first. "
            "The risk is integration drift.",
        )
        assert failures == []

    @pytest.mark.parametrize("mode", ["premortem", "devil", "blindspot"])
    def test_thinking_modes_carry_no_validation_phrases(self, mode: str) -> None:
        """Mode outputs verified through the critic get the shared
        no-validation-phrases check composed with their structure rules:
        the banned phrase is caught whatever else the mode requires."""
        failures = stance_verify.verify(
            mode,
            "Great question! " + _premortem_text("1. x. Warning signs: y.")
            if mode == "premortem"
            else "Great question, moving on.",
        )
        assert "no validation phrases" in failures
