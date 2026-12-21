from __future__ import annotations

from pathlib import Path

import pytest

from referee.check import ALL_TAGS, Referee
from referee.fsds import Dataset, load
from referee.tests.synth import write_quarters


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_quarters(tmp_path_factory.mktemp("fsds"))


@pytest.fixture(scope="session")
def dataset(data_dir: Path) -> Dataset:
    return load([data_dir], tags=ALL_TAGS)


@pytest.fixture(scope="session")
def ref(dataset: Dataset) -> Referee:
    return Referee(dataset, {"ALPHA": 9000001, "BETA": 9000002, "GAMMA": 9000003})
