"""Progress lines for the video running on this thread."""
import os
import sys
import threading

_progress_local = threading.local()

def progress(message: str) -> None:
    """Print a progress line for the video currently running on this thread."""
    label = getattr(_progress_local, "label", "")
    if label:
        print(f"{label} {message}", file=sys.stderr)
    else:
        print(message, file=sys.stderr)


def colorize(text: str) -> str:
    """Highlight text on a color terminal. Piped output stays plain."""
    if os.getenv("NO_COLOR") or not sys.stderr.isatty():
        return text
    return f"\033[1;36m{text}\033[0m"


def format_duration(seconds: float) -> str:
    """Format a finished run as hh:mm:ss."""
    whole = max(0, int(seconds))
    hours, remainder = divmod(whole, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"
