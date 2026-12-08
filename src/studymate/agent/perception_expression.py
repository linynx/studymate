"""Select a toy expression from fresh live perception snapshots."""

EXPRESSION_MAP = {
    "neutral": "blink",
    "happy": "happy",
    "supportive": "supportive",
    "surprised": "surprised",
}

ACTIVITY_MAP = {
    "screen_study": "focus",
    "paper_study": "thinking",
    "pause": "relaxed",
}


class ExpressionSelection:
    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = {}
        self.source = None

    def update(self, face, activity):
        candidates = {"activity": activity, "face": face}
        changed = [
            source for source, expression in candidates.items()
            if expression is not None and expression != self.previous.get(source)
        ]
        if changed and self.source not in changed:
            self.source = changed[0]
        elif not changed and candidates.get(self.source) is None:
            self.source = next(
                (source for source, expression in candidates.items() if expression is not None),
                None,
            )
        self.previous = candidates
        return candidates.get(self.source) or "standby"


def select_expression(state, selection):
    if (
        state.get("online") is not True
        or state.get("source") != "studymate_perception"
        or state.get("source_kind") not in ("camera", "http")
        or state.get("data_origin") not in (None, "real")
    ):
        return None

    activity = state.get("activity")
    if activity != "unknown" and activity not in ("screen_study", "paper_study", "pause"):
        return None

    hint = state.get("robot_expression_hint")
    if activity == "unknown" and hint == "standby":
        return None
    facial_expression = state.get("facial_expression")
    face = None
    if state.get("expression_valid") is True and facial_expression in (
        "neutral", "smile", "brow_furrow", "mouth_open",
    ) and isinstance(hint, str):
        face = EXPRESSION_MAP.get(hint)

    activity = None
    if state.get("decision_ready") is True and state.get("transition_pending") is False:
        activity = ACTIVITY_MAP.get(state["activity"])

    return selection.update(face, activity)
