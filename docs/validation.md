# Validation

How NAADI's models are checked against known results.

## Unit tests against known results

| Model | Check |
|---|---|
| Tero model | With one source and sink and the linear response, converges to the shortest path (Bonifaci, Mehlhorn & Varma 2012) on a hand-built maze and on 25 random graphs with a unique shortest path; flux is conserved at every node; series and parallel circuits match Kirchhoff's law by hand |
| Radiation model | Row sums equal `T_i (1 − m_i / M)` on 60 random inputs; a single entry checked by hand |
| Gravity model | Formula and scaling checked by hand |
| Global efficiency | Complete graph = 1; a path by hand; matches NetworkX on random graphs |
| Fault tolerance | Cycle = 1, tree = 0, a mixed graph by hand, length- and count-weighted |
| Algebraic connectivity | Path, cycle and complete graphs against their closed forms |
| Edge betweenness | Matches NetworkX on Zachary's karate club |
| MST | Matches NetworkX on 30 random graphs; Delaunay candidates contain the Euclidean MST |
| Steiner (KMB, Mehlhorn) | Finds the hub of a star; spans all terminals and stays within twice the MST on 20 random graphs |

## Reproducing Tero et al. (2010): the Tokyo-area rail network

**Reference:** Tero, A., Takagi, S., Saigusa, T., Ito, K., Bebber, D. P., Fricker, M. D.,
Yumiki, K., Kobayashi, R. & Nakagaki, T. (2010). Rules for biologically inspired adaptive
network design. *Science* 327(5964), 439–442.

In that study *Physarum polycephalum* was grown over 36 food sources placed at the cities of
the Tokyo area, and its network was compared with the real rail network on cost, transport
efficiency and fault tolerance. The authors also gave a mathematical model, which is the one
NAADI implements. This section repeats the comparison with NAADI's model and real data.

### Set-up

- **Cities.** The 36 OpenStreetMap `place=city` nodes with the largest `population` tags
  inside 138.9–140.9° E, 35.0–36.7° N, from the Kanto extract of 19 December 2026. Tokyo's
  special wards (names ending in 区) are left out so that Tokyo counts once. The population
  tags are used only to choose the cities.
  Tokyo, Yokohama, Kawasaki, Saitama, Chiba, Sagamihara, Funabashi, Kawaguchi, Hachioji,
  Utsunomiya, Ichikawa, Matsudo, Fujisawa, Machida, Kashiwa, Yokosuka, Takasaki, Kawagoe,
  Koshigaya, Tokorozawa, Maebashi, Mito, Ichihara, Fuchu, Hiratsuka, Soka, Chigasaki,
  Tsukuba, Yamato, Kasukabe, Chofu, Ageo, Atsugi, Ota, Isesaki, Nishitokyo.
- **Candidate links.** The Delaunay triangulation of the cities: 98 links. 11 of them touch
  the OSM coastline; in the model they cost three times their length, the way Tero et al.
  made hazardous areas unfavourable with light rather than forbidding them. All reported
  lengths are real lengths.
- **Model.** Random source–sink pairs each step, sigmoid response, γ = 1, I₀ = 2, Δt = 0.05,
  4,000 steps, threshold 10⁻³, μ = 1.0, 1.5 and 2.0, seeds 0, 1 and 2. Each run took about
  3 seconds on the test laptop.
- **Real rail network.** OSM `railway=rail` in the extract, split at junctions and
  contracted (8,230 km). Japanese operators' tracks often meet at a station without sharing a
  node, so rail nodes on different pieces within 400 m of each other are joined by transfer
  links. Each city is linked to the nearest node on the main connected network (at most
  5.6 km away). The network compared is the union of shortest paths between all 630 city
  pairs: 2,443 km.
- **Baselines.** The minimum spanning tree (501 km) and the KMB Steiner tree over the
  candidate links.

### Results

Costs and efficiencies are relative to the MST. Model rows are means over three seeds.

| Network | Cost / MST | Efficiency / MST | Fault tolerance | Detour index |
|---|---|---|---|---|
| MST | 1.00 | 1.00 | 0.00 | 1.66 |
| Steiner (KMB) | 1.00 | 1.00 | 0.00 | 1.66 |
| Candidate links (all) | 4.85 | 1.34 | 1.00 | 1.05 |
| Real rail (OSM, lines serving the 36 cities) | 4.88 | 0.63 | 0.73 | 2.49 |
| Real rail, straight-line link lengths | 4.36 | 0.70 | 0.73 | 2.24 |
| Tero model, μ = 1.0 | 4.62 | 1.33 | 1.00 | 1.05 |
| Tero model, μ = 1.5 | 1.59 | 1.18 | 0.96 | 1.22 |
| Tero model, μ = 2.0 | 1.29 | 1.10 | 0.78 | 1.35 |

Spread across seeds: μ = 1.5 cost 1.55–1.62 and fault tolerance 0.958–0.960; μ = 2.0 cost
1.26–1.31 and fault tolerance 0.72–0.83. Every model network connects all 36 cities. In this
random-pairs mode the conductivities keep fluctuating, so no run met the 10⁻⁷ convergence
tolerance; all ran the full 4,000 steps.

### What agrees with the paper

- The model's networks lie between the minimum spanning tree and the full candidate set, and
  a single parameter (μ) trades cost against fault tolerance, as in the paper.
- Unlike the MST and Steiner trees, which have zero fault tolerance, the model builds loops.
  At μ = 2.0 its fault tolerance (0.78) is close to the real rail network's (0.73).

### What doesn't

- The paper found the slime mould's network comparable to the rail network in cost and
  efficiency. Here the real rail network is about four times the MST's length even with
  straight links, and less efficient than the MST, because its lines are radial: trips
  between suburbs go through central Tokyo (detour index 2.24–2.49). The model's networks are
  far shorter and more efficient.
- The comparison isn't like-for-like. The paper compared with a simplified map of the main
  lines; this uses every operator's lines in today's OSM. The paper also grew the slime mould
  over a continuous area shaped by terrain, while this uses straight Delaunay links between
  cities. The paper's own numerical values weren't available to check against.

**Conclusion:** qualitative agreement on how the adaptive network behaves (loops, and a
tunable cost–fault-tolerance trade-off reaching the real network's fault tolerance), not on
absolute cost and efficiency against today's full rail network.

### Re-running

```powershell
cd pipeline; .venv\Scripts\python -m naadi_pipeline.download_validation; .venv\Scripts\python -m naadi_pipeline.prepare_kanto
```

```powershell
cd services\api; .venv\Scripts\python -m naadi.validation.tero_kanto
```

The results are written to `processed/validation/kanto/results.json` in the data folder.
