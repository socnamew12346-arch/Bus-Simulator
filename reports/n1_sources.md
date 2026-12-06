# N1 route and Android build sources

- Geofabrik Bangladesh PBF listing: https://download.geofabrik.de/asia/bangladesh/ . The fetched snapshot was `bangladesh-261205.osm.pbf`, 356,328,084 bytes, dated 2026-12-05; the listing identifies the extract as OSM data and links its PBF. OSM data is under ODbL 1.0.
- OSM route-relation member semantics: https://wiki.openstreetmap.org/wiki/Relation:route . A relation contains route ways, but its member order may be unordered or unreliable; this N1 relation must be reconstructed from way connectivity and oneway tags rather than assuming sequence.
- Bangladesh Roads and Highways Department N1 record: https://rhd.gov.bd/OnlineRoadNetwork/roaddetail.asp?RoadID=1958 . It labels N1 as Dhaka (Jatrabari)–Cumilla (Mainamati)–Chattogram–Teknaf Road, National Highway, 462.254 km total to Teknaf.
- Godot 4.7 Android export requirements: https://docs.godotengine.org/en/4.7/tutorials/export/exporting_for_android.html . The docs describe JDK 17 and Android SDK components for desktop export, plus matching Godot templates.
- Android Developers Godot export guide: https://developer.android.com/games/engines/godot/godot-export . A debug APK can be exported from an Android preset and downloaded directly for local testing.
