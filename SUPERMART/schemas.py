from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class ProductRecord(BaseModel):
    sku: str
    barcode: str = ""
    name: str
    category: str
    unit: str
    unit_price: float = Field(ge=0)
    supplier_id: str


class InventoryItem(BaseModel):
    sku: str
    barcode: str = ""
    name: str
    category: str
    unit: str
    unit_price: float = Field(ge=0)
    stock_qty: int = Field(ge=0)
    min_stock: int = Field(ge=0)
    suggested_order: int = Field(gt=0)
    expiry_date: str
    supplier_id: str
    supplier_name: Optional[str] = None

    @property
    def is_low_stock(self) -> bool:
        return self.stock_qty < self.min_stock


class SupplierRecord(BaseModel):
    supplier_id: str
    name: str
    contact_person: str
    phone: str
    city: str
    category_focus: str
    cost_ratio: float = Field(gt=0, le=1.0)


class SaleRecord(BaseModel):
    id: int
    sale_date: str
    period: Literal["Morning", "Afternoon", "Evening"]
    sku: str
    product_name: str
    qty_sold: int = Field(gt=0)
    revenue: float = Field(ge=0)


class PurchaseOrderItem(BaseModel):
    sku: str
    product_name: str
    unit: str
    qty: int = Field(gt=0)
    unit_cost: float = Field(ge=0)
    line_total: float = Field(ge=0)


class PurchaseOrder(BaseModel):
    id: int
    supplier_id: str
    supplier_name: str
    status: Literal["pending_approval", "approved", "rejected", "received"]
    total_cost: float = Field(ge=0)
    notes: str = ""
    created_at: str
    approved_at: Optional[str] = None
    items: list[PurchaseOrderItem] = Field(default_factory=list)


class AuditLogEntry(BaseModel):
    id: int
    timestamp: str
    actor: str
    action: str
    details: str


class CustomerRecord(BaseModel):
    customer_id: str
    name: str
    phone: str
    created_at: str


class ApprovedOffer(BaseModel):
    sku: str
    discount_pct: float = Field(ge=0, le=50)
    reason: str
    valid_until: str


class CustomerCartItem(BaseModel):
    sku: str
    barcode: str = ""
    product_name: str
    category: str
    unit: str
    qty: int = Field(gt=0)
    unit_price: float = Field(ge=0)
    discount_pct: float = Field(default=0.0, ge=0, le=50)
    final_unit_price: float = Field(ge=0)
    line_total: float = Field(ge=0)
    available_stock: int = Field(ge=0)


class PickupOrderItem(BaseModel):
    sku: str
    product_name: str
    unit: str
    qty: int = Field(gt=0)
    unit_price: float = Field(ge=0)
    discount_pct: float = Field(default=0.0, ge=0, le=50)
    final_unit_price: float = Field(ge=0)
    line_total: float = Field(ge=0)


class PickupOrder(BaseModel):
    order_id: str
    pickup_token: str
    customer_id: str
    customer_name: str
    customer_phone: str
    pickup_slot: str
    status: Literal[
        "Order Placed",
        "Stock Reserved",
        "Awaiting Preparation",
        "Ready for Pickup",
        "Completed",
        "Cancelled",
    ]
    payment_status: str
    subtotal: float = Field(ge=0)
    discount_total: float = Field(ge=0)
    total_amount: float = Field(ge=0)
    created_at: str
    updated_at: str
    items: list[PickupOrderItem] = Field(default_factory=list)
