import tempfile

from whatsthedamage.models.domain.csv_file_handler import CsvFileHandler
from whatsthedamage.models.domain.csv_row import CsvRow


def create_sample_csv_from_fixture(csv_rows: list[CsvRow], mapping: dict[str, str] | None = None) -> str:
    if mapping is None:
        mapping = {}
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as temp_file:
        sample_csv_path = temp_file.name
        writer = CsvFileHandler(sample_csv_path, mapping=mapping)
        writer.write(sample_csv_path, csv_rows)
    return sample_csv_path
