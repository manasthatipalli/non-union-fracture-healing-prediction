from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, SimpleTestCase

from .views import predict_view


class UploadScreenTests(SimpleTestCase):
    def submit(self, data):
        fields = {} if data is None else {"image": SimpleUploadedFile("test.png", data)}
        request = RequestFactory().post("/predict/", fields)
        request.user = SimpleNamespace(is_authenticated=True)
        return predict_view(request)

    @patch("dashboard.views.Prediction.objects.create")
    @patch("dashboard.views.get_model")
    def test_rejections_do_not_predict_or_save(self, model, save):
        card = np.full((400, 280, 3), 255, np.uint8)
        card[100:250] = (35, 190, 220)
        cv2.putText(card, "ID CARD", (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
        noise = np.random.default_rng(1).integers(0, 256, (300, 300), dtype=np.uint8)
        for data in [None, b"bad", b"x" * 4194305] + [
            cv2.imencode(".png", a)[1].tobytes() for a in (
                card, cv2.cvtColor(card, cv2.COLOR_BGR2GRAY), noise,
                np.full((256, 256), 100, np.uint8), np.zeros((50, 50), np.uint8)
            )
        ]:
            response = self.submit(data)
            self.assertContains(response, 'role="alert"')
            self.assertNotContains(response, "Model prediction:")
            self.assertNotContains(response, "Model score:")
        model.assert_not_called()
        save.assert_not_called()

    @patch("dashboard.views.Prediction.objects.create")
    @patch("dashboard.views.get_model")
    @patch("dashboard.views.preprocess", new=lambda image: image)
    def test_screened_images_follow_existing_model_mapping(self, model, save):
        gray = np.full((400, 300), 18, np.uint8)
        cv2.ellipse(gray, (150, 195), (70, 180), 0, 0, 360, 130, -1)
        cv2.ellipse(gray, (150, 195), (50, 160), 0, 0, 360, 205, -1)
        save.return_value.pk = 1
        for score, label, suffix in [(0.2, "Fractured", ".jpg"), (0.8, "Not Fractured", ".png")]:
            model.return_value.predict.return_value = [[score]]
            response = self.submit(cv2.imencode(suffix, gray)[1].tobytes())
            self.assertEqual(response.status_code, 302)
            self.assertEqual(save.call_args.kwargs["predicted_class"], label)
            self.assertEqual(save.call_args.kwargs["confidence"], 80)
        self.assertEqual(save.call_count, 2)
