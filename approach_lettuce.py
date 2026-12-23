"""Approach one shared-counter lettuce in the two-player tutorial."""
import argparse
import json
import socket
import select
from contextlib import contextmanager


@contextmanager
def listener_for(stream=None):
    if stream is not None:
        yield stream
        return
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(("127.0.0.1",38192))
        listener.settimeout(3)
        yield listener


def discard_motion(sock):
    if hasattr(sock,"drain"):
        return sock.drain()
    while select.select([sock], [], [], 0)[0]:
        sock.recv(65535)


def stride(distance):
    return min(2.05, max(.04, distance / 6.1))


from demo_player2 import player2_key
from test_player2_input import game_window, hold_key


def read_state(listener, ingredient="Lettuce"):
    packet = listener.next_world() if hasattr(listener,"next_world") else json.loads(listener.recv(65535))
    if packet["scene"] != "s_tutorial_01":
        raise SystemExit("Expected the tutorial kitchen.")
    objects = packet["objects"]
    chefs = [obj for obj in objects if obj["kind"] == "ServerChefSynchroniser"]
    players = {obj["name"]: obj for obj in chefs}
    if len(players) != 2 or "Player 2" not in players:
        raise SystemExit("Expected two local chefs.")
    chef = players["Player 2"]
    if chef["position"]["z"] < -3:
        raise SystemExit("Player 2 is outside the upper kitchen.")
    lettuce = {
        obj["id"]: obj["position"]["x"] for obj in objects
        if obj["name"] == ingredient and obj["parent"]=="AttachPoint" and obj["kind"] == "ServerCarryableItem"
        and abs(obj["position"]["z"] + 3.6) < 0.05
        and abs(obj["position"]["y"] - 0.5) < 0.05
    }
    return chef, lettuce, objects


def approach(move, pickup, controls=None, ingredient="Lettuce", *, stream=None, target_id=None):
    if move:
        user32, window = controls or game_window(6)
    with listener_for(stream) as listener:
        chef, lettuce, objects = read_state(listener, ingredient)
        if stream is not None:
            stream.check_pickup(target_id)
        if not lettuce:
            raise SystemExit("No target on the shared counter.")
        target = min(lettuce, key=lambda item: abs(lettuce[item] - chef["position"]["x"]))
        if target_id is not None:
            if target_id not in lettuce:
                raise SystemExit("Target moved. Stopped.")
            target = target_id
        goal = lettuce[target]

        for _ in range(14):
            if stream is not None:
                stream.check_pickup(target)
            if lettuce.get(target) != goal:
                raise SystemExit("Target moved. Stopped.")
            x, z = chef["position"]["x"], chef["position"]["z"]
            print(f"Player 2 ({x:.2f}, {z:.2f}), {ingredient} {target} at X={goal:.2f}", flush=True)
            if not move:
                return
            dx = goal - x
            if abs(dx) > 0.25:
                action = (1 if dx > 0 else -1, 0)
                duration = stride(abs(dx))
            elif z > -2.45 or chef["forward"]["z"] > -0.8:
                action = (0, 1)
                duration = 0.2
            else:
                print("Aligned and facing the target.")
                if pickup:
                    hold_key(user32, window, *player2_key("interact", interaction="pickup_or_drop"), 0.15)
                    discard_motion(listener)
                    chef, lettuce, objects = read_state(listener, ingredient)
                    item = next((obj for obj in objects if obj["id"] == target and obj["kind"] == "ServerCarryableItem"), None)
                    print("Tracked item:", item)
                    from kitchen_live import held
                    if not item or not held(chef,item):
                        raise SystemExit("Pickup not confirmed.")
                return goal
            hold_key(user32, window, *player2_key(action), duration)
            # Discard the first sample, which can precede the end of movement.
            discard_motion(listener)
            chef, lettuce, objects = read_state(listener, ingredient)
            if action[0]:
                distance = abs(chef["position"]["x"] - x)
                if distance < 0.03:
                    raise SystemExit("No movement detected.")

        raise SystemExit("Movement limit reached.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--move", action="store_true")
    parser.add_argument("--pickup", action="store_true", help="Approach and pick up one lettuce.")
    args = parser.parse_args()
    try:
        approach(args.move or args.pickup, args.pickup)
    except TimeoutError:
        raise SystemExit("No fresh game state received.")

