import hashlib


def get_variant_for_entity(entity_id: str, salt: str, traffic_share: float, variants: list) -> dict:
    combined_key = f"{salt}:{entity_id}".encode('utf-8')

    hash_hex = hashlib.md5(combined_key).hexdigest()
    hash_int = int(hash_hex, 16)

    # Получаем точность до 1%
    bucket = (hash_int % 100) / 100.0

    if bucket >= traffic_share:
        return None  # Пользователь видит default_value

    cumulative_weight = 0.0
    for variant in variants:
        cumulative_weight += variant.weight
        if bucket < cumulative_weight:
            return variant

    return variants[0]
