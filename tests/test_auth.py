import pytest
from datetime import timedelta


def test_create_and_decode_access_token():
    from app.auth.oauth2 import create_access_token, decode_token
    token = create_access_token({"sub": "testuser"})
    payload = decode_token(token)
    assert payload["sub"] == "testuser"


def test_expired_token_raises():
    from fastapi import HTTPException
    from app.auth.oauth2 import create_access_token, decode_token
    token = create_access_token({"sub": "testuser"}, expires_delta=timedelta(seconds=-1))
    with pytest.raises(HTTPException) as exc_info:
        decode_token(token)
    assert exc_info.value.status_code == 401


def test_invalid_token_raises():
    from fastapi import HTTPException
    from app.auth.oauth2 import decode_token
    with pytest.raises(HTTPException) as exc_info:
        decode_token("not.a.valid.token")
    assert exc_info.value.status_code == 401


def test_hash_and_verify_password():
    from app.auth.oauth2 import hash_password, verify_password
    hashed = hash_password("mysecret")
    assert verify_password("mysecret", hashed)
    assert not verify_password("wrong", hashed)
