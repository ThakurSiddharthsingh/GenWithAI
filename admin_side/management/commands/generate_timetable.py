# AITTGen/management/commands/generate_timetable.py
from django.core.management.base import BaseCommand
from AITTGen.timetable_solver import solver
from admin_side.models import TimetableEntry   # <-- NEW

class Command(BaseCommand):
    help = "Generate timetable using OR-Tools solver"

    def add_arguments(self, parser):
        parser.add_argument("--time", type=int, default=60, help="Max time for solver in seconds")
        parser.add_argument("--dry-run", action="store_true", help="Don't write DB, only print assignments")

    def handle(self, *args, **options):
        max_time = options["time"]
        dry_run = options["dry_run"]

        self.stdout.write("Exporting data from DB...")
        data = solver.export_input_data()

        self.stdout.write("Running solver...")
        out = solver.build_and_solve(data, max_time_seconds=max_time)

        if out["status"] != "ok":
            self.stderr.write("Solver failed: " + str(out.get("message")))
            return

        assignments = out["assignments"]

        # ---------------------------------------------------
        # DRY RUN MODE: print only
        # ---------------------------------------------------
        if dry_run:
            for a in assignments:
                self.stdout.write(str(a))
            self.stdout.write(self.style.SUCCESS("Dry run done."))
            return

        # ---------------------------------------------------
        # REAL MODE: Save timetable to database
        # ---------------------------------------------------

        # Delete old entries (so timetable refreshes cleanly)
        TimetableEntry.objects.all().delete()

        # Save new entries
        for a in assignments:
            TimetableEntry.objects.create(
                section     = a["section"],
                course      = a["course"],
                day         = a["day"],
                start_slot  = a["start_slot"],
                room        = a["room"],
                teacher     = a["teacher"],
                duration    = a.get("duration", 1)
            )

        self.stdout.write(self.style.SUCCESS(f"Saved {len(assignments)} timetable entries successfully."))
