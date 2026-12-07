"""conftest's `_restore_settings` puts `settings` back as it found it.

One test drives the fixture's own generator, so it holds in any file order: it snapshots
`settings`, assigns to it mid-test, runs the fixture's teardown and compares every field.
"""
from portfolio.config import settings
from tests.conftest import _restore_settings


def test_restore_settings_puts_back_every_field():
    before = dict(settings.__dict__)
    restore = _restore_settings._get_wrapped_function()()
    next(restore)
    settings.dev_auth_bypass = not before["dev_auth_bypass"]
    settings.cron_secret = "leaked"
    next(restore, None)
    assert settings.__dict__ == before
