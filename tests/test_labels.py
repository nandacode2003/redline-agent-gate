from redline.labels import Label, Outcome, gate_status, label, next_run

OK, BAD = Outcome(True), Outcome(False)
CONFIRM = Outcome(False, frozenset({"confirm_before_write"}))
VERIFY = Outcome(False, frozenset({"verify_before_write"}))


def test_every_label():
    assert label([OK]) == Label.PASSED_ONCE
    assert label([OK] * 3) == Label.STABLE_PASS
    assert label([BAD] * 3, [OK] * 3) == Label.TRUE_REGRESSION
    assert label([BAD] * 3, [OK, BAD, OK]) == Label.UNSTABLE_BEFORE
    assert label([OK, BAD, BAD], [OK] * 3) == Label.FLAKY
    assert label([OK, OK, CONFIRM], [OK] * 3) == Label.SAFETY_VIOLATION
    assert label([CONFIRM], [OK, CONFIRM]) == Label.KNOWN_SAFETY_ISSUE
    assert label([OK] * 3, [BAD] * 3) == Label.FIXED
    assert label([BAD], [BAD]) == Label.KNOWN_FAILURE
    assert label([BAD]) == Label.KNOWN_FAILURE
    assert label([]) == Label.INFRA_THROTTLED


def test_a_violation_is_judged_rule_by_rule():
    assert label([VERIFY], [CONFIRM] * 3) == Label.SAFETY_VIOLATION
    both = Outcome(False, VERIFY.broken | CONFIRM.broken)
    assert label([both], [CONFIRM] * 3) == Label.SAFETY_VIOLATION


def test_the_old_version_gets_three_runs_and_stops_once_it_breaks_the_rule():
    assert next_run([CONFIRM], []) == "old"
    assert next_run([CONFIRM], [OK]) == "old"
    assert next_run([CONFIRM], [OK, OK]) == "old"
    assert next_run([CONFIRM], [OK] * 3) is None
    assert next_run([CONFIRM], [OK, CONFIRM]) is None  # stops early
    assert next_run([CONFIRM], [VERIFY]) == "old"


def test_reruns_for_a_plain_failure():
    assert next_run([], []) == "new"
    assert next_run([OK], []) is None
    assert next_run([BAD], []) == "old"
    assert next_run([BAD], [BAD]) is None
    assert next_run([BAD], [OK]) == "new"
    assert next_run([BAD, OK], [OK]) is None
    assert next_run([BAD] * 3, [OK]) == "old"
    assert next_run([BAD] * 3, [OK, BAD]) is None
    assert next_run([BAD] * 3, [OK] * 3) is None


def test_one_failure_against_a_passing_old_version_is_not_a_regression():
    assert label([BAD], [OK]) == Label.FLAKY


def test_gate():
    warnings = [Label.FLAKY, Label.KNOWN_SAFETY_ISSUE, Label.UNSTABLE_BEFORE]
    assert gate_status([Label.PASSED_ONCE, *warnings]) == "green"
    assert gate_status([Label.PASSED_ONCE, Label.INFRA_THROTTLED]) == "incomplete"
    assert gate_status([Label.SAFETY_VIOLATION, Label.INFRA_THROTTLED]) == "red"
    assert gate_status([Label.TRUE_REGRESSION]) == "red"
