"""What the cameras recorded and recognised, kept in the database so it's quick and survives the hub being away."""
from .db import Database

# Most telling first
KINDS = ("doorbell", "person", "vehicle", "animal", "package", "motion")
KEEP_DAYS = 90
# Cameras start recording a moment after they notice something
BEFORE, AFTER = 15, 2


def in_order(kinds: set[str]) -> list[str]:
    """Motion only counts when nothing better is known."""
    known = [k for k in KINDS if k in kinds]
    return [k for k in known if k != "motion"] or known


class Events:
    def __init__(self, db: Database):
        self.db = db

    def between(self, start: int, end: int, camera: int | None = None) -> list[dict]:
        rows = self.db.query(
            f"""SELECT r.*, (SELECT group_concat(DISTINCT d.kind) FROM detections d
                             WHERE d.camera = r.camera AND d.starts BETWEEN r.starts - 900 AND r.ends + {AFTER}
                               AND COALESCE(d.ends, d.starts) >= r.starts - {BEFORE}) AS found
                FROM recordings r WHERE r.starts >= ? AND r.starts < ? {"" if camera is None else "AND r.camera = ?"}
                ORDER BY r.starts DESC, r.camera""",
            (start, end) if camera is None else (start, end, camera))
        return [{"id": r["id"], "camera": r["camera"], "starts": r["starts"], "ends": r["ends"],
                 "kinds": in_order(set(f"{r['kinds']},{r['found'] or ''}".split(",")))} for r in rows]

    def recording(self, recording_id: int) -> dict | None:
        rows = self.db.query("SELECT * FROM recordings WHERE id = ?", (recording_id,))
        return rows[0] if rows else None

    def replace(self, camera: int, start: int, end: int, found: list[tuple[int, int, str, str]]) -> None:
        """Makes one camera's stretch of time match the hub, which overwrites its oldest recordings. Those still there
        keep their id. `found` is (starts, ends, file, kinds)."""
        found = [f for f in found if start <= f[0] < end and f[1] > f[0]]
        keep = {f[0] for f in found}
        gone = [r["id"] for r in self.db.query(
            "SELECT id, starts FROM recordings WHERE camera = ? AND starts >= ? AND starts < ?", (camera, start, end))
            if r["starts"] not in keep]
        self.db.many(
            [("DELETE FROM recordings WHERE id = ?", (i,)) for i in gone]
            + [("""INSERT INTO recordings (camera, starts, ends, file, kinds) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (camera, starts) DO UPDATE
                   SET ends = excluded.ends, file = excluded.file, kinds = excluded.kinds""", (camera, *f))
               for f in found])

    def detected(self, camera: int, kind: str, starts: int, ends: int | None = None) -> None:
        self.db.query("""INSERT INTO detections (camera, kind, starts, ends) VALUES (?, ?, ?, ?)
                         ON CONFLICT (camera, kind, starts) DO UPDATE SET ends = COALESCE(excluded.ends, ends)""",
                      (camera, kind, starts, ends))

    def tidy(self, now: int) -> None:
        before = now - KEEP_DAYS * 86400
        self.db.many([("DELETE FROM recordings WHERE starts < ?", (before,)),
                      ("DELETE FROM detections WHERE starts < ?", (before,))])
