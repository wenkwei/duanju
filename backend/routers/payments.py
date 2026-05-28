from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import get_db
from models import User, Order, OrderStatus, CreditsLog
from routers.auth import require_user

router = APIRouter(prefix="/api/payments", tags=["payments"])

PRICING = {
    50: 9.9,
    200: 29.9,
    500: 69.9,
}


VALID_CHANNELS = {"wechat", "alipay"}


class CreateOrderReq(BaseModel):
    credits: int
    channel: str


@router.post("/create")
def create_order(
    req: CreateOrderReq,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if req.credits not in PRICING:
        raise HTTPException(status_code=400, detail="无效的点数套餐")
    if req.channel not in VALID_CHANNELS:
        raise HTTPException(status_code=400, detail="无效的支付方式")

    amount_yuan = PRICING[req.credits]

    order = Order(
        user_id=user.id,
        amount=int(amount_yuan * 100),
        credits=req.credits,
        channel=req.channel,
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    from payments.hejiao import create_payment

    try:
        qr_url = create_payment(
            order.id, amount_yuan, f"充值 {req.credits} 点数", req.channel
        )
    except NotImplementedError:
        user.credits += req.credits
        log = CreditsLog(
            user_id=user.id,
            amount=req.credits,
            reason=f"测试模式充值 {req.credits} 点数",
            order_id=order.id,
        )
        db.add(log)
        order.status = OrderStatus.paid
        db.commit()
        return {
            "order_id": order.id,
            "qr_url": "",
            "test_mode": True,
            "credits": req.credits,
        }

    return {"order_id": order.id, "qr_url": qr_url}


@router.post("/callback")
async def payment_callback(request: Request, db: Session = Depends(get_db)):
    body = await request.json()
    from payments.hejiao import verify_callback

    if not verify_callback(body):
        raise HTTPException(status_code=400, detail="签名验证失败")

    order_id = body.get("order_id")
    trade_no = body.get("trade_no")
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order or order.status != OrderStatus.pending:
        return {"errcode": 0}

    user = db.query(User).filter(User.id == order.user_id).first()
    user.credits += order.credits
    order.status = OrderStatus.paid
    order.trade_no = trade_no

    log = CreditsLog(
        user_id=user.id,
        amount=order.credits,
        reason=f"充值 {order.credits} 点数",
        order_id=order.id,
    )
    db.add(log)
    db.commit()
    return {"errcode": 0}


@router.get("/{order_id}/status")
def query_order(
    order_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {"order_id": order.id, "status": order.status.value, "credits": order.credits}
