import logging

def get_logger(level: str) -> logging.Logger:
    # Configure the ROOT logger so that every module-level logger in this
    # app (logging.getLogger(__name__), e.g. "app.ml.audio_service") is
    # actually visible on the console via propagation. A previous version
    # of this function only configured a separately-named "emotion_backend"
    # logger, which no module in the app actually logs through — INFO-level
    # messages everywhere were silently dropped as a result.
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return root_logger

