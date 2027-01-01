import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s.%(msecs)03d[%(levelname)-.1s]%(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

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
