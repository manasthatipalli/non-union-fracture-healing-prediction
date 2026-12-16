from unittest.mock import patch

import cv2
import numpy as np
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import Prediction


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class HistoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student")
        self.client.force_login(self.user)

    @patch("dashboard.views.preprocess", new=lambda image: image)
    @patch("dashboard.views.get_model")
    def test_refresh_does_not_duplicate_predictions(self, model):
        gray = np.full((400, 300), 18, np.uint8)
        cv2.ellipse(gray, (150, 195), (70, 180), 0, 0, 360, 130, -1)
        image = SimpleUploadedFile("sample.png", cv2.imencode(".png", gray)[1].tobytes())
        model.return_value.predict.return_value = [[0.8]]
        response = self.client.post("/predict/", {"image": image})
        record = Prediction.objects.get()
        self.assertRedirects(response, f"/predict/result/{record.pk}/")
        self.assertContains(self.client.get(response.url), "Not Fractured")
        self.assertContains(self.client.get(response.url), "80.0%")
        self.assertEqual(Prediction.objects.count(), 1)
        model.return_value.predict.assert_called_once()

    def test_files_are_signed_on_request(self):
        item = Prediction.objects.create(user=self.user, input_file="inputs/one.png", predicted_class="Fractured")
        path = f"/my-predictions/{item.pk}/file/"
        with patch.object(item.input_file.storage, "url", side_effect=OSError) as signer:
            self.assertContains(self.client.get("/my-predictions/"), path)
            signer.assert_not_called()
            self.assertContains(self.client.get(path, follow=True), "currently unavailable")
        self.assertRedirects(self.client.get(path), "/media/inputs/one.png", fetch_redirect_response=False)
        self.client.force_login(User.objects.create_user("other"))
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(f"/predict/result/{item.pk}/").status_code, 404)
        self.assertNotContains(self.client.get("/my-predictions/"), path)
