extends Node3D

# Bangladesh Bus Simulator - N1 driveable prototype.
# The bus body is deliberately a labeled placeholder; motion is constrained to
# the OSM route centerline so it cannot fall off the road in this prototype.

const ROUTE_FILE := "res://data/n1_route.json"
const METERS_PER_UNIT := 1.0
const DEFAULT_ROAD_WIDTH_M := 7.0
const BUS_LENGTH_M := 8.5
const BUS_WIDTH_M := 2.35
const MAX_SPEED_KMH := 100.0

var route_points: Array[Vector3] = []
var cumulative_m: PackedFloat64Array = PackedFloat64Array()
var route_length_m := 0.0
var route_index := 0
var route_width_m := DEFAULT_ROAD_WIDTH_M
var bus: Node3D
var follow_camera: Camera3D
var speed_kmh := 0.0
var fuel_l := 150.0
var distance_m := 0.0
var lane_offset_m := 0.0
var touch_accelerate := false
var touch_brake := false
var touch_left := false
var touch_right := false
var drive_label: Label
var route_label: Label
var controls_label: Label

func _ready() -> void:
 _configure_input()
 if not _load_route():
  _show_error("N1 route data is missing or invalid")
  return
 var safe_offset := maxf(0.25, route_width_m * 0.5 - BUS_WIDTH_M * 0.5 - 0.25)
 lane_offset_m = minf(route_width_m * 0.25, safe_offset)
 _build_environment()
 _build_road()
 _build_bus()
 _build_camera()
 _build_hud()
 _place_bus_on_route(0.0)

func _configure_input() -> void:
 _bind_key("accelerate", KEY_W)
 _bind_key("accelerate", KEY_UP)
 _bind_key("brake", KEY_S)
 _bind_key("brake", KEY_DOWN)
 _bind_key("steer_left", KEY_A)
 _bind_key("steer_left", KEY_LEFT)
 _bind_key("steer_right", KEY_D)
 _bind_key("steer_right", KEY_RIGHT)

func _bind_key(action: String, key: Key) -> void:
 if not InputMap.has_action(action):
  InputMap.add_action(action)
 var event := InputEventKey.new()
 event.physical_keycode = key
 InputMap.action_add_event(action, event)

func _load_route() -> bool:
 if not FileAccess.file_exists(ROUTE_FILE):
  return false
 var file := FileAccess.open(ROUTE_FILE, FileAccess.READ)
 if file == null:
  return false
 var parsed = JSON.parse_string(file.get_as_text())
 if typeof(parsed) != TYPE_DICTIONARY:
  return false
 route_width_m = float(parsed.get("road_width_m", DEFAULT_ROAD_WIDTH_M))
 var coordinates: Array = parsed.get("coordinates", [])
 if coordinates.size() < 2:
  # Compatibility fallback for the previous compact file; relation-based
  # extraction replaces this input with a correctly ordered coordinate list.
  for segment in parsed.get("segments", []):
   for point in segment.get("coordinates", []):
    if coordinates.is_empty() or coordinates[-1] != point:
     coordinates.append(point)
 if coordinates.size() < 2:
  return false
 var origin: Array = coordinates[0]
 var origin_lon := float(origin[0])
 var origin_lat := float(origin[1])
 var lat_factor := cos(deg_to_rad(origin_lat))
 for point in coordinates:
  var east_m := (float(point[0]) - origin_lon) * 111320.0 * lat_factor
  var north_m := (float(point[1]) - origin_lat) * 111320.0
  var position := Vector3(east_m, 0.0, -north_m) * METERS_PER_UNIT
  if route_points.is_empty() or route_points[-1].distance_to(position) > 0.01:
   route_points.append(position)
 if route_points.size() < 2:
  return false
 cumulative_m.resize(route_points.size())
 cumulative_m[0] = 0.0
 for i in range(1, route_points.size()):
  cumulative_m[i] = cumulative_m[i - 1] + route_points[i - 1].distance_to(route_points[i])
 route_length_m = cumulative_m[-1]
 return route_length_m > 100.0

func _build_environment() -> void:
 var env_node := WorldEnvironment.new()
 var env := Environment.new()
 env.background_mode = Environment.BG_COLOR
 env.background_color = Color("#87b4cf")
 env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
 env.ambient_light_color = Color("#dce8ec")
 env.ambient_light_energy = 0.8
 env_node.environment = env
 add_child(env_node)
 var sun := DirectionalLight3D.new()
 sun.rotation_degrees = Vector3(-45.0, -25.0, 0.0)
 sun.light_energy = 1.0
 add_child(sun)
 var ground := MeshInstance3D.new()
 var plane := PlaneMesh.new()
 plane.size = Vector2(30000.0, 30000.0)
 ground.mesh = plane
 ground.position = route_points[0] + Vector3(0.0, -0.35, 15000.0)
 var ground_material := StandardMaterial3D.new()
 ground_material.albedo_color = Color("#587a56")
 ground_material.roughness = 1.0
 ground_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
 ground.material_override = ground_material
 add_child(ground)

func _build_road() -> void:
 var vertices := PackedVector3Array()
 var indices := PackedInt32Array()
 var half_width := route_width_m * 0.5
 for i in range(route_points.size()):
  var tangent := _tangent_at(i)
  var left := Vector3(tangent.z, 0.0, -tangent.x).normalized()
  var p := route_points[i]
  vertices.append(p + left * half_width)
  vertices.append(p - left * half_width)
 for i in range(route_points.size() - 1):
  var base := i * 2
  indices.append_array(PackedInt32Array([base, base + 1, base + 3, base, base + 3, base + 2]))
 var arrays: Array = []
 arrays.resize(Mesh.ARRAY_MAX)
 arrays[Mesh.ARRAY_VERTEX] = vertices
 arrays[Mesh.ARRAY_INDEX] = indices
 var road_mesh := ArrayMesh.new()
 road_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
 var road := MeshInstance3D.new()
 road.name = "OSM_N1_single_carriageway"
 road.mesh = road_mesh
 var road_material := StandardMaterial3D.new()
 road_material.albedo_color = Color("#353a40")
 road_material.roughness = 0.95
 road_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
 road_material.cull_mode = BaseMaterial3D.CULL_DISABLED
 road.material_override = road_material
 add_child(road)
 _build_lane_marks()

func _build_lane_marks() -> void:
 var mesh := ImmediateMesh.new()
 var material := StandardMaterial3D.new()
 material.albedo_color = Color("#f4e9c2")
 material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
 material.no_depth_test = false
 mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLES, material)
 var dash_start := 0.0
 while dash_start < route_length_m:
  var dash_end := minf(dash_start + 6.0, route_length_m)
  var a := _sample_center(dash_start)
  var b := _sample_center(dash_end)
  var tangent := (b - a).normalized()
  var side := Vector3(tangent.z, 0.0, -tangent.x).normalized() * 0.055
  var lift := Vector3.UP * 0.035
  mesh.surface_add_vertex(a + side + lift)
  mesh.surface_add_vertex(a - side + lift)
  mesh.surface_add_vertex(b - side + lift)
  mesh.surface_add_vertex(a + side + lift)
  mesh.surface_add_vertex(b - side + lift)
  mesh.surface_add_vertex(b + side + lift)
  dash_start += 14.0
 mesh.surface_end()
 var marks := MeshInstance3D.new()
 marks.name = "Lane_markings"
 marks.mesh = mesh
 add_child(marks)

func _build_bus() -> void:
 bus = Node3D.new()
 bus.name = "PlaceholderBus"
 add_child(bus)
 _add_box(bus, Vector3(BUS_WIDTH_M, 2.65, BUS_LENGTH_M), Vector3(0.0, 1.55, 0.0), Color("#d7332a"), "TEMPORARY PLACEHOLDER BUS")
 _add_box(bus, Vector3(BUS_WIDTH_M * 0.86, 0.85, 4.7), Vector3(0.0, 3.2, -0.15), Color("#77b5ca"), "Cabin_windows")
 _add_box(bus, Vector3(BUS_WIDTH_M * 1.02, 0.16, BUS_LENGTH_M * 1.02), Vector3(0.0, 0.45, 0.0), Color("#e9c744"), "Lower_trim")
 for x in [-1.28, 1.28]:
  for z in [-2.65, 2.65]:
   var wheel := MeshInstance3D.new()
   var cylinder := CylinderMesh.new()
   cylinder.top_radius = 0.45
   cylinder.bottom_radius = 0.45
   cylinder.height = 0.28
   wheel.mesh = cylinder
   wheel.position = Vector3(x, 0.58, z)
   wheel.rotation_degrees = Vector3(90.0, 0.0, 0.0)
   var tire := StandardMaterial3D.new()
   tire.albedo_color = Color("#17191b")
   wheel.material_override = tire
   bus.add_child(wheel)
 var label := Label3D.new()
 label.text = "PLACEHOLDER BUS"
 label.font_size = 24
 label.position = Vector3(0.0, 2.2, 4.35)
 label.rotation_degrees.y = 180.0
 bus.add_child(label)

func _build_camera() -> void:
 follow_camera = get_node("RearFollowCamera") as Camera3D

func _build_hud() -> void:
 var layer := CanvasLayer.new()
 add_child(layer)
 var panel := ColorRect.new()
 panel.color = Color(0.025, 0.045, 0.06, 0.86)
 panel.position = Vector2(20, 18)
 panel.size = Vector2(450, 112)
 layer.add_child(panel)
 route_label = Label.new()
 route_label.position = Vector2(36, 27)
 route_label.size = Vector2(420, 28)
 route_label.add_theme_font_size_override("font_size", 19)
 route_label.text = "N1 • Dhaka → Chattogram"
 layer.add_child(route_label)
 drive_label = Label.new()
 drive_label.position = Vector2(36, 64)
 drive_label.size = Vector2(420, 55)
 drive_label.add_theme_font_size_override("font_size", 19)
 layer.add_child(drive_label)
 controls_label = Label.new()
 controls_label.position = Vector2(490, 18)
 controls_label.size = Vector2(370, 54)
 controls_label.text = "W/↑ Accelerate   S/↓ Brake\nA/← Steer left   D/→ Steer right"
 controls_label.add_theme_font_size_override("font_size", 16)
 controls_label.modulate = Color(1, 1, 1, 0.85)
 layer.add_child(controls_label)
 var placeholder_label := Label.new()
 placeholder_label.position = Vector2(490, 77)
 placeholder_label.size = Vector2(450, 26)
 placeholder_label.text = "PLACEHOLDER BUS • ROUTE-BOUNDED DRIVING"
 placeholder_label.add_theme_font_size_override("font_size", 14)
 placeholder_label.modulate = Color("#ffd477")
 layer.add_child(placeholder_label)
 _add_touch_button(layer, "◀", Vector2(35, 570), "left")
 _add_touch_button(layer, "▶", Vector2(145, 570), "right")
 _add_touch_button(layer, "ACCEL", Vector2(1030, 520), "accelerate")
 _add_touch_button(layer, "BRAKE", Vector2(1030, 610), "brake")
 _update_hud()

func _add_touch_button(layer: CanvasLayer, title: String, position: Vector2, action: String) -> void:
 var button := Button.new()
 button.text = title
 button.position = position
 button.size = Vector2(100, 72)
 button.add_theme_font_size_override("font_size", 19)
 button.button_down.connect(func(): _set_touch_action(action, true))
 button.button_up.connect(func(): _set_touch_action(action, false))
 layer.add_child(button)

func _set_touch_action(action: String, pressed: bool) -> void:
 match action:
  "left": touch_left = pressed
  "right": touch_right = pressed
  "accelerate": touch_accelerate = pressed
  "brake": touch_brake = pressed

func _physics_process(delta: float) -> void:
 if route_points.size() < 2 or bus == null:
  return
 var accelerating := Input.is_action_pressed("accelerate") or touch_accelerate
 var braking := Input.is_action_pressed("brake") or touch_brake
 var steer := -Input.get_axis("steer_left", "steer_right")
 if touch_left:
  steer += 1.0
 if touch_right:
  steer -= 1.0
 steer = clampf(steer, -1.0, 1.0)
 if accelerating:
  speed_kmh = move_toward(speed_kmh, MAX_SPEED_KMH, 22.0 * delta)
 elif braking:
  speed_kmh = move_toward(speed_kmh, 0.0, 55.0 * delta)
 else:
  speed_kmh = move_toward(speed_kmh, 0.0, 1.2 * delta)
 var safe_offset := maxf(0.25, route_width_m * 0.5 - BUS_WIDTH_M * 0.5 - 0.25)
 lane_offset_m = clampf(lane_offset_m + steer * 2.4 * delta, 0.0, safe_offset)
 var next_distance := distance_m + speed_kmh / 3.6 * delta
 if next_distance >= route_length_m:
  distance_m = route_length_m
  speed_kmh = 0.0
 else:
  distance_m = next_distance
 fuel_l = maxf(0.0, fuel_l - (speed_kmh / 3.6 * delta) * 0.00012)
 _place_bus_on_route(distance_m)
 _update_hud()

func _place_bus_on_route(meters: float) -> void:
 var sample := _sample_route(meters)
 var center: Vector3 = sample[0]
 var tangent: Vector3 = sample[1]
 var left := Vector3(tangent.z, 0.0, -tangent.x).normalized()
 bus.position = center + left * lane_offset_m
 bus.rotation.y = atan2(-tangent.x, -tangent.z)
 if follow_camera != null:
  follow_camera.position = bus.position - tangent * 14.0 + Vector3.UP * 5.2
  follow_camera.look_at(bus.position + tangent * 12.0 + Vector3.UP * 1.4, Vector3.UP)

func _sample_center(meters: float) -> Vector3:
 return _sample_route(meters)[0]

func _sample_route(meters: float) -> Array:
 var d := clampf(meters, 0.0, route_length_m)
 while route_index < cumulative_m.size() - 2 and cumulative_m[route_index + 1] < d:
  route_index += 1
 while route_index > 0 and cumulative_m[route_index] > d:
  route_index -= 1
 var a := route_points[route_index]
 var b := route_points[route_index + 1]
 var span := maxf(0.001, cumulative_m[route_index + 1] - cumulative_m[route_index])
 var t := clampf((d - cumulative_m[route_index]) / span, 0.0, 1.0)
 return [a.lerp(b, t), (b - a).normalized()]

func _tangent_at(index: int) -> Vector3:
 var previous := route_points[maxi(0, index - 1)]
 var following := route_points[mini(route_points.size() - 1, index + 1)]
 var tangent := following - previous
 tangent.y = 0.0
 return tangent.normalized()

func _add_box(parent: Node, size: Vector3, position: Vector3, color: Color, node_name: String) -> void:
 var mesh_instance := MeshInstance3D.new()
 mesh_instance.name = node_name
 var box_mesh := BoxMesh.new()
 box_mesh.size = size
 mesh_instance.mesh = box_mesh
 mesh_instance.position = position
 var material := StandardMaterial3D.new()
 material.albedo_color = color
 material.roughness = 0.82
 mesh_instance.material_override = material
 parent.add_child(mesh_instance)

func _update_hud() -> void:
 if drive_label == null:
  return
 var gear := "D1"
 if speed_kmh >= 80.0:
  gear = "D6"
 elif speed_kmh >= 65.0:
  gear = "D5"
 elif speed_kmh >= 48.0:
  gear = "D4"
 elif speed_kmh >= 32.0:
  gear = "D3"
 elif speed_kmh >= 16.0:
  gear = "D2"
 drive_label.text = "Speed %03d km/h     Fuel %05.1f L     Gear %s\nDistance %05.2f / %.2f km" % [int(speed_kmh), fuel_l, gear, distance_m / 1000.0, route_length_m / 1000.0]

func _show_error(message: String) -> void:
 var label := Label.new()
 label.text = message
 label.position = Vector2(40, 40)
 add_child(label)
