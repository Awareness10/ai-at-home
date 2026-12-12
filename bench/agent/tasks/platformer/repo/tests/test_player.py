import unittest

from game import Level, Player

ROOM = Level(["          "] * 6 + ["##########"])


class PlayerTest(unittest.TestCase):
    def test_lands(self):
        p = Player(2, 3)
        for _ in range(60):
            p.step(ROOM, 1 / 60)
        self.assertTrue(p.on_ground)
        self.assertAlmostEqual(p.y, 4.4)

    def test_walks(self):
        p = Player(2, 4.4)
        p.step(ROOM, 1 / 60)
        for _ in range(30):
            p.step(ROOM, 1 / 60, move=1)
        self.assertAlmostEqual(p.x, 5, delta=0.1)

    def test_no_jump_in_the_air(self):
        p = Player(2, 1)
        p.step(ROOM, 1 / 60, jump=True)
        self.assertGreaterEqual(p.vy, 0)


if __name__ == "__main__":
    unittest.main()
