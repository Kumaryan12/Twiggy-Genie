from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, computed_field, model_validator

from .delivery import Estimate
from .schemas import Budget, Diet, Input, Latitude, Longitude, Name, Tags

Quantity = Annotated[int, Field(strict=True, ge=1, le=20)]
DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
Version = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


class Mutation(Input):
    expected_version: Version | None = None


class Reorder(Input):
    expected_cart_id: UUID
    expected_version: Version
    dish_name: Name | None = None


class Add(Mutation):
    dish_id: DishID
    quantity: Quantity = 1


class SetQuantity(Mutation):
    quantity: Quantity


class Swap(Mutation):
    item_id: UUID
    replacement_dish_id: DishID
    quantity: Quantity


class Constraints(Mutation):
    max_total: Budget | None = None
    diet: Diet | None = None
    jain_friendly: StrictBool | None = None
    exclude_allergens: Tags | None = None
    max_eta: int | None = Field(None, strict=True, gt=0, le=2147483647)
    min_spice: int | None = Field(None, strict=True, ge=0, le=5)
    max_spice: int | None = Field(None, strict=True, ge=0, le=5)
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def check_patch(self):
        keys = self.model_fields_set - {"expected_version"}
        if not keys or any(getattr(self, k) is None for k in keys):
            raise ValueError("Supply non-null constraints")
        if ("latitude" in keys) != ("longitude" in keys):
            raise ValueError("Coordinates must be paired")
        return self


class Line(BaseModel):
    item_id: UUID
    dish_id: str
    name: str
    quantity: int
    unit_price_paise: int
    subtotal_paise: int
    eligible: bool
    reasons: list[str]


class Rules(BaseModel):
    diet: Diet | None
    exclude_allergens: list[str]
    max_total_paise: int | None
    max_eta: int | None
    min_spice: int | None
    max_spice: int | None
    explicit_location: bool


class CartView(BaseModel):
    cart_id: UUID
    version: int
    status: Literal["active"]
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[Line]
    constraints: Rules
    effective_diet: Diet
    effective_allergens: list[str]
    subtotal_paise: int
    delivery_paise: int
    fees_paise: int
    total_paise: int
    effective_budget_paise: int
    remaining_budget_paise: int
    delivery: Estimate | None
    valid: bool
    reasons: list[str]
    requires_additional_confirmation: bool

    @computed_field
    @property
    def affected_item_ids(self) -> list[UUID]:
        """A cumulative budget violation involves the entire basket."""
        return [
            line.item_id
            for line in self.items
            if not line.eligible or self.remaining_budget_paise < 0
        ]
