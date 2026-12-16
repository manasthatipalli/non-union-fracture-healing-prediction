from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.models import User
from django.db import transaction
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import RegisterForm
from .models import Profile


@transaction.atomic
def register_view(request):
    if request.method == "POST":
        form = RegisterForm(request.POST, request.FILES)

        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False
            user.save()

            profile, created = Profile.objects.get_or_create(user=user)
            profile.bio = form.cleaned_data.get("bio", "")

            if request.FILES.get("photo"):
                profile.photo = request.FILES["photo"]

            profile.save()

            return render(request, "accounts/waiting_approval.html")

    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user:
            login(request, user)
            destination = request.GET.get("next", "")
            if destination.startswith("/") and url_has_allowed_host_and_scheme(
                destination, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(destination)
            if user.is_superuser or user.is_staff:
                return redirect("/admin/")
            return redirect("predict")

        inactive = User.objects.filter(username=username, is_active=False).first()
        if inactive and password and inactive.check_password(password):
            messages.error(request, "Your account is inactive. New accounts need admin approval.")
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, "accounts/login.html")


@login_required
def logout_view(request):
    logout(request)
    return redirect("login")
