import enum, uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Boolean, Enum, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from database import Base

def _uuid(): return uuid.uuid4().hex[:12]
def _now(): return datetime.now(timezone.utc)

class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"

class GenerationStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"

class OrderStatus(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    failed = "failed"

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    credits = Column(Integer, default=0, nullable=False)
    total_generated = Column(Integer, default=0, nullable=False)
    role = Column(Enum(UserRole), default=UserRole.user, nullable=False)
    disabled = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    generations = relationship("Generation", back_populates="user")
    orders = relationship("Order", back_populates="user")
    credits_logs = relationship("CreditsLog", back_populates="user")

class Generation(Base):
    __tablename__ = "generations"
    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    style_id = Column(String, nullable=False)
    style_name = Column(String, nullable=False)
    credits_cost = Column(Integer, default=0, nullable=False)
    status = Column(Enum(GenerationStatus), default=GenerationStatus.pending, nullable=False)
    progress = Column(Integer, default=0)
    video_url = Column(String, nullable=True)
    duration = Column(Integer, nullable=True)
    provider = Column(String(50), nullable=True)
    external_task_id = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    video_url_fetched_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    user = relationship("User", back_populates="generations")

class Style(Base):
    __tablename__ = "styles"
    id = Column(String, primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="")
    preview_color = Column(String(7), default="#6366f1")
    icon = Column(String(10), default="🎬")
    prompt_template = Column(Text, default="{prompt}")

class Order(Base):
    __tablename__ = "orders"
    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    credits = Column(Integer, nullable=False)
    channel = Column(String(50), nullable=False)
    status = Column(Enum(OrderStatus), default=OrderStatus.pending, nullable=False)
    trade_no = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    user = relationship("User", back_populates="orders")

class CreditsLog(Base):
    __tablename__ = "credits_logs"
    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    reason = Column(String, nullable=False)
    order_id = Column(String, ForeignKey("orders.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    user = relationship("User", back_populates="credits_logs")

class Setting(Base):
    __tablename__ = "settings"
    key = Column(String, primary_key=True)
    value = Column(String, nullable=False)
