# Sensitivity & Room Setup Guide

Unlike an optical camera that needs light and direct line-of-sight, a Wi-Fi RF sensor detects physical absorption and multipath scattering inside the **Fresnel zone**—the radio corridor between your Wi-Fi router and each receiver.

---

## 1. Physical Room Placement

```text
                    ┌────────────────────┐
                    │   Wi-Fi Router     │
                    │    (Transmitter)   │
                    └────┬──────────┬────┘
                         │          │
       Fresnel Path A    │  Person  │    Fresnel Path B
       (Laptop -43 dBm)  │  walks   │    (Phone -49 dBm)
                         │  here!   │
                         ▼          ▼
                ┌────────────┐  ┌────────────┐
                │   Laptop   │  │   Phone    │
                │  (wlp2s0)  │  │   (ADB)    │
                └────────────┘  └────────────┘
```

- **Keep receivers stationary:** Place your laptop and phone on stable desks/tables **`2–6 meters`** from the router so walking corridors pass between them.
- **Create two distinct zones:** Put the laptop on one side of the room (e.g., *Desk*) and your Android phone across the room (e.g., *Hallway Door*). Drag the nodes on the **2D Room RF Vision Grid** to match your room, then **double-click any node** to give it its real zone name.
- **Add multi-angle coverage without extra hardware:** Open **Nearby Wi-Fi Networks** and click **Watch** on 1–3 strong neighboring routers in adjacent rooms or floors. Their dashed corridors on the 2D map anchor to your **Laptop** (the physical receiver scanning them).

---

## 2. The 3-Minute Sensitivity Calibration Walk Test

Use the dashboard's **Live Noise vs. Trigger Margin** gauge to tune thresholds accurately for your room:

1. **Measure the Quiet Noise Floor (20 seconds):**
   - Click **Recalibrate** and stay still outside the direct router-to-receiver paths.
   - Watch the **Live Noise vs. Trigger Margin** bar. A healthy quiet room typically sits at **`Δ ≈ 0.0–1.0 dB`** and **`σ ≈ 0.2–0.5 dB`** (`60%+ Quiet Margin`).
   - If the bar turns amber (`Near Trigger`) or red while nobody is moving, raise **Delta Threshold (Δ)** by `+0.5` to `+1.0 dB`.
2. **Walk Across Each Corridor:**
   - Click the quick marker **`Laptop pass`** (or **`Phone pass`**), then walk steadily between the router and that device.
   - Observe the **Peak Shift (Δ)** KPI tile and the live `<canvas>` waveform—human traversal usually produces a **`3–10 dB`** shift.
3. **Set Threshold at the Sweet Spot (~50% of Walk Peak):**
   - Example: Quiet floor = `0.8 dB`, walk peak = `6.0 dB` → set **Delta Threshold (Δ) = `3.0 dB`**.
4. **Verify in Replay:**
   - Open your recorded CSV in **Saved Sessions → Graph** to inspect the exact dB spikes aligned to your vertical purple marker pins.

---

## 3. Understanding "Occupied / Quiet" vs. "Clear / Likely Empty"

Standard RSSI sensing detects **movement**, not a completely motionless person sitting still on a sofa. Once someone stops moving for ~5–10 seconds, RSSI flattens out back to `STILL`.

To prevent false "Empty" readings while someone is simply sitting quietly:
- Switch to **Plain Mode** (default in the Room Activity Status banner).
- After any movement stops, the room enters **`Occupied / Quiet`** (`Settled 24s ago`) for the duration of your **Occupied → Likely Empty Hold Timer** (`1m`, `2m`, `5m`, or `10m`, default `2m`).
- Only after no RF disturbance occurs for the full hold window does it transition to **`Clear / Likely Empty`** (`Quiet 2m 15s`).
- Toggle **RF Tech** anytime if you prefer raw DSP state labels (`STILL`, `MOTION`, `MULTI_PATH_MOTION`).
