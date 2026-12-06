# Bangladesh Bus Simulator

## Phase 1 status: prototype; N1 route assembly and playable driving are not verified

This repository currently contains a self-contained Godot 4.7.2 procedural gameplay prototype. It is **not** the final game and must not be described as a complete Bangladesh map or production APK.

### Verified in this checkout

- Godot 4.7.2 headless editor import completes without errors.
- `main.tscn` runs for five headless frames without reported runtime errors. This does not verify visual playability, input behavior, or frame rate.
- `data/n1_route.json` contains 423 OSM ways with 9,252 coordinate points.
- `tools/audit_n1_connectivity.py` measures endpoint connectivity at a documented 20 m tolerance. The current compact data yields 18 connected components; the largest contains 328 ways and 508.982 km of mapped geometry. Total mapped-way length is 585.285 km.
- The audit report is stored at `reports/n1_connectivity.json`.

### Phase 1 work still required

- The compact route JSON omits `oneway`, `lanes`, `width`, and `highway` tags. Parallel carriageways cannot yet be classified, so a 240–250 km single-direction route cannot be responsibly reported from this file.
- The 18-component result is a geometric endpoint finding, not proof of physical gaps. Ways must be checked against complete OSM source data and ordered along the actual Dhaka–Chattogram route before joining.
- `main.gd` currently applies a fixed coordinate origin and scale to the route mesh; geographic alignment and route-following driving have not been visually verified.
- Controls, HUD, camera, bus, road, trees, and traffic remain procedural prototype elements. Runtime/headless checks do not establish that they meet the requested gameplay behavior.
- No Android APK or device test has been produced.

### Prototype / placeholder items that must not ship as final

- All meshes are runtime-generated boxes/cylinders; they are temporary test geometry.
- The OSM route data is present, but the current Godot road mesh is not proven to follow a correctly assembled, geographically aligned route.
- Traffic behavior is simplified movement, not the requested lane-aware AI.
- Fuel, fare, mission and damage values are simplified prototype logic.
- Full OSM tags and source data needed to classify carriageways and infer lane/width defaults are not present in the compact route JSON.
- No production 3D bus, traffic, environment or audio assets are included.

### Not yet done

1. Obtain/retain complete OSM source tags and verify the N1 Dhaka–Chattogram relation/route, carriageways, route order, and mapped discontinuities.
2. Validate all 8 divisions and 64 districts, route geometry, road names and places.
3. Assemble and geographically align N1 in Godot; implement and verify route-following driving with controls, HUD, and camera modes.
4. Convert OSM roads, bridges and landmarks into streamed game chunks with LOD.
5. Replace all procedural test geometry with original/licensed game assets.
6. Implement full traffic AI, passenger stops, fuel pumps, garage, save/load, GPS/minimap and bilingual localization.
7. Add online multiplayer only after the offline game loop is stable.
8. Install/verify Godot Android export template and export a signed APK.
9. Run the APK on a real Android device and profile low-end performance.

## Delivery rule

Every phase must be tested before the next phase. A phase is only called complete when the behavior is actually verified. The final APK will be delivered only after the real-device smoke test; until then, any APK is a development artifact.
