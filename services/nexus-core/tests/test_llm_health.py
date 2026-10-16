from llm_health import CircuitBreaker


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _breaker(**kwargs) -> tuple[CircuitBreaker, Clock]:
    clock = Clock()
    return CircuitBreaker(clock=clock, **kwargs), clock


def test_stays_closed_below_threshold():
    breaker, _ = _breaker(threshold=2, cooldown_s=60)
    assert breaker.record_failure('gemini') is False
    assert breaker.is_open('gemini') is False


def test_opens_at_threshold_and_reports_the_transition():
    breaker, _ = _breaker(threshold=2, cooldown_s=60)
    breaker.record_failure('gemini')
    assert breaker.record_failure('gemini') is True
    assert breaker.is_open('gemini') is True


def test_success_resets_the_failure_streak():
    breaker, _ = _breaker(threshold=2, cooldown_s=60)
    breaker.record_failure('gemini')
    breaker.record_success('gemini')
    breaker.record_failure('gemini')
    assert breaker.is_open('gemini') is False


def test_circuits_are_independent_per_provider():
    breaker, _ = _breaker(threshold=1, cooldown_s=60)
    breaker.record_failure('gemini')
    assert breaker.is_open('gemini') is True
    assert breaker.is_open('opencode_go') is False


def test_cooldown_lets_a_probe_through_then_closes_on_success():
    breaker, clock = _breaker(threshold=1, cooldown_s=60)
    breaker.record_failure('gemini')
    clock.now += 59
    assert breaker.is_open('gemini') is True
    clock.now += 2
    assert breaker.is_open('gemini') is False  # sonda liberada
    breaker.record_success('gemini')
    assert breaker.is_open('gemini') is False
    breaker.record_failure('gemini')  # a sequência recomeçou do zero
    assert breaker.is_open('gemini') is True


def test_failed_probe_reopens_immediately_with_a_fresh_cooldown():
    breaker, clock = _breaker(threshold=2, cooldown_s=60)
    breaker.record_failure('gemini')
    breaker.record_failure('gemini')
    clock.now += 61
    assert breaker.is_open('gemini') is False
    assert breaker.record_failure('gemini') is True  # uma falha só basta: já estava no limite
    assert breaker.is_open('gemini') is True
    clock.now += 59
    assert breaker.is_open('gemini') is True


def test_threshold_zero_disables_the_breaker():
    breaker, _ = _breaker(threshold=0, cooldown_s=60)
    assert breaker.record_failure('gemini') is False
    assert breaker.is_open('gemini') is False


def test_reset_one_or_all():
    breaker, _ = _breaker(threshold=1, cooldown_s=60)
    breaker.record_failure('a')
    breaker.record_failure('b')
    breaker.reset('a')
    assert breaker.is_open('a') is False
    assert breaker.is_open('b') is True
    breaker.reset()
    assert breaker.is_open('b') is False


def test_snapshot_reports_remaining_cooldown():
    breaker, clock = _breaker(threshold=1, cooldown_s=60)
    breaker.record_failure('gemini')
    clock.now += 20
    assert breaker.snapshot()['gemini'] == {'failures': 1, 'open': True, 'retry_in_s': 40.0}


def test_env_overrides_are_read_when_not_injected(monkeypatch):
    monkeypatch.setenv('NEXUS_LLM_CIRCUIT_THRESHOLD', '3')
    monkeypatch.setenv('NEXUS_LLM_CIRCUIT_COOLDOWN_S', '10')
    breaker = CircuitBreaker()
    assert breaker.threshold == 3
    assert breaker.cooldown_s == 10.0


def test_invalid_env_falls_back_to_defaults(monkeypatch):
    monkeypatch.setenv('NEXUS_LLM_CIRCUIT_THRESHOLD', 'abc')
    monkeypatch.setenv('NEXUS_LLM_CIRCUIT_COOLDOWN_S', '-5')
    breaker = CircuitBreaker()
    assert breaker.threshold == 2
    assert breaker.cooldown_s == 120.0
