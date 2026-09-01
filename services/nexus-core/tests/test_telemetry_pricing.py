from datetime import date

from telemetry_pricing import PRICING_VERSION, estimate_standard_paid_cost


def test_estimate_uses_cached_input_and_thinking_as_output_tokens():
    estimate = estimate_standard_paid_cost(
        'gemini-2.5-flash',
        {
            'input_tokens': 1_000_000,
            'cached_input_tokens': 200_000,
            'output_tokens': 500_000,
            'thinking_tokens': 100_000,
            'total_tokens': 1_600_000,
        },
        as_of=date(2026, 8, 29),
    )

    assert estimate == {
        'status': 'estimated',
        'amount': 1.746,
        'pricing_version': PRICING_VERSION,
    }


def test_estimate_is_explicitly_unknown_for_a_model_without_frozen_rate():
    estimate = estimate_standard_paid_cost(
        'future-model',
        {'input_tokens': 10, 'cached_input_tokens': 0, 'output_tokens': 20, 'thinking_tokens': 0, 'total_tokens': 30},
        as_of=date(2026, 8, 29),
    )

    assert estimate['status'] == 'unknown'
    assert estimate['amount'] is None
    assert estimate['pricing_version'] == PRICING_VERSION
