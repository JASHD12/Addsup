from __future__ import annotations

import pytest

from addsup.facts.sec import FactStore
from addsup.facts.snapshot import CompanyIndex
from tests.fixtures.synthetic import build_store


@pytest.fixture(scope="session")
def fixture_store() -> tuple[FactStore, CompanyIndex]:
    return build_store()
