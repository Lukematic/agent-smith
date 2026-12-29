"""``python -m awino``: the CLI without its launcher, which an update may be replacing."""

from awino.cli import app

if __name__ == "__main__":
    app()
