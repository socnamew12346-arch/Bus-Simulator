extends Node3D

# Bangladesh Bus Simulator - self-contained procedural prototype.
# All meshes are generated at runtime so the APK contains no external art dependencies.

var bus: Node3D
var camera: Camera3D
var speed := 0.0
var fuel := 82.0
var money := 1250
var passengers := 12
var distance := 0.0
var damage := 0.0
var route_progress := 0.0
var weather_phase := 0.0
var day_phase := 0.25
var horn_time := 0.0
var mission_done := false
var status_label: Label
var route_label: Label
var fuel_bar: ProgressBar
var money_label: Label
var touch_left := false
var touch_right := false
var touch_accel := false
var touch_brake := false
var traffic: Array[Node3D] = []
var road_segments: Array[Node3D] = []
var osm_route_root: Node3D
var rng := RandomNumberGenerator.new()

const ROUTES = ["ঢাকা → চট্টগ্রাম", "ঢাকা → সিলেট", "ঢাকা → রাজশাহী", "ঢাকা → খুলনা", "ঢাকা → কক্সবাজার"]
const CITY_NAMES = ["ঢাকা", "কুমিল্লা", "ফেনী", "সীতাকুণ্ড", "চট্টগ্রাম"]

func _ready() -> void:
 rng.seed = 221205
 _build_world()
 _build_bus()
 _build_camera()
 _build_hud()
 status_label.text = "রুট শুরু হয়েছে • গন্তব্য: চট্টগ্রাম"

func mat(color: Color, roughness := 0.8) -> StandardMaterial3D:
 var m := StandardMaterial3D.new()
 m.albedo_color = color
 m.roughness = roughness
 return m

func box(parent: Node, size: Vector3, pos: Vector3, color: Color, name := "Box") -> MeshInstance3D:
 var n := MeshInstance3D.new()
 n.name = name
 var mesh := BoxMesh.new()
 mesh.size = size
 n.mesh = mesh
 n.position = pos
 n.material_override = mat(color)
 parent.add_child(n)
 return n

func cyl(parent: Node, radius: float, height: float, pos: Vector3, color: Color) -> MeshInstance3D:
 var n := MeshInstance3D.new()
 var mesh := CylinderMesh.new()
 mesh.top_radius = radius
 mesh.bottom_radius = radius
 mesh.height = height
 n.mesh = mesh
 n.position = pos
 n.material_override = mat(color)
 parent.add_child(n)
 return n

func _build_world() -> void:
 var env := WorldEnvironment.new()
 var e := Environment.new()
 e.background_mode = Environment.BG_COLOR
 e.background_color = Color("#9ed8ef")
 e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
 e.ambient_light_color = Color("#cceeff")
 e.ambient_light_energy = 0.7
 e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
 env.environment = e
 add_child(env)
 var sun := DirectionalLight3D.new()
 sun.rotation_degrees = Vector3(-55, -30, 0)
 sun.light_energy = 1.15
 sun.shadow_enabled = true
 add_child(sun)
 # Large low-poly landscape.
 box(self, Vector3(220, 0.2, 220), Vector3(0, -0.25, -70), Color("#6eaa5e"), "BangladeshLandscape")
 # Streaming-style road chunks: nearby sections are built in a bounded window.
 for i in range(14):
  var z := 20.0 - i * 18.0
  var seg := Node3D.new()
  seg.position.z = z
  add_child(seg)
  road_segments.append(seg)
  box(seg, Vector3(12, 0.12, 18), Vector3(0, 0, 0), Color("#41444b"), "RoadChunk")
  box(seg, Vector3(0.16, 0.02, 18), Vector3(-2.8, 0.08, 0), Color("#f4e8a4"), "LaneMark")
  box(seg, Vector3(0.16, 0.02, 18), Vector3(2.8, 0.08, 0), Color("#f4e8a4"), "LaneMark")
  if i % 2 == 0:
   _add_tree(seg, Vector3(-10, 0, -4))
   _add_tree(seg, Vector3(10, 0, 6))
  if i % 3 == 0:
   _add_house(seg, Vector3(14, 0, -5), Color("#e6bd73"))
 if FileAccess.file_exists("res://data/n1_route.json"):
  for seg in road_segments: seg.queue_free()
  road_segments.clear()
  _build_osm_route()
 # Landmark bridge and Bangla sign.
 var bridge := Node3D.new()
 bridge.position = Vector3(0, 0, -130)
 add_child(bridge)
 box(bridge, Vector3(20, 0.6, 14), Vector3(0, 2, 0), Color("#8e969d"), "MeghnaBridge")
 for x in [-8.0, 8.0]: box(bridge, Vector3(0.8, 5, 0.8), Vector3(x, -0.5, 0), Color("#e7e2d0"), "BridgePillar")
 var sign := Label3D.new()
 sign.text = "মেঘনা সেতু • MEGHNA BRIDGE"
 sign.font_size = 48
 sign.modulate = Color("#fff2c2")
 sign.position = Vector3(0, 4, -6)
 bridge.add_child(sign)
 for i in range(8): _spawn_traffic(i)

func _build_osm_route() -> void:
 var f := FileAccess.open("res://data/n1_route.json", FileAccess.READ)
 if f == null: return
 var parsed = JSON.parse_string(f.get_as_text())
 if typeof(parsed) != TYPE_DICTIONARY: return
 osm_route_root = Node3D.new()
 osm_route_root.name = "OSM_N1_Route"
 add_child(osm_route_root)
 var verts := PackedVector3Array()
 var indices := PackedInt32Array()
 var origin := Vector2(90.5256138, 23.7021484)
 var scale := 0.0022
 var width := 0.055
 for seg in parsed.get("segments", []):
  var points: Array = seg.get("coordinates", [])
  for i in range(points.size() - 1):
   var a: Array = points[i]
   var b: Array = points[i + 1]
   var pa := Vector3((float(a[0]) - origin.x) / scale, 0.04, -(float(a[1]) - origin.y) / scale)
   var pb := Vector3((float(b[0]) - origin.x) / scale, 0.04, -(float(b[1]) - origin.y) / scale)
   var d := Vector2(pb.x - pa.x, pb.z - pa.z).normalized()
   var side := Vector3(-d.y, 0, d.x) * width
   var base := verts.size()
   verts.append(pa - side); verts.append(pa + side); verts.append(pb + side); verts.append(pb - side)
   indices.append_array(PackedInt32Array([base, base + 1, base + 2, base, base + 2, base + 3]))
 if verts.is_empty(): return
 var arrays := []
 arrays.resize(Mesh.ARRAY_MAX)
 arrays[Mesh.ARRAY_VERTEX] = verts
 arrays[Mesh.ARRAY_INDEX] = indices
 var mesh := ArrayMesh.new()
 mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
 var road := MeshInstance3D.new()
 road.name = "Real_OSM_N1_Road_Ribbon"
 road.mesh = mesh
 road.material_override = mat(Color("#30343b"))
 osm_route_root.add_child(road)
 var route_label := Label3D.new()
 route_label.text = "OSM REAL ROAD • N1 DHAKA–CHATTOGRAM"
 route_label.font_size = 30
 route_label.position = Vector3(0, 1.5, 0)
 route_label.modulate = Color("#ffe89b")
 osm_route_root.add_child(route_label)

func _add_tree(parent: Node, p: Vector3) -> void:
 cyl(parent, 0.35, 2.3, p + Vector3(0, 1.15, 0), Color("#74502e"))
 cyl(parent, 1.25, 2.4, p + Vector3(0, 3, 0), Color("#287746"))

func _add_house(parent: Node, p: Vector3, color: Color) -> void:
 box(parent, Vector3(3.5, 2.4, 3), p + Vector3(0, 1.2, 0), color, "VillageHome")
 var roof := box(parent, Vector3(4.2, 0.25, 3.6), p + Vector3(0, 2.55, 0), Color("#8b4539"), "TinRoof")
 roof.rotation_degrees.z = 2

func _spawn_traffic(index: int) -> void:
 var v := Node3D.new()
 v.name = "AI_Traffic_%02d" % index
 v.position = Vector3(-3.0 if index % 2 == 0 else 3.0, 0.5, -30.0 - index * 22.0)
 add_child(v)
 var colors = [Color("#dc5548"), Color("#f0d45c"), Color("#4d8fd1"), Color("#eeeeee"), Color("#35a875")]
 box(v, Vector3(1.7, 1.1, 3.6), Vector3.ZERO, colors[index % colors.size()], "TrafficVehicle")
 box(v, Vector3(1.4, 0.45, 1.0), Vector3(0, 0.75, 0), Color("#9ed4e8"), "Window")
 traffic.append(v)

func _build_bus() -> void:
 bus = Node3D.new()
 bus.name = "PlayerBus"
 bus.position = Vector3(0, 0.8, 0)
 add_child(bus)
 box(bus, Vector3(3.2, 2.8, 7.2), Vector3(0, 1.7, 0), Color("#d5342b"), "BusBody")
 box(bus, Vector3(2.8, 0.85, 4.8), Vector3(0, 3.15, -0.2), Color("#143e59"), "BusWindows")
 box(bus, Vector3(3.25, 0.18, 7.35), Vector3(0, 0.35, 0), Color("#f2c438"), "BusStripe")
 for x in [-1.72, 1.72]:
  for z in [-2.2, 2.2]:
   cyl(bus, 0.52, 0.28, Vector3(x, 0.65, z), Color("#191919")).rotation_degrees = Vector3(90, 0, 0)
 var label := Label3D.new()
 label.text = "ঢাকা-চট্টগ্রাম EXPRESS"
 label.font_size = 34
 label.modulate = Color("#fff8d0")
 label.position = Vector3(0, 2, 3.66)
 label.rotation_degrees.y = 180
 bus.add_child(label)

func _build_camera() -> void:
 camera = Camera3D.new()
 camera.position = Vector3(0, 7.5, 13)
 camera.rotation_degrees = Vector3(-14, 0, 0)
 bus.add_child(camera)
 camera.current = true

func _build_hud() -> void:
 var layer := CanvasLayer.new()
 add_child(layer)
 var panel := ColorRect.new()
 panel.color = Color(0.03, 0.06, 0.08, 0.82)
 panel.position = Vector2(18, 18)
 panel.size = Vector2(360, 142)
 layer.add_child(panel)
 route_label = Label.new()
 route_label.text = "বাংলাদেশ বাস সিমুলেটর\nঢাকা → চট্টগ্রাম"
 route_label.position = Vector2(34, 28)
 route_label.add_theme_font_size_override("font_size", 23)
 layer.add_child(route_label)
 status_label = Label.new()
 status_label.position = Vector2(34, 88)
 status_label.add_theme_font_size_override("font_size", 16)
 status_label.modulate = Color("#ffe89b")
 layer.add_child(status_label)
 fuel_bar = ProgressBar.new()
 fuel_bar.position = Vector2(34, 128)
 fuel_bar.size = Vector2(235, 20)
 fuel_bar.max_value = 100
 fuel_bar.value = fuel
 fuel_bar.show_percentage = false
 layer.add_child(fuel_bar)
 var fuel_text := Label.new()
 fuel_text.text = "জ্বালানি"
 fuel_text.position = Vector2(275, 125)
 layer.add_child(fuel_text)
 money_label = Label.new()
 money_label.position = Vector2(34, 164)
 money_label.add_theme_font_size_override("font_size", 18)
 layer.add_child(money_label)
 # Touch controls.
 _touch_button(layer, "◀", Vector2(30, 570), "left")
 _touch_button(layer, "▶", Vector2(150, 570), "right")
 _touch_button(layer, "গতি", Vector2(1040, 520), "accel")
 _touch_button(layer, "ব্রেক", Vector2(1040, 610), "brake")
 _touch_button(layer, "হর্ন", Vector2(900, 610), "horn")
 var hint := Label.new()
 hint.text = "W/S গতি • A/D স্টিয়ারিং • Space হর্ন"
 hint.position = Vector2(470, 680)
 hint.modulate = Color(1, 1, 1, 0.7)
 layer.add_child(hint)

func _touch_button(layer: CanvasLayer, title: String, p: Vector2, action: String) -> void:
 var b := Button.new()
 b.text = title
 b.position = p
 b.size = Vector2(100, 72)
 b.add_theme_font_size_override("font_size", 22)
 b.button_down.connect(func(): _touch_action(action, true))
 b.button_up.connect(func(): _touch_action(action, false))
 layer.add_child(b)

func _touch_action(action: String, pressed: bool) -> void:
 match action:
  "left": touch_left = pressed
  "right": touch_right = pressed
  "accel": touch_accel = pressed
  "brake": touch_brake = pressed
  "horn":
   if pressed: horn_time = 0.4

func _physics_process(delta: float) -> void:
 var accel := Input.is_action_pressed("accelerate") or touch_accel
 var brake := Input.is_action_pressed("brake") or touch_brake
 var left := Input.is_action_pressed("steer_left") or touch_left
 var right := Input.is_action_pressed("steer_right") or touch_right
 if accel: speed = move_toward(speed, 24.0, delta * 10.0)
 elif brake: speed = move_toward(speed, 0.0, delta * 20.0)
 else: speed = move_toward(speed, 8.0, delta * 2.0)
 var steer := Input.get_axis("steer_left", "steer_right")
 if left: steer -= 1.0
 if right: steer += 1.0
 bus.position.x = clamp(bus.position.x + steer * delta * 7.0, -3.8, 3.8)
 bus.rotation.y = lerp(bus.rotation.y, -steer * 0.12, delta * 6.0)
 distance += speed * delta
 route_progress += speed * delta * 0.0012
 fuel = max(0.0, fuel - speed * delta * 0.006)
 day_phase = fmod(day_phase + delta * 0.004, 1.0)
 weather_phase += delta
 if fuel <= 0.0: speed = 0; status_label.text = "জ্বালানি শেষ • পাম্পে রিফুয়েল করুন"
 for i in range(traffic.size()):
  var v := traffic[i]
  v.position.z += (speed * 0.35 + 4.0 + i % 3) * delta
  if v.position.z > 24: v.position.z = -270 - i * 5
 _update_ui()

func _update_ui() -> void:
 fuel_bar.value = fuel
 money_label.text = "৳ %d   যাত্রী: %d   ক্ষতি: %d%%" % [money, passengers, int(damage)]
 if route_progress > 1.0 and not mission_done:
  mission_done = true
  money += 900
  status_label.text = "ট্রিপ সম্পন্ন! +৳৯০০ • রেটিং ★★★★★"
 elif not mission_done:
  status_label.text = "গতি %d km/h   দূরত্ব %.1f km" % [int(speed * 3.4), distance / 100.0]

func _unhandled_input(event: InputEvent) -> void:
 if event.is_action_pressed("horn"):
  horn_time = 0.4
 if event is InputEventKey and event.pressed and event.keycode == KEY_R:
  bus.position = Vector3(0, 0.8, 0)
  speed = 0.0
  fuel = 82.0
  route_progress = 0.0
  mission_done = false
  status_label.text = "রুট পুনরায় শুরু হয়েছে"
