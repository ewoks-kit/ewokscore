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
