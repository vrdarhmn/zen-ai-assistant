"""Which speaker and microphone Windows is using right now, so Zen can follow a headset being
plugged in or out instead of staying on the device it found at start-up."""
import threading

_local = threading.local()


def _ready():
    if not getattr(_local, "com", False):   # COM must be set up once in every thread that asks
        try:
            import comtypes
            comtypes.CoInitialize()
        except Exception:
            pass
        _local.com = True


def speaker_id():
    """Windows' default speaker right now (an id string), or None if it can't be read."""
    try:
        _ready()
        from pycaw.pycaw import AudioUtilities
        return AudioUtilities.GetSpeakers().id
    except Exception:
        return None


def microphone_id():
    """Windows' default microphone right now (an id string), or None if it can't be read."""
    try:
        _ready()
        from pycaw.pycaw import AudioUtilities
        return AudioUtilities.GetMicrophone().GetId()
    except Exception:
        return None


def names():
    """(speaker name, microphone name), for messages. Either may be ''."""
    try:
        _ready()
        from pycaw.pycaw import AudioUtilities
        speaker = AudioUtilities.GetSpeakers().FriendlyName or ""
        mic_id = microphone_id()
        mic = next((d.FriendlyName for d in AudioUtilities.GetAllDevices() if d.id == mic_id), "") if mic_id else ""
        return speaker, mic or ""
    except Exception:
        return "", ""
