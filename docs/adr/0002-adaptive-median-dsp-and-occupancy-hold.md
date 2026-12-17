# ADR 0002: Adaptive Median DSP & Presence Occupancy Hold Timer

- **Status:** Accepted
- **Date:** 2026-12-17

## Context and Problem Statement
Consumer Wi-Fi RSSI is quantized to `1 dBm` steps, subject to sudden plateau shifts when furniture moves or a phone is repositioned, and physically returns to a flat resting line once a person sits still in the room. Naive mean-based thresholds drift during movement and falsely report `"Empty"` the moment someone sits down.

## Decision Drivers
- Eliminate baseline sticking when a receiver is moved to a new table.
- Avoid false `"Empty"` labels when someone enters a room and sits still.
- Remain lightweight (< 0.1 ms per tick) and deterministic for unit testing and offline CSV replay.

## Considered Options
1. **Simple moving average + instant `STILL` → `"Empty"` label** — drifts during walking and immediately flashes `"Empty"` when a person sits quietly.
2. **Rolling median baseline + hysteresis exit cooldown + flat-plateau auto-settle + configurable Occupancy Hold Timer (`Occupied / Quiet` → `Clear / Likely Empty`)** — resilient to spikes and plateaus while honestly communicating post-motion stillness.

## Decision Outcome
Adopted **Option 2** across `AdaptiveMotionDetector` and `RoomFusionEngine`, with a configurable `occupancy_hold_s` (`120s` default, live-tunable via `POST /api/config` and `--occupancy-hold`) plus a **Plain / RF Tech** label toggle in the dashboard.

## Consequences
- **Positive:** Crisp motion detection, zero permanent stuck states, and honest room presence reporting without claiming optical-camera certainty.
- **Negative:** Requires ~2–3 seconds of warmup (`Learning Room…`) after startup or AP BSSID roaming.
