"""Tests for mozo.tag.provision."""

import io
import sys
import tempfile
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mozo.tag.provision import main, _post_json


class TestPostJson:
    """Tests for the internal _post_json helper."""

    def _patch_urlopen(self, payload: bytes):
        """Return a context-manager-aware mock for urllib.request.urlopen."""
        fake_response = MagicMock()
        fake_response.read.return_value = payload
        mock_cm = MagicMock()
        mock_cm.__enter__.return_value = fake_response
        mock_cm.__exit__.return_value = False
        return patch("mozo.tag.provision.urllib.request.urlopen", return_value=mock_cm)

    def test_success(self):
        with self._patch_urlopen(b'{"id": "tag-uuid", "hardware_id": 42}'):
            result = _post_json("http://localhost:8000/api/v1/tags", {"account_id": "abc"})

        assert result == {"id": "tag-uuid", "hardware_id": 42}

    def test_http_error_4xx(self):
        with patch(
            "mozo.tag.provision.urllib.request.urlopen",
            side_effect=urllib.error.HTTPError(
                url="http://localhost:8000/api/v1/tags",
                code=422,
                msg="Unprocessable Entity",
                hdrs=None,
                fp=io.BytesIO(b'{"detail": "invalid account_id"}'),
            ),
        ):
            with pytest.raises(urllib.error.HTTPError):
                _post_json("http://localhost:8000/api/v1/tags", {"account_id": "bad"})

    def test_http_error_5xx(self):
        with patch(
            "mozo.tag.provision.urllib.request.urlopen",
            side_effect=urllib.error.HTTPError(
                url="http://localhost:8000/api/v1/tags",
                code=503,
                msg="Service Unavailable",
                hdrs=None,
                fp=io.BytesIO(b"backpressure"),
            ),
        ):
            with pytest.raises(urllib.error.HTTPError):
                _post_json("http://localhost:8000/api/v1/tags", {"account_id": "abc"})

    def test_url_error_unreachable(self):
        with patch(
            "mozo.tag.provision.urllib.request.urlopen",
            side_effect=urllib.error.URLError("Name or service not known"),
        ):
            with pytest.raises(urllib.error.URLError):
                _post_json("http://localhost:8000/api/v1/tags", {"account_id": "abc"})


class TestMain:
    """End-to-end tests for the provision CLI."""

    def test_missing_template_placeholder(self, tmp_path: Path):
        template = tmp_path / "bad_template.ino"
        template.write_text("#define HALO_TAG_ID 999 // no placeholder here")

        args = [
            "provision.py",
            "--account-id",
            "abc-123",
            "--template",
            str(template),
        ]

        with patch.object(sys, "argv", args):
            rc = main()

        assert rc == 1

    def test_template_substitution_success(self, tmp_path: Path):
        template = tmp_path / "sketch_tag.ino"
        template.write_text("#define HALO_TAG_ID {{HALO_TAG_ID}}")

        fake_response = MagicMock()
        fake_response.read.return_value = (
            b'{"id": "tag-uuid", "hardware_id": 42, "label": "test-tag"}'
        )
        mock_cm = MagicMock()
        mock_cm.__enter__.return_value = fake_response
        mock_cm.__exit__.return_value = False

        out_dir = tmp_path / "out"
        args = [
            "provision.py",
            "--account-id",
            "abc-123",
            "--template",
            str(template),
            "--output-dir",
            str(out_dir),
        ]

        with patch.object(sys, "argv", args):
            with patch(
                "mozo.tag.provision.urllib.request.urlopen", return_value=mock_cm
            ):
                rc = main()

        assert rc == 0
        rendered = (out_dir / "sketch_tag.ino").read_text()
        assert "#define HALO_TAG_ID 42" in rendered
        assert "{{HALO_TAG_ID}}" not in rendered

    def test_backend_4xx_returns_one(self, tmp_path: Path):
        template = tmp_path / "sketch_tag.ino"
        template.write_text("#define HALO_TAG_ID {{HALO_TAG_ID}}")

        args = [
            "provision.py",
            "--account-id",
            "bad-id",
            "--template",
            str(template),
        ]

        with patch.object(sys, "argv", args):
            with patch(
                "mozo.tag.provision.urllib.request.urlopen",
                side_effect=urllib.error.HTTPError(
                    url="http://localhost:8000/api/v1/tags",
                    code=422,
                    msg="Unprocessable Entity",
                    hdrs=None,
                    fp=io.BytesIO(b'{"detail": "invalid"}'),
                ),
            ):
                rc = main()

        assert rc == 1

    def test_backend_5xx_returns_one(self, tmp_path: Path):
        template = tmp_path / "sketch_tag.ino"
        template.write_text("#define HALO_TAG_ID {{HALO_TAG_ID}}")

        args = [
            "provision.py",
            "--account-id",
            "abc-123",
            "--template",
            str(template),
        ]

        with patch.object(sys, "argv", args):
            with patch(
                "mozo.tag.provision.urllib.request.urlopen",
                side_effect=urllib.error.HTTPError(
                    url="http://localhost:8000/api/v1/tags",
                    code=500,
                    msg="Internal Server Error",
                    hdrs=None,
                    fp=io.BytesIO(b"boom"),
                ),
            ):
                rc = main()

        assert rc == 1

    def test_unreachable_backend_returns_one(self, tmp_path: Path):
        template = tmp_path / "sketch_tag.ino"
        template.write_text("#define HALO_TAG_ID {{HALO_TAG_ID}}")

        args = [
            "provision.py",
            "--account-id",
            "abc-123",
            "--template",
            str(template),
        ]

        with patch.object(sys, "argv", args):
            with patch(
                "mozo.tag.provision.urllib.request.urlopen",
                side_effect=urllib.error.URLError("Connection refused"),
            ):
                rc = main()

        assert rc == 1
