"""Execute a notebook top to bottom and save its outputs in place (used by `make notebook`)."""

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

TIMEOUT_S = 600


def main(path: str) -> None:
    notebook_path = Path(path)
    notebook = nbformat.read(notebook_path, as_version=4)
    client = NotebookClient(
        notebook,
        timeout=TIMEOUT_S,
        kernel_name="python3",
        resources={"metadata": {"path": str(notebook_path.parent)}},
    )
    client.execute()
    nbformat.write(notebook, notebook_path)
    print(f"Executed {notebook_path}")


if __name__ == "__main__":
    main(sys.argv[1])
