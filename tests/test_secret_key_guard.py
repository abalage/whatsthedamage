"""Tests for the secret-key fail-fast guard in create_app()."""

import os
import shutil
import subprocess
import sys

import pytest

from whatsthedamage.app import create_app

GUNICORN_ARGV = ["gunicorn", "whatsthedamage.app:app"]


@pytest.fixture
def bootable_env(tmp_path, monkeypatch):
    """Point create_app at a throwaway SQLite database with no secret key.

    Boot tests must never touch the default app.db.
    """
    monkeypatch.setenv("WHATSTHEDAMAGE_DATABASE_URI", f"sqlite:///{tmp_path}/guard.db")
    monkeypatch.delenv("WHATSTHEDAMAGE_SECRET_KEY", raising=False)


@pytest.mark.usefixtures("bootable_env")
class TestSecretKeyGuardFailsFast:
    """Gunicorn boots without an explicit secret key must refuse to start."""

    def test_gunicorn_argv_without_key_raises(self, monkeypatch, tmp_path):
        """Test that a gunicorn boot with the key unset raises RuntimeError."""
        monkeypatch.setattr(sys, "argv", GUNICORN_ARGV)
        with pytest.raises(RuntimeError, match="WHATSTHEDAMAGE_SECRET_KEY"):
            create_app()
        # The guard must fire before service initialization: no
        # database file may be created on the raise path.
        assert not (tmp_path / "guard.db").exists()

    def test_gunicorn_argv_with_empty_key_raises(self, monkeypatch):
        """Test that a gunicorn boot with an empty key raises RuntimeError."""
        monkeypatch.setattr(sys, "argv", GUNICORN_ARGV)
        monkeypatch.setenv("WHATSTHEDAMAGE_SECRET_KEY", "")
        with pytest.raises(RuntimeError, match="WHATSTHEDAMAGE_SECRET_KEY"):
            create_app()

    def test_gunicorn_argv_with_whitespace_key_raises(self, monkeypatch):
        """Test that a gunicorn boot with a whitespace-only key raises."""
        monkeypatch.setattr(sys, "argv", GUNICORN_ARGV)
        monkeypatch.setenv("WHATSTHEDAMAGE_SECRET_KEY", "   ")
        with pytest.raises(RuntimeError, match="WHATSTHEDAMAGE_SECRET_KEY"):
            create_app()

    def test_gunicorn_module_loaded_without_key_raises(self, monkeypatch):
        """Test that gunicorn loaded in sys.modules (python -m gunicorn) raises."""
        monkeypatch.setattr(sys, "argv", ["/usr/local/lib/python3.13/__main__.py"])
        monkeypatch.setitem(sys.modules, "gunicorn", object())
        with pytest.raises(RuntimeError, match="WHATSTHEDAMAGE_SECRET_KEY"):
            create_app()

    def test_error_names_variable_and_development_only_fallback(self, monkeypatch):
        """Test that the error names the variable and the dev-only fallback."""
        monkeypatch.setattr(sys, "argv", GUNICORN_ARGV)
        with pytest.raises(RuntimeError) as excinfo:
            create_app()
        message = str(excinfo.value)
        assert "WHATSTHEDAMAGE_SECRET_KEY" in message
        assert "development-only" in message


@pytest.mark.usefixtures("bootable_env")
class TestSecretKeyGuardAllowsBoot:
    """Boots with an explicit key, and dev boots without one, stay unchanged."""

    def test_gunicorn_argv_with_key_boots(self, monkeypatch):
        """Test that a gunicorn boot with the key set completes create_app."""
        monkeypatch.setattr(sys, "argv", GUNICORN_ARGV)
        monkeypatch.setenv("WHATSTHEDAMAGE_SECRET_KEY", "test-secret-not-for-production")
        app = create_app()
        assert app is not None

    def test_flask_cli_argv_without_key_boots(self, monkeypatch):
        """Test that a flask CLI boot without the key keeps the random fallback."""
        monkeypatch.setattr(
            sys,
            "argv",
            ["/home/user/.local/bin/flask", "--app", "whatsthedamage.app", "retention-purge"],
        )
        monkeypatch.delitem(sys.modules, "gunicorn", raising=False)
        app = create_app()
        assert app is not None


class TestSecretKeyGuardSubprocess:
    """The env key must plumb into the booted app, and real gunicorn must fail fast."""

    def test_env_secret_key_reaches_booted_app(self, tmp_path):
        """Test that the env key flows into the booted app's SECRET_KEY config.

        Runs a fresh interpreter so the module-level `app = create_app()`
        boot reads WHATSTHEDAMAGE_SECRET_KEY from scratch, connecting the
        guard's env-var check with the key the app actually consumes.
        """
        secret = "subprocess-plumbed-secret-key"
        env = {
            **os.environ,
            "WHATSTHEDAMAGE_SECRET_KEY": secret,
            "WHATSTHEDAMAGE_DATABASE_URI": f"sqlite:///{tmp_path}/plumb.db",
        }
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import whatsthedamage.app; print(whatsthedamage.app.app.config['SECRET_KEY'])",
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        # The app logs its boot to stdout; the printed key is the last line.
        printed = result.stdout.strip().splitlines()[-1]
        assert printed == secret

    def test_real_gunicorn_preload_without_key_refuses_boot(self, tmp_path):
        """Test that real gunicorn --preload with the key unset exits non-zero."""
        gunicorn_bin = shutil.which("gunicorn")
        if gunicorn_bin is None:
            pytest.skip("gunicorn not installed in the test environment")
        env = {
            **os.environ,
            "WHATSTHEDAMAGE_DATABASE_URI": f"sqlite:///{tmp_path}/gunicorn.db",
        }
        env.pop("WHATSTHEDAMAGE_SECRET_KEY", None)
        # Audited subprocess call: the gunicorn binary comes from the
        # test environment's PATH, arguments are all literals.
        result = subprocess.run(  # noqa: S603
            [gunicorn_bin, "--preload", "--bind", "127.0.0.1:0", "whatsthedamage.app:app"],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )
        assert result.returncode != 0
        assert "WHATSTHEDAMAGE_SECRET_KEY" in result.stderr
