import hashlib
import hmac


def signature(order_id):
    return hmac.new(
        b"test-only-payment-secret",
        f"{order_id}|pay_{order_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
