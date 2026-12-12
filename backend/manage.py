#!/usr/bin/env python
import os
import sys


def main() -> None:
    # Django uses this setting to locate the project configuration before any
    # management command (runserver, migrate, test, and so on) is executed.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()

