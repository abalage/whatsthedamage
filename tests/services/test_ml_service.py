"""Tests for MLService."""

from unittest.mock import Mock, patch

import pytest

from whatsthedamage.services.ml_service import MLService


@pytest.fixture
def ml_service():
    """MLService instance under test."""
    return MLService()


class TestTrain:
    """Tests for MLService.train."""

    def test_train_uses_plain_training_by_default(self, ml_service):
        """Test that without search flags the model is trained with fixed parameters."""
        with patch("whatsthedamage.services.ml_service.Train") as mock_train_class:
            instance = mock_train_class.return_value
            ml_service.train("/data/training.json")

        mock_train_class.assert_called_once()
        assert mock_train_class.call_args.kwargs["training_data_path"] == "/data/training.json"
        instance.train.assert_called_once()
        instance.hyperparameter_tuning.assert_not_called()

    def test_train_config_flags_are_propagated(self, ml_service):
        """Test that SMOTE and distribution flags reach the MLConfig."""
        with patch("whatsthedamage.services.ml_service.Train") as mock_train_class:
            ml_service.train("/data/training.json", enable_smote=True, is_distribution=True)

        config = mock_train_class.call_args.kwargs["config"]
        assert config.enable_smote is True
        assert config.is_distribution is True
        assert config.use_hashing_vectorizer is True

    def test_train_with_gridsearch_uses_grid_tuning(self, ml_service):
        """Test that gridsearch=True selects grid hyperparameter tuning."""
        with patch("whatsthedamage.services.ml_service.Train") as mock_train_class:
            instance = mock_train_class.return_value
            ml_service.train("/data/training.json", gridsearch=True)

        instance.hyperparameter_tuning.assert_called_once_with(method="grid")
        instance.train.assert_not_called()

    def test_train_with_randomsearch_uses_random_tuning(self, ml_service):
        """Test that randomsearch=True selects random hyperparameter tuning."""
        with patch("whatsthedamage.services.ml_service.Train") as mock_train_class:
            instance = mock_train_class.return_value
            ml_service.train("/data/training.json", randomsearch=True)

        instance.hyperparameter_tuning.assert_called_once_with(method="random")
        instance.train.assert_not_called()

    def test_train_prefers_gridsearch_when_both_flags_set(self, ml_service):
        """Test that gridsearch wins when both search flags are set."""
        with patch("whatsthedamage.services.ml_service.Train") as mock_train_class:
            instance = mock_train_class.return_value
            ml_service.train("/data/training.json", gridsearch=True, randomsearch=True)

        instance.hyperparameter_tuning.assert_called_once_with(method="grid")


class TestPredict:
    """Tests for MLService.predict."""

    def test_predict_prints_inference_data(self, ml_service, capsys):
        """Test that predict runs inference and prints the results."""
        with patch("whatsthedamage.services.ml_service.Inference") as mock_inference:
            instance = mock_inference.return_value
            ml_service.predict("/models/model.skops", "/data/new.json")

        mock_inference.assert_called_once_with("/data/new.json", "/models/model.skops")
        instance.print_inference_data.assert_called_once_with(False)

    def test_predict_passes_confidence_flag(self, ml_service):
        """Test that show_confidence is forwarded to the inference output."""
        with patch("whatsthedamage.services.ml_service.Inference") as mock_inference:
            instance = mock_inference.return_value
            ml_service.predict("/models/model.skops", "/data/new.json", show_confidence=True)

        instance.print_inference_data.assert_called_once_with(True)


class TestGetPredictions:
    """Tests for MLService.get_predictions."""

    def test_get_predictions_returns_csv_rows(self, ml_service):
        """Test that predictions from the Inference layer are returned unchanged."""
        rows = [Mock(), Mock()]
        with patch("whatsthedamage.services.ml_service.Inference") as mock_inference:
            mock_inference.return_value.get_predictions.return_value = rows
            result = ml_service.get_predictions("/models/model.skops", rows)

        mock_inference.assert_called_once_with("/models/model.skops", rows)
        assert result is rows


class TestCalculateMetrics:
    """Tests for MLService.calculate_metrics."""

    def _metrics_data(self):
        return {
            "accuracy": 0.9,
            "confusion_matrix_content": "matrix content",
            "classification_report": "report text",
            "confused_pairs": [{"actual": "a", "predicted": "b", "count": 1, "percent_of_actual": 50.0}],
            "confidence_analysis": {"low_conf_count": 0, "low_conf_errors": []},
            "merchant_analysis": [],
        }

    def test_calculate_metrics_renders_report(self, ml_service, capsys):
        """Test that metrics are rendered through the Jinja2 template and printed."""
        metrics_data = self._metrics_data()
        with (
            patch("whatsthedamage.services.ml_service.Metrics") as mock_metrics,
            patch("jinja2.Environment") as mock_env,
        ):
            mock_metrics.return_value.get_metrics_data.return_value = metrics_data
            template = mock_env.return_value.get_template.return_value
            template.render.return_value = "RENDERED REPORT"

            ml_service.calculate_metrics("/models/model.skops", "/data/testdata.json")

        mock_metrics.assert_called_once_with(model_path="/models/model.skops", test_data_path="/data/testdata.json")
        render_kwargs = template.render.call_args.kwargs
        assert render_kwargs["accuracy"] == 0.9
        assert render_kwargs["confusion_matrix_content"] == "matrix content"
        assert render_kwargs["classification_report"] == "report text"
        assert render_kwargs["confused_pairs"] == metrics_data["confused_pairs"]
        assert render_kwargs["confidence_analysis"] == metrics_data["confidence_analysis"]
        assert render_kwargs["merchant_analysis"] == []
        assert "RENDERED REPORT" in capsys.readouterr().out

    def test_calculate_metrics_loads_template_from_package(self, ml_service, capsys):
        """Test that the metrics report template is fetched by its documented name."""
        with (
            patch("whatsthedamage.services.ml_service.Metrics") as mock_metrics,
            patch("jinja2.Environment") as mock_env,
        ):
            mock_metrics.return_value.get_metrics_data.return_value = self._metrics_data()
            mock_env.return_value.get_template.return_value.render.return_value = "report"

            ml_service.calculate_metrics("/models/model.skops", "/data/testdata.json")

        mock_env.return_value.get_template.assert_called_once_with("metrics_report.jinja2")
        assert "report" in capsys.readouterr().out
