# optimizer.py — Mode C only (subjects + daily hours), Rule-1 variety, deadline priority (DL), explicit slots
import random
from collections import Counter
from copy import deepcopy
import math

def _m(h, m=0): return h*60 + m

EXPLICIT_SLOTS = [
    {"idx": 0, "start": _m(6),  "end": _m(8),  "label": "06:00–08:00", "is_break": False, "break_name": None,    "capacity": 1},
    {"idx": 1, "start": _m(8),  "end": _m(9),  "label": "08:00–09:00", "is_break": True,  "break_name": "Breakfast","capacity": 0},
    {"idx": 2, "start": _m(9),  "end": _m(11), "label": "09:00–11:00", "is_break": False, "break_name": None,    "capacity": 1},
    {"idx": 3, "start": _m(11), "end": _m(13), "label": "11:00–13:00", "is_break": False, "break_name": None,    "capacity": 1},
    {"idx": 4, "start": _m(13), "end": _m(14), "label": "13:00–14:00", "is_break": True,  "break_name": "Lunch",  "capacity": 0},
    {"idx": 5, "start": _m(14), "end": _m(16), "label": "14:00–16:00", "is_break": False, "break_name": None,    "capacity": 1},
    {"idx": 6, "start": _m(16), "end": _m(18), "label": "16:00–18:00", "is_break": True,  "break_name": "Rest",   "capacity": 0},
    {"idx": 7, "start": _m(18), "end": _m(20), "label": "18:00–20:00", "is_break": False, "break_name": None,    "capacity": 1},
    {"idx": 8, "start": _m(20), "end": _m(21), "label": "20:00–21:00", "is_break": True,  "break_name": "Dinner", "capacity": 0},
    {"idx": 9, "start": _m(21), "end": _m(23), "label": "21:00–23:00", "is_break": False, "break_name": None,    "capacity": 1},
]

DAYS = list(range(1, 8))
DAY_NAMES = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]

DAILY_SLOTS   = EXPLICIT_SLOTS
SLOT_INDEXES  = [s["idx"] for s in DAILY_SLOTS]
STUDY_SLOTS   = [s["idx"] for s in DAILY_SLOTS if not s["is_break"]]
BREAK_SLOTS   = [s["idx"] for s in DAILY_SLOTS if s["is_break"]]

# weights
W = {
    "missing_units": 12,     # unmet subject target (A/C)
    "after_deadline": 8,     # unit after its deadline
    "overcap": 6,            # slot over capacity (shouldn't happen)
    "hard_adj": 2,           # hard-hard consecutive in a day
    "balance": 1,            # spread total hours over week
    "over_day_cap": 6,       # exceed daily available hours
    "under_day_cap": 0.5,    # gently encourage to use daily capacity
    "variety_shortfall": 6,  # Rule-1: fewer than 2 different subjects in a day (if 2+ slots used possible)
    "morning_bias_bonus": -0.6, # reward hard subject in 06–08 / 09–11
}

MORNING_SLOTS = {0, 2}  # 06–08 and 09–11

def hours_to_units_2h(hours_needed):
    hours_needed = max(0, int(hours_needed))
    return math.ceil(hours_needed / 2.0)

def make_units(subjects):
    units = []
    for subj in subjects:
        need_units = hours_to_units_2h(subj["hours_needed"])
        units.extend([subj["name"]] * need_units)
    random.shuffle(units)
    return units

def empty_plan():
    return {d: {si: [] for si in SLOT_INDEXES} for d in DAYS}

def score_plan(plan, subjects, day_caps):
    subj_by_name = {s["name"]: s for s in subjects}
    total = 0
    scheduled_unit_counts = Counter()
    daily_study_hours = {d: 0 for d in DAYS}  # hours (2 per filled study slot)

    slot_overcap_pen = after_deadline_pen = hard_adj_pen = 0
    morning_bonus = 0
    variety_pen = 0

    for d in DAYS:
        last_subject = None
        used_slots = 0
        for si in STUDY_SLOTS:
            bucket = plan[d][si]
            cap = DAILY_SLOTS[si]["capacity"]
            if len(bucket) > cap:
                slot_overcap_pen += W["overcap"] * (len(bucket) - cap)

            if len(bucket) > 0:
                used_slots += 1
                daily_study_hours[d] += 2
                subj = bucket[0]
                scheduled_unit_counts[subj] += 1
                srec = subj_by_name[subj]

                # deadlines (DL higher priority than variety)
                if srec.get("deadline_day") and d > srec["deadline_day"]:
                    after_deadline_pen += W["after_deadline"]

                # morning bias
                if si in MORNING_SLOTS and srec.get("difficulty", 3) >= 4:
                    morning_bonus += W["morning_bias_bonus"]

                last_subject = subj

        # Rule-1 variety: at least 2 different subjects per day when feasible within cap
        # DL priority: we won't force adding a second subject if all remaining candidate subjects would violate deadlines
        if used_slots >= 2 or (day_caps[d-1] >= 4):  # need space for 2 slots (2x2h) to be feasible
            subjects_today = [plan[d][si][0] for si in STUDY_SLOTS if plan[d][si]]
            if len(set(subjects_today)) < 2:
                # Check DL feasibility: is there at least one subject that could appear on day d without breaking DL?
                feasible_exists = any(
                    (s["deadline_day"] is None or d <= int(s["deadline_day"]))
                    for s in subjects
                )
                if feasible_exists:
                    variety_pen += W["variety_shortfall"]

    # missing units penalty (must meet subject totals)
    for s in subjects:
        need_units = hours_to_units_2h(s["hours_needed"])
        have_units = scheduled_unit_counts[s["name"]]
        if have_units < need_units:
            total += W["missing_units"] * (need_units - have_units)

    # hard adjacency (same-day consecutive hard subjects)
    hard_in_slot = {d: {si: False for si in STUDY_SLOTS} for d in DAYS}
    ordered = [si for si in SLOT_INDEXES if si in STUDY_SLOTS]
    for d in DAYS:
        for si in STUDY_SLOTS:
            if plan[d][si]:
                n = plan[d][si][0]
                hard_in_slot[d][si] = (subj_by_name[n]["difficulty"] >= 4)
        for i in range(len(ordered)-1):
            a, b = ordered[i], ordered[i+1]
            if hard_in_slot[d][a] and hard_in_slot[d][b]:
                hard_adj_pen += W["hard_adj"]

    # weekly balance
    vals = list(daily_study_hours.values())
    balance_pen = (max(vals) - min(vals)) if vals else 0

    # daily capacities
    cap_over_pen = cap_under_pen = 0
    for d, cap in enumerate(day_caps, start=1):
        used = daily_study_hours[d]
        if used > cap:
            cap_over_pen += W["over_day_cap"] * (used - cap)
        else:
            cap_under_pen += W["under_day_cap"] * (cap - used)

    total += slot_overcap_pen + after_deadline_pen + hard_adj_pen + balance_pen + cap_over_pen + cap_under_pen + variety_pen
    total += morning_bonus  # bonus is negative weight already
    return total

def random_initial_plan(subjects, day_caps):
    # Greedy seed: fill days up to caps cycling subjects (better start for Rule-1)
    units_pool = make_units(subjects)
    plan = empty_plan()
    day_used = {d: 0 for d in DAYS}

    # ensure at least 2 subjects variety seed when cap allows
    subj_idx = 0
    for d in DAYS:
        cap = day_caps[d-1]
        while day_used[d] + 2 <= cap and units_pool:
            plan[d][2 if day_used[d]==0 and 2 in STUDY_SLOTS else 0]  # no-op; keep consistent order
            # pick next subject different from last used on this day (if possible)
            pick = None
            tried = set()
            while units_pool and len(tried) < len(units_pool):
                cand = units_pool[subj_idx % len(units_pool)]
                subj_idx += 1
                if cand not in tried:
                    pick = cand
                    tried.add(cand)
                    break
            if pick is None:
                break
            # place into first free study slot of the day
            for si in STUDY_SLOTS:
                if len(plan[d][si]) == 0 and (day_used[d] + 2) <= cap:
                    plan[d][si] = [pick]
                    day_used[d] += 2
                    units_pool.remove(pick)
                    break
    return plan

def neighbors(plan):
    all_cells = [(d, si) for d in DAYS for si in STUDY_SLOTS]
    filled = [(d, si) for (d, si) in all_cells if len(plan[d][si]) > 0]
    empty  = [(d, si) for (d, si) in all_cells if len(plan[d][si]) == 0]
    if not filled:
        return []

    neighs = []
    # move
    for _ in range(20):
        if not empty: break
        d1, s1 = random.choice(filled)
        d2, s2 = random.choice(empty)
        if (d1, s1) == (d2, s2):
            continue
        newp = deepcopy(plan)
        unit = newp[d1][s1].pop(0)
        newp[d2][s2].append(unit)
        neighs.append(newp)
    # swap
    for _ in range(20):
        if len(filled) < 2: break
        (d1, s1) = random.choice(filled)
        (d2, s2) = random.choice(filled)
        if (d1, s1) == (d2, s2):
            continue
        newp = deepcopy(plan)
        newp[d1][s1][0], newp[d2][s2][0] = newp[d2][s2][0], newp[d1][s1][0]
        neighs.append(newp)

    return neighs

def hill_climb(subjects, day_caps, restarts=12, max_iters=350):
    best_plan = None
    best_score = float("inf")

    for _ in range(restarts):
        current = random_initial_plan(subjects, day_caps)
        current_score = score_plan(current, subjects, day_caps)

        for _ in range(max_iters):
            neighs = neighbors(current)
            if not neighs:
                break
            scored = [(score_plan(n, subjects, day_caps), n) for n in neighs]
            scored.sort(key=lambda x: x[0])
            if scored and scored[0][0] < current_score:
                current_score, current = scored[0]
            else:
                break

        if current_score < best_score:
            best_plan, best_score = current, current_score

    return best_plan, best_score

def build_plan(input_payload):
    subjects = input_payload["subjects"]
    for s in subjects:
        s["difficulty"] = max(1, min(5, int(s.get("difficulty", 3))))
        s["hours_needed"] = int(s.get("hours_needed", 1))
        if s.get("deadline_day") is not None:
            s["deadline_day"] = int(s["deadline_day"])

    dh = input_payload.get("day_hours") or []
    if len(dh) != 7:
        raise ValueError("Provide 7 values for daily hours (Mon..Sun).")
    day_caps = [int(x) for x in dh]

    plan, score = hill_climb(subjects, day_caps, restarts=12, max_iters=350)

    meta = {
        "days": DAYS,
        "day_names": DAY_NAMES,
        "slot_indexes": SLOT_INDEXES,
        "slots": DAILY_SLOTS,
        "study_slots": STUDY_SLOTS,
        "break_slots": BREAK_SLOTS,
    }
    return {"plan": plan, "score": score, "meta": meta}

