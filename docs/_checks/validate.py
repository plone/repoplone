"""Validate a ``repository.toml`` example against the specification 2 schema.

The examples on a page describe repositories that do not exist, so the full
settings loader cannot read them: it needs the package files. The schema that
repoplone ships still checks every key, type, and required table.

Usage: ``python docs/_checks/validate.py FILE``. Prints ``valid``, or one line
per problem, and exits with 1 when the file is not valid.
"""

from pathlib import Path
from repoplone import schemas

import jsonschema
import sys
import tomllib


def main() -> int:
    """Validate the file named on the command line.

    :returns: The exit code.
    """
    data = tomllib.loads(Path(sys.argv[1]).read_text())
    schema = schemas.load_for_spec(2)
    validator = jsonschema.validators.validator_for(schema)(schema)
    errors = sorted(validator.iter_errors(data), key=lambda error: error.json_path)
    for error in errors:
        print(f"{error.json_path}: {error.message}")
    if not errors:
        print("valid")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
