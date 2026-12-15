import os

from hypothesis import settings

settings.register_profile("default", deadline=None)
# CI failures must reproduce: the same examples on every run.
settings.register_profile("ci", deadline=None, derandomize=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
