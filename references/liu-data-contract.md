# Liu Data Contract

BatteryClaw v1 assumes Liu-style EV CSV files with these normalized columns:

- `terminaltime`
- `soc`
- `speed`
- `totalodometer`
- `chargestatus`
- `totalvoltage`
- `totalcurrent`
- `minvoltagebattery`
- `maxvoltagebattery`
- `mintemperaturevalue`
- `maxtemperaturevalue`
- `batteryvoltage`
- `probetemperatures`

Notes:

- `batteryvoltage` is a `~`-delimited sequence of per-cell voltages.
- `probetemperatures` is a `~`-delimited sequence of per-probe temperatures.
- The v1 fallback workflow can proceed without an OCV table, but the output must be labeled `fallback_bms_soc`.
- A disclosure-grade candidate segment should cross the fixed Liu voltage window `[3.90 V, 4.05 V]` and end near full charge.
