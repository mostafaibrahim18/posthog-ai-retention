"""Behavior models for seeded users.

These numbers decide the shape of every chart, so treat the output as a
demonstration of the method, not as a finding about AI features.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    name: str
    week1_active: float  # chance of coming back in week 1 (week 0 is the signup week)
    decay: float  # multiplier on that chance for each later week
    notes_per_active_week: tuple[int, int]
    uses_ai: bool = False
    first_ai_week_generations: tuple[int, int] = (0, 0)
    ai_repeat_chance: float = 0.0  # chance of using AI again in a later active week
    ai_generations_per_week: tuple[int, int] = (0, 0)

    def active_chance(self, week: int) -> float:
        if week == 0:
            return 1.0
        return self.week1_active * self.decay ** (week - 1)


PERSONAS = {
    # Never touches the AI feature, sticks around.
    "non_ai_regular": Persona("non_ai_regular", 0.60, 0.93, (2, 6)),
    # Signs up, writes a note or two, drifts away.
    "casual_churner": Persona("casual_churner", 0.25, 0.60, (1, 2)),
    # Tries the feature, likes the novelty, stops coming back.
    "ai_tryer": Persona(
        "ai_tryer", 0.70, 0.72, (1, 4),
        uses_ai=True,
        first_ai_week_generations=(1, 3),
        ai_repeat_chance=0.12,
        ai_generations_per_week=(1, 2),
    ),
    # The feature fits a job they do every week.
    "ai_adopter": Persona(
        "ai_adopter", 0.80, 0.95, (2, 7),
        uses_ai=True,
        first_ai_week_generations=(2, 5),
        ai_repeat_chance=0.85,
        ai_generations_per_week=(2, 6),
    ),
}