"""Validate proposals independently of the LLM and UI."""
from decimal import Decimal, InvalidOperation

CURRENCIES = {"EGP", "USD", "EUR", "SAR", "AED", "GBP"}

def clean(value, name, limit=240):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError(f"{name} must be nonempty and at most {limit} characters.")
    return value.strip()

def positive_int(value, name, maximum=1_000_000):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be an integer from 1 to {maximum}.")
    return value

def money(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or not 0 < amount <= Decimal("999999999999.99"):
            raise ValueError("Price must be positive and within range.")
        rounded = amount.quantize(Decimal("0.01"))
        if rounded != amount:
            raise ValueError("Price can have at most two decimal places.")
        return rounded
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid unit price.")

def validate(action, args):
    if action == "propose_offer":
        currency = clean(args.get("currency"), "currency", 3).upper()
        if currency not in CURRENCIES:
            raise ValueError("Unsupported currency.")
        return {"supplier": clean(args.get("supplier"), "supplier"),
                "product": clean(args.get("product"), "product"),
                "unit_price": str(money(args.get("unit_price"))),
                "currency": currency,
                "source": clean(args.get("source"), "source", 1500),
                "notes": clean(args.get("notes") or "No extra terms recorded", "notes", 1000)}
    if action == "propose_purchase":
        return {"offer_id": positive_int(args.get("offer_id"), "offer_id", 2**63-1),
                "quantity": positive_int(args.get("quantity"), "quantity")}
    if action == "propose_preference":
        return {"key": clean(args.get("key"), "key", 100).casefold(),
                "value": clean(args.get("value"), "value", 500)}
    raise ValueError("Unknown action")
