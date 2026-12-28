"""Each module here is imported by views that load in different orders, so each must load first."""

import pkgutil
import subprocess
import sys

import pytest

from lemonaid import remote_groves


@pytest.mark.parametrize("name", [m.name for m in pkgutil.iter_modules(remote_groves.__path__)])
def test_a_module_loads_in_a_fresh_interpreter(name):
    subprocess.run([sys.executable, "-c", f"import lemonaid.remote_groves.{name}"], check=True)
