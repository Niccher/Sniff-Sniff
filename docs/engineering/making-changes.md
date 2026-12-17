# Making Changes & Contribution Recipes

This guide explains how to extend **Sniff Sniff** safely while preserving its zero-dependency, offline-first, and tooltip-safe invariants.

---

## 1. Quick Change Matrix

| If you want to… | Touch |
|---|---|
| **Add a new RF Sensor (e.g., PicoScenes / BLE / Router SNMP)** | Subclass `BaseSensor` in `src/sniff_sniff/sensors/`, wire CLI flag in `config.py` + `cli.py`, register in `runtime.py`, add tests in `tests/`. |
| **Tune DSP or Presence Logic** | Edit `src/sniff_sniff/dsp/detector.py` or `fusion.py`, add deterministic test cases in `tests/test_detector.py` / `test_fusion.py`. |
| **Add a REST or SSE Endpoint** | Add route in `src/sniff_sniff/web/server.py`, update `docs/api/contract.md` and `docs/api/openapi.yaml`, add live test in `tests/test_web_api.py`. |
| **Modify the Web Dashboard UI** | Edit `src/sniff_sniff/web/static/index.html`, `styles.css`, and `app.js` (strictly zero `innerHTML`; dispose tooltips before dynamic rebuilds). |
| **Add or Reorganize Documentation** | Edit Markdown under `docs/`, update `mkdocs.yml`, `docs/README.md`, and `DOC_CATALOG` in `src/sniff_sniff/web/docs_renderer.py`. |

---

## 2. Recipe: Adding a New `BaseSensor` Plugin

1. Create `src/sniff_sniff/sensors/my_sensor.py` inheriting from `BaseSensor`:
   ```python
   from __future__ import annotations

   import threading
   import time
   from sniff_sniff.config import LAPTOP_PROFILE
   from sniff_sniff.sensors.base import BaseSensor, Sample


   class MyRfSensor(BaseSensor):
       def __init__(self, stop_event: threading.Event) -> None:
           self._thread = threading.Thread(target=self._run, daemon=True)
           super().__init__(
               sensor_id="my_rf",
               label="My RF Node",
               kind="custom",
               profile=LAPTOP_PROFILE,
               stop_event=stop_event,
           )

       def start(self) -> None:
           self._thread.start()

       def stop(self) -> None:
           pass

       def _run(self) -> None:
           while not self.stop_event.is_set():
               self._publish_sample(Sample(rssi=-48.0, timestamp=time.time()))
               self.stop_event.wait(0.3)
   ```
2. Register the sensor inside `MonitoringRuntime._init_live_sensors()` in `src/sniff_sniff/runtime.py` and attach hardware stickers to `self.sensor_stickers[sensor.sensor_id]`.
3. Add deterministic unit tests in `tests/test_my_sensor.py` and verify `./sniff test`.

---

## 3. Definition of Done (DoD) Checklist

Before committing or opening a pull request:
- [ ] Zero new third-party runtime dependencies added to `pyproject.toml`.
- [ ] All subprocess calls use `shell=False` with regex-validated inputs.
- [ ] Zero `innerHTML` calls in `app.js`; dynamic tooltips properly disposed.
- [ ] `./sniff test` passes 100% locally.
- [ ] `./sniff build-pyz` succeeds and `python3 dist/sniff-sniff.pyz --version` prints the right version.
- [ ] `docs/api/contract.md`, `docs/api/openapi.yaml`, `docs/README.md`, `mkdocs.yml`, and `CHANGELOG.md` updated where applicable.
