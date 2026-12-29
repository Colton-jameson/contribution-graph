import os
import random
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

# ============================================================
# CONFIGURATION — edit these whenever you want
# ============================================================

START_DATE = date(2021, 1, 8)       # Inclusive
END_DATE = date(2021, 12, 23)       # Inclusive

MIN_COMMITS_PER_ACTIVE_DAY = 1
MAX_COMMITS_PER_ACTIVE_DAY = 8

# Probability that an eligible day gets commits (0.15 = 15%)
ACTIVE_DAY_PROBABILITY = 0.15

# Set to 6 to exclude Sundays; set to None to allow every day.
EXCLUDED_WEEKDAY = 6                 # Monday=0 ... Sunday=6

# Use a fixed seed for repeatable date/count selection.
RANDOM_SEED = 2021

COMMIT_AUTHOR_NAME = "Colton-jameson"
COMMIT_AUTHOR_EMAIL = "coltonjameson0911@gmail.com"

# Only this file is staged into each generated commit.
OUTPUT_DIR = Path("synthetic_activity")
LOG_FILE = OUTPUT_DIR / "activity.log"

# ============================================================
# Git helpers
# ============================================================

def run_git(args, *, env=None, check=True):
    result = subprocess.run(
        ["git", *args],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f"Git command failed (exit {result.returncode}): "
            f"git {' '.join(args)}\n{message}"
        )
    return result


def verify_repository():
    result = run_git(
        ["rev-parse", "--is-inside-work-tree"],
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "This folder is not a Git repository.\n"
            "Open your terminal in the repository folder and run the script there."
        )


def get_head():
    result = run_git(["rev-parse", "--verify", "HEAD"], check=False)
    return result.stdout.strip() if result.returncode == 0 else None


# ============================================================
# Date and commit generation
# ============================================================

def generate_active_dates():
    if START_DATE > END_DATE:
        raise ValueError("START_DATE must be on or before END_DATE.")

    rng = random.Random(RANDOM_SEED)
    active_dates = []
    current = START_DATE

    while current <= END_DATE:
        eligible = (
            EXCLUDED_WEEKDAY is None
            or current.weekday() != EXCLUDED_WEEKDAY
        )
        if eligible and rng.random() < ACTIVE_DAY_PROBABILITY:
            active_dates.append(current)
        current += timedelta(days=1)

    return active_dates


def make_commit_for_date(commit_date, number, parent_commit):
    """
    Creates a synthetic commit using a temporary index.
    This does not read, overwrite, or stage into the user's real Git index.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Append a clearly labeled synthetic record.
    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(
            f"SYNTHETIC TEST DATA: {commit_date} - Commit {number}\n"
        )

    # A deterministic time within the selected day.
    rng = random.Random(
        RANDOM_SEED + commit_date.toordinal() * 100 + number
    )
    hour = rng.randint(9, 17)
    minute = rng.randint(0, 59)
    second = rng.randint(0, 59)

    timestamp = datetime(
        commit_date.year,
        commit_date.month,
        commit_date.day,
        hour,
        minute,
        second,
    ).strftime("%Y-%m-%dT%H:%M:%S")

    env = os.environ.copy()
    env.update({
        "GIT_AUTHOR_DATE": timestamp,
        "GIT_COMMITTER_DATE": timestamp,
        "GIT_AUTHOR_NAME": COMMIT_AUTHOR_NAME,
        "GIT_AUTHOR_EMAIL": COMMIT_AUTHOR_EMAIL,
        "GIT_COMMITTER_NAME": COMMIT_AUTHOR_NAME,
        "GIT_COMMITTER_EMAIL": COMMIT_AUTHOR_EMAIL,
    })

    # Create a temporary index file alongside the repository's Git metadata.
    git_dir = run_git(["rev-parse", "--absolute-git-dir"]).stdout.strip()
    temp_index = Path(git_dir) / f"synthetic-index-{os.getpid()}-{number}"

    try:
        env["GIT_INDEX_FILE"] = str(temp_index)

        # Build an index from the previous commit (or empty tree for new repo).
        if parent_commit:
            run_git(["read-tree", parent_commit], env=env)
        else:
            run_git(["read-tree", "--empty"], env=env)

        # Stage ONLY the synthetic log in the temporary index.
        run_git(["add", "--", str(LOG_FILE)], env=env)
        tree = run_git(["write-tree"], env=env).stdout.strip()

        message = f"TEST: synthetic activity {commit_date} #{number}"
        commit_args = ["commit-tree", tree, "-m", message]

        if parent_commit:
            commit_args.extend(["-p", parent_commit])

        new_commit = run_git(commit_args, env=env).stdout.strip()

        # Update HEAD only if it still matches the expected parent.
        if parent_commit:
            run_git(
                ["update-ref", "HEAD", new_commit, parent_commit],
                env=env,
            )
        else:
            run_git(["update-ref", "HEAD", new_commit], env=env)

        return new_commit

    finally:
        # Remove temporary index and its lock if present.
        for path in (temp_index, Path(str(temp_index) + ".lock")):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


def main():
    verify_repository()

    if not (0 <= ACTIVE_DAY_PROBABILITY <= 1):
        raise ValueError("ACTIVE_DAY_PROBABILITY must be between 0 and 1.")

    if MIN_COMMITS_PER_ACTIVE_DAY < 1:
        raise ValueError("MIN_COMMITS_PER_ACTIVE_DAY must be at least 1.")

    if MAX_COMMITS_PER_ACTIVE_DAY < MIN_COMMITS_PER_ACTIVE_DAY:
        raise ValueError(
            "MAX_COMMITS_PER_ACTIVE_DAY must be >= MIN_COMMITS_PER_ACTIVE_DAY."
        )

    active_dates = generate_active_dates()
    count_rng = random.Random(RANDOM_SEED + 1)

    parent = get_head()
    total = 0

    print("Synthetic Git history generation")
    print(f"Date range: {START_DATE} through {END_DATE}")
    print(f"Selected active days: {len(active_dates)}")
    print("Starting...\n")

    for day in active_dates:
        count = count_rng.randint(
            MIN_COMMITS_PER_ACTIVE_DAY,
            MAX_COMMITS_PER_ACTIVE_DAY,
        )
        print(f"{day}: generating {count} commit(s)")

        for number in range(1, count + 1):
            parent = make_commit_for_date(day, number, parent)
            total += 1

    print("\nFinished successfully.")
    print(f"Commits created: {total}")
    print(f"Log file: {LOG_FILE}")
    print("Note: these are synthetic commits.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError) as error:
        print(f"\\nERROR: {error}")
    input("\\nPress Enter to close...")
