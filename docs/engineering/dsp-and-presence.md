# DSP & Presence Detection Math

This guide documents the exact signal-processing math inside `src/sniff_sniff/dsp/detector.py` and `src/sniff_sniff/dsp/fusion.py`.

---

## 1. Per-Sensor Adaptive Motion Detector (`AdaptiveMotionDetector`)

Each receiver maintains a rolling baseline buffer $B$ (`baseline_window`, default 30 samples) and a short-term jitter buffer $J$ (`jitter_window`, default 6 samples):

1. **Warmup (`CALIBRATING`):** Until `samples_seen >= warmup_samples` (default 8 on laptop, 6 on Android), the sensor collects resting samples without triggering alarms.
2. **Robust Resting Baseline:** Computed as the rolling **median** $\hat{r} = \text{median}(B)$ rather than mean so brief motion spikes don't drag the resting baseline.
3. **Instantaneous Deviation & Jitter:**
   - $\Delta = |r_t - \hat{r}|$ (absolute shift from resting floor, in dB)
   - $\sigma = \text{pstdev}(J)$ (population standard deviation across the last 6 samples, in dB)
4. **Hysteresis Entry & Exit:**
   - **Enter `MOTION`:** Triggered when $\Delta \ge \Delta_{\text{enter}}$ (`2.5 dB`) **or** $\sigma \ge \sigma_{\text{enter}}$ (`1.2 dB`).
   - **Exit `MOTION` → `STILL`:** Requires **both** $\Delta \le \Delta_{\text{exit}}$ (`1.5 dB`) **and** $\sigma \le \sigma_{\text{exit}}$ (`0.8 dB`) continuously for `exit_cooldown_s` (`1.0–1.2 s`). This prevents rapid flickering during continuous walking.
5. **BSSID Roam Reset:** If the reported AP BSSID changes mid-session (mesh handoff), the buffers clear immediately and transition back to `CALIBRATING` (`BSSID_ROAM` event).
6. **Auto-Settle Plateau Re-Lock:** If someone moves a phone to a different desk or opens a door permanently, RSSI shifts to a new flat plateau. When stuck in `MOTION` while $\sigma \le \text{settle\_std}$ (`0.45 dB`) continuously for `settle_seconds` (`4.0–6.5 s`), the baseline re-locks smoothly to the new resting level (`RECALIBRATED` event).

---

## 2. Disturbance Intensity (`0–100%`)

Each sensor maps live disturbance to a normalized percentage:
$$\text{intensity} = \min\!\left(100,\;\max\!\left(0,\;\left\lfloor 100 \cdot \max\!\left(\frac{\Delta}{2.5 \cdot \Delta_{\text{enter}}},\;\frac{\sigma}{2.5 \cdot \sigma_{\text{enter}}}\right)\right\rfloor\right)\right)$$

---

## 3. Room Fusion & Occupancy Hold Timer (`RoomFusionEngine`)

Across $N$ active sensors, `RoomFusionEngine.build_snapshot()` computes both technical `room_state` and human-friendly `presence_state`:

| Active Motion Sensors | Technical `room_state` | Time Since Last Motion (`quiet_for_s`) | `presence_state` | Plain-English Label |
|---|---|---|---|---|
| `>= 2` | `MULTI_PATH_MOTION` | `0.0s` | `ACTIVE_MULTI` | **Active Movement (All Zones)** |
| `1` | `MOTION` | `0.0s` | `MOTION` | **Motion Detected** |
| `0` (any calibrating) | `CALIBRATING` | `null` | `LEARNING` | **Learning Room…** |
| `0` (still) | `STILL` | `< occupancy_hold_s` (and motion seen) | `OCCUPIED_QUIET` | **Occupied / Quiet** |
| `0` (still) | `STILL` | `>= occupancy_hold_s` (or no motion yet) | `CLEAR_EMPTY` | **Clear / Likely Empty** |
| `0` (none online) | `OFFLINE` | `null` | `NO_SIGNAL` | **No Signal** |

Default `occupancy_hold_s` is `120.0` seconds (tunable live via UI or `--occupancy-hold`, clamped to `15–3600s`).
