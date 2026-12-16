from pathlib import Path
import math

import cv2
import numpy as np
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.views.decorators.cache import never_cache
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from accounts.models import Profile

from .models import Prediction
from .xray import InvalidXray, screen_upload

MODEL_PATH = Path(settings.BASE_DIR) / "model" / "bone_fracture_resnet50_model.keras"
IMG_SIZE = 224

model = None


def get_model():
    global model

    if model is None:
        from tensorflow.keras.models import load_model
        model = load_model(MODEL_PATH, compile=False)

    return model


def preprocess(image):
    from tensorflow.keras.applications.resnet50 import preprocess_input
    return preprocess_input(image)


@login_required
def dashboard_view(request):
    return render(request, "dashboard/dashboard.html")


@login_required
def predict_view(request, pk=None):
    result = None
    confidence_score = None
    error = None

    if pk is not None:
        saved = get_object_or_404(Prediction, user=request.user, pk=pk)
        result = saved.predicted_class
        confidence_score = saved.confidence
    elif request.method == "POST":
        uploaded_file = request.FILES.get("image")

        try:
            image = screen_upload(uploaded_file)
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            image = cv2.resize(image, (IMG_SIZE, IMG_SIZE))
            image = preprocess(image.astype(np.float32))
            image = np.expand_dims(image, axis=0)

            prediction = get_model().predict(image, verbose=0)
            score = float(prediction[0][0])
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError("Invalid model output")

            predicted_class = "Fractured" if score < 0.5 else "Not Fractured"
            confidence_score = round(max(score, 1 - score) * 100, 2)
            uploaded_file.seek(0)
            saved = Prediction.objects.create(
                user=request.user,
                input_file=uploaded_file,
                predicted_class=predicted_class,
                confidence=confidence_score
            )
            return redirect("prediction_result", pk=saved.pk)
        except InvalidXray as exc:
            error = str(exc)
        except Exception:
            error = "Prediction failed. Please try again or contact the administrator."

    return render(
        request,
        "dashboard/predict.html",
        {
            "result": result,
            "confidence": confidence_score,
            "error": error,
        },
    )


@login_required
def history_view(request):
    qs = Prediction.objects.filter(user=request.user)

    class_counts = qs.values("predicted_class").annotate(
        count=Count("id")
    )

    labels = [item["predicted_class"] for item in class_counts]
    data = [item["count"] for item in class_counts]

    return render(
        request,
        "dashboard/history.html",
        {
            "labels": labels,
            "data": data,
        },
    )


@login_required
def profile_page(request):
    profile = Profile.objects.filter(user=request.user).first()

    return render(
        request,
        "dashboard/profile.html",
        {
            "profile": profile,
        },
    )


@login_required
def my_predictions(request):
    predictions = Prediction.objects.filter(user=request.user).order_by("-created_at", "-id")

    return render(
        request,
        "dashboard/my_predictions.html",
        {
            "predictions": predictions,
        },
    )

@login_required
@never_cache
def prediction_file(request, pk):
    prediction = get_object_or_404(Prediction, pk=pk, user=request.user)
    if prediction.input_file:
        try:
            return redirect(prediction.input_file.url)
        except Exception:
            pass
    messages.error(request, "This file is currently unavailable. Please try again later.")
    return redirect("my_predictions")
