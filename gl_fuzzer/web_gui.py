"""Backwards-compatibility shim for gl_fuzzer.web."""

from gl_fuzzer.web.server import GLWebRequestHandler, HTML_TEMPLATE, ThreadedTCPServer, start_web_gui, state
from gl_fuzzer.web.state import GLAppState

__all__ = ["GLAppState", "GLWebRequestHandler", "HTML_TEMPLATE", "ThreadedTCPServer", "start_web_gui", "state"]
