"""Tests for IdMappingService."""

import pytest

from whatsthedamage.models.domain.account import Account
from whatsthedamage.models.domain.dt_models import AggregatedRow, DateField, DisplayRawField
from whatsthedamage.services.cache_service import CacheService
from whatsthedamage.services.id_mapping_service import IdMappingService


class DictCacheBackend:
    """Minimal in-memory cache backend implementing CacheProtocol."""

    def __init__(self):
        self._store: dict[str, object] = {}

    def set(self, key, value, timeout: int) -> None:
        self._store[key] = value

    def get(self, key):
        return self._store.get(key)

    def delete(self, key) -> None:
        self._store.pop(key, None)

    def keys(self) -> list[str]:
        """Return the keys currently stored in the cache."""
        return list(self._store)


@pytest.fixture
def cache_backend():
    """Fresh in-memory cache backend."""
    return DictCacheBackend()


@pytest.fixture
def id_mapping_service(cache_backend):
    """IdMappingService backed by an in-memory cache."""
    return IdMappingService(CacheService(cache_backend))


def _make_account(rows: list[tuple[str, int]]) -> Account:
    """Build an Account with aggregated rows of (category_id, timestamp)."""
    data = [
        AggregatedRow(
            row_id=f"row-{index}",
            date=DateField(display="2023-01-01", timestamp=timestamp),
            category_id=category_id,
            total=DisplayRawField(display="-10.00 EUR", raw=-10.0),
            details=[],
        )
        for index, (category_id, timestamp) in enumerate(rows)
    ]
    return Account(id="default_account", data=data, currency="EUR")


class TestAccountMapping:
    """Tests for account number to opaque ID mapping."""

    def test_account_id_is_prefixed_and_deterministic(self, id_mapping_service):
        """Test that account IDs share the prefix and are stable for the same input."""
        first = id_mapping_service.get_account_id("result-1", "12345678-12345678")
        second = id_mapping_service.get_account_id("result-1", "12345678-12345678")
        assert first.startswith("acc_")
        assert len(first) == len("acc_") + 8
        assert first == second

    def test_account_ids_differ_per_account(self, id_mapping_service):
        """Test that different account numbers map to different opaque IDs."""
        first = id_mapping_service.get_account_id("result-1", "11111111-11111111")
        second = id_mapping_service.get_account_id("result-1", "22222222-22222222")
        assert first != second

    def test_account_id_served_from_cache(self, id_mapping_service, cache_backend):
        """Test that repeated lookups reuse the cached mapping."""
        account_id = id_mapping_service.get_account_id("result-1", "11111111-11111111")
        assert cache_backend.get("idmap:mapping:result-1:account:11111111-11111111") == account_id
        assert id_mapping_service.get_account_id("result-1", "11111111-11111111") == account_id

    def test_reverse_lookup_returns_account_number(self, id_mapping_service):
        """Test that the original account number can be recovered from the ID."""
        account_id = id_mapping_service.get_account_id("result-1", "11111111-11111111")
        assert id_mapping_service.get_account_number("result-1", account_id) == "11111111-11111111"

    def test_reverse_lookup_unknown_account_id_returns_none(self, id_mapping_service):
        """Test that unknown account IDs do not resolve."""
        assert id_mapping_service.get_account_number("result-1", "acc_deadbeef") is None

    def test_account_ids_are_isolated_per_result(self, id_mapping_service):
        """Test that mappings do not leak across processing results."""
        account_id = id_mapping_service.get_account_id("result-1", "11111111-11111111")
        assert id_mapping_service.get_account_number("result-2", account_id) is None


class TestCategoryMapping:
    """Tests for category name to opaque ID mapping."""

    def test_category_id_is_prefixed_and_deterministic(self, id_mapping_service):
        """Test that category IDs share the prefix and are stable."""
        first = id_mapping_service.get_category_id("result-1", "grocery")
        second = id_mapping_service.get_category_id("result-1", "grocery")
        assert first.startswith("cat_")
        assert first == second

    def test_category_id_served_from_cache(self, id_mapping_service, cache_backend):
        """Test that repeated category lookups reuse the cached mapping."""
        category_id = id_mapping_service.get_category_id("result-1", "grocery")
        assert cache_backend.get("idmap:mapping:result-1:category:grocery") == category_id

    def test_reverse_lookup_returns_category_name(self, id_mapping_service):
        """Test that the original category name can be recovered from the ID."""
        category_id = id_mapping_service.get_category_id("result-1", "grocery")
        assert id_mapping_service.get_category_name("result-1", category_id) == "grocery"

    def test_reverse_lookup_unknown_category_id_returns_none(self, id_mapping_service):
        """Test that unknown category IDs do not resolve."""
        assert id_mapping_service.get_category_name("result-1", "cat_deadbeef") is None


class TestMonthMapping:
    """Tests for month timestamp to opaque ID mapping."""

    def test_month_id_is_prefixed_and_deterministic(self, id_mapping_service):
        """Test that month IDs share the prefix and are stable."""
        first = id_mapping_service.get_month_id("result-1", "1700000000")
        second = id_mapping_service.get_month_id("result-1", "1700000000")
        assert first.startswith("month_")
        assert first == second

    def test_month_id_is_result_scoped(self, id_mapping_service, cache_backend):
        """Test that month keys carry the result_id scope segment."""
        month_id = id_mapping_service.get_month_id("result-1", "1700000000")
        assert cache_backend.get("idmap:mapping:result-1:month:1700000000") == month_id
        reverse_key = f"idmap:reverse_mapping:result-1:month:{month_id}"
        assert cache_backend.get(reverse_key) == "1700000000"

    def test_month_ids_are_isolated_per_result(self, id_mapping_service):
        """Test that the same timestamp in another result does not resolve."""
        month_id = id_mapping_service.get_month_id("result-1", "1700000000")
        assert id_mapping_service.get_month_timestamp("result-2", month_id) is None

    def test_month_keys_differ_across_results(self, id_mapping_service, cache_backend):
        """Test that the same timestamp under two results writes distinct keys."""
        id_mapping_service.get_month_id("result-1", "1700000000")
        id_mapping_service.get_month_id("result-2", "1700000000")
        keys = cache_backend.keys()
        assert "idmap:mapping:result-1:month:1700000000" in keys
        assert "idmap:mapping:result-2:month:1700000000" in keys

    def test_reverse_lookup_returns_timestamp(self, id_mapping_service):
        """Test that the original timestamp can be recovered from the month ID."""
        month_id = id_mapping_service.get_month_id("result-1", "1700000000")
        assert id_mapping_service.get_month_timestamp("result-1", month_id) == "1700000000"

    def test_reverse_lookup_rejects_foreign_prefix(self, id_mapping_service):
        """Test that non-month IDs are rejected outright."""
        assert id_mapping_service.get_month_timestamp("result-1", "acc_deadbeef") is None

    def test_reverse_lookup_unknown_month_id_returns_none(self, id_mapping_service):
        """Test that unknown month IDs do not resolve."""
        assert id_mapping_service.get_month_timestamp("result-1", "month_deadbeef") is None


class TestKeyScoping:
    """Tests pinning the key namespace and result-scope contract (AD-8)."""

    def test_all_written_keys_are_namespaced_and_result_scoped(self, id_mapping_service, cache_backend):
        """Test that every written key starts with 'idmap:' and carries the exact result scope."""
        account = _make_account([("grocery", 1700000000), ("transport", 1700003600)])
        id_mapping_service.create_mappings_for_result("result-1", {"11111111-11111111": account})

        keys = cache_backend.keys()
        assert keys
        for key in keys:
            # Key shape: idmap:(reverse_)mapping:{result_id}:{kind}:{value}
            segments = key.split(":")
            assert key.startswith("idmap:"), key
            assert len(segments) >= 3, key
            assert segments[2] == "result-1", key


class TestCreateMappingsForResult:
    """Tests for bulk mapping creation."""

    def test_creates_all_mappings_for_result(self, id_mapping_service):
        """Test that account, category and month mappings all become resolvable."""
        account = _make_account([("grocery", 1700000000), ("transport", 1700003600)])
        id_mapping_service.create_mappings_for_result("result-1", {"11111111-11111111": account})

        account_id = id_mapping_service.get_account_id("result-1", "11111111-11111111")
        assert id_mapping_service.get_account_number("result-1", account_id) == "11111111-11111111"

        grocery_id = id_mapping_service.get_category_id("result-1", "grocery")
        assert id_mapping_service.get_category_name("result-1", grocery_id) == "grocery"

        month_id = id_mapping_service.get_month_id("result-1", "1700000000")
        assert id_mapping_service.get_month_timestamp("result-1", month_id) == "1700000000"

    def test_reuses_cached_mappings(self, id_mapping_service):
        """Test that bulk creation does not duplicate existing mappings."""
        account = _make_account([("grocery", 1700000000)])
        id_mapping_service.create_mappings_for_result("result-1", {"11111111-11111111": account})
        first_account_id = id_mapping_service.get_account_id("result-1", "11111111-11111111")
        id_mapping_service.create_mappings_for_result("result-1", {"11111111-11111111": account})
        assert id_mapping_service.get_account_id("result-1", "11111111-11111111") == first_account_id


class TestClearMappingsForResult:
    """Tests for mapping cleanup."""

    def test_clear_mappings_is_a_safe_noop(self, id_mapping_service):
        """Test that clearing mappings completes without raising."""
        account = _make_account([("grocery", 1700000000)])
        id_mapping_service.create_mappings_for_result("result-1", {"11111111-11111111": account})
        id_mapping_service.clear_mappings_for_result("result-1")
        assert (
            id_mapping_service.get_account_number(
                "result-1", id_mapping_service.get_account_id("result-1", "11111111-11111111")
            )
            == "11111111-11111111"
        )
