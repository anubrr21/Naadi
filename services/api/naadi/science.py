from collections.abc import Callable
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field, model_validator

from naadi.models import demand as demand_models
from naadi.models import metrics as m
from naadi.models import tero
from naadi.models.candidates import build_candidates, haversine_m

MAX_NODES = 20_000
MAX_EDGES = 100_000
MAX_METRIC_EDGES = 20_000

UNITS = {
    "total_length_km": "kilometres",
    "global_efficiency_per_km": "mean of 1 / network distance in km over terminal pairs",
    "fault_tolerance": "share of network length, 0 to 1",
    "detour_index": "network distance / great-circle distance",
}

REFERENCES = {
    "tero2007": "Tero, Kobayashi & Nakagaki (2007). A mathematical model for adaptive transport "
    "network in path finding by true slime mold. J. Theor. Biol. 244(4), 553-564.",
    "tero2010": "Tero et al. (2010). Rules for biologically inspired adaptive network design. "
    "Science 327(5964), 439-442.",
    "bonifaci2012": "Bonifaci, Mehlhorn & Varma (2012). Physarum can compute shortest paths. "
    "J. Theor. Biol. 309, 121-133.",
    "simini2012": "Simini et al. (2012). A universal model for mobility and migration patterns. "
    "Nature 484, 96-100.",
    "latora2001": "Latora & Marchiori (2001). Efficient behavior of small-world networks. "
    "Phys. Rev. Lett. 87, 198701.",
    "kou1981": "Kou, Markowsky & Berman (1981). A fast algorithm for Steiner trees. "
    "Acta Informatica 15, 141-145.",
}


class NodeIn(BaseModel):
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    population: float = Field(default=0.0, ge=0)
    name: str | None = Field(default=None, max_length=200)


class EdgeIn(BaseModel):
    u: int = Field(ge=0)
    v: int = Field(ge=0)
    length_m: float | None = Field(default=None, gt=0)


class TeroParamsIn(BaseModel):
    response: tero.Response = "sigmoid"
    mu: float = Field(default=1.8, gt=0, le=10)
    gamma: float = Field(default=1.0, gt=0, le=10)
    flux: float = Field(default=2.0, gt=0, le=1000)
    dt: float = Field(default=0.05, gt=0, le=0.5)
    max_steps: int = Field(default=2000, ge=1, le=20_000)
    tol: float = Field(default=1e-6, ge=0)
    threshold: float = Field(default=1e-3, gt=0, lt=1)
    seed: int = Field(default=0, ge=0)


class NetworkIn(BaseModel):
    nodes: list[NodeIn] = Field(min_length=2, max_length=MAX_NODES)
    edges: list[EdgeIn] | None = Field(default=None, max_length=MAX_EDGES)
    terminals: list[int] | None = None

    @model_validator(mode="after")
    def check_indices(self) -> "NetworkIn":
        n = len(self.nodes)
        for e in self.edges or []:
            if e.u >= n or e.v >= n or e.u == e.v:
                raise ValueError("edges must join two different existing nodes")
        for t in self.terminals or []:
            if not 0 <= t < n:
                raise ValueError("terminals must be node indices")
        return self


class TeroRequest(NetworkIn):
    demand: Literal["pairs", "radiation", "gravity"] = "radiation"
    gravity_gamma: float = Field(default=2.0, gt=0, le=5)
    params: TeroParamsIn = TeroParamsIn()


class MetricsRequest(NetworkIn):
    keep: list[bool] | None = None
    baselines: bool = True

    @model_validator(mode="after")
    def check_size(self) -> "MetricsRequest":
        if self.edges is not None and len(self.edges) > MAX_METRIC_EDGES:
            raise ValueError(f"metrics accept at most {MAX_METRIC_EDGES} edges per request")
        if self.keep is not None and (self.edges is None or len(self.keep) != len(self.edges)):
            raise ValueError("keep must have one entry per edge")
        return self


def _arrays(req: NetworkIn) -> tuple[np.ndarray, np.ndarray, np.ndarray, m.Network, list[str]]:
    lons = np.array([n.lon for n in req.nodes])
    lats = np.array([n.lat for n in req.nodes])
    pop = np.array([n.population for n in req.nodes])
    assumptions: list[str] = []
    if req.edges is None:
        cand = build_candidates(lons, lats)
        net = m.Network(len(req.nodes), cand.u, cand.v, cand.length_m)
        assumptions.append(
            "Candidate links are the Delaunay triangulation of the nodes, with straight-line "
            "great-circle lengths (no terrain cost applied)."
        )
    else:
        u = np.array([e.u for e in req.edges], dtype=np.int64)
        v = np.array([e.v for e in req.edges], dtype=np.int64)
        given = np.array([e.length_m if e.length_m else np.nan for e in req.edges])
        straight = haversine_m(lons[u], lats[u], lons[v], lats[v])
        if np.isnan(given).any():
            assumptions.append("Edges without a length use the great-circle distance.")
        length = np.where(np.isnan(given), straight, given)
        if (length <= 0).any():
            raise ValueError("every edge needs a positive length (nodes may not coincide)")
        net = m.Network(len(req.nodes), u, v, length)
    return lons, lats, pop, net, assumptions


def _terminals(req: NetworkIn, pop: np.ndarray) -> np.ndarray:
    if req.terminals:
        return np.array(sorted(set(req.terminals)), dtype=np.int64)
    populated = np.nonzero(pop > 0)[0]
    return populated if populated.size >= 2 else np.arange(pop.size, dtype=np.int64)


def _score(
    net: m.Network, terminals: np.ndarray, lons: np.ndarray, lats: np.ndarray, pop: np.ndarray
) -> dict[str, float]:
    straight = demand_models.great_circle_matrix(lons[terminals], lats[terminals])
    weights = pop[terminals] if pop[terminals].sum() > 0 else None
    out = m.score(net, terminals, straight, weights)
    out["total_length_km"] = out.pop("total_length") / 1000.0
    out["global_efficiency_per_km"] = out.pop("global_efficiency") * 1000.0
    return out


def _baselines(
    net: m.Network, terminals: np.ndarray, lons: np.ndarray, lats: np.ndarray, pop: np.ndarray
) -> dict[str, Any]:
    mst = net.subset(m.minimum_spanning(net))
    out: dict[str, Any] = {"mst": _score(mst, terminals, lons, lats, pop)}
    try:
        st = net.subset(m.steiner(net, terminals))
        out["steiner"] = _score(st, terminals, lons, lats, pop)
    except ValueError as exc:
        out["steiner"] = {"error": str(exc)}
    return out


def run_tero(payload: dict[str, Any], report: Callable[[float, str], None]) -> dict[str, Any]:
    req = TeroRequest.model_validate(payload)
    lons, lats, pop, net, assumptions = _arrays(req)
    terminals = _terminals(req, pop)
    graph = tero.Graph(net.n, net.u, net.v, net.length / 1000.0)
    if not graph.is_connected():
        raise ValueError("The network isn't connected, so flow can't reach every place.")
    demand_matrix = None
    mode: tero.Mode = "pairs"
    if req.demand != "pairs":
        if pop[terminals].sum() <= 0:
            raise ValueError("Demand models need populations on the terminals.")
        dist = demand_models.great_circle_matrix(lons[terminals], lats[terminals])
        demand_matrix = (
            demand_models.radiation(pop[terminals], dist)
            if req.demand == "radiation"
            else demand_models.gravity(pop[terminals], dist, gamma=req.gravity_gamma)
        )
        mode = "demand"
        assumptions.append(
            f"Demand between places comes from the {req.demand} model on great-circle distances."
        )
    p = req.params
    params = tero.Params(
        mode=mode,
        response=p.response,
        mu=p.mu,
        gamma=p.gamma,
        flux=p.flux,
        dt=p.dt,
        max_steps=p.max_steps,
        tol=p.tol,
        threshold=p.threshold,
        seed=p.seed,
    )

    def progress(step: int, total: int, change: float) -> None:
        report(0.9 * step / total, f"Step {step} of {total}")

    result = tero.run(graph, terminals, params, demand=demand_matrix, progress=progress)
    report(0.92, "Scoring the network")
    kept = net.subset(result.kept)
    metrics = {"slime": _score(kept, terminals, lons, lats, pop)}
    metrics.update(_baselines(net, terminals, lons, lats, pop))
    metrics["candidates"] = _score(net, terminals, lons, lats, pop)
    assumptions += [
        "Edge lengths enter the model in kilometres.",
        f"An edge is kept when its conductivity exceeds {p.threshold:g} of the largest.",
        "Fault tolerance is the share of network length whose single failure cuts off no place.",
    ]
    return {
        "edges": [
            {
                "u": int(a),
                "v": int(b),
                "length_m": round(float(w), 1),
                "conductivity": float(d),
                "kept": bool(k),
            }
            for a, b, w, d, k in zip(
                net.u, net.v, net.length, result.conductivity, result.kept, strict=True
            )
        ],
        "terminals": terminals.tolist(),
        "steps": result.steps,
        "converged": result.converged,
        "metrics": metrics,
        "provenance": {
            "model": "Adaptive flow network (Tero et al. 2007, 2010)",
            "references": [
                REFERENCES[k]
                for k in (
                    "tero2007",
                    "tero2010",
                    "bonifaci2012",
                    "simini2012",
                    "latora2001",
                    "kou1981",
                )
            ],
            "inputs": "Nodes, populations and edges supplied with the request.",
            "units": UNITS,
        },
        "assumptions": assumptions,
    }


def compute_metrics(req: MetricsRequest) -> dict[str, Any]:
    lons, lats, pop, net, assumptions = _arrays(req)
    terminals = _terminals(req, pop)
    target = net.subset(np.array(req.keep)) if req.keep is not None else net
    out: dict[str, Any] = {"network": _score(target, terminals, lons, lats, pop)}
    if req.baselines:
        out.update(_baselines(net, terminals, lons, lats, pop))
    return {
        "metrics": out,
        "provenance": {
            "references": [REFERENCES[k] for k in ("latora2001", "tero2010", "kou1981")],
            "inputs": "Nodes, populations and edges supplied with the request.",
            "units": UNITS,
        },
        "assumptions": [
            *assumptions,
            "Baselines are computed over the same candidate edges and terminals.",
        ],
    }


HANDLERS: dict[str, Callable[[dict[str, Any], Callable[[float, str], None]], dict[str, Any]]] = {
    "tero": run_tero,
}
