"""Order of motor channels shared by the controller and the game adapter."""

WEAPON_SLOTS = range(1, 8)
CHANNELS = (
    "ATTACK",
    "MOVE_FORWARD_BACKWARD_DELTA",
    "MOVE_LEFT_RIGHT_DELTA",
    "TURN_LEFT_RIGHT_DELTA",
    *(f"SELECT_WEAPON{n}" for n in WEAPON_SLOTS),
)
IDLE = [0] * len(CHANNELS)
