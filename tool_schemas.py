"""The public MCP response contract; extra fields, including descriptions, are rejected."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RestaurantIdentity(ToolResult):
    id: str
    name: str
    city: str
    cuisine: str
    is_open: bool


class DishMatch(ToolResult):
    id: str
    name: str
    price: int
    eta_minutes: int
    spice_level: int


class RestaurantMatch(RestaurantIdentity):
    rating: float
    open_hours: str
    matching_dishes: list[DishMatch] | None = None


class MenuDish(ToolResult):
    id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class MenuResult(ToolResult):
    restaurant: RestaurantIdentity
    dishes: list[MenuDish]


class OrderLine(ToolResult):
    dish_id: str
    name: str
    quantity: int
    unit_price: int


class OrderResult(ToolResult):
    id: str
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant: str
    address: str
    total: int
    items: list[OrderLine]


class CartLine(OrderLine):
    line_total: int


class CartResult(ToolResult):
    restaurant_id: str | None
    restaurant: str | None
    eta_minutes: int | None
    version: int
    items: list[CartLine]
    total: int
    budget_warning: str | None
    delivery_warning: str | None
    recent_orders: list[OrderResult] = Field(default_factory=list)


class PreviewResult(ToolResult):
    restaurant: str
    items: list[CartLine]
    total: int
    address: str
    eta_minutes: int
    high_value_confirmation_required: bool
    budget_warning: str | None
    confirmation_id: str
