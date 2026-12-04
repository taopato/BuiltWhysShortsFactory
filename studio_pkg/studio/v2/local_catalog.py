"""Curated templates only: never invent or repeat a topic just to fill a slot."""

# Only storyboards the owner has seen and accepted are eligible for automatic selection.
LOCAL_TOPICS = (("local-elevator-v3", "elevator_brake.json"),
                ("local-door-lock-v3", "door_lock.json"),
                ("local-airplane-windows-v3", "airplane_windows.json"),
                ("local-drain-trap-v3", "drain_trap.json"),
                ("local-engine-four-stroke-v4", "engine_four_stroke.json"),
                ("local-gears-why-cars-v1", "gears_why_cars.json"),
                ("local-stapler-how-v1", "stapler_how.json"),
                ("local-seatbelt-lock-v1", "seatbelt_lock.json"))


def choose(jobs):
    return next(((job, storyboard) for job, storyboard in LOCAL_TOPICS
                 if not (jobs / job).exists()), None)
