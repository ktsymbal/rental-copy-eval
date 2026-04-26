from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

ABOUT_WORD_BOUNDS = (80, 220)
HEADLINE_WORD_BOUNDS = (4, 16)


class AmenityCode(StrEnum):
    AirConditioning = "AirConditioning"
    Balcony = "Balcony"
    Barbecue = "Barbecue"
    BathroomAndLaundry = "BathroomAndLaundry"
    BoardGames = "BoardGames"
    CableTV = "CableTV"
    CarbonMonoxideDetector = "CarbonMonoxideDetector"
    CoffeeMaker = "CoffeeMaker"
    DishWasher = "DishWasher"
    Dryer = "Dryer"
    Fireplace = "Fireplace"
    FreeParking = "FreeParking"
    FullKitchen = "FullKitchen"
    Garden = "Garden"
    GarageParking = "GarageParking"
    Gym = "Gym"
    Heating = "Heating"
    HotTub = "HotTub"
    InternetBroadband = "InternetBroadband"
    Microwave = "Microwave"
    PrivatePool = "PrivatePool"
    Refrigerator = "Refrigerator"
    SmartTV = "SmartTV"
    SmokeDetector = "SmokeDetector"
    WashingMachine = "WashingMachine"
    WheelchairAccessible = "WheelchairAccessible"
    Wifi = "Wifi"


_TIME_PATTERN = r"^(1[0-2]|[1-9])(:[0-5]\d)? (AM|PM)$"


class PropertyDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    headline: str
    description: str  # raw HTML preserved; stripping is a pipeline concern


class RentalInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_guests: int = Field(ge=1)
    bedrooms: int = Field(ge=0)
    bathrooms: int = Field(ge=0)


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str
    country: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Policies(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cancellation_policy: str | None
    payment_schedule: str | None
    damage_deposit: str | None


class HouseRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_in_time: str = Field(pattern=_TIME_PATTERN)
    check_out_time: str = Field(pattern=_TIME_PATTERN)


class Property(BaseModel):
    model_config = ConfigDict(extra="forbid")

    property_id: int
    property_name: str
    property_type: str
    description: PropertyDescription
    amenities: list[AmenityCode]
    image_urls: list[str]
    reviews: list[str]
    num_of_reviews: int = Field(ge=0)
    average_review_score: float = Field(ge=0.0, le=5.0)
    rental_info: RentalInfo
    location: Location
    policies: Policies
    house_rules: HouseRules


class GeneratedCopy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hero_headline: Annotated[str, Field(min_length=1, max_length=120)]
    highlights: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=140)]],
        Field(min_length=3, max_length=6),
    ]
    about: Annotated[str, Field(min_length=1, max_length=2000)]
    amenities_descriptions: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=120)]],
        Field(min_length=3, max_length=8),
    ]

    @model_validator(mode="after")
    def _check_word_counts(self) -> "GeneratedCopy":
        if msg := _check_word_count(self.about, ABOUT_WORD_BOUNDS):
            raise ValueError(f"about: {msg}")
        if msg := _check_word_count(self.hero_headline, HEADLINE_WORD_BOUNDS):
            raise ValueError(f"hero_headline: {msg}")
        return self


def _check_word_count(text: str, bounds: tuple[int, int]) -> str | None:
    """Return an error message if `text`'s word count falls outside `bounds`, else None."""
    words = len(text.split())
    lo, hi = bounds
    if lo <= words <= hi:
        return None
    return f"{words} words (target {lo}–{hi})"