from math import floor

WIDTH, HEIGHT = 0.8, 1.6
WALK = 6.0
JUMP = 18.0
GRAVITY = 45.0


class Player:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.on_ground = False

    def overlapping(self, level):
        """All solid tiles the player's box is in."""
        return [(tx, ty)
                for ty in range(floor(self.y), floor(self.y + HEIGHT) + 1)
                for tx in range(floor(self.x), floor(self.x + WIDTH) + 1)
                if level.solid(tx, ty)]

    def step(self, level, dt, move=0, jump=False):
        self.vx = move * WALK
        if jump and self.on_ground:
            self.vy = -JUMP
        self.on_ground = False
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += GRAVITY * dt
        for tx, ty in self.overlapping(level):
            self.push_out(tx, ty)

    def push_out(self, tx, ty):
        """Move the box out of a tile, the shortest way."""
        left, right = self.x + WIDTH - tx, tx + 1 - self.x
        up, down = self.y + HEIGHT - ty, ty + 1 - self.y
        shortest = min(left, right, up, down)
        if shortest < 0:
            return
        if shortest == up:
            self.y = ty - HEIGHT
            self.vy = min(self.vy, 0.0)
            self.on_ground = True
        elif shortest == down:
            self.y = ty + 1
            self.vy = max(self.vy, 0.0)
        elif shortest == left:
            self.x = tx - WIDTH
            self.vx = 0.0
        else:
            self.x = tx + 1
            self.vx = 0.0
