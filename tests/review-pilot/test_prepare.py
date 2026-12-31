import tempfile
import unittest
from pathlib import Path
from prepare import expand, cases, packet, prepare, ROLES


class Pilot(unittest.TestCase):
    def test_freeze(self):
        data = cases()
        self.assertEqual(len(data), 12)
        self.assertEqual(len(set(row[0] for row in data)), 12)
        self.assertEqual(sum(not row[5] for row in data), 4)
        for key, _, _, base, head, *_ in data:
            self.assertNotEqual(base, head)
            for source in (base, head):
                compile(source, key, "exec")

    def test_expansion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "batch"
            schedule = expand(root)
            self.assertCountEqual([r for _, r in schedule], ROLES)
            for i, (_, role) in enumerate(schedule, 1):
                task = (root / f"{i:02}.txt").read_text()
                self.assertNotIn(role, task)
                for index, row in enumerate(cases()):
                    self.assertEqual(task.count(packet(row)), int(index >= 2))
            with self.assertRaises(FileExistsError):
                expand(root)

    def test_blinding(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "pilot"
            schedule = prepare(root)
            self.assertEqual(root.stat().st_mode & 0o077, 0)
            pilot = {row[0]: row for row in cases()[:2]}
            self.assertCountEqual(schedule, [(k, r) for k in pilot for r in ROLES])
            self.assertEqual(prepare(Path(temp) / "repeat"), schedule)
            for i, (key, role) in enumerate(schedule, 1):
                task, snapshot = (root / f"{i:02}.txt").read_text().split("\n", 1)
                self.assertEqual(snapshot, packet(pilot[key]))
                self.assertNotIn(role, task)
                self.assertNotIn(key, task)
                for label in pilot[key][5]:
                    self.assertNotIn(label, task)
                    self.assertNotIn(label, snapshot.split("--- a/lib.py")[1])
            with self.assertRaises(FileExistsError):
                prepare(root)


if __name__ == "__main__":
    unittest.main()
