# platformer

The physics of a small tile platformer, standard library only. Run the tests with `python -m unittest`.

- One unit is one tile. `x` grows to the right, `y` grows **downwards**. The player is a box of 0.8 x 1.6 and
  `(x, y)` is its top left corner.
- `Level(rows)`: `#` is solid, everything else is air. Outside the level is solid on the left and right, and air
  above and below.
- `Player.step(level, dt, move, jump)` advances the game by `dt` seconds. `move` is -1, 0 or 1. `jump` is true
  while the button is held. `dt` is the frame time, anything from 1/240 to 1/20.
- Walking has no acceleration: `WALK` tiles per second at once, also in the air.
- A jump starts only from the ground, with speed `JUMP`. Gravity is `GRAVITY`, the fall speed has no limit.
  A jump reaches the height that physics gives for these numbers, `JUMP**2 / (2 * GRAVITY)` = 3.6 tiles, on every
  frame rate (within 0.05).
- The player never overlaps a solid tile and never passes through one. Against a wall, floor or ceiling the box
  ends up touching it, and the speed in that direction becomes 0. Sliding along a wall while falling works.
- `on_ground` is true when the player stands on a tile after the step.
