import sys

ERA = 0 if sys.version_info < (3, 12) else 1 if sys.version_info < (3, 14) else 2
