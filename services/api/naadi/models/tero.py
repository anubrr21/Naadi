from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import numpy.typing as npt
import pyamg
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import cg, spsolve

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
Response = Literal["linear", "power", "sigmoid"]
Mode = Literal["single", "pairs", "demand"]
Injector = Callable[[np.random.Generator], tuple[FloatArray, int]]
Progress = Callable[[int, int, float], None]

DIRECT_SOLVER_MAX_NODES = 5_000
D_FLOOR = 1e-12
SMOOTHING = 0.05
MIN_STEPS = 20


@dataclass(frozen=True)
class Graph:
    n: int
    u: IntArray
    v: IntArray
    length: FloatArray

    def __post_init__(self) -> None:
        if not (self.u.shape == self.v.shape == self.length.shape):
            raise ValueError("u, v and length must have the same shape")
        if self.u.size == 0:
            raise ValueError("the graph has no edges")
        if (self.u == self.v).any():
            raise ValueError("self-loops aren't allowed")
        if min(self.u.min(), self.v.min()) < 0 or max(self.u.max(), self.v.max()) >= self.n:
            raise ValueError("edge endpoints must be node indices")
        if not np.all(np.isfinite(self.length)) or (self.length <= 0).any():
            raise ValueError("edge lengths must be positive and finite")

    def is_connected(self) -> bool:
        adj = sp.coo_matrix(
            (np.ones(self.u.size), (self.u, self.v)), shape=(self.n, self.n)
        ).tocsr()
        count, _ = connected_components(adj, directed=False)
        return bool(count == 1)


@dataclass(frozen=True)
class Params:
    mode: Mode = "pairs"
    response: Response = "sigmoid"
    mu: float = 1.8
    gamma: float = 1.0
    flux: float = 2.0
    dt: float = 0.05
    max_steps: int = 2_000
    tol: float = 1e-6
    threshold: float = 1e-3
    seed: int = 0
    source: int | None = None
    sink: int | None = None


@dataclass
class Result:
    conductivity: FloatArray
    flux: FloatArray
    steps: int
    converged: bool
    kept: npt.NDArray[np.bool_]
    history: list[float] = field(default_factory=list)


def response(q: FloatArray, kind: Response, mu: float) -> FloatArray:
    a = np.abs(q)
    if kind == "linear":
        return a
    am: FloatArray = a**mu
    if kind == "power":
        return am
    sig: FloatArray = am / (1.0 + am)
    return sig


def laplacian(n: int, u: IntArray, v: IntArray, g: FloatArray) -> sp.csr_matrix:
    rows = np.concatenate([u, v, u, v])
    cols = np.concatenate([v, u, u, v])
    vals = np.concatenate([-g, -g, g, g])
    return sp.coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsr()


def solve_pressures(lap: sp.csr_matrix, b: FloatArray, ground: int) -> FloatArray:
    n = lap.shape[0]
    keep = np.arange(n) != ground
    a = lap[keep][:, keep].tocsr()
    rhs = b[keep]
    if n <= DIRECT_SOLVER_MAX_NODES:
        x = spsolve(a.tocsc(), rhs)
    else:
        ml = pyamg.smoothed_aggregation_solver(a, symmetry="symmetric")
        x, info = cg(a, rhs, rtol=1e-10, maxiter=500, M=ml.aspreconditioner())
        if info != 0:
            raise RuntimeError(f"pressure solve didn't converge (info={info})")
    p = np.zeros(n)
    p[keep] = x
    return p


def make_injector(
    n: int, terminals: IntArray, params: Params, demand: FloatArray | None
) -> Injector:
    i0 = params.flux
    if params.mode == "single":
        src, snk = params.source, params.sink
        if src is None or snk is None or src == snk:
            raise ValueError("single mode needs a distinct source and sink")
        fixed = np.zeros(n)
        fixed[src] = i0
        fixed[snk] = -i0
        return lambda _rng: (fixed, int(snk))

    k = terminals.size
    if k < 2:
        raise ValueError("at least two terminals are needed")

    if params.mode == "pairs":

        def pairs(rng: np.random.Generator) -> tuple[FloatArray, int]:
            a, c = rng.choice(k, size=2, replace=False)
            b = np.zeros(n)
            b[terminals[a]] = i0
            b[terminals[c]] = -i0
            return b, int(terminals[c])

        return pairs

    if demand is None or demand.shape != (k, k):
        raise ValueError("demand mode needs a k x k demand matrix over the terminals")
    t = np.array(demand, dtype=np.float64)
    np.fill_diagonal(t, 0.0)
    if (t < 0).any() or t.sum() <= 0:
        raise ValueError("demand must be non-negative with a positive total")
    rows = t.sum(axis=1)
    origin_p = rows / rows.sum()
    shares = t / np.where(rows > 0, rows, 1.0)[:, None]

    def by_demand(rng: np.random.Generator) -> tuple[FloatArray, int]:
        o = int(rng.choice(k, p=origin_p))
        b = np.zeros(n)
        np.add.at(b, terminals, -i0 * shares[o])
        b[terminals[o]] += i0
        return b, int(terminals[o])

    return by_demand


def run(
    graph: Graph,
    terminals: IntArray,
    params: Params,
    demand: FloatArray | None = None,
    initial: FloatArray | None = None,
    progress: Progress | None = None,
) -> Result:
    if not graph.is_connected():
        raise ValueError("the graph must be connected")
    if params.dt <= 0 or params.dt * params.gamma >= 1:
        raise ValueError("dt must be positive and dt * gamma below 1 for a stable step")
    rng = np.random.default_rng(params.seed)
    inject = make_injector(graph.n, terminals, params, demand)
    d = np.ones(graph.u.size) if initial is None else np.array(initial, dtype=np.float64)
    smoothed = d.copy()
    q = np.zeros_like(d)
    history: list[float] = []
    converged = False
    step = 0
    for step in range(1, params.max_steps + 1):
        b, ground = inject(rng)
        g = np.maximum(d, D_FLOOR) / graph.length
        p = solve_pressures(laplacian(graph.n, graph.u, graph.v, g), b, ground)
        q = g * (p[graph.u] - p[graph.v])
        d = np.maximum(
            d + params.dt * (response(q, params.response, params.mu) - params.gamma * d), 0.0
        )
        previous = smoothed
        smoothed = (1 - SMOOTHING) * smoothed + SMOOTHING * d
        change = float(np.abs(smoothed - previous).max() / max(smoothed.max(), D_FLOOR))
        history.append(change)
        if progress is not None and (step % 10 == 0 or step == 1):
            progress(step, params.max_steps, change)
        if step >= MIN_STEPS and change < params.tol:
            converged = True
            break
    final = smoothed if params.mode != "single" else d
    kept = final > params.threshold * max(final.max(), D_FLOOR)
    return Result(final, q, step, converged, kept, history)
