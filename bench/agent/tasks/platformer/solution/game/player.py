from math import floor

WIDTH, HEIGHT = 0.8, 1.6
WALK = 6.0
JUMP = 18.0
GRAVITY = 45.0
SKIN = 1e-9  # touching a tile is not overlapping it


class Player:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.on_ground = False

    def step(self, level, dt, move=0, jump=False):
        self.vx = move * WALK
        if jump and self.on_ground:
            self.vy = -JUMP
        self.move_x(level, self.vx * dt)
        before = self.vy
        self.vy += GRAVITY * dt
        # the average speed of the frame is exact under constant gravity, whatever dt is
        self.move_y(level, (before + self.vy) / 2 * dt)

    def blocked(self, level, columns, rows):
        return any(level.solid(tx, ty) for ty in rows for tx in columns)

    def move_x(self, level, distance):
        rows = range(floor(self.y + SKIN), floor(self.y + HEIGHT - SKIN) + 1)
        target = self.x + distance
        if distance > 0:
            for tx in range(floor(self.x + WIDTH - SKIN) + 1, floor(target + WIDTH - SKIN) + 1):
                if self.blocked(level, [tx], rows):
                    target, self.vx = tx - WIDTH, 0.0
                    break
        elif distance < 0:
            for tx in range(floor(self.x + SKIN) - 1, floor(target + SKIN) - 1, -1):
                if self.blocked(level, [tx], rows):
                    target, self.vx = tx + 1, 0.0
                    break
        self.x = target

    def move_y(self, level, distance):
        self.on_ground = False
        columns = range(floor(self.x + SKIN), floor(self.x + WIDTH - SKIN) + 1)
        target = self.y + distance
        if distance > 0:
            for ty in range(floor(self.y + HEIGHT - SKIN) + 1, floor(target + HEIGHT) + 1):
                if self.blocked(level, columns, [ty]):
                    target, self.vy, self.on_ground = ty - HEIGHT, 0.0, True
                    break
        elif distance < 0:
            for ty in range(floor(self.y + SKIN) - 1, floor(target) - 1, -1):
                if self.blocked(level, columns, [ty]):
                    target, self.vy = ty + 1, 0.0
                    break
        self.y = target
