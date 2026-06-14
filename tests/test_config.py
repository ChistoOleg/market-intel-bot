from __future__ import annotations

import pytest

from tests.fakes import make_settings


def test_parsing():
    s = make_settings(
        allowed_user_ids="2, 3",
        digest_times="06:00,10:00,22:30",
        donate_stars_amounts="50,100",
        timezone="Europe/London",
    )
    assert s.allowed_ids == {2, 3}
    assert s.authorised_ids == {1, 2, 3}
    assert s.digest_time_list == [(6, 0), (10, 0), (22, 30)]
    assert s.donate_star_amount_list == [50, 100]
    assert s.tz.key == "Europe/London"
    assert s.finnhub_enabled is False


def test_finnhub_enabled_with_key():
    assert make_settings(finnhub_api_key="abc").finnhub_enabled is True


def test_rejects_bad_timezone():
    with pytest.raises(Exception):
        make_settings(timezone="Nowhere/Nope")


def test_rejects_bad_digest_time():
    with pytest.raises(Exception):
        make_settings(digest_times="99:00")
