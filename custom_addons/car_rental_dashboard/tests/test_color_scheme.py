from odoo.modules.module import get_manifest
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestColorScheme(TransactionCase):

    def test_community_serves_light_only(self):
        # This build never serves web.assets_web_dark, so a dark stylesheet
        # would be dead code. Pinning the fact keeps the dashboard from
        # re-introducing a dark palette that can never apply.
        self.assertEqual(self.env["ir.http"].color_scheme(), "light")

    def test_manifest_has_no_dark_bundle(self):
        assets = get_manifest("car_rental_dashboard")["assets"]
        self.assertNotIn("web.assets_web_dark", assets)
        self.assertIn("web.assets_backend", assets)

    def test_dashboard_assets_are_registered(self):
        backend = get_manifest("car_rental_dashboard")["assets"]["web.assets_backend"]
        joined = " ".join(backend)
        self.assertIn("car_rental_dashboard.js", joined)
        self.assertIn("car_rental_dashboard.xml", joined)
        self.assertIn("car_rental_dashboard.scss", joined)
