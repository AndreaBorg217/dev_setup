#!/usr/bin/env python3
"""Print the report of merged MRs that the authenticated glab user authored.

Default: previous working day. `weekly`: Monday-Friday of the last completed week.

Scheduled by com.andrea.mr-report.plist (Mon-Fri 09:00) and
com.andrea.mr-report-weekly.plist (Sat 09:00), symlinked into the root-owned
~/Library/LaunchAgents so launchd loads them at login. sudo cannot prompt from
Claude's `!`, so link via the admin dialog, then reload:

    SRC=~/Documents/GitHub/dev_setup/.claude/skills/mr-report
    osascript -e "do shell script \"ln -sfn $SRC/com.andrea.mr-report.plist \
        $SRC/com.andrea.mr-report-weekly.plist $HOME/Library/LaunchAgents/\" \
        with administrator privileges"
    for n in com.andrea.mr-report com.andrea.mr-report-weekly; do
      launchctl bootout gui/$(id -u)/$n; launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/$n.plist
    done
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MALTA = ZoneInfo("Europe/Malta")
GLAB = "/opt/homebrew/bin/glab"


def glab_api(endpoint: str) -> object:
    result = subprocess.run([GLAB, "api", endpoint], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def previous_working_day(today: datetime) -> datetime:
    # Monday (0) looks back to Friday, otherwise yesterday
    days_back = 3 if today.weekday() == 0 else 1
    return today - timedelta(days=days_back)


def count_changed_lines(project_id: int, iid: int) -> tuple[int, int]:
    additions = 0
    deletions = 0
    page = 1
    while True:
        diffs = glab_api(f"projects/{project_id}/merge_requests/{iid}/diffs?per_page=100&page={page}")
        for file_diff in diffs:
            for line in file_diff["diff"].split("\n"):
                if line.startswith("+"):
                    additions += 1
                elif line.startswith("-"):
                    deletions += 1
        if len(diffs) < 100:
            return additions, deletions
        page += 1


def authored_mrs_merged_in_window(user_id: int, start: datetime, end: datetime) -> list[dict]:
    # A merge updates the MR, so updated_after narrows the query; merged_at gives the exact filter
    updated_after = start.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
    mrs = []
    page = 1
    while True:
        batch = glab_api(
            f"merge_requests?author_id={user_id}&state=merged&scope=all"
            f"&updated_after={updated_after}&per_page=100&page={page}"
        )
        mrs.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    in_window = []
    for mr in mrs:
        merged_at = datetime.fromisoformat(mr["merged_at"]).astimezone(MALTA)
        if start <= merged_at <= end:
            in_window.append(mr)
    return in_window


def main() -> None:
    weekly = "weekly" in sys.argv[1:]
    now = datetime.now(MALTA)
    if weekly:
        # Most recent Friday on or before today, so a Saturday run covers the week just ended
        report_day = now - timedelta(days=(now.weekday() - 4) % 7)
        start = (report_day - timedelta(days=4)).replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        report_day = previous_working_day(now)
        start = report_day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = report_day.replace(hour=23, minute=59, second=59, microsecond=0)

    user_id = glab_api("user")["id"]
    merged_count = 0
    repo_names: dict[int, str] = {}
    total_additions = 0
    total_deletions = 0
    for mr in authored_mrs_merged_in_window(user_id, start, end):
        project_id = mr["project_id"]
        if project_id not in repo_names:
            repo_names[project_id] = glab_api(f"projects/{project_id}")["path"]
        additions, deletions = count_changed_lines(project_id, mr["iid"])
        total_additions += additions
        total_deletions += deletions
        merged_count += 1

    if weekly:
        print(f"Weekly report - {start.strftime('%d %b')} - {report_day.strftime('%d %b %Y')}")
    else:
        print(f"Daily report - {report_day.strftime('%A %d %b %Y')}")
    print(f"1. MRs merged: {merged_count}")
    print(f"2. Repos: {', '.join(sorted(repo_names.values())) or 'none'}")
    print(f"3. Lines changed: +{total_additions} / -{total_deletions} ({total_additions + total_deletions} total)")


main()
