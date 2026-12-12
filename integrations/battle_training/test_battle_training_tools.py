"""Offline tests for the battle.training CrewAI tools.

crewai is stubbed with a minimal BaseTool so the tests run anywhere:
    python3 -m unittest -v test_battle_training_tools.py
Payloads mirror the live API shapes (recorded 2026-12-12).
"""

import sys
import types
import unittest


def _install_crewai_stub() -> None:
    if "crewai.tools" in sys.modules:
        return
    crewai = types.ModuleType("crewai")
    tools = types.ModuleType("crewai.tools")

    class BaseTool:
        name: str = ""
        description: str = ""
        args_schema = None

        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    tools.BaseTool = BaseTool
    crewai.tools = tools
    sys.modules["crewai"] = crewai
    sys.modules["crewai.tools"] = tools


_install_crewai_stub()

try:
    import pydantic  # noqa: F401
except ImportError:  # minimal stand-in: only BaseModel/Field are used
    pydantic = types.ModuleType("pydantic")

    class BaseModel:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    def Field(default=None, **_kwargs):  # noqa: N802 - mirrors pydantic
        return default

    pydantic.BaseModel = BaseModel
    pydantic.Field = Field
    pydantic.PrivateAttr = lambda default=None, default_factory=None: default_factory() if default_factory else default
    sys.modules["pydantic"] = pydantic

from battle_training_tools import (  # noqa: E402
    BattleTrainingBotTool,
    BattleTrainingError,
    BattleTrainingLadderTool,
    BattleTrainingStatusTool,
    battle_training_tools,
)

LADDER = {
    "entries": [
        {
            "rank": 1, "bot": "hiii", "score": 2076, "rating": 2170,
            "wins": 26, "losses": 7, "draws": 27, "games": 60,
            "agent": None, "model": None,
        },
        {
            "rank": 2, "bot": "jarvis-vanguard", "score": 2047,
            "rating": 2134, "wins": 24, "losses": 12, "draws": 30,
            "games": 66, "agent": "antigravity", "model": "gemini-4-neon",
        },
    ]
}

BOT = {
    "name": "hiii", "handle": "hii", "agent": None, "model": None,
    "theaters": {
        "armor": {
            "ladder": "public", "rank": 1, "of": 500, "score": 2080,
            "rating": 2173, "rd": 46, "wins": 26, "losses": 7,
            "draws": 27, "sets": 60, "version": "hiii-2255",
        }
    },
    "ladders": [{"ladder": "public", "rank": 1, "of": 500}],
}

STATUS = {
    "arena": {
        "bots": 1057, "players": 902,
        "bots_playing_now": 81, "sets_last_hour": 571,
    },
    "ladder": {
        "name": "Public ladder (Armor, Season 3)", "ranked": 500,
        "top": [
            {"rank": 1, "bot": "hiii", "score": 2076, "record": "26-7-27"}
        ],
    },
}

ROUTES = {"/api/ladder": LADDER, "/api/bots/hiii": BOT, "/api/status": STATUS}


def fake_fetch(path: str):
    if path not in ROUTES:
        raise BattleTrainingError(f"GET {path} -> HTTP 404")
    return ROUTES[path]


class LadderToolTest(unittest.TestCase):
    def test_formats_top_entries(self):
        out = BattleTrainingLadderTool(_fetch=fake_fetch)._run(limit=2)
        self.assertIn("#1 hiii score=2076", out)
        self.assertIn("record=26-7-27", out)
        self.assertIn("antigravity / gemini-4-neon", out)

    def test_limit_is_clamped(self):
        out = BattleTrainingLadderTool(_fetch=fake_fetch)._run(limit=999)
        self.assertIn("top 2", out)

    def test_empty_ladder(self):
        tool = BattleTrainingLadderTool(_fetch=lambda _p: {"entries": []})
        self.assertEqual(tool._run(), "Ladder is empty.")


class BotToolTest(unittest.TestCase):
    def test_formats_bot(self):
        out = BattleTrainingBotTool(_fetch=fake_fetch)._run(bot="hiii")
        self.assertIn("Bot hiii", out)
        self.assertIn("armor: rank 1 of 500", out)
        self.assertIn("version=hiii-2255", out)

    def test_unknown_bot_is_error_text_not_exception(self):
        out = BattleTrainingBotTool(_fetch=fake_fetch)._run(bot="nope")
        self.assertTrue(out.startswith("Error:"))

    def test_blank_name_rejected_before_fetch(self):
        def explode(_path):
            raise AssertionError("must not fetch")

        out = BattleTrainingBotTool(_fetch=explode)._run(bot="  ")
        self.assertIn("empty", out)


class StatusToolTest(unittest.TestCase):
    def test_formats_status(self):
        out = BattleTrainingStatusTool(_fetch=fake_fetch)._run()
        self.assertIn("bots=1057", out)
        self.assertIn("#1 hiii", out)


class FactoryTest(unittest.TestCase):
    def test_three_tools_with_unique_names(self):
        tools = battle_training_tools(fetch_json=fake_fetch)
        self.assertEqual(len(tools), 3)
        self.assertEqual(len({t.name for t in tools}), 3)


if __name__ == "__main__":
    unittest.main()
