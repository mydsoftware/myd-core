from myd_core.identity.security import digest_token, verify_bootstrap


def test_token_digest_is_stable_and_not_plaintext():
    token = "sample-secret-token"
    digest = digest_token(token)
    assert digest == digest_token(token)
    assert digest != token
    assert len(digest) == 64


def test_bootstrap_fails_closed_without_configured_token(monkeypatch):
    from myd_core.core.settings import Settings

    monkeypatch.setattr("myd_core.identity.security.get_settings", lambda: Settings(bootstrap_token=""))
    assert verify_bootstrap("anything") is False
