"""Curated templates only: never invent or repeat a topic just to fill a slot."""

# Unreviewed examples are not eligible for automatic selection.
LOCAL_TOPICS = (("local-door-lock-v2", "door_lock.json"),
                ("local-tape-hook-v2", "tape_hook.json"))


def choose(jobs):
    return next(((job, storyboard) for job, storyboard in LOCAL_TOPICS
                 if not (jobs / job).exists()), None)
