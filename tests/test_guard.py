import pytest
from fake_shop import PROMPT, TOOLS

from redline.guard import check_prompt


def test_matching_prompt_passes():
    assert check_prompt(PROMPT, TOOLS) == []


@pytest.mark.parametrize(
    "old,new,expected",
    [
        ("`get_order_details`", "`get_order`", "`get_order`"),
        ("`order_id` and", "`order_number` and", "`order_number`"),
        ("`reason` (text)", "`reason` (list)", "not list"),
        ("`'ordered by mistake'`", "`'found cheaper'`", "found cheaper"),
        ("`run_query`", "run_query", "backticks"),
        (" or `'ordered by mistake'`", "", "leaves out"),
        ("`find_user_id_by_email` using `email`", "`find_user_id_by_email(mail)`", "mail"),
    ],
)
def test_drift_is_caught(old, new, expected):
    errors = check_prompt(PROMPT.replace(old, new, 1), TOOLS)
    assert any(expected in e for e in errors), errors
