# বাংলাদেশ বাস সিমুলেটর — N1 প্রোটোটাইপ

এটি বিদ্যমান Godot প্রজেক্টের কাজের প্রোটোটাইপ; পূর্ণাঙ্গ সিমুলেটর বা ফোনে পরীক্ষা করা APK নয়। এই পর্যায়ে কাজের সীমা: N1 route data, চালানো যায় এমন bus prototype, screenshot/map evidence, এবং GitHub Actions debug APK।

## N1 route data — extraction যাচাই হয়েছে

বাংলাদেশের Geofabrik PBF থেকে OSM `relation/9619094` (`type=route`, `route=road`, `ref=N1`; 550 member ways) ব্যবহার করে Dhaka→Chattogram দিকের একটি ধারাবাহিক geometry chain তৈরি হয়েছে। Relation-এর সদস্য তালিকা ভৌগোলিক ক্রমে ছিল না। তাই endpoint connectivity দিয়ে সাজানো হয়েছে; relation-এ বাদ থাকা ৩টি mapped `ref=N1` highway-ও একই PBF থেকে যোগ করা হয়েছে এবং প্রতিটি segment-এ মূল OSM tags রাখা হয়েছে। নির্বাচিত chain-এ ১০৭টি way আছে, যার ১০৪টি relation member।

মাপা road geometry **236.036 km**। এটি অনুরোধের 240–250 km পরিসরের চেয়ে 3.964 km কম। এখানে শুধু নির্বাচিত OSM N1 centerline-গুলোর দৈর্ঘ্য ধরা হয়েছে; Jatrabari anchor থেকে route শুরু পর্যন্ত 1.841 km এবং Chattogram anchor-এ শেষের 0.286 km snap দূরত্ব সড়ক হিসেবে যোগ করা হয়নি। তাই মানটি RHD-এর পূর্ণ road-length figure নয়; অনুপস্থিত শহুরে approach-কে অনুমান করে যোগ করে দৈর্ঘ্য 240 km করা হয়নি।

একটানা line করতে ১৬টি same-layer, forward-aligned endpoint gap-এ সরল connector বসানো হয়েছে। Connector-গুলোর মোট দৈর্ঘ্য 2.414 km; সর্বোচ্চ 229.73 m। সবচেয়ে বড় তিনটি join:

| দৈর্ঘ্য | OSM way জোড়া | দুই endpoint (longitude, latitude) |
|---:|---|---|
| 229.73 m | `way/660119675` → `way/656171503` | (90.521829, 23.705618) → (90.524042, 23.705213) |
| 227.29 m | `way/279691066` → `way/279691060` | (91.525878, 22.915634) → (91.526804, 22.913777) |
| 226.86 m | `way/650722378` → `way/274747552` | (90.569531, 23.659286) → (90.571365, 23.658128) |

এই ১৬টি connector মানচিত্রে সরল inferred join—OSM-এ road surface হিসেবে mapped বলে ধরে নেওয়া যাবে না। দুইটি নির্বাচিত `oneway=yes` way (`way/409623411`, `way/244115103`) geometry-তে reverse direction-এ পড়েছে; বাকি segment-গুলোর legal direction-কে অগ্রাধিকার দেওয়া হয়েছে। অর্থাৎ chain একটানা, তবে OSM-এর সব oneway tag-এর সঙ্গে পুরোপুরি সামঞ্জস্যপূর্ণ নয়।

`oneway`, `lanes`, `width`, `highway`, `name`, `bridge`, `layer` সহ প্রতিটি selected way-এর সব source tag `segments[].tags`-এ সংরক্ষিত। নির্বাচিত ১০৭টি segment-এর মধ্যে ১০৭টিতে `highway` ও `name`, ১০৩টিতে `oneway`, ১০০টিতে `lanes`, ৪৩টিতে `bridge` ও `layer`; কোনো segment-এ `width` tag ছিল না, তাই road width 7 m fallback।

**316 বনাম 423:** আগের 316-way audit-এ latitude 22.35°N-এর দক্ষিণের ways বাদ ছিল; 423-way সেটে সেই cutoff-এর নিচের আরও 107টি way ছিল।

সম্পূর্ণ route data: [`data/n1_route.json`](data/n1_route.json)। Top-down view: [`evidence/n1_route_topdown.png`](evidence/n1_route_topdown.png)। উৎস: [Geofabrik Bangladesh](https://download.geofabrik.de/asia/bangladesh/), [OSM route relation](https://wiki.openstreetmap.org/wiki/Relation:route), [Bangladesh RHD N1 record](https://rhd.gov.bd/OnlineRoadNetwork/roaddetail.asp?RoadID=1958)।

## Godot driving prototype — Xvfb-এ চালিয়ে যাচাই হয়েছে

Godot 4.7.2 headless import এবং windowed Xvfb run সফল। W/↑ acceleration, S/↓ brake, A/← ও D/→ steering পরীক্ষা হয়েছে; bus-এর lateral offset road bounds-এর মধ্যে clamp হয় এবং বাম পাশের carriageway-তে থাকে। HUD-এ speed, simulated fuel, gear ও route distance দেখা যায়। Dhaka-start drive-এ HUD **10.20 km** দেখালে screenshot নেওয়া হয়েছে; পাঁচটি প্রমাণচিত্রের HUD যথাক্রমে 1.95, 3.96, 5.96, 7.97 ও 10.20 km।

বাসটি লাল box-mesh placeholder; road-ও OSM centerline থেকে তৈরি সরল একক-carriageway mesh—বাস্তব bus model, traffic, terrain বা physics handling নয়। Extracted route 236.036 km; local projection ও rounding-এর কারণে game HUD মোট 235.99 km দেখায়।

## Android debug APK — export blocker সংশোধনাধীন

`.github/workflows/android-debug.yml` Godot 4.7.2 Android ARM64 debug APK artifact তৈরির workflow। GitHub Actions Android SDK package install এবং Godot import পার করেছে; export ধাপে `Import ETC2 ASTC` setting বন্ধ থাকার কারণে ব্যর্থ হয়েছে। Setting `project.godot`-এ চালু করা হয়েছে। নতুন Actions run সফল না হওয়া পর্যন্ত APK বা download link দেওয়া যাচ্ছে না।

## উৎসের নোট

PBF snapshot: `bangladesh-261205.osm.pbf`, 2026-12-05; downloaded file SHA-256: `ce11ea77a8c5ac3cc23f713e8efe239944047911df45617a378015099eaec547`। মূল PBF `source-data/`-তে local-only; Git-এ commit করা হয় না।
