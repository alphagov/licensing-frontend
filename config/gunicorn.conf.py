import os

port = os.environ.get("CITIZEN_FRONTEND_PORT", "8000")
loglevel = "info"
bind = f"0.0.0.0:{port}"
workers = os.environ.get("CITIZEN_FRONTEND_WORKERS", "2")
# worker_class = os.environ.get("WORKER_CLASS", "gevent")
