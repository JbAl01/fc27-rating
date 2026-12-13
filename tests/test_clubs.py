"""Pro Clubs: the archetype data, AP prices, height and weight, and the build search."""
import copy
import unittest

from fcrating import clubs
from fcrating.model import load_config, rate
from fcrating.schema import OUTFIELD_ATTRIBUTES, Player

CFG = load_config()
CC = clubs.load()
PR = clubs.Prices(CC)
CCFG = clubs.clubs_cfg(CFG)


def arch(key):
    return CC["archetypes"][key]


class TestData(unittest.TestCase):
    def test_every_archetype_has_every_attribute(self):
        for k, a in CC["archetypes"].items():
            want = set(OUTFIELD_ATTRIBUTES) | (set(clubs.GK_KEYS) if a["group"] == "GK" else set())
            self.assertEqual(set(a["attrs"]), want, k)
            for name, (start, cap, tier) in a["attrs"].items():
                self.assertTrue(1 <= start <= cap <= 99 and tier in (0, 1, 2, 3), (k, name))

    def test_prices_give_the_published_ap(self):
        # Pro Clubs HQ / pro11: whole attributes
        self.assertEqual(PR.to(3, 75, 99), 467)    # Spark Acceleration 75 -> 99
        self.assertEqual(PR.to(3, 65, 96), 389)    # Maestro Dribbling 65 -> 96
        self.assertEqual(PR.to(0, 65, 99), 243)    # Maestro Reactions 65 -> 99
        self.assertEqual(PR.to(2, 75, 90), 129)    # Sprint Speed to 90 on Spark and Marauder
        self.assertEqual(PR.to(3, 72, 99), 487)    # Finisher Agility 72 -> 99

    def test_every_specialization_costs_what_is_published(self):
        """Start values, price tiers and the price table together give the AP the sites publish for all 39."""
        for k, a in CC["archetypes"].items():
            for s in a["specializations"]:
                cost = sum(PR.to(a["attrs"][x][2], a["attrs"][x][0], v) for x, v in s["req"].items())
                self.assertEqual(cost, s["ap"], (k, s["name"]))
                for x, v in s["req"].items():
                    self.assertLessEqual(v, a["attrs"][x][1], (k, s["name"], x))

    def test_ap_by_level(self):
        self.assertEqual(clubs.ap_at(CC, 40), 962)
        self.assertEqual(clubs.ap_at(CC, 55), 1419)
        self.assertEqual(clubs.ap_at(CC, 70), 1869)


class TestBody(unittest.TestCase):
    def test_owner_screenshot_maestro_5_7_176_lbs(self):
        sh = clubs.shift(CC, arch("maestro"), 67 * 2.54, 176 * clubs.LBS)
        self.assertEqual(sh, {"acceleration": 1, "agility": 1, "balance": 3, "jumping": -1, "sprint_speed": -3,
                              "strength": -1})

    def test_smallest_maestro_and_lighter_boss(self):
        self.assertEqual(clubs.shift(CC, arch("maestro"), 162, 65),
                         {"acceleration": 6, "agility": 6, "balance": 2, "jumping": -6, "sprint_speed": -2,
                          "strength": -6})
        self.assertEqual(clubs.shift(CC, arch("boss"), 196, 80), {"balance": -4, "sprint_speed": 4})
        self.assertEqual(clubs.shift(CC, arch("spark"), 175, 70), {})

    def test_keeper_heavier_and_taller(self):
        sh = clubs.shift(CC, arch("shot_stopper"), 197, 100)   # from 188 cm / 90 kg: 9 cm = 3 steps, 10 kg = 2
        self.assertEqual(sh["strength"], 3 + 2)
        self.assertEqual(sh["gk_handling"], -3 + 2)
        self.assertEqual(sh["acceleration"], -3 - 2)
        self.assertEqual(sh["gk_diving"], 3 - 2)

    def test_heights_in_whole_inches(self):
        h = clubs.heights(arch("finisher"))
        self.assertEqual(h[0][0], 65)            # 5'5"
        self.assertEqual(h[-1], (75, 190))       # 6'3", the archetype's 190 cm
        self.assertEqual(clubs.ft_in(67), "5'7\"")


class TestSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = clubs.search(CC, PR, "finisher", "ST", CCFG, 70, full=False)

    def test_build_stays_within_budget_and_caps(self):
        b, a = self.b, arch("finisher")
        spent = sum(PR.to(a["attrs"][k][2], a["attrs"][k][0], v) for k, v in b["alloc"].items())
        spent += clubs.stars_cost(a["skill_moves"], a["skill_moves"][0], b["sm"])
        spent += clubs.stars_cost(a["weak_foot"], a["weak_foot"][0], b["wf"])
        self.assertEqual(spent, b["spent"])
        self.assertLessEqual(spent, 1869)
        for k, v in b["alloc"].items():
            self.assertLessEqual(v, a["attrs"][k][1])

    def test_specialization_and_playstyles_are_legal(self):
        b, a = self.b, arch("finisher")
        if b["spec"]:
            s = next(x for x in a["specializations"] if x["name"] == b["spec"])
            for k, v in s["req"].items():
                self.assertGreaterEqual(b["alloc"][k], v)
            self.assertIn(s["ps"], b["plus"])
            self.assertNotIn(b["drop"], b["plus"] + b["base"])
        names = b["plus"] + b["base"] + b["reg"]
        self.assertEqual(len(names), len(set(names)))
        self.assertLessEqual(len(b["reg"]), 4)

    def test_same_igr_as_the_model(self):
        """The search's numbers are model.rate's (with what a human-controlled Pro does not use taken out)."""
        b = self.b
        bd = b["bd"]
        p = Player(name="Clubs Pro", position="ST", attributes={k: float(v) for k, v in bd.attrs(b["alloc"]).items()},
                   height_cm=b["cm"], weight_kg=round(b["kg"], 1), gender="M", weak_foot=b["wf"], skill_moves=b["sm"],
                   playstyles=b["base"] + b["reg"], playstyles_plus=b["plus"], roles={})
        self.assertAlmostEqual(rate(p, CCFG, groups=["ST"])["by_group"]["ST"]["igr"], round(b["igr"], 1), places=1)

    def test_no_run_ai_or_att_position_for_a_human_pro(self):
        bd = self.b["bd"]
        al = dict(self.b["alloc"])
        args = (self.b["sm"], self.b["wf"], self.b["base"], self.b["plus"], self.b["reg"])
        v0 = bd.igr(al, *args)
        al["positioning"] = max(1, al["positioning"] - 30)
        self.assertAlmostEqual(bd.igr(al, *args), v0, places=6)
        for g, bl in CCFG["weights"]["blend"].items():
            if isinstance(bl, dict):
                self.assertFalse(bl.get("run"), g)
        self.assertTrue(CFG["weights"]["blend"]["ST"].get("run"))   # the cards keep it

    def test_lower_level_costs_less(self):
        b40 = clubs.search(CC, PR, "finisher", "ST", CCFG, 40, body=(self.b["cm"], self.b["kg"]))
        self.assertLessEqual(b40["spent"], 962)
        self.assertLess(b40["igr"], self.b["igr"])

    def test_clubs_cfg_leaves_the_model_alone(self):
        before = copy.deepcopy(CFG["weights"]["skill"]["ST"])
        clubs.clubs_cfg(CFG)
        self.assertEqual(CFG["weights"]["skill"]["ST"], before)


class TestStyles(unittest.TestCase):
    def style(self, g, key):
        return next(x for x in clubs.styles_of(CC, g) if x["key"] == key)

    def test_style_leaves_the_model_alone(self):
        before = copy.deepcopy((CCFG["weights"]["blend"]["ST"], CCFG["weights"]["skill"]["ST"]))
        sc = clubs.style_cfg(CCFG, "ST", self.style("ST", "avslutter"))
        self.assertEqual((CCFG["weights"]["blend"]["ST"], CCFG["weights"]["skill"]["ST"]), before)
        self.assertGreater(sc["weights"]["skill"]["ST"]["finishing"], before[1]["finishing"])

    def test_only_existing_weights(self):
        """A style only multiplies weights the position has (nothing new is scored), except the air duel."""
        for g in clubs.GROUPS:
            for st in clubs.styles_of(CC, g):
                for k in st.get("skill", {}):
                    self.assertIn(k, CFG["weights"]["skill"][g], (g, st["key"], k))
                for k in st.get("blend", {}):
                    self.assertTrue(CFG["weights"]["blend"][g].get(k), (g, st["key"], k))

    def test_target_man_is_built_taller(self):
        plain = clubs.search(CC, PR, "finisher", "ST", CCFG, 70, full=False, try_specs=False)
        tcfg = clubs.style_cfg(CCFG, "ST", self.style("ST", "target"))
        tall = clubs.search(CC, PR, "finisher", "ST", tcfg, 70, full=False, try_specs=False)
        self.assertGreaterEqual(tall["cm"], plain["cm"] + 8)
        self.assertGreater(tall["alloc"]["heading_accuracy"], plain["alloc"]["heading_accuracy"])


class TestPage(unittest.TestCase):
    def test_keeper_page(self):
        data = clubs.build(CFG, groups=["GK"], log=lambda *a: None, workers=1)
        self.assertEqual(sorted(r[0] for r in data["groups"]["GK"]), ["shot_stopper", "sweeper_keeper"])
        b = data["builds"]["GK|" + data["groups"]["GK"][0][0]]
        self.assertTrue(b["lvs"] and b["heights"] and b["wbands"] and b["path"])
        self.assertLessEqual(sum(x[2] for x in b["path"]), 1869)
        for key, _ in data["styles"]["GK"]:
            top = data["sgroups"]["GK"][key][0][0]
            self.assertIsNotNone(data["builds"][f"GK|{key}|{top}"]["n_igr"])
        page = clubs.render(data)
        self.assertIn('<a href="clubs.html" class="on" aria-current="page">Clubs</a>', page)
        self.assertNotIn("__DATA__", page)


if __name__ == "__main__":
    unittest.main()
