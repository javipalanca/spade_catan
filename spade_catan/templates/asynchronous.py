import asyncio

from spade_catan import HeuristicStrategy, PlayerAgent


class Template(PlayerAgent):
    """Waits for something before it decides, without stopping the others."""

    def __init__(self, jid, password, referee, **kwargs):
        super().__init__(jid, password, referee, HeuristicStrategy(), **kwargs)

    async def decide(self, view, actions, can_trade):
        await asyncio.sleep(0.001)  # ask your planner, your service...
        self.strategy.note("reasoning", f"I have {sum(view.hand)} cards")
        return await super().decide(view, actions, can_trade)
