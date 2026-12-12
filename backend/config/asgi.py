import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
# ASGI is the async-capable entry point used by modern servers and tooling.
application = get_asgi_application()

