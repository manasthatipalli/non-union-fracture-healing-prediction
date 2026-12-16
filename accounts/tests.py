from secrets import token_urlsafe

from django.contrib.auth.models import User
from django.test import TestCase


class AccountTests(TestCase):
    def setUp(self):
        self.credentials = {"username": "student", "password": token_urlsafe(24)}

    def test_approval_flow(self):
        password = self.credentials["password"]
        response = self.client.post("/register/", {
            "username": "student", "email": "student@example.org",
            "password1": password, "password2": password, "bio": "Student"
        })
        self.assertContains(response, "waiting for admin approval")
        user = User.objects.get(username="student")
        self.assertFalse(user.is_active)
        self.assertEqual(user.profile.bio, "Student")
        self.assertContains(self.client.post("/login/", self.credentials), "inactive")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(self.client.post("/login/", dict(self.credentials, password="wrong")), "Invalid username or password")
        user.is_active = True
        user.save()
        self.assertRedirects(self.client.post("/login/?next=/history/", self.credentials), "/history/")

    def test_profile_recovery_and_navigation(self):
        user = User.objects.create_user(**self.credentials)
        user.profile.delete()
        self.assertRedirects(self.client.get("/predict/"), "/login/?next=/predict/")
        self.assertRedirects(self.client.post("/login/?next=https://example.org", self.credentials), "/predict/")
        for path in ["/", "/profile/", "/dashboard/", "/history/", "/my-predictions/"]:
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertContains(self.client.get("/history/"), "No predictions yet")
        self.assertRedirects(self.client.get("/logout/"), "/login/")

    def test_admin_approval_preserves_password(self):
        user = User.objects.create_user(**self.credentials, is_active=False)
        admin = User.objects.create_superuser("admin", password=token_urlsafe(24))
        self.client.force_login(admin)
        path = f"/admin/auth/user/{user.pk}/change/"
        self.assertContains(self.client.get(path), "password")
        response = self.client.post(path, {
            "username": user.username, "is_active": "on", "date_joined_0": "2026-01-01",
            "date_joined_1": "00:00:00", "_save": "Save"
        })
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(self.credentials["password"]))
