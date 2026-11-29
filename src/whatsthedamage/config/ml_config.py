"""Machine learning configuration."""

import os
from typing import TYPE_CHECKING

from pydantic import BaseModel


class MLConfig(BaseModel):
    """Configuration for the ML categorization model and its training."""

    if TYPE_CHECKING:
        # Narrow pydantic's Any-typed inherited fields so the dataclass_transform
        # synthesized __init__ carries no explicit Any (mypy disallow_any_explicit).
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    hungarian_type_stop_words: list[str] = ["ft", "forint", "bol"]
    hungarian_partner_stop_words: list[str] = [
        "es",
        "bt",
        "kft",
        "zrt",
        "rt",
        "nyrt",
        "ev",
        "korlatolt",
        "felelossegu",
        "tarsasag",
        "alapitvany",
        "kisker",
        "szolgaltato",
        "kereskedelmi",
        "kereskedes",
        "sz",
        "u.",
        "utca",
        "ut",
        "&",
        "huf",
        "otpmobl",
        "paypal",
        "crv",
        "sumup",
        "www",
        "toltoall",
    ]
    classifier_short_name: str = "rf"
    classifier_imbalance_threshold: float = 0.2
    random_state: int = 42
    min_samples_split: int = 10
    n_estimators: int = 200
    max_depth: int | None = None
    n_jobs: int = 1  # Number of jobs for parallel processing (-1 = use all cores)
    test_size: float = 0.2
    model_version: str = "v1.0"
    feature_columns: list[str] = ["type", "partner", "amount"]
    # HashingVectorizer settings (for privacy-preserving text features)
    use_hashing_vectorizer: bool = True  # Use HashingVectorizer instead of TfidfVectorizer
    hashing_n_features: int = 1024  # 2^10 features
    hashing_alternate_sign: bool = False
    # skops.io settings (for secure model serialization)
    is_distribution: bool = False  # When True, skip saving test data for public distribution
    # Confidence calibration settings
    enable_calibration: bool = True
    calibration_method: str = "sigmoid"  # Options: 'sigmoid', 'isotonic'
    calibration_cv: int = 3  # Number of folds for calibration cross-validation
    # SMOTE settings for synthetic data generation
    enable_smote: bool = False
    smote_random_state: int = 42
    smote_k_neighbors: int = 5
    smote_oversampling_factor: int = 3
    smote_majority_size_limit: float = 0.8
    smote_target_categories: list[str] | None = None  # Specific categories to oversample
    smote_min_samples_threshold: int = 150  # Categories with fewer samples get SMOTE
    # Confidence threshold for ML categorization
    ml_confidence_threshold: float = 0.65  # Default threshold for categorization confidence

    @property
    def model_path(self) -> str:
        """Return the absolute path of the serialized model file."""
        base_dir = os.path.dirname(os.path.abspath(__file__))
        static_dir = os.path.join(base_dir, "..", "static")
        return os.path.abspath(
            os.path.join(static_dir, f"model-{self.classifier_short_name}-{self.model_version}.skops")
        )

    @property
    def model_card_path(self) -> str:
        """Return the absolute path of the model card JSON file."""
        base_dir = os.path.dirname(os.path.abspath(__file__))
        static_dir = os.path.join(base_dir, "..", "static")
        return os.path.abspath(
            os.path.join(static_dir, f"model-{self.classifier_short_name}-{self.model_version}.modelcard.json")
        )

    @property
    def test_data_path(self) -> str:
        """Return the absolute path of the test data JSON file."""
        base_dir = os.path.dirname(os.path.abspath(__file__))
        static_dir = os.path.join(base_dir, "..", "static")
        return os.path.abspath(
            os.path.join(static_dir, f"model-{self.classifier_short_name}-{self.model_version}.testdata.json")
        )
