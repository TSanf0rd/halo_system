"""Tests for mozo.anchor.anchor."""

import io
import struct
import time
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from mozo.anchor.anchor import (
    _percentile,
    batteries,
    discover_tag_ids,
    filter_outliers_iqr,
    last_packet_times,
    make_callback,
    process_burst,
    rssi_buffers,
)


class TestPercentile:
    """Tests for _percentile — linear-interpolation percentile."""

    def test_single_element(self):
        assert _percentile([42], 50) == 42

    def test_two_elements_midpoint(self):
        assert _percentile([10, 20], 50) == 15.0

    def test_exact_index(self):
        data = [0, 10, 20, 30, 40]
        # n=5, idx=(5-1)*25/100 = 1 → exactly 10
        assert _percentile(data, 25) == 10

    def test_interpolated(self):
        data = [0, 10, 20, 30]
        # n=4, idx=(4-1)*50/100 = 1.5
        # lower=1 (10), upper=2 (20), weight=0.5
        # expected = 10*0.5 + 20*0.5 = 15
        assert _percentile(data, 50) == 15.0

    def test_upper_boundary(self):
        data = [1, 2]
        assert _percentile(data, 100) == 2


class TestFilterOutliersIQR:
    """Tests for filter_outliers_iqr."""

    def test_short_circuit_below_four(self):
        """n<4 should return samples unchanged."""
        samples = [1, 2, 3]
        assert filter_outliers_iqr(samples) == samples

    def test_single_outlier_removed(self):
        samples = [10, 11, 12, 13, 100]
        result = filter_outliers_iqr(samples)
        assert 100 not in result
        assert result == [10, 11, 12, 13]

    def test_no_outliers(self):
        samples = [10, 11, 12, 13, 14]
        assert filter_outliers_iqr(samples) == samples

    def test_all_same(self):
        samples = [5, 5, 5, 5, 5]
        assert filter_outliers_iqr(samples) == samples


class TestMakeCallback:
    """Tests for make_callback — the regression suite for #18 (multi-tag globals)."""

    def setup_method(self):
        rssi_buffers.clear()
        last_packet_times.clear()
        batteries.clear()

    def teardown_method(self):
        rssi_buffers.clear()
        last_packet_times.clear()
        batteries.clear()

    def _fake_advertisement(self, tag_id: int, battery: int, rssi: int = -70) -> MagicMock:
        """Build a synthetic advertisement_data object."""
        raw = struct.pack("<HB", tag_id, battery)
        adv = MagicMock()
        adv.manufacturer_data = {0xFFFF: raw}
        adv.rssi = rssi
        return adv

    def test_buffers_updated_for_monitored_tag(self):
        cb = make_callback({123})
        device = MagicMock()
        adv = self._fake_advertisement(123, battery=87, rssi=-65)

        cb(device, adv)

        assert rssi_buffers[123] == [-65]
        assert 123 in last_packet_times
        assert batteries[123] == 87

    def test_unmonitored_tag_ignored(self):
        cb = make_callback({123})
        device = MagicMock()
        adv = self._fake_advertisement(999, battery=50, rssi=-65)

        cb(device, adv)

        assert 999 not in rssi_buffers
        assert 999 not in last_packet_times
        assert 999 not in batteries

    def test_wrong_data_length_ignored(self):
        cb = make_callback({123})
        device = MagicMock()
        adv = MagicMock()
        adv.manufacturer_data = {0xFFFF: b"\x00\x01"}  # only 2 bytes
        adv.rssi = -65

        cb(device, adv)

        assert 123 not in rssi_buffers

    def test_multi_tag_isolation(self):
        """Regression for #18 — globals must not leak between tags."""
        cb = make_callback({100, 200})
        device = MagicMock()

        cb(device, self._fake_advertisement(100, battery=80, rssi=-60))
        cb(device, self._fake_advertisement(200, battery=40, rssi=-80))

        assert rssi_buffers[100] == [-60]
        assert rssi_buffers[200] == [-80]
        assert batteries[100] == 80
        assert batteries[200] == 40


class TestDiscoverTagIds:
    """Tests for discover_tag_ids."""

    def _patch_urlopen(self, payload: bytes):
        """Return a context-manager-aware mock for urllib.request.urlopen."""
        fake_response = MagicMock()
        fake_response.read.return_value = payload
        mock_cm = MagicMock()
        mock_cm.__enter__.return_value = fake_response
        mock_cm.__exit__.return_value = False
        return patch("mozo.anchor.anchor.urllib.request.urlopen", return_value=mock_cm)

    def test_returns_hardware_ids(self):
        with self._patch_urlopen(b'[{"hardware_id": 1}, {"hardware_id": 2}]'):
            result = discover_tag_ids("http://localhost:8000", "account-uuid")

        assert result == {1, 2}

    def test_empty_list(self):
        with self._patch_urlopen(b"[]"):
            result = discover_tag_ids("http://localhost:8000", "account-uuid")

        assert result == set()

    def test_missing_hardware_id_skipped(self):
        with self._patch_urlopen(b'[{"hardware_id": 5}, {"id": "no-hw-id"}]'):
            result = discover_tag_ids("http://localhost:8000", "account-uuid")

        assert result == {5}

    def test_url_error_raises(self):
        with patch(
            "mozo.anchor.anchor.urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ):
            with pytest.raises(urllib.error.URLError):
                discover_tag_ids("http://localhost:8000", "account-uuid")

    def test_http_error_raises(self):
        with patch(
            "mozo.anchor.anchor.urllib.request.urlopen",
            side_effect=urllib.error.HTTPError(
                url="http://localhost:8000/api/v1/tags?account_id=account-uuid",
                code=500,
                msg="Internal Server Error",
                hdrs=None,
                fp=io.BytesIO(b"server error"),
            ),
        ):
            with pytest.raises(urllib.error.HTTPError):
                discover_tag_ids("http://localhost:8000", "account-uuid")
