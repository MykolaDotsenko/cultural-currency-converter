from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import reverse
from PIL import Image


class PwaSurfaceTests(SimpleTestCase):
    def test_manifest_is_public_stable_and_installable(self) -> None:
        response = self.client.get(reverse("web_app_manifest"))

        assert response.status_code == 200
        assert response["Content-Type"].startswith("application/manifest+json")
        assert response["Cache-Control"] == "public, max-age=3600"

        payload = json.loads(response.content)
        assert payload["id"] == "/"
        assert payload["start_url"] == "/"
        assert payload["scope"] == "/"
        assert payload["display"] == "standalone"
        assert payload["theme_color"] == "#f5f2eb"
        assert [icon["sizes"] for icon in payload["icons"]] == ["192x192", "512x512"]
        assert payload["icons"][1]["purpose"] == "any maskable"
        assert {shortcut["url"] for shortcut in payload["shortcuts"]} == {"/", "/explore/"}
        assert "saved" not in response.content.decode("utf-8").lower()

    def test_service_worker_is_root_scoped_and_never_caches_navigation_html(self) -> None:
        response = self.client.get(reverse("service_worker"))

        assert response.status_code == 200
        assert response["Content-Type"].startswith("text/javascript")
        assert response["Service-Worker-Allowed"] == "/"
        assert response["Cache-Control"] == "no-cache"

        source = response.content.decode("utf-8")
        assert 'request.mode === "navigate"' in source
        assert "fetch(request).catch(() => offlineNavigationResponse(url))" in source
        assert "cache.put(request, response.clone())" in source
        assert "isPublicStaticPath(url)" in source
        assert 'const PRIVATE_TRIP_CACHE = "cultural-currency-private-trip-v1"' in source
        assert "privateCache.match(snapshotUrl)" in source
        assert "privateCache.put" not in source
        # The worker reads the pocket guides; only the page that asked for one writes it.
        assert source.count("POCKET_CACHE") == 2
        assert source.count("cache.put(") == 1
        assert "/accounts/" not in source
        assert "/admin/" not in source

    def test_another_build_gives_the_saved_copy_another_name(self) -> None:
        def cache_name() -> str:
            source = self.client.get(reverse("service_worker")).content.decode("utf-8")
            return source.split('const CACHE_VERSION = "')[1].split('"')[0]

        with TemporaryDirectory() as folder:
            manifest = Path(folder) / "manifest.json"
            with self.settings(VITE_MANIFEST_PATH=manifest):
                manifest.write_text('{"app.ts": {"file": "assets/app-one.js"}}')
                first = cache_name()
                assert first == cache_name()
                manifest.write_text('{"app.ts": {"file": "assets/app-two.js"}}')
                assert first != cache_name()

    def test_offline_shell_is_generic_and_only_lists_explicit_device_snapshots(self) -> None:
        response = self.client.get(reverse("offline_shell"))

        assert response.status_code == 200
        assert response["Cache-Control"] == "public, max-age=300"
        assert response["X-Robots-Tag"] == "noindex, nofollow"
        policy = response["Content-Security-Policy"]
        assert "default-src 'none'" in policy
        assert "script-src 'self'" in policy
        assert "style-src 'unsafe-inline'" in policy
        assert "connect-src 'none'" in policy

        html = response.content.decode("utf-8")
        normalized = " ".join(html.split())
        assert "You\u2019re offline." in normalized
        assert "Your account pages are never stored on this device." in normalized
        assert "Trips saved on this device" in normalized
        assert 'src="/static/pwa/offline-shell.js"' in html
        assert 'rel="stylesheet"' not in html.lower()

    def test_pwa_icons_are_real_pngs_with_required_dimensions(self) -> None:
        for size in (192, 512):
            path = Path(settings.BASE_DIR) / "static" / "pwa" / f"icon-{size}.png"
            assert path.is_file()
            with Image.open(path) as image:
                assert image.format == "PNG"
                assert image.size == (size, size)

    def test_favicon_answers_at_the_conventional_address(self) -> None:
        response = self.client.get("/favicon.ico")

        assert response.status_code == 200
        assert response["Content-Type"] == "image/png"
        assert response.content.startswith(b"\x89PNG")
