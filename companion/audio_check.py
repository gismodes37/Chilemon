"""companion/audio_check.py -- prove audio I/O opens before an install finishes.

Reuses ``AudioEngine`` so the check exercises the exact stream-open path used
at call time, including the native-rate fallback for host APIs (WASAPI/MME)
that reject 8000 Hz. The installer runs this before registering autostart, so
a clean install either proves RX playback works or fails with the device name
instead of reporting "Companion ready" on a machine that can never be heard.

Exit code 0 means an output stream opened (RX can play). Exit code 1 means no
output stream could be opened. A missing input only warns: TX may be silent,
but the install is still usable.
"""

from __future__ import annotations

import logging
import sys

from companion.audio import AudioEngine

logger = logging.getLogger("companion.audio_check")


def check_audio() -> int:
    """Open input and output once and report the devices actually chosen."""
    engine = AudioEngine()
    engine.start()
    try:
        output_ok = engine._output_stream is not None
        input_ok = engine._input_stream is not None
        input_desc = engine._describe_device(engine._input_device_id)
        output_desc = engine._describe_device(engine._output_device_id)
        output_rate = engine._output_rate
    finally:
        engine.stop()

    if input_ok:
        logger.info("Audio check input OK: %s", input_desc)
    else:
        logger.warning(
            "Audio check: no input (microphone) stream — TX will be silent"
        )

    if output_ok:
        logger.info("Audio check output OK: %s @ %d Hz", output_desc, output_rate)
        return 0

    logger.error(
        "Audio check: no output (speaker) stream could be opened: %s", output_desc
    )
    return 1


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    return check_audio()


if __name__ == "__main__":
    sys.exit(main())
