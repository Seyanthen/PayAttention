import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
# WSGI is the synchronous entry point used by traditional Python web servers.
application = get_wsgi_application()

