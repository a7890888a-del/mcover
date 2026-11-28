import logging
import os
import sys

logger = logging.getLogger("mcover")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(os.environ.get("MCOVER_LOG_LEVEL", "INFO").upper())
    logger.propagate = False
