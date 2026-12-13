"""Pro Clubs: the best build for every position, rated with the same IGR as the cards (owner 13.12).

A Clubs Pro is built from an archetype (config/clubs.json). Every attribute has a start value, a cap and a price
tier, and Attribute Points (AP) buy one point at a time at a price that rises with the value. Height and weight move
six attributes in steps from the archetype's standard body, and the body itself counts as it does for a card
(height in the feel, build and size in the body profile, AcceleRATE).

What is different from a card, and why (no double counting, nothing new in the scoring):
  - a Pro is always controlled by a human, so IGR leaves out Løps-AI (blend run) and Att. Position (skill): both
    measure how the AI moves a player without the ball, and a human makes his own runs. Human Pros ignore roles
    (pro11, FC IQ), so no role points.
  - the body type is worked out from height and weight like for a card without one (body.derive), and counts as an
    estimate (half, body_profile.derive.estimated_factor): nobody knows if the game sorts a created Pro into EA's body
    types at all, so a guessed Lean or Stocky must not decide the height alone.
Everything else is model.rate, through evolab.FastRater (the same formulas, unrounded here).

The search, per position and archetype: greedy AP spending (the move with the most IGR per AP: +1, +3 or +5 points in
one attribute, a star of weak foot or skill moves, or a Specialization with the points it needs), first at the
standard body, then at every height in whole inches with the weight that suits that height (all weights tried with
the spending found), then each Specialization forced at the best body.
"""
from __future__ import annotations

import copy
import html
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .schema import ATTRIBUTE_LABELS, Player

ROOT = Path(__file__).resolve().parent.parent
CLUBS_PATH = ROOT / "config" / "clubs.json"
GROUPS = ["ST", "W", "CAM", "CM", "CDM", "FB", "CB", "GK"]
GROUP_POS = {"ST": "ST", "W": "LW", "CAM": "CAM", "CM": "CM", "CDM": "CDM", "FB": "LB", "CB": "CB", "GK": "GK"}
GROUP_NO = {"ST": "Spiss", "W": "Kant", "CAM": "CAM", "CM": "CM", "CDM": "CDM", "FB": "Back", "CB": "Midtstopper",
            "GK": "Keeper"}
GK_KEYS = ("gk_diving", "gk_handling", "gk_kicking", "gk_reflexes", "gk_positioning")
STEPS = (1, 3, 5)
LBS = 0.45359237
TOP_FULL = 4   # heights optimised in full per archetype made for the position
STYLE_FULL = 2  # per play style, the archetypes searched in full after the quick search
CLOSE = 1.0    # an archetype not made for the position this close to the best one that is gets the full search
VERSION = 4   # raise when the search changes, so a cached result is not reused
REFRESH = 5   # lazy greedy: every move re-prices the moved attribute, every REFRESH moves re-price all


def load(path=None) -> dict:
    with open(path or CLUBS_PATH, encoding="utf-8") as f:
        return json.load(f)


def clubs_cfg(cfg: dict) -> dict:
    """The model as it applies to a human-controlled Pro: no Løps-AI and no Att. Position (see the module text)."""
    c = dict(cfg)
    w = copy.deepcopy(cfg["weights"])
    for b in w["blend"].values():
        if isinstance(b, dict) and b.get("run"):
            b["run"] = 0.0
    for s in w["skill"].values():
        if isinstance(s, dict) and "positioning" in s:
            s["positioning"] = 0.0
    c["weights"] = w
    return c


def style_cfg(ccfg: dict, group: str, st: dict) -> dict:
    """The model for one play style (config clubs.json styles): the parts the style uses count more. Weights that
    already exist are multiplied (blend parts, the position's skill weights, PlayStyle categories, how much of
    «vanskelig å stoppe» is with the ball). A style that plays in the air (air: share of the core) adds Matchup's air
    duel, the one part IGR lacks for it (real height; Heading Accuracy and Jumping count little or nothing elsewhere)."""
    c = dict(ccfg)
    w = dict(ccfg["weights"])
    bl = dict(w["blend"])
    b = dict(bl[group])
    for k, m in (st.get("blend") or {}).items():
        if b.get(k):
            b[k] = b[k] * m
    bl[group] = b
    w["blend"] = bl
    sk = dict(w["skill"])
    sg = dict(sk[group])
    for k, m in (st.get("skill") or {}).items():
        if k in sg:
            sg[k] = sg[k] * m
    sk[group] = sg
    w["skill"] = sk
    if "ball_share" in st and w.get("hard_to_stop"):
        w["hard_to_stop"] = dict(w["hard_to_stop"], ball_share=st["ball_share"])
    c["weights"] = w
    c["clubs_style"] = {"key": st.get("key"), "air": float(st.get("air") or 0.0)}
    if st.get("ps"):
        ps = dict(ccfg["playstyles"])
        tbl = {}
        for name, e in ps["playstyles"].items():
            if isinstance(e, dict) and e.get("category") in st["ps"]:
                rel = dict(e.get("relevance") or ps["category_relevance"][e["category"]])
                rel[group] = rel.get(group, 0.0) * st["ps"][e["category"]]
                e = dict(e, relevance=rel)
            tbl[name] = e
        ps["playstyles"] = tbl
        c["playstyles"] = ps
    return c


def styles_of(cc: dict, group: str) -> List[dict]:
    return [s for s in (cc.get("styles") or {}).get(group, [])]


class Prices:
    """AP for one point, raised TO value v, on price tier t (0 cheapest .. 3 dearest)."""

    def __init__(self, cc: dict):
        cb = cc["cost_bands"]
        self.t = []
        for tier in cb["tiers"]:
            row = [0] * 100
            for v in range(1, 100):
                row[v] = tier[next(i for i, u in enumerate(cb["upto"]) if v <= u)]
            self.t.append(row)

    def point(self, tier: int, v: int) -> int:
        return self.t[tier][v]

    def to(self, tier: int, a: int, b: int) -> int:
        """AP from a to b (0 if b <= a)."""
        return sum(self.t[tier][v] for v in range(a + 1, b + 1))


def ap_at(cc: dict, level: int) -> int:
    lv = cc["ap_by_level"]
    return lv[max(1, min(len(lv), level)) - 1]


def stars_cost(spec: list, a: int, b: int) -> int:
    """AP for weak foot / skill moves from a to b stars ([start, max, [AP per star]])."""
    start, _, steps = spec
    return sum(steps[s - start - 1] for s in range(a + 1, b + 1))


def heights(arch: dict) -> List[Tuple[int, float]]:
    """(inches, cm) for every whole inch the archetype allows. cm is the inch value, as the game measures the
    standard-body steps from it (5'7" on a 175 cm Maestro = 4.8 cm shorter = 2 steps, as in the game)."""
    _, _, lo, hi, _, _ = arch["body"]
    out = []
    for i in range(int(round(lo / 2.54)), int(round(hi / 2.54)) + 1):
        out.append((i, round(min(hi, max(lo, i * 2.54)), 1)))
    return out


def ft_in(inches: int) -> str:
    return f"{inches // 12}'{inches % 12}\""


def shift(cc: dict, arch: dict, cm: float, kg: float) -> Dict[str, int]:
    """What height and weight do to the attributes (config clubs.json body)."""
    b = cc["body"]
    h0, w0 = arch["body"][0], arch["body"][1]

    def steps(d: float, size: float, top: int) -> int:
        if abs(d) < 1e-9:
            return 0
        return int(math.copysign(min(top, math.ceil(abs(d) / size - 1e-9)), d))
    sh = steps(cm - h0, b["height_step_cm"], b["height_max_steps"])
    sw = steps(kg - w0, b["weight_step_kg"], b["weight_max_steps"])
    table = b["gk"] if arch["group"] == "GK" else b["outfield"]
    return {k: ph * sh + pw * sw for k, (ph, pw) in table.items() if ph * sh + pw * sw}


def body_label(cm: float, kg: float, cfg: dict) -> Optional[str]:
    from .body import LABEL_NO, derive
    bp = cfg["weights"].get("body_profile")
    if not bp:
        return None
    b, s = derive(cm, kg, "M", bp["derive"])
    return f"{LABEL_NO[b]} {LABEL_NO[s]}" if b and s else None


def _ps_names(cfg: dict, group: str) -> List[str]:
    out = []
    for name, e in cfg["playstyles"]["playstyles"].items():
        if str(name).startswith("_") or not isinstance(e, dict) or "category" not in e:
            continue
        if (e["category"] == "goalkeeper") != (group == "GK"):
            continue
        out.append(name)
    return out


class Body:
    """One archetype, one position, one body: IGR of an allocation, and the greedy AP spending."""

    def __init__(self, cc: dict, prices: Prices, akey: str, group: str, cm: float, kg: float, ccfg: dict):
        from .evolab import FastRater, State
        self.cc, self.pr, self.akey, self.g, self.cm, self.kg = cc, prices, akey, group, cm, kg
        self.arch = a = cc["archetypes"][akey]
        self.defs = {k: tuple(v) for k, v in a["attrs"].items()}
        self.sh = shift(cc, a, cm, kg)
        self._keys = [(k, self.sh.get(k, 0)) for k in self.defs]
        self.label = body_label(cm, kg, ccfg)
        start = {k: float(v[0]) for k, v in self.defs.items()}
        p = Player(name="Clubs Pro", position=GROUP_POS[group], attributes=start, height_cm=cm, weight_kg=round(kg, 1),
                   gender="M", roles={})
        self.fr = FastRater(p, group, ccfg)
        self.fr.exact = True
        air = (ccfg.get("clubs_style") or {}).get("air")
        if air:   # the air duel from Matchup (Heading Accuracy, Jumping, Strength and real height), for a play style
            from .matchup import settings
            ms = settings(ccfg)
            lw, hc = ms["luft"], ms["height"]
            h_adj = max(-hc["max"], min(hc["max"], (cm - hc["ref_cm"]) * hc["per_cm"]))
            tot = sum(lw.values())
            self.fr.extra = [(air * sum(ccfg["weights"]["blend"][group][k] for k in ("feel", "pace", "skill", "run", "stop")
                                        if ccfg["weights"]["blend"][group].get(k)),
                              lambda at: sum(at[k] * v for k, v in lw.items()) / tot + h_adj)]
        self.st = State.__new__(State)
        self.st.roles = {}
        self.gk = a["group"] == "GK"
        self.ps_pool = _ps_names(ccfg, group)
        self.level = 70
        self.set_level(70)

    def set_level(self, level: int) -> None:
        sl = self.cc["playstyle_slots"]
        sig = self.arch["signature"]
        self.level = level
        self.slots = sum(1 for x in sl["slots_from_level"] if level >= x)
        self.sig_state = [(n, level >= lv) for n, lv in zip(sig, sl["signature_plus_levels"])]

    def attrs(self, alloc: Dict[str, int]) -> Dict[str, float]:
        out = {}
        for k, d in self._keys:
            v = alloc[k] + d
            out[k] = 99 if v > 99 else 1 if v < 1 else v
        if self.gk:   # GK Speed as EA works out the keeper's speed: Acceleration and Sprint Speed like PAC
            out["gk_speed"] = round(0.45 * out["acceleration"] + 0.55 * out["sprint_speed"])
        return out

    def sig_lists(self, spec: Optional[dict], drop: Optional[int]) -> Tuple[List[str], List[str]]:
        """(base, plus) PlayStyles from the signatures and the active Specialization (which replaces signature drop)."""
        base, plus = [], []
        for i, (n, is_plus) in enumerate(self.sig_state):
            if spec is not None and i == drop:
                continue
            (plus if is_plus else base).append(n)
        if spec is not None and spec["ps"] not in plus:
            plus.append(spec["ps"])
            base = [n for n in base if n != spec["ps"]]
        return base, plus

    def igr(self, alloc, sm, wf, base, plus, reg) -> float:
        st = self.st
        st.attrs = self.attrs(alloc)
        st.ps, st.psp, st.sm, st.wf = base + reg, plus, sm, wf
        return self.fr.igr(st)

    def pick_regular(self, alloc, sm, wf, base, plus, pool=None) -> Tuple[List[str], List[Tuple[str, float]]]:
        """The regular PlayStyle slots: the ones worth most one by one (the PlayStyle value is a sorted sum,
        so the best single ones are the best set). Returns (chosen, every candidate with its value).
        pool: only these candidates (during the search: the best ones of the last full pick)."""
        have = set(base) | set(plus)
        ref = self.igr(alloc, sm, wf, base, plus, [])
        vals = []
        for n in (pool or self.ps_pool):
            if n in have:
                continue
            vals.append((n, self.igr(alloc, sm, wf, base, plus, [n]) - ref))
        vals.sort(key=lambda x: -x[1])
        return [n for n, v in vals[:self.slots] if v > 0], vals

    def spec_choice(self, alloc, sm, wf, spec) -> Tuple[int, List[str], List[str], List[str], float]:
        """Which signature the Specialization replaces: the one that keeps the most IGR."""
        best = None
        for drop in range(len(self.sig_state)):
            base, plus = self.sig_lists(spec, drop)
            reg, _ = self.pick_regular(alloc, sm, wf, base, plus)
            v = self.igr(alloc, sm, wf, base, plus, reg)
            if best is None or v > best[4] + 1e-9:
                best = (drop, base, plus, reg, v)
        return best

    def run(self, budget: int, specs: Optional[List[dict]] = None, forced: Optional[dict] = None,
            target: Optional[dict] = None) -> dict:
        """Greedy AP spending (lazy: a move priced before the last purchase is priced again before it is taken).
        specs: the Specializations the search may buy (None = all of the archetype's); forced: buy this one first.
        target: a finished build to reach (its values are the caps): gives the order to buy it in.
        Returns the build with its purchase path."""
        a = self.arch
        caps = {k: v[1] for k, v in self.defs.items()}
        sm_max, wf_max = a["skill_moves"][1], a["weak_foot"][1]
        if target is not None:
            caps = dict(target["alloc"])
            sm_max, wf_max = target["sm"], target["wf"]
        alloc = {k: v[0] for k, v in self.defs.items()}
        sm, wf = a["skill_moves"][0], a["weak_foot"][0]
        spent, path = 0, []
        spec, drop = None, None
        base, plus = self.sig_lists(None, None)
        pool = list(a["specializations"] if specs is None else specs)
        if forced is not None:
            if any(v > self.defs[k][1] for k, v in forced["req"].items()):
                return {"igr": None, "spec": forced["name"]}
            need = {k: max(alloc[k], v) for k, v in forced["req"].items()}
            cost = sum(self.pr.to(self.defs[k][2], alloc[k], v) for k, v in need.items())
            if cost > budget:
                return {"igr": None, "spec": forced["name"]}
            for k, v in need.items():
                if v > alloc[k]:
                    path.append([k, v, self.pr.to(self.defs[k][2], alloc[k], v), forced["name"]])
                    alloc[k] = v
            spent += cost
            spec = forced
            drop, base, plus, _, _ = self.spec_choice(alloc, sm, wf, spec)
            pool = []
        reg, vals = self.pick_regular(alloc, sm, wf, base, plus)
        cand = [n for n, _ in vals[:self.slots + 6]]
        cur = self.igr(alloc, sm, wf, base, plus, reg)
        gains: Dict[tuple, list] = {}   # move -> [ratio, gain, cost, version priced at]
        ver = 0

        def val(al, s_, w_, b_, p_, r_) -> float:
            return self.igr(al, s_, w_, b_, p_, r_) - cur

        def price_attr(k: str) -> None:
            v, tier, cap = alloc[k], self.defs[k][2], caps[k]
            c = 0
            for n in range(1, 6):
                m = ("a", k, v + n)
                if v + n > cap:
                    break
                c += self.pr.point(tier, v + n)
                if n in STEPS:
                    alloc[k] = v + n
                    g = val(alloc, sm, wf, base, plus, reg)
                    alloc[k] = v
                    gains[m] = [g / c, g, c, ver]

        def price_stars() -> None:
            for key in [m for m in gains if m[0] in ("sm", "wf")]:
                del gains[key]
            if sm < sm_max:
                c = stars_cost(a["skill_moves"], sm, sm + 1)
                g = val(alloc, sm + 1, wf, base, plus, reg)
                gains[("sm", sm + 1)] = [g / c, g, c, ver]
            if wf < wf_max:
                c = stars_cost(a["weak_foot"], wf, wf + 1)
                g = val(alloc, sm, wf + 1, base, plus, reg)
                gains[("wf", wf + 1)] = [g / c, g, c, ver]

        def price_specs() -> None:
            for key in [m for m in gains if m[0] == "spec"]:
                del gains[key]
            for i, s in enumerate(pool):
                if any(v > self.defs[k][1] for k, v in s["req"].items()):
                    continue
                need = {k: max(alloc[k], v) for k, v in s["req"].items()}
                c = max(1, sum(self.pr.to(self.defs[k][2], alloc[k], v) for k, v in need.items()))
                trial = dict(alloc)
                trial.update(need)
                g = -1e9
                for d in range(len(self.sig_state)):
                    b2, p2 = self.sig_lists(s, d)
                    r2 = [n for n in reg if n not in b2 and n not in p2]
                    g = max(g, val(trial, sm, wf, b2, p2, r2))
                gains[("spec", i)] = [g / c, g, c, ver]

        def price_all() -> None:
            gains.clear()
            for k in self.defs:
                price_attr(k)
            price_stars()
            price_specs()

        price_all()
        moves = 0
        while True:
            rem = budget - spent
            best = None
            for m, e in gains.items():
                if e[2] <= rem and e[1] > 1e-9 and (best is None or e[0] > best[1][0] + 1e-12):
                    best = (m, e)
            if best is None:
                break
            m, e = best
            if e[3] != ver:   # stale: price this attribute again and choose again
                price_attr(m[1])
                continue
            c = e[2]
            if m[0] == "a":
                k, to = m[1], m[2]
                path.append([k, to, c, None])
                alloc[k] = to
            elif m[0] == "sm":
                sm = m[1]
                path.append(["skill_moves", sm, c, None])
            elif m[0] == "wf":
                wf = m[1]
                path.append(["weak_foot", wf, c, None])
            else:
                s = pool[m[1]]
                for k, v in s["req"].items():
                    if v > alloc[k]:
                        path.append([k, v, self.pr.to(self.defs[k][2], alloc[k], v), s["name"]])
                        alloc[k] = v
                spec, pool = s, []
                drop, base, plus, reg, _ = self.spec_choice(alloc, sm, wf, spec)
                cand = [n for n in self.ps_pool if n not in base and n not in plus]
            spent += c
            moves += 1
            ver += 1
            if moves % REFRESH == 0 or m[0] == "spec":
                reg, vals = self.pick_regular(alloc, sm, wf, base, plus, cand)
                cand = [n for n, _ in vals[:self.slots + 6]]
                cur = self.igr(alloc, sm, wf, base, plus, reg)
                price_all()
            else:
                cur = self.igr(alloc, sm, wf, base, plus, reg)
                if m[0] == "a":
                    for key in [x for x in gains if x[0] == "a" and x[1] == m[1]]:
                        del gains[key]
                    price_attr(m[1])
                price_stars()
                price_specs()
        if target is not None:   # what the greedy found worth nothing on the way still belongs to the build
            if pool:
                for k, v in pool[0]["req"].items():
                    if v > alloc[k]:
                        path.append([k, v, self.pr.to(self.defs[k][2], alloc[k], v), pool[0]["name"]])
                        spent += path[-1][2]
                        alloc[k] = v
            for k, v in caps.items():
                if v > alloc[k]:
                    path.append([k, v, self.pr.to(self.defs[k][2], alloc[k], v), None])
                    spent += path[-1][2]
                    alloc[k] = v
            for key, now, top, spec_ in (("skill_moves", sm, sm_max, a["skill_moves"]), ("weak_foot", wf, wf_max, a["weak_foot"])):
                for st_ in range(now + 1, top + 1):
                    path.append([key, st_, stars_cost(spec_, st_ - 1, st_), None])
                    spent += path[-1][2]
            sm, wf = sm_max, wf_max
        reg, alts = self.pick_regular(alloc, sm, wf, base, plus)
        final = self.igr(alloc, sm, wf, base, plus, reg)
        return {"igr": final, "alloc": alloc, "sm": sm, "wf": wf, "spec": spec["name"] if spec else None,
                "drop": self.arch["signature"][drop] if spec is not None else None, "base": base, "plus": plus,
                "reg": reg, "alts": alts, "spent": spent, "left": budget - spent, "path": path}

    def order(self, b: dict) -> List[list]:
        """The order to buy build b in: the same greedy, with b's values as the caps and its Specialization as the
        only one, so the points that pay most come first and the Specialization when it is worth its AP."""
        spec = [s for s in self.arch["specializations"] if s["name"] == b["spec"]]
        r = self.run(10 ** 6, specs=spec, target=b)
        return r["path"]

    def detail(self, b: dict) -> dict:
        """The parts of IGR for a finished build (feel, pace, skill, ...)."""
        st = self.st
        st.attrs = self.attrs(b["alloc"])
        st.ps, st.psp, st.sm, st.wf = b["base"] + b["reg"], b["plus"], b["sm"], b["wf"]
        return self.fr.detail(st)

    def values(self, b: dict) -> Dict[str, List[float]]:
        """IGR from +5 and -5 points in each attribute (to the cap / the start), the rest of the build kept."""
        out = {}
        args = (b["sm"], b["wf"], b["base"], b["plus"], b["reg"])
        ref = self.igr(b["alloc"], *args)
        al = dict(b["alloc"])
        for k, (s0, cap, _) in self.defs.items():
            v = al[k]
            up = dn = 0.0
            if v < cap:
                al[k] = min(cap, v + 5)
                up = self.igr(al, *args) - ref
            if v > s0:
                al[k] = max(s0, v - 5)
                dn = ref - self.igr(al, *args)
            al[k] = v
            out[k] = [round(up, 2), round(dn, 2)]
        return out


def weights_kg(arch: dict) -> List[int]:
    _, _, _, _, lo, hi = arch["body"]
    return list(range(int(lo), int(hi) + 1))


def scan_weights(cc, pr, akey, group, cm, ccfg, b: dict) -> List[Tuple[int, float, str]]:
    """IGR at every whole kg for one height, with build b's spending and PlayStyles."""
    out = []
    for kg in weights_kg(cc["archetypes"][akey]):
        bd = Body(cc, pr, akey, group, cm, kg, ccfg)
        bd.set_level(b.get("level", 70))
        out.append((kg, bd.igr(b["alloc"], b["sm"], b["wf"], b["base"], b["plus"], b["reg"]), bd.label))
    return out


def best_weight(scan: List[Tuple[int, float, str]], arch: dict) -> int:
    """The best kg; among equal ones the one closest to the archetype's standard weight."""
    top = max(v for _, v, _ in scan)
    w0 = arch["body"][1]
    return min((kg for kg, v, _ in scan if v >= top - 1e-6), key=lambda kg: abs(kg - w0))


def search(cc: dict, pr: Prices, akey: str, group: str, ccfg: dict, level: int = 70, full: bool = True,
           body: Optional[Tuple[float, int]] = None, try_specs: bool = True) -> dict:
    """The best build of one archetype in one position.

    Heights: every whole inch is rated with the spending found so far (each with the weight that suits it best);
    the most promising are optimised in full (full: the best TOP_FULL, else the best one), and again while a height
    rated with an earlier spending beats the best optimised one. body: (cm, kg) fixed (the levels on the way up).
    Then every Specialization is forced at the best body, and none."""
    arch = cc["archetypes"][akey]
    budget = ap_at(cc, level)

    def opt(cm, kg, forced=None, specs=None):
        bd = Body(cc, pr, akey, group, cm, kg, ccfg)
        bd.set_level(level)
        r = bd.run(budget, specs=specs, forced=forced)
        r.update(cm=cm, kg=kg, level=level)
        return bd, r

    rows = []
    if body is not None:
        best_bd, best = opt(*body)
    else:
        h0, w0 = arch["body"][0], arch["body"][1]
        _, ref = opt(h0, w0)
        rows = [{"in": i, "cm": cm, "kg": None, "igr": -1e9, "bd": None, "r": None} for i, cm in heights(arch)]

        def estimate(b: dict) -> None:
            for row in rows:
                if row["bd"] is not None:
                    continue
                sc = scan_weights(cc, pr, akey, group, row["cm"], ccfg, b)
                kg = best_weight(sc, arch)
                v = max(x for _, x, _ in sc)
                if v > row["igr"]:
                    row.update(igr=v, kg=kg)
        estimate(ref)
        n_full = TOP_FULL if full else 1
        best_bd, best = None, None
        while True:
            todo = sorted((r for r in rows if r["bd"] is None), key=lambda r: -r["igr"])
            if best is not None:
                todo = [r for r in todo if r["igr"] > best["igr"] + 1e-6]
            todo = todo[:max(0, n_full - sum(1 for r in rows if r["bd"] is not None))] or todo[:1]
            if not todo:
                break
            for row in todo:
                bd, r = opt(row["cm"], row["kg"])
                sc = scan_weights(cc, pr, akey, group, row["cm"], ccfg, r)
                kg2 = best_weight(sc, arch)
                if kg2 != row["kg"]:
                    bd2, r2 = opt(row["cm"], kg2)
                    if r2["igr"] > r["igr"]:
                        bd, r = bd2, r2
                row.update(igr=r["igr"], kg=r["kg"], bd=bd, r=r)
                if best is None or r["igr"] > best["igr"]:
                    best_bd, best = bd, r
            estimate(best)
    # every Specialization forced at the best body (the greedy can pick a cheap one that blocks a better one)
    specs = []
    for s in (arch["specializations"] if try_specs else []):
        bd, r = opt(best["cm"], best["kg"], forced=s)
        specs.append([s["name"], s["ps"], None if r["igr"] is None else round(r["igr"], 2), s["ap"]])
        if r["igr"] is not None and r["igr"] > best["igr"] + 1e-6:
            best_bd, best = bd, r
    if try_specs:
        bd0, r0 = opt(best["cm"], best["kg"], specs=[])
        specs.append(["Ingen", None, round(r0["igr"], 2), 0])
        if r0["igr"] > best["igr"] + 1e-6:
            best_bd, best = bd0, r0
    for row in rows:
        if row["cm"] == best["cm"]:
            row["igr"] = max(row["igr"], best["igr"])
    best["specs"] = specs
    best["rows"] = rows
    best["bd"] = best_bd
    return best


# ---------------------------------------------------------------- page data

def scan_lbs(cc, pr, akey, group, cm, ccfg, b: dict) -> List[Tuple[int, float, float]]:
    """(lbs, kg, IGR) for every whole pound the archetype allows, at one height, with build b."""
    lo, hi = cc["archetypes"][akey]["body"][4:6]
    out = []
    for lbs in range(int(round(lo / LBS)), int(round(hi / LBS)) + 1):
        kg = min(hi, max(lo, lbs * LBS))
        bd = Body(cc, pr, akey, group, cm, kg, ccfg)
        bd.set_level(b.get("level", 70))
        out.append((lbs, kg, bd.igr(b["alloc"], b["sm"], b["wf"], b["base"], b["plus"], b["reg"])))
    return out


def lbs_bands(scan: List[Tuple[int, float, float]]) -> List[list]:
    """Neighbouring pounds with the same IGR as one band: [[from lbs, to lbs, IGR], ...]."""
    out: List[list] = []
    for lbs, _, v in scan:
        if out and abs(out[-1][2] - v) < 0.005:
            out[-1][1] = lbs
        else:
            out.append([lbs, lbs, v])
    return [[a, b_, round(v, 2)] for a, b_, v in out]


def _build_out(cc: dict, akey: str, b: dict, ccfg: dict) -> dict:
    bd: Body = b["bd"]
    det = bd.detail(b)
    inch = int(round(b["cm"] / 2.54))
    bands = lbs_bands(scan_lbs(cc, bd.pr, akey, bd.g, b["cm"], ccfg, b))
    top = max(bands, key=lambda x: x[2])
    lbs = (top[0] + top[1]) // 2   # the middle of the best band: a pound either way changes nothing
    kg = round(min(cc["archetypes"][akey]["body"][5], max(cc["archetypes"][akey]["body"][4], lbs * LBS)), 1)
    if abs(kg - b["kg"]) > 1e-6:   # rate the build at the weight shown (the same band, so the same IGR)
        bd = Body(cc, bd.pr, akey, bd.g, b["cm"], kg, ccfg)
        bd.set_level(b["level"])
        b = dict(b, kg=kg, bd=bd, igr=bd.igr(b["alloc"], b["sm"], b["wf"], b["base"], b["plus"], b["reg"]))
        det = bd.detail(b)
    path = []
    for k, to, c, sp in bd.order(b):   # consecutive moves in one attribute as one line
        if path and path[-1][0] == k and path[-1][3] == sp:
            path[-1][1] = to
            path[-1][2] += c
        else:
            path.append([k, to, c, sp])
    return {
        "igr": round(b["igr"], 2), "lv": b["level"], "cm": b["cm"], "in": inch, "kg": kg, "lbs": lbs,
        "lbs_lo": top[0], "lbs_hi": top[1], "label": bd.label, "acc": det.get("acc"),
        "shift": bd.sh, "alloc": b["alloc"], "sm": b["sm"], "wf": b["wf"], "spec": b["spec"], "drop": b["drop"],
        "plus": b["plus"], "base": b["base"], "reg": b["reg"],
        "alts": [[n, round(v, 2)] for n, v in b["alts"][:9]],
        "spent": b["spent"], "left": b["left"], "path": path,
        "parts": {k: det.get(k) for k in ("feel", "pace", "stp", "body", "obd")},
        "val": bd.values(b), "wbands": bands,
    }


_W: dict = {}


def _init(cc: dict, ccfg: dict) -> None:
    _W.update(cc=cc, ccfg=ccfg, pr=Prices(cc))


def _cfg_for(g: str, style: Optional[str]) -> dict:
    """The model for this position and play style (made once per worker)."""
    if not style:
        return _W["ccfg"]
    key = (g, style)
    if key not in _W.setdefault("styled", {}):
        st = next(x for x in styles_of(_W["cc"], g) if x["key"] == style)
        _W["styled"][key] = style_cfg(_W["ccfg"], g, st)
    return _W["styled"][key]


def _neutral(cc, pr, akey: str, g: str, o: dict, level: int) -> float:
    """The plain IGR of a build made for a play style."""
    bd = Body(cc, pr, akey, g, o["cm"], o["kg"], _W["ccfg"])
    bd.set_level(level)
    return round(bd.igr(o["alloc"], o["sm"], o["wf"], o["base"], o["plus"], o["reg"]), 2)


def _task(job: tuple) -> Tuple[str, str, dict]:
    """One archetype in one position (and play style): the level-70 build (with its heights and Specializations)
    and, when searched in full, the builds at level 40 and 55 with the same body. A quick search (full False and a
    play style) leaves out the forced Specializations; the best ones are searched again in full."""
    g, akey, full = job[:3]
    style = job[3] if len(job) > 3 else None
    cc, pr = _W["cc"], _W["pr"]
    ccfg = _cfg_for(g, style)
    b = search(cc, pr, akey, g, ccfg, 70, full=full, try_specs=full or not style)
    out = _build_out(cc, akey, b, ccfg)
    out["heights"] = [[r["in"], r["cm"], int(round(r["kg"] / LBS)), round(r["igr"], 2), 1 if r["bd"] is not None else 0]
                      for r in sorted(b["rows"], key=lambda r: r["in"])]
    out["specs"] = b["specs"]
    out["lvs"] = {}
    if style:
        out["n_igr"] = _neutral(cc, pr, akey, g, out, 70)
    if full:
        for lv in cc["levels"]:
            if lv == 70:
                continue
            bl = search(cc, pr, akey, g, ccfg, lv, body=(b["cm"], b["kg"]))
            o = _build_out(cc, akey, bl, ccfg)
            out["lvs"][str(lv)] = {k: o[k] for k in ("igr", "alloc", "sm", "wf", "spec", "drop", "plus", "base", "reg",
                                                     "alts", "spent", "left", "acc", "path", "parts", "val")}
            if style:
                out["lvs"][str(lv)]["n_igr"] = _neutral(cc, pr, akey, g, o, lv)
    return (g if not style else f"{g}|{style}"), akey, out


def signature(cc: dict, ccfg: dict) -> str:
    """Changes when anything the builds depend on changes (archetype data, model weights, PlayStyles, learned body)."""
    import hashlib
    w = {k: v for k, v in ccfg["weights"].items() if not str(k).startswith("_")}
    blob = json.dumps([cc, w, ccfg["playstyles"], VERSION], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def build(cfg: dict, cc: Optional[dict] = None, groups: Optional[List[str]] = None, log=print,
          workers: Optional[int] = None, cache: Optional[Path] = None) -> dict:
    """Everything the page shows: per position every archetype ranked, and the full build for each.
    cache: a file with the last result; used again while nothing it depends on has changed."""
    import os
    import time
    t0 = time.time()
    cc = cc or load()
    ccfg = clubs_cfg(cfg)
    sig = signature(cc, ccfg)
    if cache and Path(cache).exists() and not groups:
        try:
            old = json.loads(Path(cache).read_text(encoding="utf-8"))
            if old.get("sig") == sig:
                log(f"Clubs: uendret modell ({sig}), bruker forrige utregning")
                return old
        except (OSError, ValueError):
            pass
    jobs = []
    for g in groups or GROUPS:
        for akey, a in cc["archetypes"].items():
            if (a["group"] == "GK") == (g == "GK"):
                jobs.append((g, akey, akey in cc["groups"][g]))
    jobs.sort(key=lambda j: not j[2])   # the long ones first
    builds: Dict[str, dict] = {}
    n = workers if workers is not None else min(4, os.cpu_count() or 1)

    def run_jobs(todo):
        if n > 1 and len(todo) > 1:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=n, initializer=_init, initargs=(cc, ccfg)) as ex:
                for g, akey, out in ex.map(_task, todo, chunksize=1):
                    builds[f"{g}|{akey}"] = out
        else:
            _init(cc, ccfg)
            for job in todo:
                g, akey, out = _task(job)
                builds[f"{g}|{akey}"] = out
    # play styles: every archetype quickly, the best STYLE_FULL of each style again in full (with the levels)
    sjobs = [(g, akey, False, st["key"]) for g in (groups or GROUPS) for st in styles_of(cc, g)
             for akey, a in cc["archetypes"].items() if (a["group"] == "GK") == (g == "GK")]
    run_jobs(jobs + sjobs)
    # an archetype not made for the position that comes close gets the full search too (and the levels on the way up)
    again = []
    for g in groups or GROUPS:
        made = [builds[f"{g}|{k}"]["igr"] for k in cc["groups"][g] if f"{g}|{k}" in builds]
        bar = max(made) - CLOSE if made else -1e9
        again += [(g, akey, True) for (g2, akey, full) in jobs if g2 == g and not full and builds[f"{g}|{akey}"]["igr"] >= bar]
    for g in groups or GROUPS:
        for st in styles_of(cc, g):
            pre = f"{g}|{st['key']}|"
            rows = sorted(((k[len(pre):], v["igr"]) for k, v in builds.items() if k.startswith(pre)), key=lambda r: -r[1])
            again += [(g, akey, True, st["key"]) for akey, _ in rows[:STYLE_FULL]]
    if again:
        run_jobs(again)
    out_groups = {}
    for g in groups or GROUPS:
        rows = sorted(([k.split("|")[1], v["igr"], 1 if k.split("|")[1] in cc["groups"][g] else 0]
                       for k, v in builds.items() if k.startswith(g + "|") and k.count("|") == 1), key=lambda r: -r[1])
        out_groups[g] = rows
        log(f"Clubs {GROUP_NO[g]}: " + ", ".join(f"{cc['archetypes'][k]['name']} {v:.1f}" for k, v, _ in rows[:3]))
    sgroups: Dict[str, Dict[str, list]] = {}
    for g in groups or GROUPS:
        for st in styles_of(cc, g):
            pre = f"{g}|{st['key']}|"
            rows = sorted(([k[len(pre):], v["igr"], 1 if k[len(pre):] in cc["groups"][g] else 0, v.get("n_igr")]
                           for k, v in builds.items() if k.startswith(pre)), key=lambda r: -r[1])
            sgroups.setdefault(g, {})[st["key"]] = rows
            log(f"Clubs {GROUP_NO[g]}, {st['name']}: " + ", ".join(
                f"{cc['archetypes'][k]['name']} {v:.1f}" for k, v, _, _ in rows[:3]))
    log(f"Clubs: {len(builds)} bygg på {time.time() - t0:.0f} s")
    arch = {k: {"name": a["name"], "group": a["group"], "positions": a["positions"], "sig": a["signature"],
                "attrs": a["attrs"], "specs": [[s["name"], s["ps"], s["req"], s.get("note")] for s in a["specializations"]],
                "sm": a["skill_moves"][:2], "wf": a["weak_foot"][:2], "body": a["body"], "model": a.get("inspired_by")}
            for k, a in cc["archetypes"].items()}
    data = {"sig": sig, "groups": out_groups, "sgroups": sgroups, "builds": builds, "arch": arch,
            "styles": {g: [[st["key"], st["name"]] for st in styles_of(cc, g)] for g in (groups or GROUPS)},
            "labels": {k: v for k, v in ATTRIBUTE_LABELS.items()},
            "group_no": GROUP_NO, "designed": {g: cc["groups"][g] for g in GROUPS},
            "ap": {str(lv): ap_at(cc, lv) for lv in cc["levels"]}, "ap_by_level": cc["ap_by_level"], "pros": cc["pros"],
            "tiers": cc["cost_bands"]}
    if cache and not groups:
        try:
            Path(cache).parent.mkdir(parents=True, exist_ok=True)
            Path(cache).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        except OSError:
            pass
    return data


_HTML = (Path(__file__).resolve().parent / "clubs_page.html")


def render(data: dict) -> str:
    from .report import PAGE_CSS

    def dump(obj) -> str:
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    stamp = html.escape(datetime.now().strftime("%d.%m.%Y kl. %H:%M"))
    return _HTML.read_text(encoding="utf-8").replace("__CSS__", PAGE_CSS).replace("__DATA__", dump(data)).replace(
        "__STAMP__", stamp)


def write(cfg: dict, out_dir: str, log=print, cache: Optional[Path] = None) -> str:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "clubs.html"
    data = build(cfg, log=log, cache=cache)
    path.write_text(render(data), encoding="utf-8")
    log(f"Clubs: {len(data['builds'])} bygg i {path}")
    return str(path)
