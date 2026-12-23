from spade_catan import Strategy


class Template(Strategy):
    """Builds whatever it can. If not, it ends its turn."""

    WISHES = ("ROLL", "BUILD_CITY", "BUILD_SETTLEMENT", "BUILD_ROAD", "END_TURN")

    def choose_action(self, view, actions):
        # an action is [color, kind, value], as ["RED", "BUILD_ROAD", [8, 9]]
        for kind in self.WISHES:
            options = [action for action in actions if action[1] == kind]
            if options:
                self.note("rule", f"I can {kind.lower()}")  # seen in the page
                return max(options, key=lambda action: self.score(view, action))
        return actions[0]

    def score(self, view, action):
        """Where to build: where the dice give more cards."""
        _, kind, node = action
        if kind == "BUILD_SETTLEMENT":
            return sum(view.production(node).values())
        return 0
