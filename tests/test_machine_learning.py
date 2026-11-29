# tests/test_machine_learning.py
"""
Unit tests for machine_learning.py module.

Tests cover all major components while ensuring existing models
are never overwritten by using temporary directories and files.
"""

import json
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import NotFittedError
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline

from whatsthedamage.config.ml_config import MLConfig
from whatsthedamage.models.domain.csv_row import CsvRow
from whatsthedamage.models.domain.machine_learning import (
    Inference,
    Metrics,
    Train,
    apply_ml_text_cleaning,
    generate_model_card_markdown,
    load,
    save,
    validate_model_for_inference,
)


# Fixtures Section
@pytest.fixture
def ml_config_temp():
    """MLConfig with temporary file paths to avoid overwriting existing models."""
    with tempfile.TemporaryDirectory() as temp_dir:
        # Create a custom MLConfig with temporary paths
        config = MLConfig(test_size=0.3)  # Test size that ensures at least 2 samples per class

        # Create properties for skops-based model paths
        def get_model_path(self):
            return os.path.join(temp_dir, "test-model.skops")

        def get_model_card_path(self):
            return os.path.join(temp_dir, "test-model.modelcard.json")

        def get_test_data_path(self):
            return os.path.join(temp_dir, "test-model.testdata.json")

        # Override the properties
        config.__class__.model_path = property(get_model_path)
        config.__class__.model_card_path = property(get_model_card_path)
        config.__class__.test_data_path = property(get_test_data_path)
        yield config


@pytest.fixture
def sample_training_data():
    """Sample training dataset for testing with sufficient samples per class."""
    return [
        {
            "amount": -100.0,
            "category_id": "grocery",
            "currency": "EUR",
            "date": "2023-01-01",
            "partner": "Test Grocery Store",
            "type": "Payment",
        },
        {
            "amount": -50.0,
            "category_id": "grocery",
            "currency": "EUR",
            "date": "2023-01-02",
            "partner": "Test Market",
            "type": "Payment",
        },
        {
            "amount": -75.0,
            "category_id": "grocery",
            "currency": "EUR",
            "date": "2023-01-03",
            "partner": "Test Supermarket",
            "type": "Payment",
        },
        {
            "amount": -30.0,
            "category_id": "transportation",
            "currency": "EUR",
            "date": "2023-01-04",
            "partner": "Test Taxi Service",
            "type": "Payment",
        },
        {
            "amount": -20.0,
            "category_id": "transportation",
            "currency": "EUR",
            "date": "2023-01-05",
            "partner": "Test Bus Company",
            "type": "Payment",
        },
        {
            "amount": -40.0,
            "category_id": "transportation",
            "currency": "EUR",
            "date": "2023-01-06",
            "partner": "Test Train Company",
            "type": "Payment",
        },
        {
            "amount": 200.0,
            "category_id": "salary",
            "currency": "EUR",
            "date": "2023-01-07",
            "partner": "Test Employer",
            "type": "Deposit",
        },
        {
            "amount": 150.0,
            "category_id": "salary",
            "currency": "EUR",
            "date": "2023-01-08",
            "partner": "Test Company",
            "type": "Deposit",
        },
        {
            "amount": 180.0,
            "category_id": "salary",
            "currency": "EUR",
            "date": "2023-01-09",
            "partner": "Test Corporation",
            "type": "Deposit",
        },
    ]


@pytest.fixture
def sample_test_data():
    """Sample test data for metrics testing."""
    return [
        {
            "amount": -75.0,
            "category": "Grocery",
            "currency": "EUR",
            "date": "2023-02-01",
            "partner": "Test Supermarket",
            "type": "Payment",
        },
        {
            "amount": -30.0,
            "category": "Transportation",
            "currency": "EUR",
            "date": "2023-02-02",
            "partner": "Test Bus Company",
            "type": "Payment",
        },
    ]


# Test Classes
class TestUtilityFunctions:
    """Test utility functions."""

    def test_save_and_load_with_temp_file(self, ml_config_temp):
        """Test save and load functions with temporary file."""
        # Create a simple real pipeline that can be pickled
        preprocessor = ColumnTransformer([("test", TfidfVectorizer(), "test_col")])
        classifier = RandomForestClassifier(random_state=42, n_estimators=2)
        pipeline = Pipeline([("preprocessor", preprocessor), ("classifier", classifier)], memory=None)

        # Fit with minimal data to make it picklable
        X_train = pd.DataFrame({"test_col": ["test1", "test2"]})
        y_train = ["cat1", "cat2"]
        pipeline.fit(X_train, y_train)

        # Create Model Card instead of manifest
        model_card = {
            "model_name": "test_model",
            "version": "test_v1",
            "model_type": "RandomForestClassifier",
            "language": "test",
            "license": "GPL-3.0",
            "developer": "test",
            "repository": "https://github.com/test/test",
            "format": "skops",
            "parameters": {"model_version": "test_v1", "training_date": "2023-01-01"},
            "training_info": {
                "training_data_size": "2 transactions",
                "category_count": 2,
            },
            "evaluation": {},
            "privacy": {
                "safe_for_public_use": False,
                "vocabulary_stored": True,
                "test_data_included": False,
                "training_data_paths_exposed": False,
            },
            "environment": {"sklearn_version": "1.7.2"},
            "created_date": "2023-01-01",
        }

        # Test save
        save(pipeline, model_card, ml_config_temp)

        # Verify files were created
        assert os.path.exists(ml_config_temp.model_path)
        # Now we save Model Card instead of manifest
        assert os.path.exists(ml_config_temp.model_card_path)

        # Test load
        with open(ml_config_temp.model_card_path, encoding="utf-8") as model_card_file:
            loaded_model_card = json.load(model_card_file)
        assert loaded_model_card["version"] == "test_v1"

    def test_validate_model_for_inference_with_fitted_model(self):
        """Test validation with a properly fitted model."""
        # Create a simple fitted pipeline
        preprocessor = ColumnTransformer([("test", TfidfVectorizer(), "test_col")])
        classifier = RandomForestClassifier(random_state=42, n_estimators=2)
        pipeline = Pipeline([("preprocessor", preprocessor), ("classifier", classifier)], memory=None)

        # Fit with minimal data
        X_train = pd.DataFrame({"test_col": ["test1", "test2"]})
        y_train = ["cat1", "cat2"]
        pipeline.fit(X_train, y_train)

        # Should not raise exception
        validate_model_for_inference(pipeline)

    def test_validate_model_for_inference_with_unfitted_model(self):
        """Test validation with an unfitted model should raise RuntimeError."""
        # Create an unfitted pipeline
        pipeline = Pipeline(
            [
                ("preprocessor", ColumnTransformer([("test", TfidfVectorizer(), "test_col")])),
                ("classifier", RandomForestClassifier()),
            ],
            memory=None,
        )

        with pytest.raises(RuntimeError, match="Model is not fitted for inference"):
            validate_model_for_inference(pipeline)

    def test_apply_ml_text_cleaning(self):
        """Test ML text cleaning function."""
        df = pd.DataFrame({"partner": ["Test Partner Ltd.", "Another Company Kft.", "Simple Name"]})

        cleaned_df = apply_ml_text_cleaning(df)

        # Should not raise exceptions and return DataFrame
        assert isinstance(cleaned_df, pd.DataFrame)
        assert len(cleaned_df) == 3
        assert "partner" in cleaned_df.columns


class TestTrainClass:
    """Test the Train class."""

    def test_initialization_with_custom_config(self, ml_config_temp, sample_training_data):
        """Test Train class initialization with custom config."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(sample_training_data, f)
            temp_training_path = f.name

        try:
            train_instance = Train(temp_training_path, ml_config_temp)

            # Verify attributes are set
            assert train_instance._config == ml_config_temp
            assert len(train_instance._df) == 9  # Should have loaded 9 samples
            assert not train_instance._df.empty

            # Verify data was split
            assert len(train_instance._df_train) > 0
            assert len(train_instance._df_test) > 0

        finally:
            os.unlink(temp_training_path)

    def test_validate_and_clean_data(self, ml_config_temp):
        """Test data validation and cleaning."""
        train_instance = Train.__new__(Train)  # Create without calling __init__
        train_instance._config = ml_config_temp

        # Test with valid data
        df = pd.DataFrame(
            {
                "type": ["Payment", "Deposit"],
                "partner": ["Test Partner", "Another Partner"],
                "amount": [-100.0, 200.0],
                "category": ["Grocery", "Salary"],
            }
        )

        cleaned_df = train_instance._validate_and_clean_data(df)
        assert len(cleaned_df) == 2
        assert not cleaned_df.isna().any().any()

    def test_validate_and_clean_data_missing_columns(self, ml_config_temp):
        """Test data validation with missing required columns."""
        train_instance = Train.__new__(Train)
        train_instance._config = ml_config_temp

        # Test with missing columns
        df = pd.DataFrame(
            {
                "type": ["Payment"],
                "amount": [-100.0],
                "category": ["Grocery"],
                # Missing 'partner' column
            }
        )

        with pytest.raises(ValueError, match="Missing required columns"):
            train_instance._validate_and_clean_data(df)

    def test_create_preprocessor(self, ml_config_temp):
        """Test preprocessor creation."""
        train_instance = Train.__new__(Train)
        train_instance._config = ml_config_temp

        preprocessor = train_instance._create_preprocessor()

        # Verify it's a ColumnTransformer
        assert isinstance(preprocessor, ColumnTransformer)

        # Verify expected transformers are present
        transformer_names = [name for name, _, _ in preprocessor.transformers]
        # With HashingVectorizer, transformers are named type_vec and partner_vec
        assert "type_vec" in transformer_names
        assert "partner_vec" in transformer_names
        assert "amount_sign" in transformer_names

    def test_create_preprocessor_with_tfidf_vectorizers(self, fast_ml_config):
        """Test that disabling hashing falls back to TfidfVectorizer transformers."""
        fast_ml_config.use_hashing_vectorizer = False
        train_instance = Train.__new__(Train)
        train_instance._config = fast_ml_config

        preprocessor = train_instance._create_preprocessor()

        transformers = [transformer for _, transformer, _ in preprocessor.transformers]
        assert all(isinstance(transformer, TfidfVectorizer) for transformer in transformers[:2])

    def test_create_pipeline(self, ml_config_temp):
        """Test pipeline creation."""
        train_instance = Train.__new__(Train)
        train_instance._config = ml_config_temp
        train_instance._preprocessor = train_instance._create_preprocessor()
        train_instance._class_weight = None  # Set required attribute

        # Temporarily disable calibration to simplify test
        original_calibration = train_instance._config.enable_calibration
        train_instance._config.enable_calibration = False

        try:
            pipeline = train_instance._create_pipeline()

            # Verify it's a Pipeline
            assert isinstance(pipeline, Pipeline)

            # Verify expected steps are present
            step_names = list(pipeline.named_steps.keys())
            assert "preprocessor" in step_names
            assert "classifier" in step_names
        finally:
            train_instance._config.enable_calibration = original_calibration

    def test_create_model_card(self, ml_config_temp):
        """Test Model Card creation."""
        train_instance = Train.__new__(Train)
        train_instance._config = ml_config_temp
        train_instance._training_data_path = "test_data.json"
        train_instance._model_save_path = ml_config_temp.model_path
        train_instance._testdata_save_path = ml_config_temp.test_data_path

        # Create a simple pipeline
        preprocessor = train_instance._create_preprocessor()

        # Temporarily disable calibration to simplify test
        original_calibration = train_instance._config.enable_calibration
        train_instance._config.enable_calibration = False

        try:
            # Fit the preprocessor first to avoid NotFittedError
            train_instance._x_train = pd.DataFrame({"type": ["Payment"], "partner": ["Test"], "amount": [-100.0]})
            preprocessor.fit(train_instance._x_train)

            # Add required attributes
            train_instance._df = train_instance._x_train.copy()
            train_instance._df["category"] = "TestCategory"
            train_instance._y = train_instance._df["category"]
            train_instance._df_test = train_instance._x_train.copy()
            train_instance._y_test = pd.Series(["TestCategory"])

            pipeline = Pipeline(
                [("preprocessor", preprocessor), ("classifier", RandomForestClassifier())], memory=None
            )

            model_card = train_instance._create_model_card(pipeline)

            # Verify Model Card structure (HuggingFace standard)
            assert "model_name" in model_card
            assert "version" in model_card
            assert "model_type" in model_card
            assert "language" in model_card
            assert "license" in model_card
            assert "parameters" in model_card
            assert "training_info" in model_card
            assert "evaluation" in model_card
            assert "privacy" in model_card
            # Verify privacy settings
            assert model_card["privacy"]["training_data_paths_exposed"] == False
        finally:
            train_instance._config.enable_calibration = original_calibration

    def test_train_method_with_mock(self, ml_config_temp, sample_training_data):
        """Test train method with mocked pipeline fitting."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(sample_training_data, f)
            temp_training_path = f.name

        try:
            train_instance = Train(temp_training_path, ml_config_temp)

            # Fit the preprocessor first to avoid NotFittedError in manifest creation
            train_instance._preprocessor.fit(train_instance._x_train)

            # Mock the pipeline fit method to avoid actual training
            with patch.object(train_instance._pipe, "fit") as mock_fit:
                mock_fit.return_value = train_instance._pipe

                # Mock the save function to avoid file operations
                with patch("whatsthedamage.models.domain.machine_learning.save") as mock_save:
                    train_instance.train()

                    # Verify fit was called
                    mock_fit.assert_called_once()

                    # Verify save was called
                    mock_save.assert_called_once()

        finally:
            os.unlink(temp_training_path)


class TestMetricsClass:
    """Test the Metrics class."""

    def test_initialization_with_existing_model(self):
        """Test Metrics initialization with existing model file."""
        # Use the existing model file
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"
        existing_test_data_path = "src/whatsthedamage/static/model-rf-v6alpha_en.testdata.json"

        if os.path.exists(existing_model_path) and os.path.exists(existing_test_data_path):
            metrics = Metrics(existing_model_path, existing_test_data_path)

            # Verify attributes are set
            assert hasattr(metrics, "model")
            assert hasattr(metrics, "test_data")
            assert hasattr(metrics, "x_test")
            assert hasattr(metrics, "y_test")
            assert hasattr(metrics, "y_pred")
            assert hasattr(metrics, "y_proba")

            # Verify predictions were made
            assert len(metrics.y_pred) > 0
            assert len(metrics.y_proba) > 0
        else:
            pytest.skip("Existing model files not found")

    def test_get_metrics_data(self):
        """Test metrics data retrieval."""
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"
        existing_test_data_path = "src/whatsthedamage/static/model-rf-v6alpha_en.testdata.json"

        if os.path.exists(existing_model_path) and os.path.exists(existing_test_data_path):
            metrics = Metrics(existing_model_path, existing_test_data_path)
            metrics_data = metrics.get_metrics_data()

            # Verify expected keys are present
            expected_keys = [
                "accuracy",
                "confusion_matrix",
                "confusion_matrix_content",
                "classification_report",
                "confused_pairs",
                "confidence_analysis",
                "merchant_analysis",
                "predictions",
                "probabilities",
                "test_samples",
            ]

            for key in expected_keys:
                assert key in metrics_data

            # Verify accuracy is a float between 0 and 1
            assert 0.0 <= metrics_data["accuracy"] <= 1.0

        else:
            pytest.skip("Existing model files not found")


class TestInferenceClass:
    """Test the Inference class."""

    def test_initialization_with_existing_model(self):
        """Test Inference initialization with existing model."""
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"

        if os.path.exists(existing_model_path):
            # Sample input data as JSON string (file path)
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
                input_data = [
                    {
                        "date": "2023-04-01",
                        "type": "Payment",
                        "partner": "Test Grocery Store",
                        "amount": -75.0,
                        "currency": "EUR",
                    }
                ]
                json.dump(input_data, f)
                temp_input_path = f.name

            try:
                inference = Inference(existing_model_path, temp_input_path)
            finally:
                os.unlink(temp_input_path)

            # Verify attributes are set
            assert hasattr(inference, "model")
            assert hasattr(inference, "df_input")
            assert hasattr(inference, "df_output")

            # Verify predictions were made
            assert "predicted_category_id" in inference.df_output.columns
            assert "prediction_confidence" in inference.df_output.columns

        else:
            pytest.skip("Existing model file not found")

    def test_get_predictions(self):
        """Test get_predictions method."""
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"

        if os.path.exists(existing_model_path):
            # Sample input data as JSON string (file path)
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
                input_data = [
                    {
                        "date": "2023-04-01",
                        "type": "Payment",
                        "partner": "Test Grocery Store",
                        "amount": -75.0,
                        "currency": "EUR",
                    }
                ]
                json.dump(input_data, f)
                temp_input_path = f.name

            try:
                inference = Inference(existing_model_path, temp_input_path)
            finally:
                os.unlink(temp_input_path)
            predictions = inference.get_predictions()

            # Verify predictions are returned as CsvRow objects
            assert len(predictions) == 1
            assert all(isinstance(pred, CsvRow) for pred in predictions)

            # Verify each prediction has required attributes
            for pred in predictions:
                assert hasattr(pred, "confidence")
                assert 0.0 <= pred.confidence <= 1.0

        else:
            pytest.skip("Existing model file not found")

    def test_prepare_input_data_with_csv_rows(self, csv_rows):
        """Test input data preparation with CsvRow objects."""
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"

        if os.path.exists(existing_model_path):
            # Inference expects either file path or List[CsvRow] - use the CsvRow list directly
            inference = Inference(existing_model_path, csv_rows)

            # Verify input data was prepared correctly
            assert len(inference.df_input) == 2
            assert "type" in inference.df_input.columns
            assert "partner" in inference.df_input.columns
            assert "amount" in inference.df_input.columns

        else:
            pytest.skip("Existing model file not found")


# Integration Tests
class TestIntegration:
    """Integration tests for the ML workflow."""

    def test_end_to_end_workflow_with_temp_files(self, ml_config_temp, sample_training_data):
        """Test complete workflow from training to inference."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(sample_training_data, f)
            temp_training_path = f.name

        try:
            # Train model
            train_instance = Train(temp_training_path, ml_config_temp)

            # Fit the preprocessor first to avoid NotFittedError in manifest creation
            train_instance._preprocessor.fit(train_instance._x_train)

            # Mock the save function to avoid file operations and pickling issues
            # Mock training to avoid long execution
            with (
                patch("whatsthedamage.models.domain.machine_learning.save") as mock_save,
                patch.object(train_instance._pipe, "fit") as mock_fit,
            ):
                mock_fit.return_value = train_instance._pipe
                train_instance.train()

                # Verify fit was called
                mock_fit.assert_called_once()

                # Verify save was called
                mock_save.assert_called_once()

            # Test inference with trained model (using existing model since we mocked save)
            test_data = [
                {"date": "2023-05-01", "type": "Payment", "partner": "Test Store", "amount": -50.0, "currency": "EUR"}
            ]

            # Use existing model for inference test
            existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"
            if os.path.exists(existing_model_path):
                with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f2:
                    json.dump(test_data, f2)
                    temp_test_path = f2.name

                try:
                    inference = Inference(existing_model_path, temp_test_path)
                    predictions = inference.get_predictions()

                    assert len(predictions) == 1
                    assert isinstance(predictions[0], CsvRow)
                finally:
                    os.unlink(temp_test_path)
            else:
                pytest.skip("Existing model file not found")

        finally:
            os.unlink(temp_training_path)

    def test_model_saving_loading_cycle(self, ml_config_temp):
        """Test model saving and loading cycle with Model Card."""
        # Create a simple pipeline
        preprocessor = ColumnTransformer([("test", TfidfVectorizer(), "test_col")])
        classifier = RandomForestClassifier(random_state=42, n_estimators=2)
        pipeline = Pipeline([("preprocessor", preprocessor), ("classifier", classifier)], memory=None)

        # Fit with minimal data
        X_train = pd.DataFrame({"test_col": ["test1", "test2"]})
        y_train = ["cat1", "cat2"]
        pipeline.fit(X_train, y_train)

        # Create Model Card
        model_card = {
            "model_name": "test_model",
            "version": "test_v1",
            "model_type": "RandomForestClassifier",
            "training_date": "2023-01-01",
            "privacy": {
                "safe_for_public_use": False,
                "vocabulary_stored": True,
                "test_data_included": False,
                "training_data_paths_exposed": False,
            },
            "parameters": {},
            "training_info": {},
            "evaluation": {},
            "environment": {"sklearn_version": "1.7.2"},
            "created_date": "2023-01-01",
        }
        save(pipeline, model_card, ml_config_temp)

        # Load the model
        loaded_pipeline = load(ml_config_temp.model_path)

        # Verify loaded model works
        predictions = loaded_pipeline.predict(X_train)
        assert len(predictions) == 2

        # Verify Model Card was saved correctly
        with open(ml_config_temp.model_card_path, "r", encoding="utf-8") as f:
            loaded_model_card = json.load(f)
        assert loaded_model_card["version"] == "test_v1"


# Error Handling Tests
class TestErrorHandling:
    """Test error handling scenarios."""

    def test_train_with_invalid_data(self, ml_config_temp):
        """Test training with invalid/empty data."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump([], f)  # Empty dataset
            temp_training_path = f.name

        try:
            with pytest.raises(ValueError, match="Loaded DataFrame is empty"):
                Train(temp_training_path, ml_config_temp)
        finally:
            os.unlink(temp_training_path)

    def test_metrics_with_missing_columns(self, ml_config_temp):
        """Test metrics with missing required columns."""
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"

        if os.path.exists(existing_model_path):
            # Create test data with missing columns
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
                test_data = [{"amount": -50.0, "category": "Grocery"}]  # Missing type, partner
                json.dump(test_data, f)
                temp_test_path = f.name

            try:
                with pytest.raises(ValueError, match="Missing required columns"):
                    Metrics(existing_model_path, temp_test_path)
            finally:
                os.unlink(temp_test_path)
        else:
            pytest.skip("Existing model file not found")

    def test_inference_with_empty_data(self, ml_config_temp):
        """Test inference with empty input data."""
        existing_model_path = "src/whatsthedamage/static/model-rf-v6alpha_en.skops"

        if os.path.exists(existing_model_path):
            with pytest.raises(ValueError, match="Input DataFrame is empty"):
                Inference(existing_model_path, [])
        else:
            pytest.skip("Existing model file not found")


# Additional fixtures and helpers for extended coverage
def _make_training_rows(rows_per_class: int = 6) -> list[dict]:
    """Build a small labeled transaction dataset with three distinct categories."""
    rows: list[dict] = []
    for i in range(rows_per_class):
        rows.append(
            {
                "date": f"2023-01-{i + 1:02d}",
                "type": "Payment",
                "partner": f"Grocery Shop {i}",
                "amount": -(10 + i),
                "currency": "EUR",
                "category_id": "grocery",
            }
        )
        rows.append(
            {
                "date": f"2023-01-{i + 1:02d}",
                "type": "Payment",
                "partner": f"Bus Company {i}",
                "amount": -(20 + i),
                "currency": "EUR",
                "category_id": "transport",
            }
        )
        rows.append(
            {
                "date": f"2023-01-{i + 1:02d}",
                "type": "Deposit",
                "partner": f"Employer Number {i}",
                "amount": 100 + i,
                "currency": "EUR",
                "category_id": "salary",
            }
        )
    return rows


def _make_duplicate_class_rows(rows_per_class: int = 6) -> list[dict]:
    """Build two categories with identical features (unresolvable by any model)."""
    rows: list[dict] = []
    for category in ("dupA", "dupB"):
        for i in range(rows_per_class):
            rows.append(
                {
                    "date": f"2023-01-{i + 1:02d}",
                    "type": "Payment",
                    "partner": "Duplicate Partner Co",
                    "amount": -1.0,
                    "currency": "EUR",
                    "category_id": category,
                }
            )
    return rows


def _write_json_rows(tmp_path, filename: str, rows: list[dict]) -> str:
    """Write rows to a JSON file and return the path."""
    path = str(tmp_path / filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    return path


class _UnfittedPredictModel(BaseEstimator):
    """Estimator that passes check_is_fitted but fails on predict/predict_proba."""

    def __init__(self) -> None:
        self.classes_ = ["a", "b"]

    def fit(self, X, y=None):
        return self

    def predict(self, X):
        raise NotFittedError("estimator is not fitted")

    def predict_proba(self, X):
        raise NotFittedError("estimator is not fitted")


class _ExplodingNamedSteps:
    """Object whose named_steps attribute access raises a non-NotFittedError."""

    @property
    def named_steps(self):
        raise ValueError("boom")


class _PlainPreprocessor:
    """Preprocessor stub without transformers_ that returns a fixed-width matrix."""

    def transform(self, X):
        return np.zeros((len(X), 5))


@pytest.fixture
def fast_ml_config(tmp_path, monkeypatch):
    """MLConfig tuned for fast real training, with all output paths inside tmp_path."""
    config = MLConfig(
        n_estimators=10,
        max_depth=4,
        min_samples_split=2,
        enable_calibration=False,
        use_hashing_vectorizer=True,
        hashing_n_features=64,
        test_size=0.3,
        n_jobs=1,
        model_version="vTest",
    )
    model_path = str(tmp_path / "nested" / "dir" / "model.skops")
    monkeypatch.setattr(MLConfig, "model_path", property(lambda self: model_path))
    monkeypatch.setattr(MLConfig, "model_card_path", property(lambda self: str(tmp_path / "model.modelcard.json")))
    monkeypatch.setattr(MLConfig, "test_data_path", property(lambda self: str(tmp_path / "model.testdata.json")))
    return config


@pytest.fixture(scope="module")
def trained_model(tmp_path_factory):
    """Train a tiny real model once and expose all saved artifacts."""
    tmp = tmp_path_factory.mktemp("trained_model")
    model_path = str(tmp / "model.skops")
    card_path = str(tmp / "model.modelcard.json")
    testdata_path = str(tmp / "model.testdata.json")
    config = MLConfig(
        n_estimators=10,
        max_depth=4,
        min_samples_split=2,
        enable_calibration=False,
        use_hashing_vectorizer=True,
        hashing_n_features=64,
        test_size=0.3,
        n_jobs=1,
        model_version="vTest",
    )
    originals = {name: MLConfig.__dict__[name] for name in ("model_path", "model_card_path", "test_data_path")}
    MLConfig.model_path = property(lambda self: model_path)
    MLConfig.model_card_path = property(lambda self: card_path)
    MLConfig.test_data_path = property(lambda self: testdata_path)
    try:
        training_path = _write_json_rows(tmp, "training.json", _make_training_rows() + _make_duplicate_class_rows())
        train_instance = Train(training_path, config)
        train_instance.train()
    finally:
        for name, prop in originals.items():
            setattr(MLConfig, name, prop)
    return SimpleNamespace(
        config=config,
        model_path=model_path,
        card_path=card_path,
        testdata_path=testdata_path,
    )


class TestGenerateModelCardMarkdown:
    """Tests for generate_model_card_markdown."""

    def test_renders_hashing_vectorizer_details(self):
        """Test that the markdown mentions HashingVectorizer with its feature count."""
        markdown = generate_model_card_markdown(
            {
                "model_name": "my_model",
                "parameters": {"use_hashing_vectorizer": True, "hashing_n_features": 512},
                "training_info": {},
                "evaluation": {"accuracy": 0.9, "macro_f1": 0.8},
                "environment": {"sklearn_version": "1.7.2"},
            }
        )
        assert "my_model" in markdown
        assert "HashingVectorizer (512 features)" in markdown
        assert "0.9" in markdown

    def test_renders_tfidf_vectorizer_details(self):
        """Test that the markdown mentions TfidfVectorizer when hashing is disabled."""
        markdown = generate_model_card_markdown(
            {
                "model_name": "my_model",
                "parameters": {"use_hashing_vectorizer": False},
                "training_info": {},
                "evaluation": {},
                "environment": {},
            }
        )
        assert "TfidfVectorizer" in markdown

    def test_falls_back_when_template_missing(self):
        """Test that a missing template file yields a minimal fallback markdown."""
        with patch("builtins.open", side_effect=FileNotFoundError):
            markdown = generate_model_card_markdown({})
        assert markdown == "# Model Card: Unknown"

    def test_fallback_uses_model_name(self):
        """Test that the fallback markdown uses the card's model_name."""
        with patch("builtins.open", side_effect=FileNotFoundError):
            markdown = generate_model_card_markdown({"model_name": "fallback_name"})
        assert markdown == "# Model Card: fallback_name"


class TestSaveFunctionBranches:
    """Tests for the save function's conditional branches."""

    def _fitted_pipeline(self):
        pipeline = Pipeline(
            [
                ("preprocessor", ColumnTransformer([("test", TfidfVectorizer(), "test_col")])),
                ("classifier", RandomForestClassifier(random_state=42, n_estimators=2)),
            ],
            memory=None,
        )
        pipeline.fit(pd.DataFrame({"test_col": ["sample one", "sample two"]}), ["cat1", "cat2"])
        return pipeline

    def test_save_writes_test_data_when_not_distribution(self, fast_ml_config):
        """Test that test data is saved when not in distribution mode."""
        test_data_df = pd.DataFrame({"type": ["Payment"], "partner": ["X"], "amount": [-1.0], "category_id": ["a"]})
        save(self._fitted_pipeline(), {"model_name": "m"}, fast_ml_config, test_data_df=test_data_df)
        assert os.path.exists(fast_ml_config.test_data_path)
        with open(fast_ml_config.test_data_path, encoding="utf-8") as f:
            loaded = json.load(f)
        assert len(loaded) == 1

    def test_save_skips_test_data_in_distribution_mode(self, fast_ml_config):
        """Test that test data is not saved in distribution mode."""
        fast_ml_config.is_distribution = True
        test_data_df = pd.DataFrame({"type": ["Payment"], "partner": ["X"], "amount": [-1.0], "category_id": ["a"]})
        save(self._fitted_pipeline(), {"model_name": "m"}, fast_ml_config, test_data_df=test_data_df)
        assert not os.path.exists(fast_ml_config.test_data_path)
        assert os.path.exists(fast_ml_config.model_path)

    def test_save_creates_missing_output_directory(self, fast_ml_config):
        """Test that save creates the model output directory when it does not exist."""
        assert not os.path.exists(os.path.dirname(fast_ml_config.model_path))
        save(self._fitted_pipeline(), {"model_name": "m"}, fast_ml_config)
        assert os.path.exists(fast_ml_config.model_path)

    def test_save_wraps_errors_in_runtime_error(self, fast_ml_config):
        """Test that failures during save raise RuntimeError with context."""
        with (
            patch("whatsthedamage.models.domain.machine_learning.sio.dump", side_effect=OSError("disk full")),
            pytest.raises(RuntimeError, match="Error during save operation"),
        ):
            save(self._fitted_pipeline(), {"model_name": "m"}, fast_ml_config)

    def test_save_writes_markdown_model_card(self, fast_ml_config):
        """Test that save also writes a markdown model card next to the JSON one."""
        save(self._fitted_pipeline(), {"model_name": "markdown_model"}, fast_ml_config)
        md_path = fast_ml_config.model_card_path.replace(".json", ".md")
        assert os.path.exists(md_path)
        with open(md_path, encoding="utf-8") as f:
            assert "markdown_model" in f.read()


class TestLoadFunctionBranches:
    """Tests for the load function's conditional branches."""

    def test_load_missing_file_raises_runtime_error(self):
        """Test that loading a nonexistent model raises RuntimeError."""
        with pytest.raises(RuntimeError, match="Failed to load model"):
            load("/nonexistent/path/model.skops")

    def test_load_non_skops_file_skips_trust_check(self):
        """Test that non-.skops files are loaded without the untrusted-type check."""
        sentinel = object()
        with (
            patch("whatsthedamage.models.domain.machine_learning.sio.load", return_value=sentinel) as mock_load,
            patch("whatsthedamage.models.domain.machine_learning.sio.get_untrusted_types") as mock_types,
        ):
            result = load("model.bin")
        assert result is sentinel
        mock_types.assert_not_called()
        mock_load.assert_called_once_with("model.bin")

    def test_load_skops_file_with_untrusted_types_uses_trusted_list(self):
        """Test that .skops files with untrusted types are loaded with the trusted list."""
        sentinel = object()
        with (
            patch(
                "whatsthedamage.models.domain.machine_learning.sio.get_untrusted_types",
                return_value=["custom.Thing"],
            ),
            patch("whatsthedamage.models.domain.machine_learning.sio.load", return_value=sentinel) as mock_load,
        ):
            result = load("model.skops")
        assert result is sentinel
        _, kwargs = mock_load.call_args
        assert "sklearn.pipeline.Pipeline" in kwargs["trusted"]

    def test_load_skops_file_without_untrusted_types_loads_directly(self):
        """Test that .skops files without untrusted types are loaded without a trusted list."""
        sentinel = object()
        with (
            patch(
                "whatsthedamage.models.domain.machine_learning.sio.get_untrusted_types", return_value=[]
            ) as mock_types,
            patch("whatsthedamage.models.domain.machine_learning.sio.load", return_value=sentinel) as mock_load,
        ):
            result = load("model.skops")
        assert result is sentinel
        mock_types.assert_called_once()
        mock_load.assert_called_once_with("model.skops")


class TestValidateModelForInferenceBranches:
    """Tests for validate_model_for_inference's model-shape branches."""

    def test_fitted_direct_estimator_passes(self):
        """Test that a fitted bare estimator passes validation."""
        estimator = RandomForestClassifier(random_state=42, n_estimators=2)
        estimator.fit([[0.0], [1.0]], [0, 1])
        validate_model_for_inference(estimator)

    def test_unfitted_direct_estimator_raises(self):
        """Test that an unfitted bare estimator fails validation."""
        with pytest.raises(RuntimeError, match="Model is not fitted for inference"):
            validate_model_for_inference(RandomForestClassifier())

    def test_unfitted_calibrated_pipeline_raises(self):
        """Test that an unfitted calibrated pipeline fails validation."""
        base = Pipeline(
            [
                ("preprocessor", ColumnTransformer([("test", TfidfVectorizer(), "test_col")])),
                ("classifier", RandomForestClassifier()),
            ],
            memory=None,
        )
        calibrated = Pipeline([("calibration", CalibratedClassifierCV(estimator=base))], memory=None)
        with pytest.raises(RuntimeError, match="Model is not fitted for inference"):
            validate_model_for_inference(calibrated)

    def test_pipeline_without_classifier_step_uses_pipeline_itself(self):
        """Test that a fitted pipeline without classifier/calibration steps passes."""
        pipeline = Pipeline([("vec", TfidfVectorizer())], memory=None)
        pipeline.fit(["hello world", "another document"])
        validate_model_for_inference(pipeline)

    def test_unexpected_error_is_wrapped_in_runtime_error(self):
        """Test that non-NotFittedError failures raise a generic RuntimeError."""
        with pytest.raises(RuntimeError, match="Model validation failed"):
            validate_model_for_inference(_ExplodingNamedSteps())


class TestTrainEndToEnd:
    """End-to-end training tests against a real (tiny) model."""

    def test_train_saves_model_card_and_test_data(self, fast_ml_config, tmp_path):
        """Test that train() saves model, model card (JSON and MD) and test data."""
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        train_instance = Train(training_path, fast_ml_config)
        train_instance.train()

        assert os.path.exists(fast_ml_config.model_path)
        assert os.path.exists(fast_ml_config.model_card_path)
        assert os.path.exists(fast_ml_config.model_card_path.replace(".json", ".md"))
        assert os.path.exists(fast_ml_config.test_data_path)

        with open(fast_ml_config.model_card_path, encoding="utf-8") as f:
            model_card = json.load(f)
        assert model_card["model_name"].startswith("transaction_classifier_")
        assert model_card["training_info"]["category_count"] == 3
        assert model_card["privacy"]["vocabulary_stored"] is False
        assert model_card["privacy"]["training_data_paths_exposed"] is False
        assert isinstance(model_card["evaluation"]["accuracy"], float)
        assert isinstance(model_card["evaluation"]["macro_f1"], float)
        assert isinstance(model_card["evaluation"]["classification_report"], dict)
        assert model_card["parameters"]["use_hashing_vectorizer"] is True

        loaded = load(fast_ml_config.model_path)
        predictions = loaded.predict(train_instance._x_train.head(2))
        assert len(predictions) == 2

    def test_train_distribution_mode_excludes_test_data(self, fast_ml_config, tmp_path):
        """Test that distribution mode skips test data and marks the card public-safe."""
        fast_ml_config.is_distribution = True
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        Train(training_path, fast_ml_config).train()

        assert os.path.exists(fast_ml_config.model_path)
        assert not os.path.exists(fast_ml_config.test_data_path)
        with open(fast_ml_config.model_card_path, encoding="utf-8") as f:
            model_card = json.load(f)
        assert model_card["privacy"]["safe_for_public_use"] is True
        assert model_card["privacy"]["test_data_included"] is False
        assert isinstance(model_card["evaluation"]["accuracy"], float)

    def test_train_with_calibration_records_calibration_parameters(self, fast_ml_config, tmp_path):
        """Test that a calibrated model saves calibration parameters in its card."""
        fast_ml_config.enable_calibration = True
        fast_ml_config.calibration_cv = 2
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        Train(training_path, fast_ml_config).train()

        with open(fast_ml_config.model_card_path, encoding="utf-8") as f:
            model_card = json.load(f)
        assert model_card["parameters"]["calibration_enabled"] is True
        assert model_card["parameters"]["calibration_method"] == "sigmoid"
        assert model_card["parameters"]["calibration_cv"] == 2

        loaded = load(fast_ml_config.model_path)
        assert "calibration" in loaded.named_steps

    def test_train_propagates_save_failure(self, fast_ml_config, tmp_path):
        """Test that a failing save operation propagates the error out of train()."""
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        train_instance = Train(training_path, fast_ml_config)
        with (
            patch(
                "whatsthedamage.models.domain.machine_learning.save",
                side_effect=RuntimeError("Error during save operation: disk full"),
            ),
            pytest.raises(RuntimeError, match="disk full"),
        ):
            train_instance.train()

    def test_train_sets_balanced_class_weight_on_imbalance(self, fast_ml_config, tmp_path):
        """Test that a strongly imbalanced training set yields a balanced class weight."""
        rows = _make_training_rows(1)
        rows = [row for row in rows if row["category_id"] == "grocery"] * 1
        rows = [dict(row, date=f"2023-01-{i:02d}", partner=f"Grocery Shop {i}") for i, row in enumerate(rows * 20)]
        rows.append(
            {
                "date": "2023-01-20",
                "type": "Deposit",
                "partner": "Employer Number 1",
                "amount": 100.0,
                "currency": "EUR",
                "category_id": "salary",
            }
        )
        rows.append(
            {
                "date": "2023-01-21",
                "type": "Deposit",
                "partner": "Employer Number 2",
                "amount": 101.0,
                "currency": "EUR",
                "category_id": "salary",
            }
        )
        training_path = _write_json_rows(tmp_path, "training.json", rows)
        train_instance = Train(training_path, fast_ml_config)
        assert train_instance._pipe.named_steps["classifier"].class_weight == "balanced"

    def test_train_with_smote_enabled_leaves_data_unchanged_when_all_rare(self, fast_ml_config, tmp_path):
        """Test that SMOTE is a no-op when every category is rare (overfitting guard)."""
        fast_ml_config.enable_smote = True
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        train_instance = Train(training_path, fast_ml_config)
        assert len(train_instance._x_train) == len(train_instance._df_train)
        assert list(train_instance._y_train) == list(train_instance._y_train)

    def test_smote_wiring_logs_and_filters_target_categories(self, fast_ml_config, tmp_path):
        """Test that SMOTE wiring filters unknown target categories and logs resampling."""
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        train_instance = Train(training_path, fast_ml_config)
        train_instance._config.enable_smote = True
        train_instance._config.smote_target_categories = ["grocery", "ghost"]

        x_train = train_instance._x_train
        y_train = train_instance._y_train
        x_augmented = pd.concat([x_train, x_train.iloc[:2]], ignore_index=True)
        y_augmented = pd.concat([y_train, y_train.iloc[:2]], ignore_index=True)

        with patch.object(train_instance._smote_service, "apply_smote", return_value=(x_augmented, y_augmented)) as m:
            train_instance._prepare_features()

        m.assert_called_once()
        assert m.call_args[0][3] == ["grocery"]
        assert len(train_instance._x_train) == len(x_train) + 2


class TestTrainErrorPaths:
    """Tests for Train's data validation error paths."""

    def test_train_rejects_class_with_single_sample(self, fast_ml_config, tmp_path):
        """Test that a category with a single sample is rejected for stratified split."""
        rows = _make_training_rows(2)[:1] + _make_training_rows(2)[3:5]
        training_path = _write_json_rows(tmp_path, "training.json", rows)
        with pytest.raises(ValueError, match="at least 2 samples"):
            Train(training_path, fast_ml_config)

    def test_train_rejects_data_where_all_rows_dropped(self, fast_ml_config, tmp_path):
        """Test that data consisting only of missing feature values is rejected."""
        rows = [
            {"type": None, "partner": None, "amount": None, "category_id": "grocery"},
            {"type": None, "partner": None, "amount": None, "category_id": "grocery"},
        ]
        training_path = _write_json_rows(tmp_path, "training.json", rows)
        with pytest.raises(ValueError, match="All rows were dropped"):
            Train(training_path, fast_ml_config)

    def test_train_raises_when_training_data_is_none(self):
        """Test that train() refuses to fit when the training split is missing."""
        train_instance = Train.__new__(Train)
        train_instance._x_train = None
        train_instance._y_train = None
        train_instance._pipe = None
        with pytest.raises(ValueError, match="Training data"):
            train_instance.train()


class TestHyperparameterTuning:
    """Tests for Train.hyperparameter_tuning."""

    def _train_once(self, fast_ml_config, tmp_path):
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        train_instance = Train(training_path, fast_ml_config)
        train_instance.train()
        return train_instance

    def test_grid_search_saves_tuned_model(self, fast_ml_config, tmp_path):
        """Test that grid tuning fits GridSearchCV and saves the tuned model card."""
        train_instance = self._train_once(fast_ml_config, tmp_path)
        fitted_pipe = train_instance._pipe
        with (
            patch("whatsthedamage.models.domain.machine_learning.GridSearchCV") as mock_grid,
            patch("whatsthedamage.models.domain.machine_learning.save") as mock_save,
        ):
            search = mock_grid.return_value
            search.best_estimator_ = fitted_pipe
            search.best_params_ = {"classifier__n_estimators": 50}
            result = train_instance.hyperparameter_tuning("grid")

        assert result is fitted_pipe
        mock_grid.return_value.fit.assert_called_once()
        mock_save.assert_called_once()
        assert mock_save.call_args.kwargs["model_card"]["parameters"]["tuning_method"] == "grid"
        assert mock_save.call_args.kwargs["model_card"]["parameters"]["best_parameters"] == {
            "classifier__n_estimators": 50
        }
        param_names = list(mock_grid.call_args[0][1].keys())
        assert all(name.startswith("classifier__") for name in param_names)

    def test_grid_search_without_best_params_omits_them_from_card(self, fast_ml_config, tmp_path):
        """Test that a search without best parameters saves a card without them."""
        train_instance = self._train_once(fast_ml_config, tmp_path)
        fitted_pipe = train_instance._pipe
        with (
            patch("whatsthedamage.models.domain.machine_learning.GridSearchCV") as mock_grid,
            patch("whatsthedamage.models.domain.machine_learning.save") as mock_save,
        ):
            search = mock_grid.return_value
            search.best_estimator_ = fitted_pipe
            search.best_params_ = None
            result = train_instance.hyperparameter_tuning("grid")

        assert result is fitted_pipe
        card = mock_save.call_args.kwargs["model_card"]
        assert card["parameters"]["tuning_method"] == "grid"
        assert "best_parameters" not in card["parameters"]

    def test_tuning_raises_when_training_data_is_none(self, fast_ml_config):
        """Test that hyperparameter_tuning refuses to run without training data."""
        train_instance = Train.__new__(Train)
        train_instance._config = fast_ml_config
        train_instance._pipe = None
        train_instance._x_train = None
        train_instance._y_train = None
        with pytest.raises(ValueError, match="Training data"):
            train_instance.hyperparameter_tuning("grid")

    def test_random_search_saves_tuned_model(self, fast_ml_config, tmp_path):
        """Test that random tuning fits RandomizedSearchCV and saves the model card."""
        train_instance = self._train_once(fast_ml_config, tmp_path)
        fitted_pipe = train_instance._pipe
        with (
            patch("whatsthedamage.models.domain.machine_learning.RandomizedSearchCV") as mock_random,
            patch("whatsthedamage.models.domain.machine_learning.save") as mock_save,
        ):
            search = mock_random.return_value
            search.best_estimator_ = fitted_pipe
            search.best_params_ = {"classifier__max_depth": 10}
            result = train_instance.hyperparameter_tuning("random")

        assert result is fitted_pipe
        mock_random.return_value.fit.assert_called_once()
        mock_save.assert_called_once()
        assert mock_save.call_args.kwargs["model_card"]["parameters"]["tuning_method"] == "random"

    def test_invalid_method_returns_current_model_without_saving(self, fast_ml_config, tmp_path):
        """Test that an unknown tuning method returns the untrained model and saves nothing."""
        training_path = _write_json_rows(tmp_path, "training.json", _make_training_rows(6))
        train_instance = Train(training_path, fast_ml_config)
        with patch("whatsthedamage.models.domain.machine_learning.save") as mock_save:
            result = train_instance.hyperparameter_tuning("bogus")
        assert result is None
        mock_save.assert_not_called()

    def test_calibrated_model_uses_calibration_prefixed_parameters(self, fast_ml_config, tmp_path):
        """Test that tuned parameter names use the calibration prefix when calibrated."""
        fast_ml_config.enable_calibration = True
        fast_ml_config.calibration_cv = 2
        train_instance = self._train_once(fast_ml_config, tmp_path)
        fitted_pipe = train_instance._pipe
        with (
            patch("whatsthedamage.models.domain.machine_learning.GridSearchCV") as mock_grid,
            patch("whatsthedamage.models.domain.machine_learning.save") as mock_save,
        ):
            search = mock_grid.return_value
            search.best_estimator_ = fitted_pipe
            search.best_params_ = {"calibration__classifier__n_estimators": 50}
            result = train_instance.hyperparameter_tuning("grid")

        assert result is fitted_pipe
        param_names = list(mock_grid.call_args[0][1].keys())
        assert all(name.startswith("calibration__classifier__") for name in param_names)
        mock_save.assert_called_once()


class TestModelCardInternals:
    """Tests for model card creation fallback branches."""

    def test_create_model_card_without_transformers_attribute(self, fast_ml_config):
        """Test the shape fallback when the preprocessor lacks transformers_."""
        train_instance = Train.__new__(Train)
        train_instance._config = fast_ml_config
        train_instance._x_train = pd.DataFrame(
            {"type": ["Payment"] * 2, "partner": ["A", "B"], "amount": [-1.0, -2.0]}
        )
        train_instance._df = train_instance._x_train.copy()
        train_instance._df["category_id"] = "grocery"
        train_instance._y = train_instance._df["category_id"]
        train_instance._df_test = train_instance._x_train.copy()
        train_instance._y_test = pd.Series(["grocery", "grocery"])

        pipeline = Pipeline(
            [("preprocessor", _PlainPreprocessor()), ("classifier", RandomForestClassifier())], memory=None
        )
        model_card = train_instance._create_model_card(pipeline)
        assert model_card["training_info"]["feature_matrix_shape"] == [2, 5]

    def test_get_preprocessor_from_unfitted_calibrated_model_falls_back(self):
        """Test the estimator fallback for calibrated models without fitted classifiers."""
        preprocessor = ColumnTransformer([("test", TfidfVectorizer(), "test_col")])
        base = Pipeline([("preprocessor", preprocessor), ("classifier", RandomForestClassifier())], memory=None)
        calibrated = Pipeline([("calibration", CalibratedClassifierCV(estimator=base))], memory=None)
        train_instance = Train.__new__(Train)
        extracted = train_instance._get_preprocessor_from_model(calibrated)
        assert extracted is preprocessor


class TestMetricsWithTrainedModel:
    """Tests for Metrics against the real tiny trained model."""

    def test_metrics_initializes_and_predicts(self, trained_model, tmp_path):
        """Test that Metrics loads the model, validates it and predicts on test data."""
        test_path = _write_json_rows(
            tmp_path,
            "testdata.json",
            [
                {
                    "date": "2023-02-01",
                    "type": "Payment",
                    "partner": "Grocery Shop 1",
                    "amount": -11.0,
                    "currency": "EUR",
                    "category_id": "grocery",
                },
                {
                    "date": "2023-02-02",
                    "type": "Deposit",
                    "partner": "Employer Number 2",
                    "amount": 102.0,
                    "currency": "EUR",
                    "category_id": "salary",
                },
            ],
        )
        metrics = Metrics(trained_model.model_path, test_path)
        assert len(metrics.y_pred) == 2
        assert metrics.y_proba.shape == (2, 5)

    def test_get_metrics_data_structure(self, trained_model, tmp_path):
        """Test that get_metrics_data returns all documented sections."""
        test_path = _write_json_rows(
            tmp_path,
            "testdata.json",
            [
                {
                    "date": "2023-02-01",
                    "type": "Payment",
                    "partner": "Duplicate Partner Co",
                    "amount": -1.0,
                    "currency": "EUR",
                    "category_id": "dupA",
                },
                {
                    "date": "2023-02-02",
                    "type": "Payment",
                    "partner": "Duplicate Partner Co",
                    "amount": -1.0,
                    "currency": "EUR",
                    "category_id": "dupB",
                },
                {
                    "date": "2023-02-03",
                    "type": "Payment",
                    "partner": "Very Long Partner Name Over Limit",
                    "amount": -99.0,
                    "currency": "EUR",
                    "category_id": "unseen_cat",
                },
                {
                    "date": "2023-02-04",
                    "type": "Payment",
                    "partner": "Very Long Partner Name Over Limit",
                    "amount": -98.0,
                    "currency": "EUR",
                    "category_id": "unseen_cat",
                },
                {
                    "date": "2023-02-05",
                    "type": "Deposit",
                    "partner": "Employer Number 1",
                    "amount": 101.0,
                    "currency": "EUR",
                    "category_id": "salary",
                },
                {
                    "date": "2023-02-06",
                    "type": "Deposit",
                    "partner": "Bus Company 1",
                    "amount": -21.0,
                    "currency": "EUR",
                    "category_id": "abcde",
                },
                {
                    "date": "2023-02-07",
                    "type": "Deposit",
                    "partner": "Bus Company 2",
                    "amount": -22.0,
                    "currency": "EUR",
                    "category_id": "abcdef",
                },
            ],
        )
        metrics = Metrics(trained_model.model_path, test_path)
        data = metrics.get_metrics_data()

        assert 0.0 <= data["accuracy"] <= 1.0
        assert "Confusion Matrix" in data["confusion_matrix_content"]
        assert "Legend:" in data["confusion_matrix_content"]

        abbreviations = data["confusion_matrix"]["abbreviations"]
        assert len(abbreviations) == len(set(abbreviations))
        assert "dupA" in abbreviations  # short class names stay as-is

        # At least one duplicate-class row must be misclassified (identical features)
        assert data["confused_pairs"]
        assert data["confused_pairs"][0]["count"] >= data["confused_pairs"][-1]["count"]

        confidence = data["confidence_analysis"]
        assert set(confidence) == {
            "low_conf_count",
            "low_conf_percentage",
            "low_conf_errors",
            "high_conf_count",
            "high_conf_errors",
        }
        for error in confidence["low_conf_errors"] + confidence["high_conf_errors"]:
            assert 0.0 <= error["confidence"] <= 1.0

        # Merchant analysis groups by partner and truncates long names
        assert data["merchant_analysis"]
        long_names = [entry for entry in data["merchant_analysis"] if entry["display_name"].endswith("...")]
        assert long_names
        assert all(entry["percentage"] > 0 for entry in data["merchant_analysis"])

        samples = data["test_samples"]
        assert len(samples) == 7
        for sample in samples:
            assert set(sample) == {"actual", "predicted", "confidence", "partner", "amount"}
            assert isinstance(sample["amount"], float)

        assert len(data["predictions"]) == 7
        assert len(data["probabilities"]) == 7

    def test_metrics_rejects_missing_columns(self, trained_model, tmp_path):
        """Test that test data without the required columns is rejected."""
        test_path = _write_json_rows(tmp_path, "testdata.json", [{"amount": -1.0, "category_id": "grocery"}])
        with pytest.raises(ValueError, match="Missing required columns"):
            Metrics(trained_model.model_path, test_path)

    def test_metrics_rejects_data_where_all_rows_dropped(self, trained_model, tmp_path):
        """Test that test data with only missing values is rejected."""
        test_path = _write_json_rows(
            tmp_path,
            "testdata.json",
            [{"type": "Payment", "partner": "X", "amount": None, "category_id": "grocery"}],
        )
        with pytest.raises(ValueError, match="All rows were dropped"):
            Metrics(trained_model.model_path, test_path)

    def test_metrics_raises_runtime_error_for_unfitted_model(self, tmp_path):
        """Test that a model that fails prediction raises RuntimeError."""
        test_path = _write_json_rows(
            tmp_path,
            "testdata.json",
            [{"type": "Payment", "partner": "X", "amount": -1.0, "category_id": "grocery"}],
        )
        with (
            patch("whatsthedamage.models.domain.machine_learning.load", return_value=_UnfittedPredictModel()),
            pytest.raises(RuntimeError, match="Model is not fitted for inference"),
        ):
            Metrics("fake.skops", test_path)


class TestMetricsAnalysisOnSyntheticData:
    """Tests for Metrics analysis methods using fully controlled evaluation data."""

    @pytest.fixture
    def metrics_instance(self):
        """Metrics instance with hand-crafted predictions for deterministic branches."""
        instance = Metrics.__new__(Metrics)
        test_data = pd.DataFrame(
            {
                "type": ["Payment", "Payment", "Deposit", "Deposit", "Payment"],
                "partner": [
                    "Short Partner",
                    "Very Long Partner Name Over Limit",
                    "Partner Three",
                    "Very Long Partner Name Over Limit",
                    "Partner Five",
                ],
                "amount": [-1.0, -2.0, 3.0, -4.0, -5.0],
                "category_id": ["catA", "catA", "catB", "catB", "food"],
            }
        )
        instance.test_data = test_data
        instance.x_test = test_data[["type", "partner", "amount"]]
        instance.y_test = test_data["category_id"]
        instance.y_pred = np.array(["catA", "catB", "catB", "catX", "food"])
        instance.y_proba = np.array([[0.8, 0.2], [0.5, 0.5], [0.7, 0.3], [0.95, 0.05], [0.9, 0.1]])
        return instance

    def test_confidence_analysis_covers_low_and_high_confidence(self, metrics_instance):
        """Test that low and high confidence errors are separated correctly."""
        analysis = metrics_instance._get_confidence_analysis_data()
        assert analysis["low_conf_count"] == 1
        assert analysis["low_conf_percentage"] == 50.0
        low = analysis["low_conf_errors"][0]
        assert low["actual"] == "catA"
        assert low["predicted"] == "catB"
        assert low["confidence"] == 0.5
        assert analysis["high_conf_count"] == 1
        high = analysis["high_conf_errors"][0]
        assert high["confidence"] == 0.95

    def test_confidence_analysis_with_indexless_features(self, metrics_instance):
        """Test that confidence analysis falls back to positional slicing without an index."""
        metrics_instance.x_test = metrics_instance.x_test.to_numpy()
        analysis = metrics_instance._get_confidence_analysis_data()
        assert analysis["low_conf_count"] == 1
        assert analysis["low_conf_errors"][0]["partner"] == "Very Long Partner Name Over Limit"

    def test_confidence_analysis_with_no_errors(self, metrics_instance):
        """Test that perfect predictions yield an empty confidence analysis."""
        metrics_instance.y_pred = np.array(["catA", "catA", "catB", "catB", "food"])
        analysis = metrics_instance._get_confidence_analysis_data()
        assert analysis["low_conf_count"] == 0
        assert analysis["high_conf_count"] == 0
        assert analysis["low_conf_errors"] == []

    def test_merchant_analysis_truncates_long_names(self, metrics_instance):
        """Test that merchant names longer than 28 characters are truncated."""
        merchants = metrics_instance._get_merchant_analysis_data()
        assert len(merchants) == 1
        assert merchants[0]["display_name"].endswith("...")
        assert merchants[0]["count"] == 2
        assert merchants[0]["percentage"] == 100.0

    def test_merchant_analysis_with_no_errors(self, metrics_instance):
        """Test that perfect predictions yield no merchant analysis entries."""
        metrics_instance.y_pred = np.array(["catA", "catA", "catB", "catB", "food"])
        assert metrics_instance._get_merchant_analysis_data() == []

    def test_confused_pairs_sorted_by_count(self, metrics_instance):
        """Test that confused pairs are sorted by descending count."""
        pairs = metrics_instance._get_confused_pairs_data()
        assert pairs
        assert pairs == sorted(pairs, key=lambda pair: pair["count"], reverse=True)
        assert pairs[0]["actual"] == "catA"
        assert pairs[0]["percent_of_actual"] == 50.0

    def test_get_metrics_data_returns_all_sections(self, metrics_instance):
        """Test that get_metrics_data includes every documented key."""
        data = metrics_instance.get_metrics_data()
        assert set(data) == {
            "accuracy",
            "confusion_matrix",
            "confusion_matrix_content",
            "classification_report",
            "confused_pairs",
            "confidence_analysis",
            "merchant_analysis",
            "predictions",
            "probabilities",
            "test_samples",
        }
        assert data["accuracy"] == 0.6

    def test_abbreviation_fallback_for_prefix_colliding_classes(self, metrics_instance):
        """Test abbreviation fallback when one class name prefixes another."""
        metrics_instance.y_test = pd.Series(["abcde", "abcde", "abcdef", "abcdef", "food"])
        abbreviations = metrics_instance._get_confusion_matrix_data()["abbreviations"]
        assert "ABCE" in abbreviations
        assert "ABCDEF" in abbreviations


class TestConvertToList:
    """Tests for the Metrics._convert_to_list helper."""

    def _metrics(self):
        return Metrics.__new__(Metrics)

    def test_numpy_array_is_converted(self):
        """Test that a numpy array is converted to a nested list."""
        assert self._metrics()._convert_to_list(np.array([[1, 2], [3, 4]])) == [[1, 2], [3, 4]]

    def test_single_element_tuple(self):
        """Test that a single-array tuple is flattened."""
        assert self._metrics()._convert_to_list((np.array([1, 2]),)) == [1, 2]

    def test_multi_element_tuple(self):
        """Test that a multi-array tuple becomes a list of lists."""
        result = self._metrics()._convert_to_list((np.array([1]), np.array([2])))
        assert result == [[1], [2]]

    def test_plain_iterable(self):
        """Test that plain iterables fall back to list conversion."""
        assert self._metrics()._convert_to_list(["a", "b"]) == ["a", "b"]

    def test_non_iterable_returns_empty_list(self):
        """Test that non-iterable input yields an empty list."""
        assert self._metrics()._convert_to_list(object()) == []


class TestInferenceWithTrainedModel:
    """Tests for Inference against the real tiny trained model."""

    def test_inference_from_json_path(self, trained_model, tmp_path):
        """Test that Inference predicts from a JSON file input."""
        input_path = _write_json_rows(
            tmp_path,
            "input.json",
            [
                {
                    "date": "2023-04-01",
                    "type": "Payment",
                    "partner": "Grocery Shop 3",
                    "amount": -13.0,
                    "currency": "EUR",
                }
            ],
        )
        inference = Inference(trained_model.model_path, input_path)
        assert "predicted_category_id" in inference.df_output.columns
        assert "prediction_confidence" in inference.df_output.columns
        assert len(inference.df_output) == 1

    def test_get_predictions_returns_csv_rows(self, trained_model, tmp_path):
        """Test that get_predictions returns CsvRow objects with confidence."""
        input_path = _write_json_rows(
            tmp_path,
            "input.json",
            [
                {
                    "date": "2023-04-01",
                    "type": "Payment",
                    "partner": "Grocery Shop 3",
                    "amount": -13.0,
                    "currency": "EUR",
                },
                {
                    "date": "2023-04-02",
                    "type": "Deposit",
                    "partner": "Employer Number 4",
                    "amount": 104.0,
                    "currency": "EUR",
                },
            ],
        )
        predictions = Inference(trained_model.model_path, input_path).get_predictions()
        assert len(predictions) == 2
        assert all(isinstance(prediction, CsvRow) for prediction in predictions)
        for prediction in predictions:
            assert isinstance(prediction.category_id, str)
            assert 0.0 <= prediction.confidence <= 1.0

    def test_inference_from_csv_rows(self, trained_model, csv_rows):
        """Test that Inference accepts a list of CsvRow objects."""
        inference = Inference(trained_model.model_path, csv_rows)
        assert len(inference.df_input) == 2
        assert "predicted_category_id" in inference.df_output.columns

    def test_print_inference_data_without_confidence(self, trained_model, tmp_path, capsys):
        """Test that print_inference_data prints predictions without confidence."""
        input_path = _write_json_rows(
            tmp_path,
            "input.json",
            [{"date": "2023-04-01", "type": "Payment", "partner": "Grocery Shop 3", "amount": -13.0}],
        )
        inference = Inference(trained_model.model_path, input_path)
        inference.print_inference_data()
        captured = capsys.readouterr().out
        assert "predicted_category_id" in captured
        assert "prediction_confidence" not in captured

    def test_print_inference_data_with_confidence(self, trained_model, tmp_path, capsys):
        """Test that print_inference_data includes confidence when requested."""
        input_path = _write_json_rows(
            tmp_path,
            "input.json",
            [{"date": "2023-04-01", "type": "Payment", "partner": "Grocery Shop 3", "amount": -13.0}],
        )
        inference = Inference(trained_model.model_path, input_path)
        inference.print_inference_data(with_confidence=True)
        assert "prediction_confidence" in capsys.readouterr().out


class TestInferenceErrorPaths:
    """Tests for Inference error handling with the real trained model."""

    def test_inference_rejects_unsupported_input_type(self, trained_model):
        """Test that a non-path, non-list input raises TypeError."""
        with pytest.raises(TypeError, match="Input must be a JSON file path"):
            Inference(trained_model.model_path, {"bad": "input"})

    def test_inference_rejects_empty_list(self, trained_model):
        """Test that an empty input list raises ValueError."""
        with pytest.raises(ValueError, match="Input DataFrame is empty"):
            Inference(trained_model.model_path, [])

    def test_inference_raises_runtime_error_for_unfitted_model(self, csv_rows):
        """Test that an unfitted model raises RuntimeError during prediction."""
        with (
            patch("whatsthedamage.models.domain.machine_learning.load", return_value=_UnfittedPredictModel()),
            pytest.raises(RuntimeError, match="Model is not fitted for inference"),
        ):
            Inference("fake.skops", csv_rows)
