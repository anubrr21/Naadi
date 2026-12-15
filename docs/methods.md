# Methods

Every model NAADI runs, with its equations, parameters and the paper it comes from.

## Agent-based Physarum (Jones 2010)

Used for the living, glowing simulation drawn over the map.

**Reference:** Jones, J. (2010). Characteristics of pattern formation and evolution in
approximations of *Physarum* transport networks. *Artificial Life* 16(2), 127–153.

Each agent has a position and a heading. Every step:

1. **Sense.** Read the trail map at three sensors placed `SO` cells ahead: straight ahead
   (F), at `+SA` (FL) and at `−SA` (FR). A sensor over water or outside the area reads −1.
2. **Rotate.**
   - F > FL and F > FR: keep heading.
   - F < FL and F < FR: turn by `RA` to a random side.
   - FL < FR: turn right by `RA`.
   - FR < FL: turn left by `RA`.
   - Otherwise keep heading.
3. **Move** `SS` cells forward. If the new cell is water or outside the area, stay put and
   pick a random new heading.
4. **Deposit** `depT` onto the trail map after a successful move.

Then, for every cell of the trail map:

```
t' = (1 − decay) · ( mix(t, mean3×3(t), diffusion) + deposits + food · foodStrength )
```

Water cells are held at zero.

| Parameter | Symbol | Default | Source |
|---|---|---|---|
| Sensor angle | SA | 22.5° | Jones (2010) |
| Rotation angle | RA | 45° | Jones (2010) |
| Sensor offset | SO | 9 cells | Jones (2010) |
| Step size | SS | 1 cell | Jones (2010) |
| Deposit | depT | 5 | Jones (2010) |
| Decay | | 0.1 | Jones (2010) |
| Diffusion | | 1 (full 3 × 3 mean) | Jones (2010) |
| Food strength | | 2 | NAADI choice, adjustable |

**Food.** Food is real population. Each cell's attractant is its GHS-POP 2025 population
divided by the 99.9th percentile of populated cells, capped at 1. Below the cap it's exactly
proportional to population. The cap stops a handful of extreme cells from swamping the rest.

**Grid.** Hyderabad uses a 2048 × 1878 Web Mercator grid (about 41 m cells on the ground)
covering 78.05–78.85° E, 17.10–17.80° N. The simulation lives on this fixed grid, and the
picture is mapped onto the map using the projected corners of the grid. Panning and zooming
therefore can't make it drift.

**Randomness.** Agents start at random positions on dry land with random headings, and the
random turns come from a PCG hash seeded per step. This randomness is part of the algorithm;
it never stands in for data.

## Population on the simulation grid

1. Crop GHS-POP (3 arcsec, WGS84) to the area plus a 0.02° margin.
2. Convert people per cell to density using each source cell's true area on a sphere
   (R = 6,371,008.8 m).
3. Sample density at each grid cell's centre and multiply by the grid cell's ground area.
4. Check the grid total against the source total for the same area. The build fails if they
   differ by more than 1%.

## Named places

Every grid cell is assigned to its nearest OSM place (city, town, suburb or village). This
is a Voronoi partition. A place's population is the GHS-POP total of its cells, so the place
totals add up exactly to the grid total. Places whose area reaches the edge of the map are
marked as partial.

## Agent count

The engine adjusts the number of active agents to keep the GPU's time per frame near 12 ms.
Every second it compares the median frame time with that budget: more than 15% over cuts
agents by 20%, and more than 20% under adds 20%.
