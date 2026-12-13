import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing

from app import create_app


class CafeDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "cafes.db")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.database_path,
                "SECRET_KEY": "test-only-secret",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _csrf_token(self, response):
        match = re.search(
            rb'name="_csrf_token" value="([^"]+)"',
            response.data,
        )
        self.assertIsNotNone(match)
        return match.group(1).decode("ascii")

    def _cafe_form(self, csrf_token, **overrides):
        form = {
            "_csrf_token": csrf_token,
            "name": "The Quiet Corner",
            "map_url": "https://maps.example.test/quiet-corner",
            "img_url": "",
            "location": "Hackney",
            "has_wifi": "on",
            "has_sockets": "on",
            "seats": "10-20",
            "coffee_price": "£2.90",
        }
        form.update(overrides)
        return form

    def test_directory_lists_seeded_cafes_and_amenities(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"21", response.data)
        self.assertIn(b"Science Gallery London", response.data)
        self.assertIn(b"Wi-Fi", response.data)
        self.assertIn(b"London Bridge", response.data)

    def test_add_persists_to_runtime_database(self):
        token = self._csrf_token(self.client.get("/cafes/new"))
        response = self.client.post(
            "/cafes/new",
            data=self._cafe_form(token),
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"The Quiet Corner", response.data)

        restarted_app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.database_path,
                "SECRET_KEY": "test-only-secret",
            }
        )
        with restarted_app.test_client() as restarted_client:
            self.assertIn(
                b"The Quiet Corner",
                restarted_client.get("/").data,
            )

    def test_invalid_map_url_is_rejected(self):
        token = self._csrf_token(self.client.get("/cafes/new"))
        response = self.client.post(
            "/cafes/new",
            data=self._cafe_form(token, map_url="javascript:alert(1)"),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Enter a valid http or https URL", response.data)
        self.assertNotIn(b"The Quiet Corner", self.client.get("/").data)

    def test_delete_requires_confirmation_page_and_valid_csrf(self):
        confirmation = self.client.get("/cafes/1/delete")
        self.assertEqual(confirmation.status_code, 200)
        self.assertIn(b"Remove this cafe?", confirmation.data)
        self.assertIn(b"Science Gallery London", self.client.get("/").data)

        rejected = self.client.post("/cafes/1/delete")
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(b"Science Gallery London", self.client.get("/").data)

        token = self._csrf_token(confirmation)
        deleted = self.client.post(
            "/cafes/1/delete",
            data={"_csrf_token": token},
            follow_redirects=True,
        )
        self.assertEqual(deleted.status_code, 200)
        with closing(sqlite3.connect(self.database_path)) as database:
            remaining = database.execute(
                "SELECT COUNT(*) FROM cafe WHERE id = 1"
            ).fetchone()[0]
        self.assertEqual(remaining, 0)
        self.assertIn(b"has been removed", deleted.data)


if __name__ == "__main__":
    unittest.main()
