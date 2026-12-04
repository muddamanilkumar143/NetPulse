import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.sagas.models import create_session_factory


@pytest.fixture
def session_factory():
    return create_session_factory()