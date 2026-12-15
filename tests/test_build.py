import unittest
from unittest.mock import patch

from scripts import build


class ArchiveLicenseTests(unittest.TestCase):
    def test_accepts_reusable_licenses_and_rejects_restricted_ones(self):
        accepted = (
            "https://creativecommons.org/publicdomain/mark/1.0/",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            "https://creativecommons.org/licenses/by/4.0/",
        )
        rejected = (
            "https://creativecommons.org/licenses/by-nc/4.0/",
            "https://creativecommons.org/licenses/by-nd/4.0/",
            "https://creativecommons.org/licenses/by-sa/4.0/",
            "https://example.com/license",
        )
        for license_url in accepted:
            with self.subTest(license_url=license_url):
                self.assertTrue(build.reusable_ia_license(license_url))
        for license_url in rejected:
            with self.subTest(license_url=license_url):
                self.assertFalse(build.reusable_ia_license(license_url))


class ArchiveSearchTests(unittest.TestCase):
    def test_skips_restricted_record_and_uses_matching_cc_by_audio(self):
        search_url = build.IA_SEARCH_API + "?"
        results = {
            "response": {
                "docs": [
                    {"identifier": "restricted"},
                    {"identifier": "reusable"},
                ]
            }
        }

        def fake_json_request(url):
            if url.startswith(search_url):
                return results
            if url.endswith("/restricted"):
                return {
                    "metadata": {
                        "licenseurl": "https://creativecommons.org/licenses/by-nc/4.0/"
                    },
                    "files": [{"name": "Composer - Work.mp3", "size": "1000"}],
                }
            if url.endswith("/reusable"):
                return {
                    "metadata": {
                        "title": "Work",
                        "creator": "Composer",
                        "licenseurl": "https://creativecommons.org/licenses/by/4.0/",
                    },
                    "files": [{"name": "recording.mp3", "size": "1000"}],
                }
            self.fail(f"Unexpected URL: {url}")

        work = {
            "komponist": "Composer",
            "werk": "Work",
            "suche": "Composer Work",
            "treffer": ["composer", "work"],
        }
        with patch.object(build, "json_request", side_effect=fake_json_request):
            info, warning = build.ia_suchen(work)

        self.assertIsNone(warning)
        self.assertEqual(info["datei"], "recording.mp3")
        self.assertEqual(info["autor"], "Composer")
        self.assertIn("/reusable/recording.mp3", info["url"])


class FallbackTests(unittest.TestCase):
    def test_commons_tries_composer_and_work_after_primary_search(self):
        response = {
            "query": {
                "pages": [{
                    "title": "File:Composer Work.mp3",
                    "index": 1,
                    "imageinfo": [{
                        "url": "https://commons.wikimedia.org/audio.mp3",
                        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Composer_Work.mp3",
                        "extmetadata": {},
                    }],
                }]
            }
        }
        work = {
            "komponist": "Composer",
            "werk": "Work",
            "suche": "Original title",
            "treffer": ["composer", "work"],
        }
        with patch.object(build, "api", side_effect=[{"query": {"pages": []}}, response]) as commons:
            info, warning = build.suchen(work)

        self.assertIsNone(warning)
        self.assertEqual(info["datei"], "Composer Work.mp3")
        self.assertIn("Composer Work filetype:audio", commons.call_args_list[1].args[0]["gsrsearch"])

    def test_internet_archive_is_used_when_commons_has_no_match(self):
        archive_info = {"datei": "recording.mp3", "seite": "https://archive.org/details/item"}
        with (
            patch.object(build, "suchen", return_value=(None, "keine Aufnahme gefunden")),
            patch.object(build, "ia_suchen", return_value=(archive_info, None)) as archive_search,
        ):
            info, warning = build.suchen_mit_fallback({"id": "001"})

        self.assertEqual(info, archive_info)
        self.assertEqual(warning, "Internet Archive als Ausweichquelle verwendet")
        archive_search.assert_called_once()

    def test_exact_commons_match_avoids_fallback(self):
        commons_info = {"datei": "Commons.ogg"}
        with (
            patch.object(build, "suchen", return_value=(commons_info, None)),
            patch.object(build, "ia_suchen") as archive_search,
        ):
            info, warning = build.suchen_mit_fallback({"id": "001"})

        self.assertEqual(info, commons_info)
        self.assertIsNone(warning)
        archive_search.assert_not_called()


if __name__ == "__main__":
    unittest.main()
