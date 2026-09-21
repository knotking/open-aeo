from open_aeo.core import auth


def test_hash_and_verify_password_round_trips():
    hashed = auth.hash_password("correct horse battery staple")
    assert auth.verify_password("correct horse battery staple", hashed) is True
    assert auth.verify_password("wrong password", hashed) is False


def test_verify_password_handles_malformed_hash_gracefully():
    assert auth.verify_password("anything", "not-a-real-bcrypt-hash") is False


def test_generate_api_key_returns_distinct_raw_and_hash():
    raw, key_hash = auth.generate_api_key()
    assert raw.startswith("tk_")
    assert raw != key_hash
    assert auth.hash_api_key(raw) == key_hash


def test_generate_api_key_is_unique_per_call():
    raw1, _ = auth.generate_api_key()
    raw2, _ = auth.generate_api_key()
    assert raw1 != raw2


def test_generate_invite_token_returns_distinct_raw_and_hash():
    raw, token_hash = auth.generate_invite_token()
    assert raw != token_hash
    assert auth.hash_invite_token(raw) == token_hash
