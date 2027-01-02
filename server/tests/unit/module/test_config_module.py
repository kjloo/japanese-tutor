import os

from app.module import config_module


def test_pytest_selects_the_testing_environment():
    assert os.environ["ENV"] == "testing"
    assert config_module.env == "testing"
