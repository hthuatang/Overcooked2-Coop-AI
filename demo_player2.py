"""Translate original Demo policy actions into player 2 keyboard commands."""

import json
from pathlib import Path
import sys


DIRECTIONS = {
    (0, -1): (0x48, 0x0009),
    (0, 1): (0x50, 0x0009),
    (-1, 0): (0x4B, 0x0009),
    (1, 0): (0x4D, 0x0009),
}


def player2_key(action, *, interaction=None):
    """Return scan code and flags. Live state must resolve context-sensitive interactions."""
    if action == (0, 0):
        return None
    if action == "interact":
        if interaction == "pickup_or_drop":
            return (0x36, 0x0008)
        if interaction == "chop":
            return (0x1D, 0x0009)
        raise ValueError("The live interaction target is needed before sending an interact action.")
    return DIRECTIONS[action]


def load_agent():
    bundle = "Overcooked_Final_20261207"
    workspace = Path(__file__).resolve().parent
    code = workspace / bundle / bundle / "code"
    simulator = code / "vendor/overcooked_ai/src"
    if not simulator.is_dir():
        raise SystemExit("Run the bundled code/submission/prepare_simulator.py first.")
    sys.path[:0] = [str(code / "src"), str(simulator)]
    sys.path.append(str(workspace / ".bridge-deps"))
    from belief_planner import BeliefPlannerAgent
    from kitchen import initial_state, world

    protocol = json.loads((code / "results/planning_study/frozen_protocol.json").read_text())
    config = dict(protocol["configs"]["core"])
    config.update(config.get("method_overrides", {}).get("P", {}))
    config["model_path"] = str(code / config["model_path"])
    mdp, planner = world("island")
    method = config.get("agent_kind", "P")
    agent = BeliefPlannerAgent(mdp, planner, method, config)
    return agent

def preview():
    agent = load_agent()
    from kitchen import initial_state
    mdp, method = agent.mdp, agent.method
    action = agent.action(initial_state(mdp, 155))
    print(f"Original Demo planner {method}: {action!r}")
    if action == "interact":
        print("Interaction requires a live target. No input sent.")
    else:
        print(f"Player 2 keyboard mapping: {player2_key(action)}. No input sent.")


if __name__ == "__main__":
    preview()
