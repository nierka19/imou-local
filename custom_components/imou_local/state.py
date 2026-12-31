"""Pure event interpretation; no Home Assistant dependency."""
from .const import EVENT_CODES, CHANNELS


class DetectionState:
    def __init__(self):
        self.connected = False
        self.states = {(kind, lens): None for kind in EVENT_CODES.values()
                       for lens in CHANNELS.values()}

    def reset(self, connected):
        self.connected = connected
        for key in self.states:
            self.states[key] = None

    def event(self, event):
        if event.get("Code") != "Intelligent":
            return False
        data = event.get("Data")
        if not isinstance(data, dict):
            return False
        kind = EVENT_CODES.get(str(data.get("event")))
        index = event.get("Index")
        lens = CHANNELS.get(index) if type(index) is int else None
        action = event.get("Action")
        if kind is None or lens is None or action not in ("Start", "Stop"):
            return False
        key = (kind, lens)
        value = action == "Start"
        changed = self.states[key] is not value
        self.states[key] = value
        return changed

    def get(self, kind, lens):
        if lens != "all":
            return self.states[(kind, lens)]
        values = [self.states[(kind, channel)] for channel in CHANNELS.values()]
        if True in values:
            return True
        if all(v is False for v in values):
            return False
        return None
