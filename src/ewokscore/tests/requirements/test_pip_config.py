import os
import sys

from ...requirements._utils import pip_config


def test_install_env(tmp_path, monkeypatch):
    """The pip configuration is kept, except the options that install elsewhere."""
    config_file = tmp_path / "pip.conf"
    config_file.write_text(
        "[global]\ntimeout = 33\ntarget = /target\nretries = 4\n[install]\nretries = 5\n"
    )
    monkeypatch.setenv("PIP_CONFIG_FILE", str(config_file))
    monkeypatch.setenv("PIP_TIMEOUT", "44")

    extra_env = pip_config.install_env(sys.executable)

    assert extra_env["PIP_RETRIES"] == "5"
    assert "PIP_TIMEOUT" not in extra_env
    assert extra_env["PIP_TARGET"] is None
    assert extra_env["PIP_USER"] == "0"


def test_package_indexes(tmp_path, monkeypatch):
    """The indexes other than PyPI, without credentials."""
    config_file = tmp_path / "pip.conf"
    config_file.write_text(
        "[global]\nindex-url = https://pypi.org/simple/\n"
        "extra-index-url =\n    https://user:secret@host1/simple/\n    https://host2/simple\n"
    )
    monkeypatch.setenv("PIP_CONFIG_FILE", str(config_file))
    monkeypatch.delenv("PIP_INDEX_URL", raising=False)
    monkeypatch.delenv("PIP_EXTRA_INDEX_URL", raising=False)
    indexes = ["https://host1/simple", "https://host2/simple"]
    assert pip_config.package_indexes() == indexes

    monkeypatch.setenv("PIP_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("PIP_INDEX_URL", "https://host3/simple")
    assert pip_config.package_indexes() == ["https://host3/simple"]
