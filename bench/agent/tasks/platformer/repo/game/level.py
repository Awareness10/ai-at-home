class Level:
    def __init__(self, rows):
        self.rows = rows
        self.width = max(len(row) for row in rows)

    def solid(self, tx, ty):
        if tx < 0 or tx >= self.width:
            return True
        if ty < 0 or ty >= len(self.rows):
            return False
        row = self.rows[ty]
        return tx < len(row) and row[tx] == "#"
