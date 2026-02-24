import hashlib
from typing import TypeVar
from app.models.models import Variant

T = TypeVar("T", bound=Variant)


def check_targeting(targeting_rules: dict | None, entity_context: dict) -> bool:
    """
    Простейшая проверка таргетинга.
    targeting_rules: {"country": "RU", "device": "ios"}
    """
    if not targeting_rules:
        return True

    for key, expected_value in targeting_rules.items():
        if entity_context.get(key) != expected_value:
            return False
    return True


def get_variant_for_entity(
        entity_id: str,
        salt: str,
        traffic_share: float,
        variants: list[T],
        targeting_rules: dict | None = None,
        entity_context: dict | None = None
    ) -> T | None:

    if not check_targeting(targeting_rules, entity_context or {}):
        return None

    if not variants or traffic_share <= 0:
        return None

    combined_key = f"{salt}:{entity_id}".encode('utf-8')
    hash_hex = hashlib.md5(combined_key).hexdigest()
    hash_int = int(hash_hex, 16)

    user_bucket = (hash_int % 10000) / 10000.0

    if user_bucket >= traffic_share:
        return None

    variant_bucket = (hash_int // 10000 % 10000) / 10000.0

    total_weight = sum(v.weight for v in variants)
    cumulative_weight = 0.0

    for variant in variants:
        normalized_weight = variant.weight / total_weight
        cumulative_weight += normalized_weight
        if variant_bucket < cumulative_weight:
            return variant

    return variants[-1]