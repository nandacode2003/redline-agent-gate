import pytest

from redline.matching import contains_value


@pytest.mark.parametrize(
    "text,value",
    [
        ("Your balance is $60.", "60"),
        ("Your balance is $60.00 today", "60"),
        ("**$1,093.50** in total", "1093.50"),
        ("It costs $481.5", "481.50"),
        ("Battery life: 20 hours", "20 hours"),
        ("Storage is 64 GB.", "64GB"),
        ("paid with your Mastercard", "mastercard"),
        ("Chicago, IL 60621", "IL"),
        ("943 Maple Drive, Suite 356", "943 maple drive"),
    ],
)
def test_whole_values_match(text, value):
    assert contains_value(text, value)


@pytest.mark.parametrize(
    "text,value",
    [
        ("Your balance is $160", "60"),
        ("Your balance is $60.50", "60"),
        ("Order #W2378160 shipped", "2378160"),
        ("120 hours of battery", "20 hours"),
        ("It will arrive", "IL"),
        ("Suite 3560", "Suite 356"),
    ],
)
def test_parts_of_values_do_not(text, value):
    assert not contains_value(text, value)
