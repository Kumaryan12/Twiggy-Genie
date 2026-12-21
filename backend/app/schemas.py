from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

from .policy import normalize

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Budget = Annotated[int, Field(strict=True, gt=0, le=21474836)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Address = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180)]


def canonical(values):
    try:
        return sorted({normalize(v) for v in values})
    except ValueError:
        raise PydanticCustomError(
            "unsupported_allergen", "Unsupported allergen"
        ) from None


Tags = Annotated[
    list[Annotated[str, Field(max_length=50)]],
    Field(max_length=32),
    AfterValidator(canonical),
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_max_length=512)


class Evaluation(Input):
    diet: Diet
    allergens: Tags
    city: Name
    budget: Budget


class Patch(Input):
    diet: Diet | None = None
    allergens: Tags | None = None
    city: Name | None = None
    budget: Budget | None = None
    full_name: Name | None = None
    address: Address | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def valid_patch(self):
        if not self.model_fields_set or any(
            getattr(self, k) is None
            for k in self.model_fields_set & {"diet", "budget", "city", "allergens"}
        ):
            raise ValueError("Empty update or null required field")
        if ("latitude" in self.model_fields_set) != (
            "longitude" in self.model_fields_set
        ) or (self.latitude is None) != (self.longitude is None):
            raise ValueError("Supply both coordinates together")
        return self


class ProfileView(Evaluation):
    full_name: Name | None = None
    address: Address | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def paired(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Supply both coordinates together")
        return self


class Credentials(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class Signup(ProfileView, Credentials):
    password: SecretStr = Field(min_length=15, max_length=128)

    @model_validator(mode="after")
    def password_policy(self):
        if not self.password.get_secret_value().strip():
            raise ValueError("Blank password")
        return self


class Token(BaseModel):
    token: str


class Identity(BaseModel):
    id: UUID
    email: str | None
    account_type: Literal["regular", "evaluation"]
