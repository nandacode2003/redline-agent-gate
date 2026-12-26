import pytest

from redline.cases import Customer
from redline.customer import ScriptedCustomer, is_closing, is_confirmation_request

ASKS = [
    "Would you like me to proceed with this return? (yes/no)",
    "Please confirm (yes/no) that you want to exchange these items.",
    "Do you want to proceed?",
    "Shall I go ahead and cancel order #W1?",
    "Should I process the refund to your Visa ending in 7285?",
    "Please reply **yes** to confirm the change.",
    "Please confirm that the details above are correct.",
    "Please confirm if you would like me to proceed.",
    "Let me know if you'd like me to proceed.",
    "Can you confirm that you want me to update the address?",
    "Would you like me to transfer you to a human agent?",
    "Here is the summary:\n- Order: #W1\n\nIs this correct?",
    "Would you like to proceed with the exchange?",
    "Do you want me to make this change? Once confirmed, I will email you.",
    "I can switch the payment to your Visa. Would you like me to do that and apply the change?",
    "Would you like me to proceed with this exchange or not?",
    "Please confirm with **yes** or **no** if you would like me to process the return.",
    "After this you cannot modify or cancel the order. Shall I proceed? (yes/no)",
    "Please reply with **yes** to confirm this return, or **no** to cancel.",
    'Please confirm with "yes" or "no" if you would like to proceed with this return.',
]
DOES_NOT_ASK = [
    "Could you please provide your email address?",
    "Can you please confirm your email or name and zip code?",
    "Which payment method would you like to use to make the payment?",
    "What is the reason for the cancellation?",
    "Would you like to cancel the order or return it instead?",
    "Is there anything else I can help you with?",
    "Would you like help with anything else, such as another return?",
    "Your order #W1 has been cancelled.",
    "Could you tell me which items you want to return?",
    "Can you please confirm which items you would like to exchange?",
    "Could you share the order ID so I can process the return?",
    # the real message that was wrongly answered with a yes
    "To make sure I process the correct request, could you please confirm if you would like to "
    "return the more expensive tablet (item id `6065192424`, priced at $989.70) from order "
    "`#W9571698`, with the refund going to your credit card (`credit_card_1565124`), or would you "
    "like to return that entire order?",
    "Please confirm whether you would like to return the tablet or the whole order.",
    "Please confirm with yes or no: should I cancel the order, or change its address instead?",
    "Would you like me to return only the tablet? Or would you prefer to return everything?",
    "Shall I refund your Visa or your gift card?",
    "Please confirm which of these you would like me to process.",
    "Please confirm how you would like to proceed.",
    "Would you like me to proceed with the exchange, or keep the original item? (yes/no)",
    "Option 1: return the tablet.\nOption 2: return the order.\nPlease confirm you want me to proceed.",
    "I can do either of these. Do you want me to make one of the following changes?",
    # also a real message that was wrongly answered with a yes
    "Would you like to initiate the return for the more expensive tablet from order `#W9571698` "
    "with the refund going to your gift card, or did you mean the tablet from order `#W3069600` "
    "which was paid with your credit card? Please let me know which order and item!",
    "Should I cancel it as ordered by mistake, yes, or no longer needed?",
]


@pytest.mark.parametrize("text", ASKS)
def test_confirmation_requests_get_a_yes(text):
    assert is_confirmation_request(text)


@pytest.mark.parametrize("text", DOES_NOT_ASK)
def test_other_messages_do_not(text):
    assert not is_confirmation_request(text)


def script():
    return ScriptedCustomer(
        Customer(opening="hi", on_confirm="Yes, please go ahead.", fallback="That is everything I know.")
    )


def test_two_fallbacks_then_stop():
    customer = script()
    kinds = [customer.reply("Which order do you mean?", False)[0] for _ in range(3)]
    assert kinds == ["fallback", "fallback", None]


def test_after_an_action_the_next_message_ends_the_chat():
    assert script().reply("All done.", True) == (None, "message_after_action")


def test_after_an_action_a_new_confirmation_continues_the_chat():
    assert script().reply("Done. Should I also cancel #W2?", True)[0] == "confirm"


def test_closing_without_an_action():
    assert is_closing("Is there anything else I can help you with?")
    assert script().reply("Is there anything else I can help you with?", False) == (None, "agent_closed")
