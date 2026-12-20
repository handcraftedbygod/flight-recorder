"""Flight recorder: observe a command with strace and replay the session."""

from flightrec.models import Session
from flightrec.record import record_command
from flightrec.session import load_session, save_session

__all__ = ["Session", "load_session", "record_command", "save_session"]
__version__ = "0.1.0"
