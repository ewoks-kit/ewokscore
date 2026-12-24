"""Files with the certificates that package managers trust."""

from pathlib import Path

from .._commands import interpreter

# The `requests` package decides, for example it uses REQUESTS_CA_BUNDLE
_REQUESTS_CODE = """
import sys, requests
session = requests.Session()
session.verify = {'True': True, 'False': False}.get(sys.argv[1], sys.argv[1])
settings = session.merge_environment_settings('https://pypi.org', {}, None, None, None)
verify = settings['verify']
print(requests.certs.where() if verify is True else verify)
"""


def requests_file(python: str, ssl_verify: str = "True") -> Path:
    """File that the `requests` package of this python uses.

    :param ssl_verify: "True", "False" or a path.
    :raises RuntimeError: the certificates are not in a file
    """
    path = Path(interpreter.run_code(python, _REQUESTS_CODE, ssl_verify))
    if not path.is_file():
        raise RuntimeError(f"'{path}' is not a file")
    return path
