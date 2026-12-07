import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from app.security import validate_init_data

TOKEN = "123456:TEST"


def make_init_data(user: dict, auth_date: int, token: str = TOKEN) -> str:
    fields = {"auth_date": str(auth_date), "user": json.dumps(user)}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_valid():
    data = make_init_data({"id": 42, "first_name": "Ewor"}, int(time.time()))
    assert validate_init_data(data, TOKEN, 3600)["id"] == 42


def test_wrong_token_rejected():
    data = make_init_data({"id": 42}, int(time.time()), token="999:OTHER")
    with pytest.raises(ValueError):
        validate_init_data(data, TOKEN, 3600)


def test_expired_rejected():
    data = make_init_data({"id": 42}, int(time.time()) - 10_000)
    with pytest.raises(ValueError):
        validate_init_data(data, TOKEN, 3600)
