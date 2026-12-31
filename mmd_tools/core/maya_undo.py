"""Undo grouping shared by the functions that edit the Maya scene."""

from contextlib import contextmanager
from uuid import uuid4


@contextmanager
def undo_chunk_or_revert(cmds, name):
    """Make the body one Undo step, and undo it if the body raises an Exception.

    Nothing is undone while Undo is off.
    """
    chunk = f"{name} {uuid4().hex}"
    cmds.undoInfo(openChunk=True, chunkName=chunk)
    failed = False
    try:
        yield
    except Exception:
        failed = True
        raise
    finally:
        cmds.undoInfo(closeChunk=True)
        # An empty chunk never enters the queue. Undo would then revert the user's preceding action.
        if failed and cmds.undoInfo(query=True, undoName=True) == chunk:
            cmds.undo()
