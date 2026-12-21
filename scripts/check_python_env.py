"""RC-20: show which Python a Dataproc job runs and whether modules exist (Dataproc docs sample)."""
import getpass
import importlib.util
import sys

print(f'This job is running as "{getpass.getuser()}".')
print(sys.executable, sys.version_info)
for package in sys.argv[1:]:
    try:
        spec = importlib.util.find_spec(package)
    except ModuleNotFoundError:  # a parent package (e.g. google.cloud) is missing
        spec = None
    print(package, "->", "FOUND" if spec else "MISSING")
