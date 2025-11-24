"""
FINAL WIDE-CANDIDATE solver.py — ML-guided scalable timetable solver (current rule)

Key points:
- Keeps current rule: theory classes_per_week = credit; lab classes_per_week = base+2
- Larger candidate pools so multiple weekly sessions can be placed
- JSON-safe writer and robust background worker
- Global safety cap to avoid explosion on extremely large datasets
"""

import multiprocessing
# set spawn to be safe on Windows and avoid fork-related issues
try:
    multiprocessing.set_start_method("spawn", force=True)
except RuntimeError:
    # start method already set, ignore
    pass

import os
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "AITTGen.settings")
django.setup()

import time
import json
import traceback
import random
from collections import defaultdict
from datetime import datetime
from multiprocessing import Process
from pathlib import Path
from typing import Dict, Any

import numpy as np
import joblib
from ortools.sat.python import cp_model

# ---------------------------------------------------------------------------
# CONFIG — widen candidate pools
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parents[1]
MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "tt_model.joblib"

# Per-group (section,course) raw enumeration cap (bigger)
MAX_RAW_PER_GROUP = 2000

# Keep more candidates per group so CP-SAT can pick multiple weekly sessions
TOP_N = 50
MIN_CANDIDATE_MULTIPLIER = 5

# Limits and safety
SYNTHETIC_SAMPLES = 1000
MAX_TIME_SECONDS = 45
NUM_WORKERS = 8
GLOBAL_MAX_RAW_CANDIDATES = 1_500_000  # global safety cap

# Relaxation: allow missing class-hours (soft)
ALLOW_RELAXATION = True
RELAX_PENALTY_PER_MISSING = 10000

# Random seed
RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def ensure_model_dir():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

def time_to_minutes(t_str):
    parts = t_str.split(":")
    return int(parts[0]) * 60 + int(parts[1])

def contiguous_groups(slot_times):
    if not slot_times:
        return []
    groups = []
    n = len(slot_times)
    i = 0
    while i < n:
        start = i
        j = i
        while j + 1 < n:
            end_j = time_to_minutes(slot_times[j][1])
            start_j1 = time_to_minutes(slot_times[j + 1][0])
            if end_j == start_j1:
                j += 1
            else:
                break
        groups.append((start, j - start + 1))
        i = j + 1
    return groups

# ---------------------------------------------------------------------------
# Export DB -> solver data
# ---------------------------------------------------------------------------
def export_input_data(min_slots_default=10) -> Dict[str, Any]:
    from admin_side.models import Course, Room, Section, Meeting
    from admin_side.models import Faculty as FacultyModel

    meetings_qs = list(Meeting.objects.all().order_by("day", "slot_start"))
    if meetings_qs:
        days = []
        slots_by_day = {}
        for m in meetings_qs:
            d = m.day
            if d not in days:
                days.append(d)
                slots_by_day[d] = []
            slots_by_day[d].append((m.slot_start.strftime("%H:%M"), m.slot_end.strftime("%H:%M")))
        slots_per_day = max(len(v) for v in slots_by_day.values()) if slots_by_day else min_slots_default
        continuous_blocks = {d: contiguous_groups(stimes) for d, stimes in slots_by_day.items()}
    else:
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        slots_per_day = min_slots_default
        slots_by_day = {d: [(f"{8+i:02d}:00", f"{9+i:02d}:00") for i in range(slots_per_day)] for d in days}
        continuous_blocks = {d: [(0, slots_per_day)] for d in days}

    # Sections
    sections = []
    section_size = {}
    section_objects = Section.objects.select_related("department_name", "semester").all()
    for sec in section_objects:
        sid = str(sec.section_id)
        sections.append(sid)
        section_size[sid] = sec.section_capacity or 0

    # Courses — keep current rule
    courses = {}
    course_objects = Course.objects.select_related("semester", "department").all()
    for c in course_objects:
        cid = str(c.courseid)
        inst = (c.instruction_mode or "").lower()
        credit = int(getattr(c, "credit", 0) or 0)
        if inst in ("theory", "online"):
            duration = 1
            classes_per_week = credit if credit > 0 else 1
            req_type = ["Theory"]
        else:
            duration = 2
            base = max(1, credit // 2)
            classes_per_week = base + 2
            req_type = ["Lab"]
        courses[cid] = {
            "credit": credit,
            "instruction": inst,
            "duration": duration,
            "classes_per_week": classes_per_week,
            "required_room_types": req_type,
            "department": c.department.dept_id if c.department else None,
            "semester": c.semester.sem_number if c.semester else None,
            "title": getattr(c, "course_name", cid),
        }

    # secs_by_dept_sem
    secs_by_dept_sem = defaultdict(list)
    for sec in section_objects:
        try:
            key = (sec.department_name.dept_id, sec.semester.sem_number)
            secs_by_dept_sem[key].append(str(sec.section_id))
        except Exception:
            continue

    # Rooms
    rooms = {}
    for r in Room.objects.prefetch_related("courses").all():
        rid = str(r.room_id)
        allowed = [str(cc.courseid) for cc in r.courses.all()]
        rtype = "Lab" if str(r.category).lower().startswith("lab") else "Theory"
        rooms[rid] = {"capacity": r.capacity or 0, "types": [rtype], "allowed_courses": allowed}

    # Teachers
    teachers = {}
    for f in FacultyModel.objects.all():
        tid = str(f.faculty_id)
        qualified = []
        for p in ("preference1", "preference2", "preference3"):
            obj = getattr(f, p, None)
            if obj:
                try:
                    qualified.append(str(obj.courseid))
                except Exception:
                    continue
        if not qualified:
            qualified = [str(cc) for cc in courses.keys()]
        teachers[tid] = {"qualified": set(qualified)}

    return {
        "days": days,
        "slots_per_day": slots_per_day,
        "slots_by_day": slots_by_day,
        "continuous_blocks": continuous_blocks,
        "sections": sections,
        "section_size": section_size,
        "courses": courses,
        "rooms": rooms,
        "teachers": teachers,
        "secs_by_dept_sem": secs_by_dept_sem,
    }

# ---------------------------------------------------------------------------
# Feature builder + synthetic data
# ---------------------------------------------------------------------------
def build_feature_row(section, course_id, day, start_slot, room_id, teacher_id, data):
    courses = data["courses"]
    rooms = data["rooms"]
    teachers = data["teachers"]
    section_size = data["section_size"]
    slots_per_day = data["slots_per_day"]

    c = courses[course_id]
    r = rooms[room_id]
    t = teachers[teacher_id]

    feat = {
        "course_type_theory": 1 if c.get("instruction") == "theory" else 0,
        "course_type_practical": 1 if c.get("instruction") not in ("theory", "online") else 0,
        "classes_per_week": c.get("classes_per_week", 1),
        "duration": c.get("duration", 1),
        "section_size": section_size.get(section, 0),
        "room_capacity": r.get("capacity", 0),
        "room_capacity_ratio": section_size.get(section, 0) / max(1, r.get("capacity", 1)),
        "room_is_lab": 1 if "Lab" in r.get("types", []) else 0,
        "room_is_theory": 1 if "Theory" in r.get("types", []) else 0,
        "teacher_num_qualified": len(t.get("qualified", [])),
        "slot_index": start_slot,
        "slot_from_end": (slots_per_day - 1) - start_slot,
        "day_index": data["days"].index(day) if day in data["days"] else 0,
        "teacher_prefers_course": 1 if course_id in t.get("qualified", []) else 0,
    }
    feat_names = sorted(feat.keys())
    return np.array([feat[k] for k in feat_names], dtype=float), feat_names

def generate_synthetic_training_data(data, n_samples=SYNTHETIC_SAMPLES, seed=RANDOM_SEED):
    random.seed(seed)
    np.random.seed(seed)

    X, y = [], []
    sections = data["sections"]
    courses = data["courses"]
    rooms = data["rooms"]
    teachers = data["teachers"]
    days = data["days"]
    slots_per_day = data["slots_per_day"]

    if not sections or not courses or not rooms or not teachers:
        return np.empty((0, 0)), np.array([])

    for _ in range(n_samples):
        s = random.choice(sections)
        c_id = random.choice(list(courses.keys()))
        c = courses[c_id]
        dur = int(c.get("duration", 1) or 1)
        day = random.choice(days)
        start_slot = random.randrange(0, max(1, slots_per_day - dur + 1))
        r_id = random.choice(list(rooms.keys()))
        t_id = random.choice(list(teachers.keys()))
        feat_arr, _ = build_feature_row(s, c_id, day, start_slot, r_id, t_id, data)

        score = 0.0
        sec_size = data["section_size"].get(s, 0)
        cap = rooms[r_id]["capacity"] or 1
        ratio = sec_size / max(1, cap)
        score += 1.0 - abs(1.0 - ratio)
        if any(rt in rooms[r_id]["types"] for rt in c.get("required_room_types", [])):
            score += 1.0
        kval = len(teachers[t_id]["qualified"])
        score += max(0, (20 - kval) / 20.0)
        score += (slots_per_day - start_slot) / (2.0 * slots_per_day)
        if cap < sec_size:
            score -= 2.0
        score += np.random.normal(scale=0.1)

        X.append(feat_arr)
        y.append(score)

    return np.vstack(X), np.array(y, dtype=float)

def train_or_load_model(data):
    ensure_model_dir()
    if MODEL_PATH.exists():
        try:
            m = joblib.load(MODEL_PATH)
            print("[ML] Loaded model from", MODEL_PATH)
            return m
        except Exception as e:
            print("[ML] Failed to load model:", e)

    X, y = generate_synthetic_training_data(data)
    if X.size == 0 or len(y) == 0:
        print("[ML] Not enough data to train, skipping ML.")
        return None

    from sklearn.ensemble import RandomForestRegressor
    from sklearn.model_selection import train_test_split

    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.15, random_state=RANDOM_SEED)
    model = RandomForestRegressor(n_estimators=100, random_state=RANDOM_SEED, n_jobs=-1)
    model.fit(X_train, y_train)
    try:
        score = model.score(X_val, y_val)
        print(f"[ML] model R^2 on val: {score:.3f}")
    except Exception:
        pass
    joblib.dump(model, MODEL_PATH)
    print("[ML] Model trained and saved to", MODEL_PATH)
    return model

# ---------------------------------------------------------------------------
# Main solver: enumerate -> score -> prune -> CP-SAT solve
# ---------------------------------------------------------------------------
def build_and_solve_ml(data: Dict[str, Any], max_time_seconds=MAX_TIME_SECONDS, top_n=TOP_N,
                       min_group_multiplier=MIN_CANDIDATE_MULTIPLIER, use_ml=True, debug=False):
    days = data["days"]
    slots_per_day = data["slots_per_day"]
    continuous_blocks = data.get("continuous_blocks", {})
    sections = data["sections"]
    section_size = data["section_size"]
    courses = data["courses"]
    rooms = data["rooms"]
    teachers = data["teachers"]
    secs_by_dept_sem = data.get("secs_by_dept_sem", {})

    model = train_or_load_model(data) if use_ml else None

    raw_candidate_keys = []
    candidate_feats = {}
    grouped_counts = defaultdict(int)

    # Enumerate candidates (wider pools)
    for c_id, c in courses.items():
        dept = c.get("department"); sem = c.get("semester")
        dur = int(c.get("duration", 1) or 1)
        target_sections = secs_by_dept_sem.get((dept, sem), []) or sections

        # iterate all sections (but cap raw per group)
        for s in target_sections:
            for d in days:
                blocks = continuous_blocks.get(d, [(0, slots_per_day)])
                for (block_start, block_len) in blocks:
                    if block_len < dur:
                        continue
                    # iterate all possible starts in the block
                    for start in range(block_start, block_start + block_len - dur + 1):
                        # break early if too many raw candidates globally
                        if len(raw_candidate_keys) >= GLOBAL_MAX_RAW_CANDIDATES:
                            break
                        # iterate all rooms (no small subset)
                        for r_id, r in rooms.items():
                            # capacity check
                            if r["capacity"] < section_size.get(s, 0):
                                continue
                            # allowed_courses check (if non-empty)
                            if r["allowed_courses"] and (c_id not in r["allowed_courses"]):
                                continue
                            # iterate all teachers (no small subset)
                            for t_id, t in teachers.items():
                                if c_id not in t["qualified"]:
                                    continue
                                # per-group cap
                                if grouped_counts[(s, c_id)] >= MAX_RAW_PER_GROUP:
                                    break
                                key = (s, c_id, d, start, r_id, t_id)
                                try:
                                    farr, _ = build_feature_row(s, c_id, d, start, r_id, t_id, data)
                                except Exception:
                                    continue
                                raw_candidate_keys.append(key)
                                candidate_feats[key] = farr
                                grouped_counts[(s, c_id)] += 1
                            if grouped_counts[(s, c_id)] >= MAX_RAW_PER_GROUP:
                                break
                        if grouped_counts[(s, c_id)] >= MAX_RAW_PER_GROUP:
                            break
                    if len(raw_candidate_keys) >= GLOBAL_MAX_RAW_CANDIDATES:
                        break
                if len(raw_candidate_keys) >= GLOBAL_MAX_RAW_CANDIDATES:
                    break
            if len(raw_candidate_keys) >= GLOBAL_MAX_RAW_CANDIDATES:
                break
        if len(raw_candidate_keys) >= GLOBAL_MAX_RAW_CANDIDATES:
            if debug:
                print("[DEBUG] reached GLOBAL_MAX_RAW_CANDIDATES cap:", GLOBAL_MAX_RAW_CANDIDATES)
            break

    if debug:
        print("[DEBUG] raw candidate count:", len(raw_candidate_keys))

    if not raw_candidate_keys:
        return {"status": "infeasible", "message": "No raw candidates (rooms/teachers/sections mismatched)", "diagnostics": {}}

    # If we exceeded GLOBAL_MAX_RAW_CANDIDATES by collection (unlikely due to break checks),
    # sample evenly per group to reduce memory — but we already enforced cap above.
    if len(raw_candidate_keys) > GLOBAL_MAX_RAW_CANDIDATES:
        if debug:
            print("[DEBUG] sampling down raw candidates from", len(raw_candidate_keys), "to", GLOBAL_MAX_RAW_CANDIDATES)
        raw_candidate_keys = random.sample(raw_candidate_keys, GLOBAL_MAX_RAW_CANDIDATES)
        # rebuild candidate_feats accordingly
        candidate_feats = {k: candidate_feats[k] for k in raw_candidate_keys}

    # Score candidates
    if model is not None:
        feats_matrix = np.vstack([candidate_feats[k] for k in raw_candidate_keys])
        try:
            scores = model.predict(feats_matrix)
        except Exception as e:
            print("[ML] predict failed:", e)
            scores = np.zeros(len(raw_candidate_keys), dtype=float)
    else:
        scores = np.zeros(len(raw_candidate_keys), dtype=float)
        for i, k in enumerate(raw_candidate_keys):
            s, c_id, d, st, r_id, t_id = k
            sec_size = section_size.get(s, 0)
            cap = rooms[r_id]["capacity"] or 1
            scores[i] = 1.0 - abs(1.0 - (sec_size / max(1, cap)))
            if any(rt in rooms[r_id]["types"] for rt in courses[c_id].get("required_room_types", [])):
                scores[i] += 1.0

    # Group & prune — ensure we request enough per class_per_week
    grouped = defaultdict(list)
    for k, sc in zip(raw_candidate_keys, scores):
        grouped[(k[0], k[1])].append((sc, k))

    pruned = []
    per_group_stats = {}
    for grp, items in grouped.items():
        s, c_id = grp
        cpw = int(courses[c_id].get("classes_per_week", 1) or 1)
        items.sort(reverse=True, key=lambda t: t[0])
        # request at least TOP_N, but also cpw * MIN_CANDIDATE_MULTIPLIER
        min_needed = max(top_n, cpw * min_group_multiplier, cpw * 3)
        chosen = items[:min_needed] if len(items) >= min_needed else items[:]
        pruned.extend([k for _, k in chosen])
        per_group_stats[grp] = {"raw": len(items), "kept": len(chosen), "requested_min": min_needed}

    pruned = list(dict.fromkeys(pruned))
    if debug:
        print("[DEBUG] pruned candidates:", len(pruned))

    # Build CP vars
    model_cp = cp_model.CpModel()
    x = {}
    course_vars_by_section = defaultdict(list)

    for k in pruned:
        s, c_id, d, start, r_id, t_id = k
        dur = int(courses.get(c_id, {}).get("duration", 1) or 1)
        if dur < 1:
            dur = 1
        if start < 0 or start + dur > slots_per_day:
            continue
        var = model_cp.NewBoolVar(f"x_s{s}_c{c_id}_d{d}_st{start}_r{r_id}_t{t_id}")
        x[k] = var
        course_vars_by_section[(s, c_id)].append(var)

    if debug:
        print(f"[DEBUG] CP variables built: {len(x)}")

    # Build occupancy index for exclusivity
    occ_index = defaultdict(list)
    for k, var in x.items():
        s, c_id, d, start, r_id, t_id = k
        dur = int(courses.get(c_id, {}).get("duration", 1) or 1)
        end_slot = min(start + dur, slots_per_day)
        for slot in range(start, end_slot):
            occ_index[("section", s, d, slot)].append(var)
            occ_index[("teacher", t_id, d, slot)].append(var)
            occ_index[("room", r_id, d, slot)].append(var)

    # Add exclusivity constraints
    for s in sections:
        for d in days:
            for slot in range(slots_per_day):
                group = occ_index.get(("section", s, d, slot))
                if group:
                    model_cp.Add(sum(group) <= 1)

    for t_id in teachers.keys():
        for d in days:
            for slot in range(slots_per_day):
                group = occ_index.get(("teacher", t_id, d, slot))
                if group:
                    model_cp.Add(sum(group) <= 1)

    for r_id in rooms.keys():
        for d in days:
            for slot in range(slots_per_day):
                group = occ_index.get(("room", r_id, d, slot))
                if group:
                    model_cp.Add(sum(group) <= 1)

    # Weekly hours per (section,course) -> equality or soft miss var
    missing_vars = []
    for c_id, c in courses.items():
        cpw = int(c.get("classes_per_week", 1) or 1)
        if cpw < 0:
            cpw = 0
        dept = c.get("department"); sem = c.get("semester")
        target_sections = secs_by_dept_sem.get((dept, sem), []) or sections
        for s in target_sections:
            vars_for_course = course_vars_by_section.get((s, c_id), [])
            if not vars_for_course:
                if ALLOW_RELAXATION:
                    miss = model_cp.NewIntVar(0, cpw, f"miss_s{s}_c{c_id}")
                    model_cp.Add(miss == cpw)
                    missing_vars.append(miss)
                else:
                    return {"status": "infeasible", "message": f"No candidates for course {c_id} section {s}"}
            else:
                assigned = model_cp.NewIntVar(0, len(vars_for_course), f"assigned_s{s}_c{c_id}")
                model_cp.Add(assigned == sum(vars_for_course))
                if ALLOW_RELAXATION:
                    miss = model_cp.NewIntVar(0, cpw, f"miss_s{s}_c{c_id}")
                    model_cp.Add(assigned + miss == cpw)
                    missing_vars.append(miss)
                else:
                    model_cp.Add(assigned == cpw)

    # Objective: maximize scores - penalties for missing
    raw_score_map = {k: s for k, s in zip(raw_candidate_keys, scores)}
    score_map = {k: raw_score_map.get(k, 0.0) for k in pruned}
    pruned_for_obj = [k for k in pruned if k in x]

    if pruned_for_obj:
        scs2 = np.array([score_map.get(k, 0.0) for k in pruned_for_obj], dtype=float)
        min_sc2 = float(np.min(scs2))
        shifted2 = scs2 - min_sc2
        max_sc2 = float(np.max(shifted2)) if np.max(shifted2) > 0 else 1.0
        scaled = [int(round((v / max_sc2) * 1000)) for v in shifted2]
    else:
        scaled = []

    obj_terms = []
    for k, w in zip(pruned_for_obj, scaled):
        obj_terms.append(w * x[k])

    if ALLOW_RELAXATION and missing_vars:
        penalty = int(RELAX_PENALTY_PER_MISSING)
        for mv in missing_vars:
            obj_terms.append(-penalty * mv)

    model_cp.Maximize(sum(obj_terms))

    # Solve
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_time_seconds
    solver.parameters.num_search_workers = NUM_WORKERS
    start = datetime.now()
    try:
        status = solver.Solve(model_cp)
    except KeyboardInterrupt:
        elapsed = (datetime.now() - start).total_seconds()
        return {"status": "interrupted", "diagnostics": {"elapsed": elapsed, "vars": len(x), "pruned": len(pruned), "raw": len(raw_candidate_keys)}}
    except Exception as e:
        elapsed = (datetime.now() - start).total_seconds()
        tb = traceback.format_exc()
        return {"status": "error", "message": str(e), "traceback": tb, "diagnostics": {"elapsed": elapsed}}
    elapsed = (datetime.now() - start).total_seconds()

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        results = []
        for k, var in x.items():
            try:
                if solver.Value(var):
                    s, c_id, d, start, r_id, t_id = k
                    results.append({
                        "section": s, "course": c_id, "day": d, "start_slot": start,
                        "room": r_id, "teacher": t_id, "duration": courses[c_id]["duration"]
                    })
            except Exception:
                continue
        diagnostics = {
            "elapsed": elapsed, "vars": len(x), "pruned": len(pruned), "raw": len(raw_candidate_keys),
            "per_group_stats": per_group_stats, "status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE"
        }
        if ALLOW_RELAXATION and missing_vars:
            try:
                total_missing = sum(solver.Value(mv) for mv in missing_vars)
            except Exception:
                total_missing = None
            diagnostics["total_missing"] = total_missing
        if debug:
            print("[DEBUG] solver status:", diagnostics.get("status"), "elapsed:", elapsed)
        return {"status": "ok", "assignments": results, "diagnostics": diagnostics}
    else:
        diagnostics = {"elapsed": elapsed, "vars": len(x), "pruned": len(pruned), "raw": len(raw_candidate_keys),
                       "per_group_stats": per_group_stats, "status_code": int(status)}
        if debug:
            print("[DEBUG] solver returned non-feasible:", diagnostics)
        return {"status": "infeasible", "diagnostics": diagnostics}

# ---------------------------------------------------------------------------
# Background wrapper + JSON-safe writer
# ---------------------------------------------------------------------------
def _stringify_keys(obj):
    if isinstance(obj, dict):
        new = {}
        for k, v in obj.items():
            if isinstance(k, tuple):
                k2 = "_".join(str(x) for x in k)
            else:
                k2 = str(k)
            new[k2] = _stringify_keys(v)
        return new
    if isinstance(obj, list):
        return [_stringify_keys(x) for x in obj]
    return obj

def _background_worker(max_time_seconds=MAX_TIME_SECONDS, top_n=TOP_N, use_ml=True, debug=False, result_path=None):
    if debug:
        print("[BG] background worker started", {"pid": os.getpid(), "max_time_seconds": max_time_seconds, "top_n": top_n})
    if result_path is None:
        result_path = str(BASE_DIR / "tt_result.json")
    else:
        result_path = str(result_path)
    try:
        Path(result_path).parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    res = {"status": "error", "message": "not started", "diagnostics": {}}
    start_time = time.time()
    pre_diag = {}
    try:
        data = export_input_data()
        pre_diag = {"sections": len(data.get("sections", [])),
                    "courses": len(data.get("courses", {})),
                    "rooms": len(data.get("rooms", {})),
                    "teachers": len(data.get("teachers", {})),
                    "days": len(data.get("days", [])),
                    "slots_per_day": data.get("slots_per_day")}
        if debug:
            print("[BG] exported input data snapshot:", pre_diag)
        res = build_and_solve_ml(data, max_time_seconds=max_time_seconds, top_n=top_n, use_ml=use_ml, debug=debug)
        if not isinstance(res, dict):
            res = {"status": "error", "message": "solver returned non-dict", "diagnostics": {"raw": str(res)}}
    except KeyboardInterrupt:
        res = {"status": "interrupted", "message": "KeyboardInterrupt in background worker", "diagnostics": {}}
    except Exception as e:
        tb = traceback.format_exc()
        res = {"status": "error", "message": str(e), "traceback": tb, "diagnostics": {}}
        if debug:
            print("[BG] Exception in background worker:", e)
            print(tb)
    finally:
        elapsed = time.time() - start_time
        try:
            res.setdefault("diagnostics", {})["wall_time_seconds"] = elapsed
            res.setdefault("diagnostics", {})["export_snapshot"] = pre_diag
        except Exception:
            pass
        # write JSON safely
        try:
            safe_res = _stringify_keys(res)
            with open(result_path, "w") as fo:
                json.dump(safe_res, fo, indent=2)
            if debug:
                print(f"[BG] wrote result JSON to {result_path}")
        except Exception as e:
            if debug:
                print("[BG] failed to write result file:", e)
        # save to DB if ok
        try:
            if res.get("status") == "ok":
                from admin_side.models import TimetableEntry, Section, Course, Room, Faculty
                if debug:
                    print("[BG] saving timetable entries to DB (clearing old entries first)")
                TimetableEntry.objects.all().delete()
                for a in res["assignments"]:
                    try:
                        TimetableEntry.objects.create(
                            section=Section.objects.get(section_id=a["section"]),
                            course=Course.objects.get(courseid=a["course"]),
                            day=a["day"],
                            start_slot=a["start_slot"],
                            duration=a["duration"],
                            room=Room.objects.get(room_id=a["room"]) if a.get("room") else None,
                            teacher=Faculty.objects.get(faculty_id=a["teacher"]) if a.get("teacher") else None
                        )
                    except Exception as e:
                        res.setdefault("diagnostics", {}).setdefault("save_errors", []).append({"error": str(e), "assignment": a})
                        if debug:
                            print("[BG] SAVE ERROR:", e, a)
        except Exception as e:
            if debug:
                print("[BG] exception while saving to DB:", e)
                print(traceback.format_exc())
            res.setdefault("diagnostics", {}).setdefault("save_exceptions", str(e))
        if debug:
            print("[BG] background solver finished. status=", res.get("status"))
        return res

def run_in_background(max_time_seconds=MAX_TIME_SECONDS, top_n=TOP_N, use_ml=True, debug=False, result_path=None):
    if result_path is None:
        result_path = str(BASE_DIR / "tt_result.json")
    p = Process(target=_background_worker, args=(max_time_seconds, top_n, use_ml, debug, result_path))
    p.daemon = False
    p.start()
    if debug:
        print(f"[RUN_BG] started background process pid={p.pid}, result_path={result_path}")
    return p.pid

# ---------------------------------------------------------------------------
# CLI entry
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Running solver in debug mode (no background).")
    data = export_input_data()
    model = train_or_load_model(data)
    res = build_and_solve_ml(data, debug=True, use_ml=True)
    print("Result:", res.get("status"))
    try:
        print(json.dumps(res.get("diagnostics", {}), indent=2, default=str))
    except Exception:
        print(res.get("diagnostics", {}))
