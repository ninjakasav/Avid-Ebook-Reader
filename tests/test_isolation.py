"""Tests must leave the user's own library and passwords alone."""

import pytest

from avid import app as avid_app
from avid.core.secrets import Secrets


def test_the_app_under_test_keeps_passwords_in_memory(qapp, tmp_path):
    controller = avid_app.create_controller(watch=False)
    controller.koreaderSync.secrets.set("kosync", "made up")
    assert controller.koreaderSync.secrets.get("kosync") == "made up"
    assert controller.db.path.is_relative_to(tmp_path)
    controller.shutdown()
    controller.db.close()


def test_the_real_keyring_is_out_of_reach():
    real = Secrets()
    for use in (
        lambda: real.get("kosync"),
        lambda: real.set("kosync", "made up"),
        lambda: real.delete("kosync"),
    ):
        with pytest.raises(AssertionError, match="real keyring"):
            use()
