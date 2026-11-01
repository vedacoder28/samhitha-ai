import pathlib
import sys

# Ensure repository root is on sys.path
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest
import config
from tests.fixtures import FakeNLP


@pytest.fixture
def temp_data_dir(tmp_path: pathlib.Path) -> pathlib.Path:
    """Provide an isolated temporary directory for test runtime data."""
    original_data_dir = config.DATA_DIR
    original_public_dir = config.PUBLIC_STORAGE_DIR
    config.DATA_DIR = tmp_path
    config.PUBLIC_STORAGE_DIR = tmp_path / "public"
    yield tmp_path
    config.DATA_DIR = original_data_dir
    config.PUBLIC_STORAGE_DIR = original_public_dir


@pytest.fixture
def fake_nlp_pipeline() -> FakeNLP:
    """Return a fake NLP pipeline fixture for unit testing."""
    return FakeNLP()
