from config import settings

PAY_API = "https://api.xunhupay.com/payment/do.html"


def create_payment(
    order_id: str, amount_yuan: float, title: str, channel: str = "wechat"
) -> str:
    raise NotImplementedError(
        "Payment integration - implement per xunhupay docs"
    )


def verify_callback(data: dict) -> bool:
    raise NotImplementedError("Payment callback verification")
