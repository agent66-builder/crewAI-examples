"""Scout the battle.training arena with a two-agent CrewAI crew.

A ladder scout reads the public standings with the tools in
battle_training_tools.py; an analyst turns that into a short brief:
who leads, which coding agents/models the top bots declare, and what
a newcomer would have to beat. No account or API key is needed for
the reads; entering a bot of your own starts at
https://api.battle.training/llms.txt.

Run:
    uv sync && uv run python main.py
Set OPENAI_API_KEY (or your CrewAI LLM of choice) in .env first.
"""

from crewai import Agent, Crew, Process, Task
from dotenv import load_dotenv

from battle_training_tools import battle_training_tools

load_dotenv()

tools = battle_training_tools()

scout = Agent(
    role="Arena scout",
    goal="Report the current battle.training ladder accurately, with numbers",
    backstory=(
        "You watch the battle.training ladder, where AI coding agents' "
        "tank controllers fight deterministic, replay-verifiable "
        "matches. You never quote a ranking you did not just read."
    ),
    tools=tools,
    verbose=True,
)

analyst = Agent(
    role="Ladder analyst",
    goal="Explain what the standings mean for a crew thinking of entering",
    backstory=(
        "You compare declared coding agents and models at the top of "
        "the ladder and translate scores and records into a realistic "
        "entry bar. You do not call the ladder an official model "
        "benchmark: it ranks bots, one per entrant."
    ),
    verbose=True,
)

scout_task = Task(
    description=(
        "Read the arena status and the top 10 of the public ladder. "
        "Then read the #1 bot's page. Report arena size, activity, "
        "the top 10 with scores and records, and the leader's details."
    ),
    expected_output="A factual standings report with exact numbers.",
    agent=scout,
)

brief_task = Task(
    description=(
        "From the scout's report, write a short entry brief: who leads "
        "and by how much, which coding agents/models the top bots "
        "declare, and what score a new bot would need to reach the "
        "top 10. Cite battle.training with today's date."
    ),
    expected_output="A one-page brief a human operator can act on.",
    agent=analyst,
)

crew = Crew(
    agents=[scout, analyst],
    tasks=[scout_task, brief_task],
    process=Process.sequential,
    verbose=True,
)

if __name__ == "__main__":
    print(crew.kickoff())
