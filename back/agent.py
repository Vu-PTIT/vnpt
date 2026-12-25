"""Entry point for Harbor. Keep local lab code out of this module."""
import asyncio
import os

from harbor.agents.base import AgentCapabilities, BaseAgent
from harbor.agents.terminus_2.terminus_2 import Terminus2

if __package__:
    from .harness.budget import SECONDS
    from .harness.gateway import connect
    from .harness.loop import solve
else:
    from harness.budget import SECONDS
    from harness.gateway import connect
    from harness.loop import solve


class TeamAgent(BaseAgent):
    MODEL_CONNECTION = Terminus2.MODEL_CONNECTION
    capabilities = AgentCapabilities(base_url=True)

    @staticmethod
    def name():
        return "vnpt-team"

    def version(self):
        return "1.5.0"

    async def setup(self, environment):
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    async def run(self, instruction, environment, context):
        conn = self.model_connection
        async with connect(conn.resolved_base_url, conn.api_key, retries=0) as client:
            async with asyncio.timeout(SECONDS):
                models = [m.strip() for m in os.environ.get("VNPTAI_MODELS", "").split(",") if m.strip()]
                await solve(client, models or [conn.model_id], environment, instruction,
                            self.logs_dir, context=context)
