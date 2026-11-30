"""Install the measured long bin inside the archived app's disposable fake server."""
from contextlib import closing
import sqlite3


LABELS = ("Harbour", "Lighthouse", "Beach", "Bridge", "Stream", "Forest", "Castle",
          "Village", "Island", "Mountain", "Meadow", "Orchard", "Valley", "Garden",
          "Cliffs", "Cove", "River", "Lake")
ORDERS = {
    "fixed": (3, 4, 5, 6, 7, 8, 9, 10, 1, 2, 11, 12, 13, 14, 15, 16, 17, 18),
    "farther": (3, 4, 5, 6, 7, 8, 9, 10, 1, 11, 12, 13, 14, 15, 16, 2, 17, 18),
}


def seed_bin(scratch, order):
    from backend import storage
    from backend.schemas import GenerateRequest
    from PIL import Image, ImageDraw

    database = scratch / "data" / "auradream.db"
    with closing(sqlite3.connect(database)) as conn, conn:
        planted = conn.execute("SELECT seed,model_id FROM images WHERE job_id='planted' ORDER BY seed").fetchall()
        if [s for s, _ in planted] != [1, 2] or conn.execute("SELECT COUNT(*) FROM images").fetchone() != (2,):
            raise ValueError("Expected the pinned fake server's two freshly planted records")
        conn.execute("DELETE FROM images WHERE job_id='planted'")
    # The app pages newest id first. Insert in reverse and leave gallery and lightbox
    # ordering to the original application. Each record has its own ordinary PNG.
    for seed in reversed(ORDERS[order]):
        label = LABELS[seed - 1]
        request = GenerateRequest(prompt=label, width=256, height=256)
        with Image.new("RGB", (256, 256), color=(24 + seed * 9, 64, 160)) as image:
            ImageDraw.Draw(image).text((12, 12), label, fill="white")
            storage.save_image(image, request, seed=seed, duration_ms=1, model_id=planted[0][1],
                               job_id="bin-return", run_id="bin-return")
    # The lightbox displays this date. Both creation and bin dates are fixed.
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("UPDATE images SET binned_at='2025-01-06T12:01:00+00:00', "
                     "created_at=printf('2025-01-06T12:00:%02d+00:00',seed) WHERE job_id='bin-return'")
        rows = conn.execute("SELECT seed FROM images WHERE binned_at IS NOT NULL ORDER BY id DESC")
        if tuple(seed for seed, in rows) != ORDERS[order]:
            raise ValueError("The seeded bin order differs from the requested order")
