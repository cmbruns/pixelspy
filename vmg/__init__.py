import logging

from . import log_buffer

# Root at DEBUG so launch debug messages exist at all; the console
# handler stays at INFO to avoid flooding stderr in dev, and the
# buffer keeps every record until the log window drains it.
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s.%(msecs)03d[%(levelname)-.1s]%(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
for _handler in logging.getLogger().handlers:
    _handler.setLevel(logging.INFO)
log_buffer.install()

# Instantiate top level app logger prior to stderr redirection tricks
logger = logging.getLogger(__name__)
logger.info("Loading vmg module")


def __getattr__(name):
    # Lazy: importing vmg (or a light submodule such as
    # vmg.startup_profile) must not drag in the application and its
    # heavy dependencies.  `from vmg import VimageApp` still works,
    # and pays the import cost at that line, where it can be measured.
    if name == "VimageApp":
        from .app import VimageApp
        return VimageApp
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
