# Tube Rat

Tube Rat is a tiny self-hosted YouTube channel watcher: public upload feeds in,
Discord notifications out. It is a sibling of [Repo Rat](https://github.com/tdotlab/repo-rat), built around the same public-signal-watcher pattern:

```text
public source -> fetch -> detect new items -> remember state -> notify
```

There is no hosted dashboard, Google project, YouTube API key, or artificial
intelligence standing in a raincoat between you and a video link. Configure a
few channel IDs, run one poll on a schedule, and Tube Rat only reports videos
it has not already seen.

## Quick start

Clone the repository, add channel IDs to `config.json`, and run one poll:

```bash
git clone https://github.com/ClankClub/tube-rat.git
cd tube-rat
python -m tube_rat --once
```

Tube Rat has no runtime dependencies beyond Python 3.11+.

To receive Discord notifications, create a webhook for the target channel and
set it as an environment variable:

```bash
export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."
python -m tube_rat --once
```

The webhook URL is a secret. Do not put it in `config.json`, an issue, a commit,
or a screenshot destined for the internet's landfill.

## Configuration

`config.json` starts safely empty:

```json
{
  "channels": [
    {
      "id": "UCxxxxxxxxxxxxxxxxxxxxxx",
      "name": "Optional display name",
      "enabled": true
    }
  ],
  "poll_interval_seconds": 3600,
  "bootstrap_mode": "seed",
  "state_path": "data/state.json",
  "max_seen_videos_per_channel": 200
}
```

Use canonical channel IDs, not video URLs. If a channel URL already looks like
`youtube.com/channel/UC...`, copy the `UC...` part. For a handle URL such as
`youtube.com/@example`, open the channel page source and search for
`"channelId"`; copy the value beginning with `UC`. This is intentionally a
small MVP tradeoff: reliable feeds without a Google API key beat brittle handle
scraping.

`enabled: false` leaves a channel in the file without polling it. Relative
`state_path` values are resolved relative to the configuration file.

## First run and state

The first successful poll for every channel is silent. Tube Rat records the
currently visible uploads and sends nothing, so enabling a channel does not
turn Discord into an archaeological dig. Later runs report only unseen videos.
If a channel deletes something and an older video slides back into its feed,
that video is history and is not reported.

State lives in `data/state.json` by default. It is written atomically, after
every post, so a run that dies halfway does not repeat itself. If a
Discord delivery fails, the video is deliberately left unseen and retried on a
later poll. If no webhook is configured, new videos remain pending rather than
being silently discarded.

YouTube's public feed exposes only a recent upload window. Tube Rat is a
monitor, not a time machine for recovering six months of missed uploads.
`max_seen_videos_per_channel` below 50 counts as 50, because forgetting a video
that is still in the feed would post it again.

## GitHub Actions

The included workflow runs hourly and can also be started manually from the
Actions tab. Until `config.json` lists a channel it checks nothing, and the log
says `checked=0`.

1. Add your channel IDs to `config.json` and commit them.
2. Open **Settings → Secrets and variables → Actions**.
3. Create a repository secret named `DISCORD_WEBHOOK_URL`.
4. Run **Tube Rat** manually once. It will silently establish the baseline.

GitHub-hosted runners vanish after each job, so the workflow force-adds and
commits the ignored `data/state.json` file after a poll. That commit is the
rat's memory. A fork or downloaded ZIP can include old state; delete
`data/state.json` if you want to establish a fresh baseline for your own
channels.

Scheduled Actions are best-effort and may start late during GitHub load. For a
tighter cadence, run `python -m tube_rat --once` from your own scheduler.

## Local watch mode

For a local machine or server, Tube Rat can sleep between polls:

```bash
python -m tube_rat --watch
```

Use `--config path/to/config.json` to point at another configuration file.

## Troubleshooting

- **No notifications after setup:** the first successful poll seeds a silent baseline. Publish or wait for a later video.
- **`pending` is nonzero:** `DISCORD_WEBHOOK_URL` is absent; Tube Rat did not throw the videos away.
- **`feed_failures` is nonzero:** verify the channel ID and try the feed URL in a browser.
- **Repeated notifications after copying the project:** remove `data/state.json` and let the new installation seed itself once.
- **A workflow run failed after a temporary YouTube or Discord problem:** inspect the log; failed channel fetches and webhook deliveries remain retryable.

## Development

```bash
python -m unittest discover -s tests -v
python -m tube_rat --help
```

MIT licensed. Built as a compact experiment in agent-assisted public-signal watchers.
