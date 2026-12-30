# Integration

| Part | Status |
|---|---|
| REST gateway, `POST /api/flex/{session}/gateway` | Implemented, locally tested |
| MQTT bridge, `scripts/mqtt_bridge.py` | Implemented, locally tested with a real broker (`--selftest`) |
| Sensors, ACs, meter, DISCOM | Simulated |
| PowerTag through EcoStruxure Panel Server | Proposed |
| Beside EcoStruxure Building Activate or Zenatix | Proposed, requires vendor access |

## Envelope (our own format, not a Schneider, BACnet or OpenADR interface)

```json
{ "schema": "comfortvote.flex/1", "type": "telemetry", "site": "reference-clinic", "room": "waiting",
  "ts": "2027-01-10T11:00:00+05:30", "data": { "temp": 28.4, "rh": 58, "co2": 1310, "lux": 120, "occupied": true } }
```

| `type` | `data` | Direction |
|---|---|---|
| `telemetry` | `temp`, `rh`, `co2`, `lux`, `occupied` | in |
| `equipment` | `ac_on`, `setpoint`, `fan_on` | in, logged |
| `meter` | `kw` | in, logged |
| `ack` | `command_id`, `ok` | in |
| `dr_request` | `kw`, `minutes` (no `room`) | in. Evaluated only: a person must accept |
| `command` | `ac_on`, `setpoint`, `fan_on`, `lights_on`, `command_id` | out, `POST /api/flex/{session}/commands` |

Send the header `X-Flex-Token`. Wrong or missing fields are refused with a reason.
MQTT topics: `comfortvote/<site>/in/<type>`, `comfortvote/<site>/out/command`, `comfortvote/<site>/out/receipt`.

## Possible mapping to Schneider products (proposed, nothing connected)

| Our need | Product | What Schneider documents | What we would have to do |
|---|---|---|---|
| kW per circuit | PowerTag Energy with EcoStruxure Panel Server | The [Panel Server guide](https://productinfo.se.com/ecostruxurepanelserverguide/doca0172-ecostruxure-panel-server-user-guide/English/DOCA0172%20EcoStruxure%20Panel%20Server%20Universal%20User%20Guide_0000492433.xml/$/TPC_PanelServerGatewayFunction-3453ABB2) describes a Modbus TCP/IP gateway function serving its IEEE 802.15.4 wireless devices | Write a Modbus TCP reader that fills `meter` |
| Building platform | EcoStruxure Building Activate | Its [user guide](https://productinfo.se.com/ecostruxure_building_activate_ug/ecostruxuretm-building-activate-user-guide/English/DOCA0343EN_EcoStr_B_Act_UG_DD00763886.xml/$/EcoStr_B_Act_AbouttheBook_DD00763896) lists Modbus RTU, Modbus TCP/IP, BACnet MSTP and BACnet IP devices | Offer our gateway as a Modbus or BACnet device. We found no public API |

Beside an existing system, that system keeps control and safety. Flex adds what people feel, how much load can move, and the reason.
Alone, the gateway does everything for a small building that has no such system.
