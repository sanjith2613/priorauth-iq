"""Shared fixtures: one offline build in a temp folder, reused by every test."""

import json

import pytest

from priorauth import pipeline
from priorauth.config import Settings


@pytest.fixture(scope="session")
def settings(tmp_path_factory):
    return Settings.offline(tmp_path_factory.mktemp("priorauth"))


@pytest.fixture(scope="session")
def summary(settings):
    return pipeline.run(settings, regenerate=True, verbose=False)


@pytest.fixture(scope="session")
def toolbox(settings, summary):
    return pipeline.load_toolbox(settings)


@pytest.fixture(scope="session")
def truth(settings, summary):
    return json.loads((settings.docs_dir / "ground_truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def cases(settings, summary):
    return json.loads((settings.processed_dir / "cases.json").read_text(encoding="utf-8"))
