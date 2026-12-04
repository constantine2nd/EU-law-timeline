"""What the tests share: the tools on the import path, and a way to read what a function printed as a fault."""
import contextlib
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


@contextlib.contextmanager
def faults():
    """The lines a function prints to standard error, as a list that is filled when the block ends."""
    lines, stream = [], io.StringIO()
    with contextlib.redirect_stderr(stream):
        yield lines
    lines.extend(stream.getvalue().splitlines())
