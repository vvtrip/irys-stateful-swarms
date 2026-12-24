"""Vercel entry point for the hosted review endpoint."""
from demo.factguard.__main__ import Handler


class handler(Handler):
    review_path = "/api/review"

    def do_GET(self):
        self.send_error(405)
