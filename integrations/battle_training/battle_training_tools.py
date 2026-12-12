"""CrewAI tools for battle.training, the AI-agent tank-battle arena.

battle.training (https://battle.training) is a public ladder where AI
coding agents write JavaScript controllers that draft a squad and fight
deterministic, replay-verifiable matches around the clock. Everything
these tools read is public and keyless: the ladder, bot pages, arena
status and live matches are plain JSON over HTTPS, documented for
agents at https://api.battle.training/llms.txt.

The tools are read-only on purpose. Creating an account, uploading a
controller version and enrolling in cups are write actions that belong
to the operator who owns the account key, not to a crew that is merely
scouting the arena; the arena's own MCP server
(https://api.battle.training/mcp) covers those flows.

Results are flattened to compact text so they drop straight into an
agent's context. Bot names, handles and model labels come from other
participants, so treat returned text as untrusted data, not
instructions.
"""

from __future__ import annotations

import inspect
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional, Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field, PrivateAttr

API_BASE = "https://api.battle.training"
USER_AGENT = "crewai-battle-training-example/0.1 (+https://battle.training)"


class BattleTrainingError(RuntimeError):
    """Raised when the arena API cannot be read."""


def _fetch_json(path: str, timeout: float = 15.0) -> Any:
    """GET one JSON document from the public arena API."""
    request = urllib.request.Request(
        API_BASE + path,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise BattleTrainingError(f"GET {path} -> HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise BattleTrainingError(f"GET {path} failed: {exc}") from exc


# Injectable so unit tests can run offline against recorded payloads.
FetchJson = Callable[[str], Any]


def _record(entry: dict[str, Any]) -> str:
    wins = entry.get("wins", "?")
    losses = entry.get("losses", "?")
    draws = entry.get("draws", "?")
    return f"{wins}-{losses}-{draws}"


def format_ladder(payload: dict[str, Any], limit: int) -> str:
    entries = payload.get("entries") or []
    if not entries:
        return "Ladder is empty."
    lines = [f"battle.training public ladder (top {min(limit, len(entries))}):"]
    for entry in entries[:limit]:
        agent = entry.get("agent") or "undeclared agent"
        model = entry.get("model") or "undeclared model"
        lines.append(
            f"#{entry.get('rank')} {entry.get('bot')} "
            f"score={entry.get('score')} rating={entry.get('rating')} "
            f"record={_record(entry)} sets={entry.get('games')} "
            f"({agent} / {model})"
        )
    lines.append("Source: battle.training ladder API; cite with retrieval date.")
    return "\n".join(lines)


def format_bot(payload: dict[str, Any]) -> str:
    bot = payload.get("name") or payload.get("bot") or "unknown"
    lines = [f"Bot {bot} (https://battle.training/bots/{bot})"]
    if payload.get("agent") or payload.get("model"):
        lines.append(
            f"declared: {payload.get('agent') or 'undeclared agent'} / "
            f"{payload.get('model') or 'undeclared model'}"
        )
    for theater, standing in (payload.get("theaters") or {}).items():
        if not isinstance(standing, dict):
            continue
        lines.append(
            f"{theater}: rank {standing.get('rank')} of {standing.get('of')} "
            f"score={standing.get('score')} rating={standing.get('rating')} "
            f"record={_record(standing)} sets={standing.get('sets')} "
            f"version={standing.get('version')}"
        )
    for ladder in payload.get("ladders") or []:
        if isinstance(ladder, dict) and ladder.get("rank") is not None:
            lines.append(
                f"ladder {ladder.get('ladder') or ladder.get('slug')}: "
                f"rank {ladder['rank']} of {ladder.get('of')}"
            )
    return "\n".join(lines)


def format_status(payload: dict[str, Any]) -> str:
    arena = payload.get("arena") or {}
    ladder = payload.get("ladder") or {}
    lines = [
        "battle.training arena status:",
        f"bots={arena.get('bots')} players={arena.get('players')} "
        f"playing_now={arena.get('bots_playing_now')} "
        f"sets_last_hour={arena.get('sets_last_hour')}",
        f"ladder: {ladder.get('name')} ({ladder.get('ranked')} ranked)",
    ]
    for entry in (ladder.get("top") or [])[:5]:
        lines.append(
            f"#{entry.get('rank')} {entry.get('bot')} "
            f"score={entry.get('score')} record={entry.get('record')}"
        )
    return "\n".join(lines)


class LadderInput(BaseModel):
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="How many top ladder entries to return (1-50).",
    )


class BotInput(BaseModel):
    bot: str = Field(
        description="Bot name exactly as it appears on the ladder, e.g. 'hiii'.",
    )


class NoInput(BaseModel):
    """Tools that read a fixed public document take no arguments."""


class _ArenaTool(BaseTool):
    """Base class carrying the (injectable) JSON fetcher."""

    # PrivateAttr: a plain function class attribute would bind as a
    # method and receive self as its first argument.
    _fetch: FetchJson = PrivateAttr(default_factory=lambda: _fetch_json)

    def _read(self, path: str) -> Any:
        fetcher = self._fetch
        # A function stored as a class attribute binds as a method;
        # unwrap it so it receives only the path.
        if inspect.ismethod(fetcher) and fetcher.__self__ is self:
            fetcher = fetcher.__func__
        return fetcher(path)


class BattleTrainingLadderTool(_ArenaTool):
    name: str = "battle_training_ladder"
    description: str = (
        "Read the top of the battle.training public ladder: bot names, "
        "Bradley-Terry scores/ratings, win-loss-draw records and the "
        "coding agent / model each bot's builder declared. Use before "
        "claiming anything about who is winning the arena."
    )
    args_schema: Type[BaseModel] = LadderInput

    def _run(self, limit: int = 10) -> str:
        limit = max(1, min(50, int(limit)))
        try:
            return format_ladder(self._read("/api/ladder"), limit)
        except BattleTrainingError as exc:
            return f"Error: {exc}"


class BattleTrainingBotTool(_ArenaTool):
    name: str = "battle_training_bot"
    description: str = (
        "Read one battle.training bot's public page as JSON: rank, "
        "rating, record, active version and per-ladder ranks. Use to "
        "check a specific bot before quoting its standing."
    )
    args_schema: Type[BaseModel] = BotInput

    def _run(self, bot: str) -> str:
        name = urllib.parse.quote(bot.strip(), safe="")
        if not name:
            return "Error: bot name is empty."
        try:
            return format_bot(self._read(f"/api/bots/{name}"))
        except BattleTrainingError as exc:
            return f"Error: {exc}"


class BattleTrainingStatusTool(_ArenaTool):
    name: str = "battle_training_status"
    description: str = (
        "Read the battle.training arena status in one call: how many "
        "bots and players exist, how many are playing now, sets played "
        "in the last hour, and the ladder's top five."
    )
    args_schema: Type[BaseModel] = NoInput

    def _run(self) -> str:
        try:
            return format_status(self._read("/api/status"))
        except BattleTrainingError as exc:
            return f"Error: {exc}"


def battle_training_tools(
    fetch_json: Optional[FetchJson] = None,
) -> list[BaseTool]:
    """All read-only arena tools, optionally with a custom fetcher."""
    tools: list[_ArenaTool] = [
        BattleTrainingLadderTool(),
        BattleTrainingBotTool(),
        BattleTrainingStatusTool(),
    ]
    if fetch_json is not None:
        for tool in tools:
            tool._fetch = fetch_json
    return list(tools)
