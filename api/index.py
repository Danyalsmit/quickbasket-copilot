"""Vercel Python entrypoint for the QuickBasket backend."""

from copilot.api import create_app


app = create_app(log_path="/tmp/copilot.jsonl")
