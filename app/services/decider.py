import hashlib
from typing import TypeVar
from app.models.models import Variant

T = TypeVar("T", bound=Variant)

def get_variant_for_entity(entity_id: str, salt: str, traffic_share: float, variants: list[T]) -> T | None:
    if not variants or traffic_share <= 0:
        return None

    combined_key = f"{salt}:{entity_id}".encode('utf-8')
    hash_hex = hashlib.md5(combined_key).hexdigest()
    hash_int = int(hash_hex, 16)

    # Получаем точность до 0.01%
    bucket = (hash_int % 10000) / 10000.0

    if bucket >= traffic_share:
        return None

    variant_bucket = bucket / traffic_share

    cumulative_weight = 0.0
    for variant in variants:
        cumulative_weight += variant.weight
        if variant_bucket <= cumulative_weight:
            return variant

    return variants[0]
