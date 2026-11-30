"""Tests pinning the no-templating guard in the Flask app factory (AD-1, CAP-8)."""

import pytest
from jinja2 import TemplateNotFound

from whatsthedamage.app import create_app


@pytest.fixture
def bootable_app(tmp_path, monkeypatch):
    """Boot the app against a throwaway SQLite database.

    Guard tests must never touch the default app.db.
    """
    monkeypatch.setenv("WHATSTHEDAMAGE_DATABASE_URI", f"sqlite:///{tmp_path}/templating.db")
    return create_app()


class TestTemplatingDisabled:
    """The backend carries no Flask templating capability."""

    def test_app_factory_disables_template_folder(self, bootable_app):
        """Test that the factory passes template_folder=None: no search path exists."""
        app = bootable_app
        assert app.template_folder is None

    def test_template_rendering_raises_regardless_of_directories(self, bootable_app):
        """Test that no template can be rendered, even if one is created on disk.

        With template_folder=None the jinja loader has no search path,
        so the AD-1 regression (a contributor dropping a template into
        any directory and re-enabling server-side rendering) is
        structurally impossible, not just discouraged.
        """
        app = bootable_app
        with app.app_context(), pytest.raises(TemplateNotFound):
            app.jinja_env.get_template("index.html")


class TestStaticSpaServingUntouched:
    """Removing templating must not disturb integrated SPA serving."""

    def test_static_folder_kept_for_integrated_deployment(self, bootable_app):
        """Test that the static_folder kwarg stays for the SPA build."""
        app = bootable_app
        assert app.static_folder is not None
        assert app.static_folder.replace("\\", "/").endswith("view/static")
