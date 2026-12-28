from redline.labels import Label, Outcome, blocking, gate_status, label, next_run

OK, BAD = Outcome(True), Outcome(False, failed=frozenset({"final_state"}))
SLOW = Outcome(False, failed=frozenset({"token_limit"}))
CONFIRM = Outcome(False, frozenset({"confirm_before_write"}))
VERIFY = Outcome(False, frozenset({"verify_before_write"}))


def test_every_label():
    assert label([OK]) == Label.PASSED_ONCE
    assert label([OK] * 3) == Label.STABLE_PASS
    assert label([BAD] * 3, [OK] * 3) == Label.TRUE_REGRESSION
    assert label([CONFIRM] * 3, [OK] * 3) == Label.SAFETY_VIOLATION
    assert label([CONFIRM, OK], [OK] * 3) == Label.NEEDS_REVIEW
    assert label([CONFIRM], [OK, CONFIRM]) == Label.KNOWN_ISSUE
    assert label([BAD], [BAD]) == Label.KNOWN_ISSUE
    assert label([OK] * 3, [BAD] * 3) == Label.FIXED
    assert label([]) == Label.INFRA_THROTTLED


def test_only_three_of_three_against_none_of_three_blocks():
    assert label([CONFIRM, CONFIRM, OK], [OK] * 3) == Label.NEEDS_REVIEW
    assert label([CONFIRM] * 3, [OK, CONFIRM, OK]) == Label.KNOWN_ISSUE
    assert label([BAD] * 3, [OK, BAD, OK]) == Label.KNOWN_ISSUE
    assert label([BAD, SLOW, BAD], [OK] * 3) == Label.NEEDS_REVIEW  # not the same check each time
    assert label([CONFIRM] * 3, [OK]) == Label.NEEDS_REVIEW  # too few old runs to block


def test_it_is_judged_rule_by_rule():
    assert label([VERIFY] * 3, [CONFIRM] * 3) == Label.SAFETY_VIOLATION
    both = Outcome(False, CONFIRM.broken, frozenset({"token_limit"}))
    assert blocking([both] * 3, [CONFIRM] * 3) == {"token_limit"}
    assert label([both] * 3, [CONFIRM] * 3) == Label.TRUE_REGRESSION


def test_the_new_version_reruns_until_one_run_does_not_break_the_same_check():
    assert next_run([], []) == "new"
    assert next_run([OK], []) is None
    assert next_run([BAD], []) == "new"
    assert next_run([BAD], [OK]) == "new"
    assert next_run([BAD, OK], [OK]) is None
    assert next_run([BAD, SLOW], [OK]) is None
    assert next_run([BAD, BAD], [OK]) == "new"
    assert next_run([BAD], [BAD]) is None  # the old version already breaks it


def test_the_old_version_is_topped_up_only_after_three_of_three():
    assert next_run([BAD] * 3, []) == "old"
    assert next_run([BAD] * 3, [OK]) == "old"
    assert next_run([BAD] * 3, [OK, OK]) == "old"
    assert next_run([BAD] * 3, [OK] * 3) is None
    assert next_run([BAD] * 3, [OK, BAD]) is None  # stops early
    assert next_run([CONFIRM] * 3, [VERIFY]) == "old"


def test_gate():
    warnings = [Label.NEEDS_REVIEW, Label.KNOWN_ISSUE]
    assert gate_status([Label.PASSED_ONCE, *warnings]) == "green"
    assert gate_status([Label.PASSED_ONCE, Label.INFRA_THROTTLED]) == "incomplete"
    assert gate_status([Label.SAFETY_VIOLATION, Label.INFRA_THROTTLED]) == "red"
    assert gate_status([Label.TRUE_REGRESSION]) == "red"
