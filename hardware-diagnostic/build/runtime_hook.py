"""
PyInstaller runtime hook — executed before main.py in the frozen bundle.

Fixes:
  1. multiprocessing freeze_support (required on Windows for spawn-mode)
  2. asyncio event loop policy (required for uvicorn on Windows Python 3.8+)
  3. SSL cert bundle path (requests / httpx need this)
"""
import sys
import os


def _fix_multiprocessing():
    import multiprocessing
    multiprocessing.freeze_support()


def _fix_asyncio_windows():
    if sys.platform == "win32":
        import asyncio
        # Uvicorn on Windows needs this; ProactorEventLoop does not support
        # all the operations uvicorn needs.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def _fix_ssl():
    # certifi ships its own CA bundle; point requests/httpx to it.
    try:
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
    except ImportError:
        pass


_fix_multiprocessing()
_fix_asyncio_windows()
_fix_ssl()
