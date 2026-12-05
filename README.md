# Bangladesh Bus Simulator

## Phase 1 status: playable prototype only

This repository currently contains a self-contained Godot 4.7.2 procedural gameplay prototype. It is **not** the final game and must not be described as a complete Bangladesh map or production APK.

### Verified working

- Godot project imports successfully in headless mode.
- A procedural 3D driving scene loads from `main.tscn`.
- Keyboard controls: W/S acceleration and braking, A/D steering, Space horn, R restart.
- Touch-style on-screen controls are present in the scene UI.
- Runtime HUD displays route, speed, distance, fuel, money, passengers and damage.
- Procedural traffic vehicles move through the scene.
- A Bangladesh-themed route label and bridge landmark are included.
- Official Geofabrik Bangladesh OSM PBF endpoint is reachable:
  `https://download.geofabrik.de/asia/bangladesh/bangladesh-latest.osm.pbf`

### Prototype / placeholder items that must not ship as final

- All meshes are runtime-generated boxes/cylinders; they are temporary test geometry.
- The road is a fake straight test road, not OSM geometry.
- Traffic behavior is simplified movement, not the requested lane-aware AI.
- Fuel, fare, mission and damage values are simplified prototype logic.
- No real OSM extract has been downloaded or converted yet.
- No production 3D bus, traffic, environment or audio assets are included.

### Not yet done

1. Download and process the Bangladesh OSM PBF extract.
2. Validate all 8 divisions and 64 districts, route geometry, road names and places.
3. Convert OSM roads, bridges and landmarks into streamed game chunks with LOD.
4. Replace all procedural test geometry with original/licensed game assets.
5. Implement full traffic AI, passenger stops, fuel pumps, garage, save/load, GPS/minimap and bilingual localization.
6. Add online multiplayer only after the offline game loop is stable.
7. Install/verify Godot Android export template and export a signed APK.
8. Run the APK on a real Android device and profile low-end performance.

## Delivery rule

Every phase must be tested before the next phase. A phase is only called complete when the behavior is actually verified. The final APK will be delivered only after the real-device smoke test; until then, any APK is a development artifact.
