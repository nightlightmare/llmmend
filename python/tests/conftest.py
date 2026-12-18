import os
import sys

from hypothesis import settings

settings.register_profile("default", deadline=None)
# CI failures must reproduce: the same examples on every run.
settings.register_profile("ci", deadline=None, derandomize=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))

# t-strings are a syntax error before 3.14: the module that writes them is not even imported.
collect_ignore = [] if sys.version_info >= (3, 14) else ["tstrings.py"]
