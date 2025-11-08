from flask import Flask, render_template, request, redirect, url_for, flash
from optimizer import build_plan

app = Flask(__name__)
app.secret_key = "dev-secret"   # change for production

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            # ---- subjects (all required in Mode C) ----
            names = request.form.getlist("name[]")
            hours = request.form.getlist("hours[]")
            diffs = request.form.getlist("difficulty[]")
            dls   = request.form.getlist("deadline[]")

            subjects = []
            for i in range(len(names)):
                n = (names[i] or "").strip()
                if not n:
                    continue
                try:
                    h = int((hours[i] or "").strip())
                    d = int((diffs[i] or "").strip())
                    dl = int((dls[i] or "").strip())
                except Exception:
                    raise ValueError("All numeric fields must be integers.")

                if h < 1:
                    raise ValueError("Total Hours Required (week) must be ≥ 1.")
                d = max(1, min(5, d))
                dl = max(1, min(7, dl))

                subjects.append({
                    "name": n,
                    "difficulty": d,
                    "hours_needed": h,
                    "deadline_day": dl
                })

            if not subjects:
                flash("Please add at least one subject.", "error")
                return redirect(url_for("index"))

            # ---- daily hours (required Mon..Sun) ----
            dh_vals = request.form.getlist("day_hours[]")
            if len(dh_vals) != 7:
                raise ValueError("Provide daily available hours for all 7 days (Mon..Sun).")

            day_hours = []
            for v in dh_vals:
                if (v or "").strip() == "":
                    raise ValueError("Daily available hours cannot be blank.")
                try:
                    hv = int(v)
                except Exception:
                    raise ValueError("Daily available hours must be integers.")
                if hv < 0:
                    raise ValueError("Daily available hours must be ≥ 0.")
                day_hours.append(hv)

            payload = {
                "subjects": subjects,
                "day_hours": day_hours,   # Mon..Sun
                # Mode C only (both enforced) with Rule-1 + Deadline priority handled in optimizer
            }

            result = build_plan(payload)
            return render_template("plan.html", result=result)

        except Exception as e:
            flash(f"Error: {e}", "error")
            return redirect(url_for("index"))

    return render_template("index.html")
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)


