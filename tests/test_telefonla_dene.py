import re

from scripts.telefonla_dene import lan_addresses, load_or_create_token


def test_token_is_created_once_and_easy_to_type(tmp_path):
    folder = tmp_path / "kisisel"
    token = load_or_create_token(folder)
    assert re.fullmatch(r"(?:[a-hjkmnp-z2-9]{4}-){3}[a-hjkmnp-z2-9]{4}", token)
    assert load_or_create_token(folder) == token


def test_lan_addresses_are_private_ipv4():
    assert all(re.fullmatch(r"\d+\.\d+\.\d+\.\d+", a) and not a.startswith("127.") for a in lan_addresses())
