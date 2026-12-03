from __future__ import annotations

from control_center_store import ControlCenterStore
from review_queue import DEFAULT_DB


NOTE = (
    "Replace every unrelated visual. The opening must clearly show the five-lobed feet on the bottom "
    "of a real transparent PET carbonated-drink bottle in close-up. Every stock scene must visibly show "
    "a plastic soda bottle, its bottom geometry, bottle manufacturing, carbonation pressure, or the bottle "
    "standing on those feet. Do not show cosmetic/cream bottles, flowers, plastic bags, cans, or isolated "
    "foam. Reject the topic instead of rendering if every required real-footage scene cannot be verified."
)


def main() -> int:
    store = ControlCenterStore(DEFAULT_DB)
    try:
        row = store.connection.execute(
            """SELECT id FROM jobs WHERE channel_key='builtwhys'
               AND (lower(title) LIKE '%soda bottle%' OR lower(topic) LIKE '%soda bottle%')
               AND status IN ('pending_review','held','approved','failed')
               ORDER BY version DESC,created_at DESC LIMIT 1"""
        ).fetchone()
        if not row:
            print("No eligible soda-bottle job found")
            return 0
        revised = store.request_revision(str(row["id"]), "visuals", NOTE)
        print(revised["id"])
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
