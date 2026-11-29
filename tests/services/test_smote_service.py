"""Tests for SmoteService."""

import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.preprocessing import FunctionTransformer

from whatsthedamage.config.ml_config import MLConfig
from whatsthedamage.services.smote_service import SmoteService


@pytest.fixture
def smote_config():
    """Default SMOTE configuration with small, deterministic parameters."""
    return MLConfig(
        smote_k_neighbors=5,
        smote_oversampling_factor=3,
        smote_majority_size_limit=0.8,
        smote_random_state=42,
    )


@pytest.fixture
def service(smote_config):
    """SmoteService built from the default test configuration."""
    return SmoteService(smote_config)


def _make_features(n_majority: int, n_rare: int) -> tuple[pd.DataFrame, pd.Series]:
    """Build a feature frame and labels with one majority and one rare category."""
    rows = []
    labels = []
    for _ in range(n_majority):
        rows.append({"type": "Deposit", "partner": "Major Partner Co", "amount": 100.0})
        labels.append("majority")
    for i in range(n_rare):
        rows.append({"type": "Payment", "partner": f"Rare Partner {i}", "amount": -(i + 1.0)})
        labels.append("rare")
    return pd.DataFrame(rows), pd.Series(labels)


class TestCalculateParameters:
    """Tests for SmoteService.calculate_parameters."""

    def test_calculates_effective_k_and_sampling_strategy(self, service):
        """Test effective k and per-category target sizes for rare categories."""
        y = pd.Series(["a"] * 30 + ["b"] * 5 + ["c"] * 4)
        effective_k, strategy = service.calculate_parameters(y, ["b", "c"])
        # smallest rare class has 4 samples, so k is capped at 3
        assert effective_k == 3
        # b: min(5 * 3, 30 * 0.8) = 15; c: min(4 * 3, 24) = 12
        assert strategy == {"b": 15, "c": 12}

    def test_target_capped_by_majority_size_limit(self, service):
        """Test that targets never exceed the majority-size limit."""
        y = pd.Series(["a"] * 5 + ["b"] * 100)
        _, strategy = service.calculate_parameters(y, ["a"])
        # 5 * 3 = 15 capped at 100 * 0.8 = 80
        assert strategy == {"a": 15}

    def test_categories_that_cannot_grow_are_excluded(self, smote_config):
        """Test that rare categories already at their target are not oversampled."""
        smote_config.smote_oversampling_factor = 1
        service = SmoteService(smote_config)
        y = pd.Series(["a"] * 20 + ["b"] * 20)
        _, strategy = service.calculate_parameters(y, ["b"])
        assert strategy == {}

    def test_zero_k_neighbors_config_yields_zero(self, smote_config):
        """Test that a zero k_neighbors configuration propagates to effective k."""
        smote_config.smote_k_neighbors = 0
        service = SmoteService(smote_config)
        y = pd.Series(["a"] * 20 + ["b"] * 5)
        effective_k, _ = service.calculate_parameters(y, ["b"])
        assert effective_k == 0


class TestShouldApplySmote:
    """Tests for SmoteService.should_apply_smote."""

    def _base_args(self, n_majority=20, n_rare=5):
        X, y = _make_features(n_majority, n_rare)
        return X, y

    def test_returns_false_without_rare_categories(self, service):
        """Test that SMOTE is skipped when no rare categories are given."""
        X, y = self._base_args()
        assert service.should_apply_smote(X, y, [], 5, {"rare": 10}) is False

    def test_returns_false_when_effective_k_is_zero(self, smote_config):
        """Test that SMOTE is skipped when k_neighbors is smaller than one."""
        smote_config.smote_k_neighbors = 0
        service = SmoteService(smote_config)
        X, y = self._base_args()
        assert service.should_apply_smote(X, y, ["rare"], 0, {"rare": 10}) is False

    def test_returns_false_when_no_oversampling_needed(self, service):
        """Test that SMOTE is skipped when the sampling strategy is empty."""
        X, y = self._base_args()
        assert service.should_apply_smote(X, y, ["rare"], 5, {}) is False

    def test_returns_false_when_too_few_samples(self, service):
        """Test that SMOTE is skipped for very small training sets."""
        X, y = self._base_args(n_majority=6, n_rare=2)
        assert service.should_apply_smote(X, y, ["rare"], 5, {"rare": 6}) is False

    def test_returns_false_when_all_categories_are_rare(self, service):
        """Test that SMOTE is skipped when every category is rare."""
        X, y = self._base_args()
        assert service.should_apply_smote(X, y, ["majority", "rare"], 5, {"rare": 10}) is False

    def test_returns_true_when_all_conditions_hold(self, service):
        """Test that SMOTE is applied when every safety condition passes."""
        X, y = self._base_args()
        assert service.should_apply_smote(X, y, ["rare"], 5, {"rare": 15}) is True


class TestCreateSyntheticSamples:
    """Tests for SmoteService.create_synthetic_samples."""

    def test_creates_expected_number_of_synthetic_rows(self, service):
        """Test that the combined frame has one row per resampled sample."""
        X = pd.DataFrame(
            {
                "type": ["Payment"] * 3,
                "partner": ["Alpha", "Beta", "Gamma"],
                "amount": [-1.0, -2.0, -3.0],
            }
        )
        X_resampled = np.zeros((5, 8))
        result = service.create_synthetic_samples(X, X_resampled)
        assert len(result) == 5
        assert list(result.columns) == ["type", "partner", "amount"]
        assert list(result.index) == [0, 1, 2, 3, 4]

    def test_synthetic_rows_vary_from_originals(self, service):
        """Test that synthetic rows carry unique type and varied amount values."""
        X = pd.DataFrame(
            {
                "type": ["Payment"] * 3,
                "partner": ["Alpha", "Beta", "Gamma"],
                "amount": [-1.0, -2.0, -3.0],
            }
        )
        X_resampled = np.zeros((5, 8))
        result = service.create_synthetic_samples(X, X_resampled)

        first_synthetic = result.iloc[3]
        assert first_synthetic["type"] == "Payment_syn0"
        assert first_synthetic["partner"] == "Alpha_v0"
        assert first_synthetic["amount"] == pytest.approx(-1.0 * 0.94)

        second_synthetic = result.iloc[4]
        assert second_synthetic["type"] == "Payment_syn1"
        assert second_synthetic["partner"] == "Beta_v1"
        assert second_synthetic["amount"] == pytest.approx(-2.0 * 0.96)

        # Original rows are preserved untouched
        assert result.iloc[0]["partner"] == "Alpha"
        assert result.iloc[2]["amount"] == -3.0


class TestApplySmote:
    """Tests for SmoteService.apply_smote end-to-end."""

    def _preprocessor(self):
        return ColumnTransformer(
            transformers=[
                ("type_vec", HashingVectorizer(n_features=16, alternate_sign=False), "type"),
                ("partner_vec", HashingVectorizer(n_features=16, alternate_sign=False), "partner"),
                ("amount_sign", FunctionTransformer(np.sign, validate=False), ["amount"]),
            ]
        )

    def test_returns_input_unchanged_when_all_categories_rare(self, service):
        """Test that apply_smote is a no-op when every category is marked rare."""
        X, y = _make_features(12, 4)
        x_result, y_result = service.apply_smote(X, y, self._preprocessor(), ["majority", "rare"])
        assert x_result is X
        assert y_result is y

    def test_returns_input_unchanged_for_small_training_sets(self, service):
        """Test that apply_smote is a no-op below the minimum sample count."""
        X, y = _make_features(6, 2)
        x_result, y_result = service.apply_smote(X, y, self._preprocessor(), ["rare"])
        assert x_result is X
        assert y_result is y

    def test_applies_smote_and_expands_rare_category(self, service):
        """Test that apply_smote oversamples the rare category to its target size."""
        X, y = _make_features(30, 10)
        x_result, y_result = service.apply_smote(X, y, self._preprocessor(), ["rare"])

        counts = pd.Series(y_result).value_counts()
        assert counts["rare"] == 24  # min(10 * 3, 30 * 0.8)
        assert len(x_result) == len(pd.Series(y_result))
        assert len(x_result) > len(X)

        # Synthetic rows are marked with a unique type suffix
        synthetic_types = [value for value in x_result["type"] if "_syn" in value]
        assert len(synthetic_types) == 14
        assert x_result.iloc[0]["type"] == "Deposit"
