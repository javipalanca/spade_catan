from spade_catan import HeuristicStrategy, Offer


class Template(HeuristicStrategy):
    """Plays as `heuristic`, but it trades in its own way."""

    def propose_trade(self, view):
        """My turn: one of what I have most of, for one of what I lack."""
        hand = view.hand  # wood, brick, sheep, wheat, ore
        most, least = hand.index(max(hand)), hand.index(min(hand))
        if hand[most] < 3 or hand[least] > 0:
            return None
        self.note("trade", "I have too many of one, and none of another")
        return Offer(give=self.one(most), want=self.one(least))

    def answer_offer(self, view, offer, proposer):
        """Another player offers: I would receive offer.give and pay offer.want."""
        after = [h - w + g for h, w, g in zip(view.hand, offer.want, offer.give)]
        if min(after) < 0:
            return None  # I cannot pay it
        if view.public_points(proposer) >= view.vps_to_win - 2:
            return None  # it is about to win
        return offer if after.count(0) < view.hand.count(0) else None

    @staticmethod
    def one(resource):
        return tuple(int(i == resource) for i in range(5))
