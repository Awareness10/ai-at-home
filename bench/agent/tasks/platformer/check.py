import random
import unittest
from math import floor

from game import Level, Player

RATES = [20, 30, 48, 60, 75, 90, 120, 144, 165, 240]
EPS = 1e-6


def inside(level, p):
    return [(tx, ty) for ty in range(floor(p.y + EPS), floor(p.y + 1.6 - EPS) + 1)
            for tx in range(floor(p.x + EPS), floor(p.x + 0.8 - EPS) + 1) if level.solid(tx, ty)]


def settle(level, p, hz=60):
    for _ in range(hz * 3):
        p.step(level, 1 / hz)
    return p


class Check(unittest.TestCase):
    def test_long_fall(self):
        level = Level([" " * 6] * 80 + ["######"] + [" " * 6] * 8)
        for hz in RATES:
            for start in (0, 0.13, 0.5, 0.77, 11.3):
                p = settle(level, Player(2.1, start), hz)
                self.assertAlmostEqual(p.y, 78.4, places=5, msg=f"{hz} Hz from {start}")
                self.assertTrue(p.on_ground)
                self.assertEqual(p.vy, 0)

    def test_flat_walk(self):
        level = Level([" " * 60] * 6 + ["#" * 60])
        for hz in RATES:
            for start in (1, 1.05, 1.37, 1.9):
                p = settle(level, Player(start, 4.4), hz)
                for i in range(hz * 5):
                    p.step(level, 1 / hz, move=1)
                    self.assertTrue(p.on_ground, f"{hz} Hz step {i}")
                self.assertAlmostEqual(p.x, start + 30, delta=0.01, msg=f"{hz} Hz")
                for _ in range(hz * 4):
                    p.step(level, 1 / hz, move=-1)
                self.assertAlmostEqual(p.x, start + 6, delta=0.01, msg=f"{hz} Hz back")

    def test_land_walking(self):
        level = Level([" " * 60] * 20 + ["#" * 60])
        for hz in RATES:
            for start in (0, 1.3, 7.7, 12.2):
                p = Player(1.2, start)
                for _ in range(hz * 3):
                    p.step(level, 1 / hz, move=1)
                self.assertAlmostEqual(p.x, 19.2, delta=0.01, msg=f"{hz} Hz from {start}")
                self.assertAlmostEqual(p.y, 18.4, places=5)

    def test_jump_height(self):
        level = Level([" " * 10] * 12 + ["#" * 10])
        for hz in RATES:
            p = settle(level, Player(4, 10), hz)
            ground, top = p.y, p.y
            p.step(level, 1 / hz, jump=True)
            self.assertFalse(p.on_ground)
            while not p.on_ground:
                top = min(top, p.y)
                p.step(level, 1 / hz)
            # at low rates the top lies between two frames: at most g/2 * (dt/2)^2 is missed
            self.assertAlmostEqual(ground - top, 3.6, delta=0.05 + 22.5 / (4 * hz * hz), msg=f"{hz} Hz")
            self.assertAlmostEqual(p.y, ground, places=5)

    def test_wall_stops(self):
        level = Level(["        #"] * 8 + ["#########"])
        for hz in RATES:
            p = settle(level, Player(3, 6.4), hz)
            for _ in range(hz * 2):
                p.step(level, 1 / hz, move=1)
            self.assertAlmostEqual(p.x, 7.2, places=5)
            self.assertEqual(p.vx, 0)
            for _ in range(hz * 3):
                p.step(level, 1 / hz, move=-1)
            self.assertAlmostEqual(p.x, 0, places=5)

    def test_slide_down_wall(self):
        level = Level(["     #"] * 40 + ["######"])
        for hz in RATES:
            p, free = Player(4.2, 0), Player(2, 0)
            for _ in range(hz):
                p.step(level, 1 / hz, move=1)
                free.step(level, 1 / hz)
                self.assertFalse(p.on_ground)
            self.assertAlmostEqual(p.y, free.y, places=5)
            self.assertAlmostEqual(p.x, 4.2, places=5)

    def test_ceiling(self):
        level = Level(["######"] + ["      "] * 3 + ["######"])
        for hz in RATES:
            p = settle(level, Player(2, 2.4), hz)
            top = p.y
            p.step(level, 1 / hz, jump=True)
            for _ in range(hz):
                top = min(top, p.y)
                self.assertGreaterEqual(p.vy, -18)
                p.step(level, 1 / hz)
            self.assertAlmostEqual(top, 1, places=5, msg=f"{hz} Hz")
            self.assertTrue(p.on_ground)

    def test_walk_off_ledge(self):
        level = Level([" " * 12] * 4 + ["####        "] + [" " * 12] * 4 + ["#" * 12])
        for hz in RATES:
            p = settle(level, Player(1, 2.4), hz)
            for _ in range(hz):
                p.step(level, 1 / hz, move=1)
            self.assertAlmostEqual(p.x, 7, delta=0.01)
            self.assertAlmostEqual(settle(level, p, hz).y, 7.4, places=5)

    def test_hold_jump_jumps_again(self):
        level = Level([" " * 10] * 12 + ["#" * 10])
        p = settle(level, Player(4, 10))
        jumps, before = 0, p.on_ground
        for _ in range(180):
            p.step(level, 1 / 60, jump=True)
            jumps += before and not p.on_ground
            before = p.on_ground
        self.assertGreaterEqual(jumps, 3)

    def test_random_play_never_overlaps(self):
        rng = random.Random(3)
        for game in range(60):
            rows = ["".join("#" if rng.random() < 0.18 else " " for _ in range(24)) for _ in range(30)] + ["#" * 24]
            rows[0] = rows[1] = rows[2] = " " * 24
            level, hz = Level(rows), rng.choice(RATES)
            p, move, jump = Player(rng.uniform(0, 23), 0.5), 0, False
            for i in range(hz * 4):
                if rng.random() < 0.08:
                    move, jump = rng.choice((-1, 0, 1)), rng.random() < 0.5
                p.step(level, 1 / hz, move=move, jump=jump)
                self.assertEqual(inside(level, p), [], f"game {game} step {i} at {p.x}, {p.y}")
            self.assertLess(p.y, 29.41)
