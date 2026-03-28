import logging
import datetime
from pathlib import Path


def setup_logger() -> logging.Logger:
    logger = logging.getLogger("NexusCore")
    logger.setLevel(logging.INFO)

    # Guard de idempotência: só configura handlers uma vez.
    # Múltiplas chamadas a setup_logger() retornam o mesmo logger sem duplicar handlers.
    if not logger.handlers:
        log_dir = Path(__file__).parent / "logs"
        log_dir.mkdir(exist_ok=True)

        today_str = datetime.datetime.now().strftime("%Y-%m-%d")
        log_file = log_dir / f"nexus_runtime_{today_str}.log"

        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

        fh = logging.FileHandler(log_file, encoding='utf-8')
        fh.setFormatter(formatter)

        ch = logging.StreamHandler()
        ch.setFormatter(formatter)

        logger.addHandler(fh)
        logger.addHandler(ch)

    return logger
