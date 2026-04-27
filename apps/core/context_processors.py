from django.conf import settings


def project_settings(request):
    return {
        "PROJECT_NAME": settings.PROJECT_NAME,
        "PROJECT_TAGLINE": settings.PROJECT_TAGLINE,
    }
