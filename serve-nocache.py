"""Local no-cache dev server for the kk7trackmap web tool.

Serves the `web/` folder on http://localhost:8000 with headers that prevent
the browser from reusing stale index.html / app.js / style.css.
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()


if __name__ == "__main__":
    handler = partial(NoCacheHandler, directory="web")
    with ThreadingHTTPServer(("127.0.0.1", 8000), handler) as httpd:
        print("Serving web/ at http://localhost:8000 (no-cache)", flush=True)
        httpd.serve_forever()
