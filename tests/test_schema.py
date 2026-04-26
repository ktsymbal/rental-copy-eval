import copy

import pytest
from pydantic import ValidationError

from src.schema import AmenityCode, GeneratedCopy, Property

CANONICAL_PROPERTY: dict = {
    "property_id": 1,
    "property_name": "Sunset Villa",
    "property_type": "Villa",
    "description": {
        "name": "Sunset Villa",
        "headline": "Breathtaking ocean views",
        "description": "<p>A stunning retreat.</p>",
    },
    "amenities": ["Wifi", "PrivatePool", "DishWasher"],
    "image_urls": ["https://example.com/img1.jpg"],
    "reviews": ["Great stay!", "Loved it."],
    "num_of_reviews": 2,
    "average_review_score": 4.8,
    "rental_info": {"max_guests": 6, "bedrooms": 3, "bathrooms": 2},
    "location": {
        "city": "Marbella",
        "country": "Spain",
        "latitude": 36.51,
        "longitude": -4.88,
    },
    "policies": {
        "cancellation_policy": "Free cancellation within 48 hours",
        "payment_schedule": "50% upfront, 50% on arrival",
        "damage_deposit": "€500",
    },
    "house_rules": {"check_in_time": "3 PM", "check_out_time": "11 AM"},
}

CANONICAL_COPY: dict = {
    "hero_headline": "Your private Marbella escape with pool",
    "highlights": [
        "Unobstructed ocean views from every terrace",
        "Walking distance to Marbella's old town and beach",
        "Ideal for groups of up to six seeking privacy and sun",
    ],
    "about": (
        "Perched above the Costa del Sol, Sunset Villa is a three-bedroom retreat where "
        "every terrace catches the same sweep of ocean horizon. Mornings begin with espresso "
        "from the Italian-style machine in the open kitchen, taken outside as the haze lifts "
        "off the bay; afternoons stretch out on sun-warmed teak loungers beside the heated "
        "private pool, with the old-town rooftops just visible past the pines. The villa "
        "sleeps six in proper comfort — three king bedrooms, two ensuite — and the long "
        "central living room turns naturally into the evening gathering point as the dining "
        "doors slide open onto the upper terrace. Walking distance to Marbella's harbour and "
        "the beach paseo means you can leave the car parked all week if you want to. The "
        "space feels distinctly private without ever feeling remote, which is the trick "
        "good villas pull off and lesser ones miss entirely."
    ),
    "amenities_descriptions": [
        "Superfast broadband WiFi throughout",
        "Private heated pool exclusively for guests",
        "Dishwasher for effortless clean-ups",
    ],
}


def _prop(**overrides) -> dict:
    data = copy.deepcopy(CANONICAL_PROPERTY)
    data.update(overrides)
    return data


def _nested_prop(path: str, value) -> dict:
    data = copy.deepcopy(CANONICAL_PROPERTY)
    keys = path.split(".")
    obj = data
    for k in keys[:-1]:
        obj = obj[k]
    obj[keys[-1]] = value
    return data


def _delete_nested(path: str) -> dict:
    data = copy.deepcopy(CANONICAL_PROPERTY)
    keys = path.split(".")
    obj = data
    for k in keys[:-1]:
        obj = obj[k]
    del obj[keys[-1]]
    return data


class TestPropertyHappyPath:
    def test_canonical_loads(self):
        prop = Property.model_validate(CANONICAL_PROPERTY)
        assert prop.property_id == 1
        assert prop.house_rules.check_in_time == "3 PM"
        assert AmenityCode.Wifi in prop.amenities


class TestPropertyPolicies:
    @pytest.mark.parametrize("field", ["cancellation_policy", "payment_schedule", "damage_deposit"])
    def test_accepts_string(self, field):
        Property.model_validate(_nested_prop(f"policies.{field}", "Some policy text"))

    @pytest.mark.parametrize("field", ["cancellation_policy", "payment_schedule", "damage_deposit"])
    def test_accepts_null(self, field):
        Property.model_validate(_nested_prop(f"policies.{field}", None))

    @pytest.mark.parametrize("field", ["cancellation_policy", "payment_schedule", "damage_deposit"])
    def test_requires_key_present(self, field):
        with pytest.raises(ValidationError):
            Property.model_validate(_delete_nested(f"policies.{field}"))


class TestPropertyRequiredFields:
    @pytest.mark.parametrize(
        "key",
        [
            "property_id", "property_name", "property_type", "description",
            "amenities", "image_urls", "reviews", "num_of_reviews",
            "average_review_score", "rental_info", "location", "policies", "house_rules",
        ],
    )
    def test_missing_raises(self, key):
        data = copy.deepcopy(CANONICAL_PROPERTY)
        del data[key]
        with pytest.raises(ValidationError):
            Property.model_validate(data)


class TestPropertyNumericRanges:
    def test_review_score_too_high(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_prop(average_review_score=6.0))

    def test_review_score_too_low(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_prop(average_review_score=-0.1))

    def test_review_score_boundary_zero(self):
        Property.model_validate(_prop(average_review_score=0.0))

    def test_review_score_boundary_five(self):
        Property.model_validate(_prop(average_review_score=5.0))

    def test_max_guests_zero(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("rental_info.max_guests", 0))

    def test_bedrooms_negative(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("rental_info.bedrooms", -1))

    def test_bathrooms_negative(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("rental_info.bathrooms", -1))

    def test_num_of_reviews_negative(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_prop(num_of_reviews=-1))

    def test_latitude_out_of_range(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("location.latitude", 91.0))

    def test_longitude_out_of_range(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("location.longitude", 181.0))


class TestPropertyExtraForbidden:
    @pytest.mark.parametrize(
        "path,extra_key",
        [
            ("", "extra_top"),
            ("description", "extra_desc"),
            ("rental_info", "extra_rental"),
            ("location", "extra_loc"),
            ("policies", "extra_pol"),
            ("house_rules", "extra_hr"),
        ],
    )
    def test_extra_key_raises(self, path, extra_key):
        data = copy.deepcopy(CANONICAL_PROPERTY)
        target = data if path == "" else data[path]
        target[extra_key] = "oops"
        with pytest.raises(ValidationError):
            Property.model_validate(data)


class TestPropertyAmenityCode:
    def test_unknown_code_raises(self):
        with pytest.raises(ValidationError):
            Property.model_validate(_prop(amenities=["Teleporter"]))


class TestPropertyTimeFormat:
    @pytest.mark.parametrize("bad_time", ["15:00", "3pm", "13 PM", "0 AM", "3 pm"])
    def test_check_in_rejects_bad(self, bad_time):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("house_rules.check_in_time", bad_time))

    @pytest.mark.parametrize("bad_time", ["15:00", "3pm", "13 PM", "0 AM", "3 pm"])
    def test_check_out_rejects_bad(self, bad_time):
        with pytest.raises(ValidationError):
            Property.model_validate(_nested_prop("house_rules.check_out_time", bad_time))

    @pytest.mark.parametrize("good_time", ["3 PM", "11 AM", "11:30 AM", "12 AM", "12 PM"])
    def test_check_in_accepts_valid(self, good_time):
        Property.model_validate(_nested_prop("house_rules.check_in_time", good_time))

    @pytest.mark.parametrize("good_time", ["3 PM", "11 AM", "11:30 AM", "12 AM", "12 PM"])
    def test_check_out_accepts_valid(self, good_time):
        Property.model_validate(_nested_prop("house_rules.check_out_time", good_time))


class TestGeneratedCopyHappyPath:
    def test_canonical_loads(self):
        result = GeneratedCopy.model_validate(CANONICAL_COPY)
        assert result.hero_headline.startswith("Your private")
        assert len(result.highlights) == 3


class TestGeneratedCopyHighlights:
    def test_too_few(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "highlights": ["One", "Two"]})

    def test_too_many(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "highlights": [f"Item {i}" for i in range(7)]})

    def test_empty_bullet(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "highlights": ["Valid", "Valid", ""]})


class TestGeneratedCopyRequiredText:
    def test_empty_hero_headline(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "hero_headline": ""})

    def test_empty_about(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "about": ""})


class TestGeneratedCopyAmenitiesDescriptions:
    def test_too_few(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "amenities_descriptions": ["One", "Two"]})

    def test_too_many(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "amenities_descriptions": [f"A {i}" for i in range(9)]})

    def test_empty_item(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "amenities_descriptions": ["Valid", "Valid", ""]})


class TestGeneratedCopyExtraForbidden:
    def test_extra_key_raises(self):
        with pytest.raises(ValidationError):
            GeneratedCopy.model_validate({**CANONICAL_COPY, "extra_field": "oops"})
