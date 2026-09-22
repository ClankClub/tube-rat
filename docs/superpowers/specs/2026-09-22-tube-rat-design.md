# Tube Rat design

**Date:** 2026-09-22  
**Status:** Approved design — implementation pending  
**Repository:** `ClankClub/tube-rat`

## Purpose

Tube Rat is a small, self-hosted YouTube channel watcher. It monitors public
YouTube upload feeds, remembers which videos have already been handled, and
sends new uploads to Discord.

It is the second instance of the broader **public-signal watcher** pattern
established by Release Rat:

```text
public source -> fetch -> normalize -> detect new/changed items -> persist state -> notify
```

Tube Rat is independently useful as a channel-to-Discord notifier and is meant
to be forkable by anyone. It is not a hosted service or an AI-agent platform.

## Scope

The first release will:

- accept canonical YouTube channel IDs in a checked-in JSON configuration;
- retrieve each public channel Atom feed at
  `https://www.youtube.com/feeds/videos.xml?channel_id=<id>`;
- normalize current feed entries into video IDs, channel information, title,
  link, publication timestamp, description, and thumbnail URL when supplied;
- use persistent state to deduplicate videos;
- silently establish a baseline for every newly configured channel;
- post newly discovered videos to a Discord webhook;
- run locally as one poll or repeatedly, and run hourly in GitHub Actions;
- persist Actions state by committing `data/state.json` back to the
  repository.

The first release deliberately excludes YouTube Data API usage, Google
credentials, channel-handle scraping, transcript downloads, LLM summaries,
accounts, dashboards, and hosted infrastructure.

## Architecture

The package is `tube_rat` and separates five concerns:

| Component | Responsibility |
| --- | --- |
| `config` | Load and validate `config.json`; expand paths. |
| `youtube` | Fetch and parse Atom feeds using the Python standard library. |
| `state` | Atomically load and save per-channel seen video IDs and bootstrap markers. |
| `delivery` | Build and send Discord webhook payloads. |
| `runner` / `cli` | Coordinate polling, first-run behavior, failure isolation, and command-line modes. |

The runtime has no third-party Python dependencies. Standard-library HTTP and
XML parsing are enough for the public feeds and Discord webhook posts.

## Configuration and command line

A checked-in `config.json` provides safe defaults and an empty channel list:

```json
{
  "channels": [],
  "poll_interval_seconds": 3600,
  "bootstrap_mode": "seed",
  "state_path": "data/state.json",
  "max_seen_videos_per_channel": 200
}
```

Channels are configured as objects with a required `id`, optional display
`name`, and optional `enabled` boolean.

`python -m tube_rat --once` is the default one-shot command. `--watch`
runs repeated local polls; GitHub Actions uses only `--once`.

`DISCORD_WEBHOOK_URL` is read from the environment. If it is absent, the
program completes detection safely but does not mark notifications delivered.

## State and delivery semantics

State is a human-readable JSON document. Writes are made to a temporary file
and atomically replaced so a partial write cannot erase the baseline.

On the first successful poll for a channel, Tube Rat records the currently
visible feed entries as seen and sends no notifications. A newly added channel
receives the same silent bootstrap even if other channels were already running.

For later polls, a video is marked delivered only after a successful Discord
response. A Discord failure leaves it eligible for the next run. A feed failure
does not alter that channel's existing state and does not stop remaining
channels from being checked.

Exactly-once delivery cannot be guaranteed against a process crash between a
successful webhook response and the following state write; at worst a later
run can repeat a notification.

## Discord reports

Each new video produces a compact Discord webhook embed with the channel,
linked title, published time, description when available, and thumbnail when
available. The webhook itself is always a secret and is never placed in
configuration or logs.

## GitHub Actions

The repository includes:

- CI for unit tests and a CLI smoke test on supported Python versions;
- an hourly Tube Rat workflow with manual dispatch;
- a concurrency group to prevent overlapping scheduled/manual polls;
- `contents: write` permission only for committing state changes;
- a state-commit step that runs only when `data/state.json` changed.

Scheduled Actions may be delayed by GitHub; the workflow is a convenient
poller, not a real-time notification system. The public Atom feed also exposes
only a recent window of uploads, so Tube Rat is not a historical recovery
tool.

## Testing

Tests use fake HTTP clients and feed fixtures. They cover configuration
validation, Atom parsing, silent bootstrap, deduplication, state persistence,
delivery payloads, failed delivery retry, and per-channel failure isolation.

## Future direction

A future shared library may be justified only after several Rat projects have
real duplicated code. For now, Tube Rat should expose the common watcher
pattern through clear boundaries, not speculative abstraction.
