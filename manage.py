#!/usr/bin/env python
import os
import sys


def main():
    if sys.argv[1:2] == ["test"]:
        # Set, not a default: a window prepared for Celery (README.md) names the dev settings,
        # and tests must never use the development cache. --settings still wins.
        os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
