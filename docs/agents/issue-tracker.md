# Issue tracker

## Dual Tracker Setup

This repo uses two issue trackers for different purposes:

### GitHub Issues (meta project management)
Issues for this meta project itself (poller optimization, skill development, etc.). Use the `gh` CLI.

### Gitea Issues (managed projects)
Issues for projects managed by this pipeline (WEB-share, pm2-swift, etc.). Processed automatically by poller — do NOT manually operate.

## GitHub Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`
- **Read an issue**: `gh issue view <number> --comments`
- **List issues**: `gh issue list --state open`
- **Comment**: `gh issue comment <number> --body "..."`
- **Apply labels**: `gh issue edit <number> --add-label "..."`

## Gitea Conventions

Gitea issues are NOT manually operated. They are scanned and processed by `scripts/gitea_issue_poller.py` automatically.

## When a skill says "publish to the issue tracker"

For meta project tasks → Create a GitHub issue.
For managed project issues → Let the poller handle it.
