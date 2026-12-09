English · [简体中文](baseline-collection.zh-CN.md)

# Baseline collection

In baseline mode, the service records shadow decisions and sends no automatic board reminders. Use a separate database for collected records. Run the following commands from the repository root. First prepare the devices, perception and the daily service configuration as in [Quick start](../README.md#quick-start).

```sh
uv run --locked --extra model --extra perception --extra voice sm --db data/local/baseline.sqlite3 \
  serve --service-config data/local/voice-service.toml --mode baseline
```

Start and end sessions in the dev panel's current session section (「当前会话」). The decisions and feedback section (「决策和反馈」) shows decision results. For pre-reminder self-reports, set `count = 2` in `[agent.probes]` in the local configuration. Probes are scheduled at 20%–80% of the target duration, at least 8 minutes apart. Participants can answer the activity, energy and whether it was a good time to be reminded, or skip. In the summary, `sessions.shadow_suggestions` counts shadow suggestions that meet the spacing and per-session quota.

While the baseline service runs, records can be exported by date. The date is chosen by the session's local time zone and start time.

```sh
uv run --locked sm export --service-config data/local/voice-service.toml --day YYYY-MM-DD -o data/local/baseline-records.json
```

[Input interface and panel development](development.md) · [Architecture](architecture.md)
