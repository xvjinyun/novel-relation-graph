"""Temporary #15 probe: this test MUST fail in CI and the branch MUST NOT merge."""


def test_intentional_failure_proves_required_test_gate_is_red():
    assert 2 + 2 == 5, "intentional failing-test probe for issue #15"
