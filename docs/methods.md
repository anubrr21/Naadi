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

The engine adjusts the number of active agents from the time between drawn frames. Once a
second it takes the median interval: if it's slower than 48 fps, agents are cut in proportion
to the overshoot (at least 20%, at most 75%); if frames keep pace with the display's refresh
rate, agents are added by 10%. A count that proved too slow becomes a ceiling for 10 seconds,
and gaps longer than 250 ms (a hidden tab) are ignored.

## Demand

### Gravity model

```
T_ij = k · P_i^α · P_j^β / d_ij^γ        (i ≠ j)
```

Defaults α = β = 1, γ = 2. `k` is 1, or chosen so the trips add up to a requested total.

### Radiation model

**Reference:** Simini, González, Maritan & Barabási (2012). A universal model for mobility
and migration patterns. *Nature* 484, 96–100.

```
T_ij = T_i · m_i n_j / ((m_i + s_ij)(m_i + n_j + s_ij))
```

`m_i` and `n_j` are the populations of the origin and destination, `s_ij` is the population of
every other place strictly closer to `i` than `j` is (places at exactly the same distance as
`j` aren't counted), and `T_i` defaults to `m_i`. It has no tunable parameters. For a finite
set of places, each row adds up to `T_i (1 − m_i / M)`, where `M` is the total population;
the tests check this on random inputs.

## Adaptive flow network (Tero model)

**References:** Tero, Kobayashi & Nakagaki (2007), *J. Theor. Biol.* 244, 553–564; Tero et
al. (2010), *Science* 327, 439–442; Bonifaci, Mehlhorn & Varma (2012), *J. Theor. Biol.* 309,
121–133.

Every edge has a length `L_ij` (kilometres) and a conductivity `D_ij`, starting at 1. Each step:

1. **Inject flux.** `+I₀` enters at a source and `−I₀` leaves at the sinks.
   - *single:* a fixed source and sink.
   - *pairs:* a random pair of terminals each step (Tero 2010).
   - *demand:* an origin drawn in proportion to its total demand, with `I₀` leaving at the
     other terminals in proportion to the demand matrix row (gravity or radiation).
2. **Solve Kirchhoff's law** `Σ_j (D_ij / L_ij)(p_i − p_j) = b_i`, a sparse weighted graph
   Laplacian system with one node grounded. Graphs up to 5,000 nodes use a direct sparse
   solver; larger ones use conjugate gradients preconditioned with smoothed-aggregation
   algebraic multigrid (PyAMG).
3. **Flux** `Q_ij = (D_ij / L_ij)(p_i − p_j)`.
4. **Adapt** with an explicit Euler step: `D ← max(0, D + Δt (f(|Q|) − γ D))`, where `f` is
   linear `|Q|` (Tero 2007), a power `|Q|^μ`, or the sigmoid `|Q|^μ / (1 + |Q|^μ)` (Tero
   2010). `Δt · γ` must be below 1.

Conductivities below 10⁻¹² are floored for the solve so the system stays non-singular. In the
random modes `D` keeps fluctuating, so convergence is judged on an exponential moving average
(weight 0.05). The run stops when its largest relative change falls below the tolerance, or
after the step limit. An edge is kept when its averaged conductivity exceeds a threshold
(default 10⁻³) times the largest.

Defaults: sigmoid response, μ = 1.8, γ = 1, I₀ = 2, Δt = 0.05, 2,000 steps.

**Shortest path.** With one fixed source and sink and the linear response, Bonifaci et al.
proved the dynamics converge to the shortest path. The tests check this on a hand-built maze
and on 25 random graphs with a unique shortest path.

## Candidate links

The Delaunay triangulation of the places (computed in a local equirectangular projection)
gives candidate links; it always contains the Euclidean minimum spanning tree, which the
tests check. A link's cost is its great-circle length times the mean of `1 + w · tan(slope)`
sampled every kilometre along it (default `w = 10`). Water and protected-area penalties aren't
applied yet.

## Network metrics

| Metric | Definition | Reference |
|---|---|---|
| Total length | Sum of edge lengths | |
| Global efficiency | `1 / (k(k−1)) Σ 1/d_ij` over the terminals, with network distances | Latora & Marchiori (2001), *PRL* 87, 198701 |
| Fault tolerance | Share of network length whose single failure cuts no terminal off from another (a length-weighted version of Tero et al. 2010's measure; a count-weighted version is available) | Tero et al. (2010) |
| Detour index | Mean of network distance / great-circle distance over terminal pairs, weighted by `P_i P_j` when populations are given | |
| Algebraic connectivity | Second-smallest eigenvalue of the Laplacian over the nodes the network uses | Fiedler (1973) |
| Edge betweenness | Brandes' algorithm via NetworkX, optionally sampled | Brandes (2001) |
| Bridges and articulation points | Tarjan's algorithm via NetworkX | Tarjan (1974) |

Baselines over the same candidate links and terminals: the minimum spanning tree (Kruskal,
via SciPy) and Steiner trees by Kou, Markowsky & Berman (1981) and Mehlhorn (1988), both
2-approximations.
