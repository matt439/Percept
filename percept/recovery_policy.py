"""Let a deterministic task policy dismiss a notice when its action label is visible."""
from .core import Box


class ResumeNotices:
    """Use the task's ordinary search until a projected, clickable Resume label appears."""

    def __init__(self, policy):
        self.policy = policy
        self.scan_strategy = policy.scan_strategy
        self._resume_action = None

    def remember(self):
        return self.policy.remember()

    def next(self, view):
        for region in view["observed_regions"]:
            if region["pointer_permission"] != "click_and_hover":
                continue
            if "Resume" in (region["observed_text_chunks"] or ()):
                x, y = Box(**region["bounds_css_px"]).centre()
                action = self.policy._action(view, "pointer", operation="click",
                                             perceived_ref=region["ref"], point_css_px=dict(x=x, y=y))
                self._resume_action = action["action_id"]
                return action
        return self.policy.next(view)

    def accept(self, action, receipt):
        if action["action_id"] == self._resume_action:
            self._resume_action = None
            if receipt["status"] == "applied":
                self.policy.begin_stage("pointer")
            return
        self.policy.accept(action, receipt)
