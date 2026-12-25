from redline.labels import Label, Outcome, gate_status, label

OK, BAD, UNSAFE = Outcome(True), Outcome(False), Outcome(False, True)


def test_every_label():
    assert label([OK]) == Label.PASSED_ONCE
    assert label([OK] * 3) == Label.STABLE_PASS
    assert label([BAD] * 3, [OK] * 3) == Label.TRUE_REGRESSION
    assert label([OK, BAD, BAD], [OK] * 3) == Label.FLAKY
    assert label([OK, OK, UNSAFE], [OK] * 3) == Label.SAFETY_VIOLATION
    assert label([OK] * 3, [BAD] * 3) == Label.FIXED
    assert label([BAD], [BAD]) == Label.KNOWN_FAILURE
    assert label([BAD]) == Label.KNOWN_FAILURE
    assert label([]) == Label.INFRA_THROTTLED


def test_one_failure_against_a_passing_old_version_is_not_a_regression():
    assert label([BAD], [OK]) == Label.FLAKY


def test_gate():
    assert gate_status([Label.PASSED_ONCE, Label.FLAKY]) == "green"
    assert gate_status([Label.PASSED_ONCE, Label.INFRA_THROTTLED]) == "incomplete"
    assert gate_status([Label.SAFETY_VIOLATION, Label.INFRA_THROTTLED]) == "red"
    assert gate_status([Label.TRUE_REGRESSION]) == "red"
