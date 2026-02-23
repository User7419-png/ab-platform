from app.services.decider import get_variant_for_entity
from app.models.models import Variant

def create_mock_variants(total_weight: float):
    return [
        Variant(variant_name="A", weight=total_weight/2, is_control=True, value="red"),
        Variant(variant_name="B", weight=total_weight/2, is_control=False, value="blue"),
    ]


def test_stickiness():
    traffic_share = 0.2
    variants = create_mock_variants(traffic_share)
    entity_id = "user_123"
    salt = "experiment_123"

    first_result = get_variant_for_entity(entity_id, salt, traffic_share, variants)

    for _ in range(10):
        subsequent_result = get_variant_for_entity(entity_id, salt, traffic_share, variants)
        assert first_result == subsequent_result


def test_distribution_accuracy():
    traffic_share = 0.2
    variants = create_mock_variants(traffic_share)  # A=10%, B=10%, всего 20%
    salt = "test_salt"
    total_users = 10000

    results = {"A": 0, "B": 0, "default": 0}

    for i in range(total_users):
        res = get_variant_for_entity(str(i), salt, traffic_share, variants)
        if res is None:
            results["default"] += 1
        else:
            results[res.variant_name] += 1

    # Проверяем отклонение (<=2%)
    # Ожидаем: A ~ 1000, B ~ 1000, default ~ 8000
    print(results["A"])
    print(results["B"])
    print(results["default"])
    assert 900 <= results["A"] <= 1100
    assert 900 <= results["B"] <= 1100
    assert 7800 <= results["default"] <= 8200


def test_different_salts_give_different_results():
    traffic_share = 1.0
    variants = create_mock_variants(traffic_share)

    found_difference = False
    for i in range(10):
        entity_id = f"user_{i}"
        res1 = get_variant_for_entity(entity_id, "salt_A", traffic_share, variants)
        res2 = get_variant_for_entity(entity_id, "salt_B", traffic_share, variants)

        if res1.variant_name != res2.variant_name:
            found_difference = True
            break

    assert found_difference