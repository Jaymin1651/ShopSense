"""Relational schema for multi-vendor marketplace and analytics."""
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import String, Integer, DateTime, ForeignKey, Numeric, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))  # admin/vendor/customer
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey('vendors.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Vendor(Base):
    __tablename__ = 'vendors'
    id: Mapped[int] = mapped_column(primary_key=True)
    business_name: Mapped[str] = mapped_column(String(200))
    owner_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str] = mapped_column(String(30))
    category: Mapped[str] = mapped_column(String(100))
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal('10.00'))
    status: Mapped[str] = mapped_column(String(20), default='pending', index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Product(Base):
    __tablename__ = 'products'
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey('vendors.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default='')
    category: Mapped[str] = mapped_column(String(100), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Optional purchase cost; enables money-based inventory turnover (COGS / avg inventory value).
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    inventory: Mapped['Inventory'] = relationship(back_populates='product', uselist=False, cascade='all,delete-orphan')


class Warehouse(Base):
    __tablename__ = 'warehouses'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    location: Mapped[str] = mapped_column(String(200), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Category(Base):
    """Product category hierarchy (e.g. Electronics > Mobile). Products keep their
    category name; this table supplies the parent for roll-ups."""
    __tablename__ = 'categories'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey('categories.id'), nullable=True)


class Inventory(Base):
    __tablename__ = 'inventory'
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'), unique=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5)  # reorder level
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey('warehouses.id'), nullable=True)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)
    last_updated: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow,
                                                          nullable=True)
    product: Mapped[Product] = relationship(back_populates='inventory')


class InventoryMovement(Base):
    __tablename__ = 'inventory_movements'
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'), index=True)
    delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CustomerProfile(Base):
    __tablename__ = 'customer_profiles'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))


class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    status: Mapped[str] = mapped_column(String(20), default='placed')
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    items: Mapped[list['OrderItem']] = relationship(back_populates='order', cascade='all,delete-orphan', lazy='selectin')


class OrderItem(Base):
    __tablename__ = 'order_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'))
    vendor_id: Mapped[int] = mapped_column(ForeignKey('vendors.id'), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # snapshot at time of sale
    order: Mapped[Order] = relationship(back_populates='items')


class Interaction(Base):
    __tablename__ = 'interactions'
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'), index=True)
    event_type: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


Index('ix_order_items_vendor_order', OrderItem.vendor_id, OrderItem.order_id)


class WorkflowRun(Base):
    """One execution of an automated analytical workflow (Milestone 3)."""
    __tablename__ = 'workflow_runs'
    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(60), index=True)
    trigger: Mapped[str] = mapped_column(String(20), default='schedule')  # schedule, manual, simulation
    status: Mapped[str] = mapped_column(String(20), default='running', index=True)  # running, success, failed
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(Text, default='')
    metrics: Mapped[str] = mapped_column(Text, default='{}')  # JSON


class AnalyticsSnapshot(Base):
    """Pre-computed analytics result shared by API workers and refreshed by workflows.

    ``data_version`` records which state of the orders/interactions the payload
    was computed from, so readers can tell whether it is current.
    """
    __tablename__ = 'analytics_snapshots'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    scope: Mapped[str] = mapped_column(String(40), default='all')
    data_version: Mapped[str] = mapped_column(String(80))
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (Index('ix_snapshot_name_scope', 'name', 'scope', unique=True),)


class UATResponse(Base):
    """One user-acceptance-testing questionnaire (Milestone 4).

    Ratings are 1-5 (1 = very dissatisfied / strongly disagree, 5 = very
    satisfied / strongly agree). ``source`` is 'in_app' for the feedback page
    or 'import' for answers collected on paper or in an online form.
    """
    __tablename__ = 'uat_responses'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    role: Mapped[str] = mapped_column(String(20), index=True)  # admin, vendor, customer
    tester: Mapped[str] = mapped_column(String(120), default='')
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0)
    tasks_total: Mapped[int] = mapped_column(Integer, default=0)
    q_overall: Mapped[int] = mapped_column(Integer)
    q_ease: Mapped[int] = mapped_column(Integer)
    q_dashboards: Mapped[int] = mapped_column(Integer)
    q_accuracy: Mapped[int] = mapped_column(Integer)
    q_insights: Mapped[int] = mapped_column(Integer)
    q_speed: Mapped[int] = mapped_column(Integer)
    would_recommend: Mapped[int] = mapped_column(Integer)
    comments: Mapped[str] = mapped_column(Text, default='')
    source: Mapped[str] = mapped_column(String(20), default='in_app')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
