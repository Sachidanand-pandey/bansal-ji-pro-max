extends RefCounted

# Builds the 3D Indian startup office, meeting room, dynamic props, and controllable lighting.


static func make_mat(
		color: Color,
		roughness: float = 0.72,
		metallic: float = 0.0,
		alpha: float = 1.0
) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.roughness = roughness
	mat.metallic = metallic
	if alpha < 1.0:
		mat.albedo_color.a = alpha
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	return mat


static func add_box(
		parent: Node3D,
		pos: Vector3,
		size: Vector3,
		mat: Material,
		rot_deg: Vector3 = Vector3.ZERO,
		node_name: String = ""
) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	if not node_name.is_empty():
		mi.name = node_name
	var mesh := BoxMesh.new()
	mesh.size = size
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot_deg
	parent.add_child(mi)
	return mi


static func add_cylinder(
		parent: Node3D,
		pos: Vector3,
		top_r: float,
		bot_r: float,
		height: float,
		mat: Material,
		rot_deg: Vector3 = Vector3.ZERO,
		node_name: String = ""
) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	if not node_name.is_empty():
		mi.name = node_name
	var mesh := CylinderMesh.new()
	mesh.top_radius = top_r
	mesh.bottom_radius = bot_r
	mesh.height = height
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot_deg
	parent.add_child(mi)
	return mi


static func add_sphere(
		parent: Node3D,
		pos: Vector3,
		radius: float,
		mat: Material,
		scale_vec: Vector3 = Vector3.ONE,
		rot_deg: Vector3 = Vector3.ZERO
) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var mesh := SphereMesh.new()
	mesh.radius = radius
	mesh.height = radius * 2.0
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.scale = scale_vec
	mi.rotation_degrees = rot_deg
	parent.add_child(mi)
	return mi


static func add_prism(
		parent: Node3D,
		pos: Vector3,
		size: Vector3,
		mat: Material,
		rot_deg: Vector3 = Vector3.ZERO
) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var mesh := PrismMesh.new()
	mesh.size = size
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot_deg
	parent.add_child(mi)
	return mi


static func build_office(root: Node3D, ui_font: Font) -> Dictionary:
	var lighting := Node3D.new()
	lighting.name = "StudioLighting"
	root.add_child(lighting)
	var light_refs := _build_lighting(lighting)

	var office := Node3D.new()
	office.name = "IndianOffice"
	root.add_child(office)

	_build_room_shell(office)
	var notice_lbl := _build_wall_decor(office, ui_font)
	_build_boss_zone(office, ui_font)
	_build_cubicle_cluster(office, ui_font)
	_build_bookshelf_and_chai_station(office)
	_build_potted_plant(office, Vector3(-4.6, 0.0, -3.9))
	_build_potted_plant(office, Vector3(4.5, 0.0, -3.9))
	_build_potted_plant(office, Vector3(-4.6, 0.0, 2.8))

	var fans: Array[Node3D] = [
		_build_ceiling_fan(office, Vector3(-1.4, 3.62, -1.2)),
		_build_ceiling_fan(office, Vector3(1.8, 3.62, 1.2)),
	]

	var laptop_refs := _build_insert_laptop(root, ui_font)

	var meeting_refs := _build_meeting_room(root, ui_font)
	var meeting_room: Node3D = meeting_refs["meeting_root"]
	meeting_room.visible = false

	return {
		"fans": fans,
		"office_root": office,
		"meeting_root": meeting_room,
		"meeting_board_lbl": meeting_refs["board_lbl"],
		"notice_lbl": notice_lbl,
		"lighting": light_refs,
		"insert_laptop": laptop_refs,
	}


static func _build_lighting(parent: Node3D) -> Dictionary:
	var world_env := WorldEnvironment.new()
	var env := Environment.new()
	var sky := Sky.new()
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.36, 0.66, 0.94)
	sky_mat.sky_horizon_color = Color(0.90, 0.91, 0.94)
	sky_mat.ground_bottom_color = Color(0.45, 0.38, 0.30)
	sky_mat.ground_horizon_color = Color(0.82, 0.77, 0.70)
	sky.sky_material = sky_mat
	env.sky = sky
	env.background_mode = Environment.BG_SKY
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.78
	world_env.environment = env
	parent.add_child(world_env)

	var sun := DirectionalLight3D.new()
	sun.name = "WindowSunlight"
	sun.position = Vector3(-4.5, 5.2, 3.2)
	sun.rotation_degrees = Vector3(-44.0, -35.0, 0.0)
	sun.light_color = Color(1.0, 0.96, 0.90)
	sun.light_energy = 1.20
	sun.shadow_enabled = true
	sun.shadow_blur = 1.8
	parent.add_child(sun)

	var lamps: Array[OmniLight3D] = []
	for lx in [-2.3, 2.3]:
		for lz in [-1.8, 1.8]:
			var lamp := OmniLight3D.new()
			lamp.position = Vector3(lx, 3.35, lz)
			lamp.light_color = Color(1.0, 0.96, 0.88)
			lamp.light_energy = 1.05
			lamp.omni_range = 9.5
			parent.add_child(lamp)
			lamps.append(lamp)

	return {
		"world_env": world_env,
		"env": env,
		"sun": sun,
		"lamps": lamps,
	}


static func set_lighting_dim(light_refs: Dictionary, dimmed: bool) -> void:
	if light_refs.is_empty():
		return
	var env: Environment = light_refs.get("env")
	var sun: DirectionalLight3D = light_refs.get("sun")
	var lamps: Array = light_refs.get("lamps", [])
	if env:
		env.ambient_light_energy = 0.16 if dimmed else 0.78
	if sun:
		sun.light_energy = 0.22 if dimmed else 1.20
		sun.light_color = Color(0.42, 0.52, 0.78) if dimmed else Color(1.0, 0.96, 0.90)
	for l in lamps:
		if l is OmniLight3D:
			var ol := l as OmniLight3D
			ol.light_energy = 0.14 if dimmed else 1.05
			ol.light_color = Color(0.45, 0.56, 0.82) if dimmed else Color(1.0, 0.96, 0.88)


static func _build_room_shell(parent: Node3D) -> void:
	var tile_a := make_mat(Color(0.94, 0.90, 0.81), 0.52)
	var tile_b := make_mat(Color(0.89, 0.83, 0.72), 0.56)
	var wall_mat := make_mat(Color(0.95, 0.89, 0.76), 0.88)
	var dado_mat := make_mat(Color(0.58, 0.35, 0.20), 0.64)
	var ceiling_mat := make_mat(Color(0.97, 0.96, 0.94), 0.92)

	# Checkered vitrified office tile floor (12m x 10m)
	add_box(parent, Vector3(0.0, -0.06, 0.0), Vector3(12.0, 0.1, 10.0), tile_b, Vector3.ZERO, "FloorBase")
	for gx in range(-6, 6):
		for gz in range(-5, 5):
			if (gx + gz) % 2 == 0:
				add_box(parent, Vector3(gx + 0.5, 0.002, gz + 0.5), Vector3(0.98, 0.008, 0.98), tile_a)

	# Ceiling & LED tube panels
	add_box(parent, Vector3(0.0, 3.85, 0.0), Vector3(12.0, 0.1, 10.0), ceiling_mat, Vector3.ZERO, "Ceiling")
	var panel_mat := make_mat(Color(1.0, 0.99, 0.95), 0.2)
	panel_mat.emission_enabled = true
	panel_mat.emission = Color(1.0, 0.97, 0.88)
	panel_mat.emission_energy_multiplier = 1.6
	for px in [-3.0, 0.0, 3.0]:
		for pz in [-2.2, 1.4]:
			add_box(parent, Vector3(px, 3.78, pz), Vector3(1.5, 0.04, 0.34), panel_mat)

	# Back, left, and right walls with wooden skirting
	add_box(parent, Vector3(0.0, 1.9, -4.75), Vector3(12.0, 3.8, 0.12), wall_mat, Vector3.ZERO, "BackWall")
	add_box(parent, Vector3(0.0, 0.42, -4.68), Vector3(12.0, 0.84, 0.04), dado_mat)

	add_box(parent, Vector3(-5.75, 1.9, 0.0), Vector3(0.12, 3.8, 10.0), wall_mat, Vector3.ZERO, "LeftWall")
	add_box(parent, Vector3(-5.68, 0.42, 0.0), Vector3(0.04, 0.84, 10.0), dado_mat)

	add_box(parent, Vector3(5.75, 1.9, 0.0), Vector3(0.12, 3.8, 10.0), wall_mat, Vector3.ZERO, "RightWall")
	add_box(parent, Vector3(5.68, 0.42, 0.0), Vector3(0.04, 0.84, 10.0), dado_mat)

	# Left-wall sunny window
	var frame_mat := make_mat(Color(0.84, 0.24, 0.18), 0.45)
	var glass_mat := make_mat(Color(0.62, 0.86, 0.98), 0.08, 0.1, 0.42)
	add_box(parent, Vector3(-5.67, 2.1, -1.2), Vector3(0.08, 1.75, 2.5), frame_mat)
	add_box(parent, Vector3(-5.64, 2.1, -1.2), Vector3(0.03, 1.56, 2.3), glass_mat)
	add_box(parent, Vector3(-5.62, 2.1, -1.2), Vector3(0.05, 1.58, 0.06), frame_mat)
	add_box(parent, Vector3(-5.62, 2.1, -1.2), Vector3(0.05, 0.06, 2.34), frame_mat)

	# Glass cabin partition on back-right wall (like modern office conference wing)
	var alu := make_mat(Color(0.45, 0.48, 0.52), 0.35, 0.5)
	add_box(parent, Vector3(3.6, 1.5, -2.5), Vector3(3.8, 2.6, 0.04), make_mat(Color(0.75, 0.88, 0.95), 0.08, 0.1, 0.20))
	add_box(parent, Vector3(3.6, 2.82, -2.5), Vector3(3.85, 0.07, 0.07), alu)
	add_box(parent, Vector3(1.70, 1.45, -2.5), Vector3(0.07, 2.8, 0.07), alu)

	# Wooden entrance door on back-right wall + fire extinguisher
	var door_mat := make_mat(Color(0.46, 0.26, 0.14), 0.5)
	var handle_mat := make_mat(Color(0.86, 0.72, 0.28), 0.25, 0.8)
	add_box(parent, Vector3(3.4, 1.15, -4.67), Vector3(1.15, 2.30, 0.06), door_mat)
	add_sphere(parent, Vector3(2.96, 1.12, -4.62), 0.045, handle_mat)

	var ext_red := make_mat(Color(0.82, 0.12, 0.12), 0.35)
	add_cylinder(parent, Vector3(4.35, 1.05, -4.55), 0.075, 0.075, 0.42, ext_red)
	add_cylinder(parent, Vector3(4.35, 1.30, -4.55), 0.025, 0.03, 0.08, make_mat(Color(0.14, 0.14, 0.16)))


static func _build_wall_decor(parent: Node3D, ui_font: Font) -> Label3D:
	var frame_dark := make_mat(Color(0.24, 0.16, 0.12), 0.5)
	var red_banner := make_mat(Color(0.76, 0.14, 0.14), 0.45)
	var gold_trim := make_mat(Color(0.95, 0.76, 0.26), 0.25, 0.65)
	var white_card := make_mat(Color(0.99, 0.99, 0.98), 0.75)

	# Main Company Startup Banner on back wall
	add_box(parent, Vector3(-0.2, 3.05, -4.66), Vector3(3.1, 0.68, 0.06), gold_trim)
	add_box(parent, Vector3(-0.2, 3.05, -4.63), Vector3(2.96, 0.54, 0.03), red_banner)
	var sign_lbl := Label3D.new()
	sign_lbl.text = "MALIK JI PRO MAX PVT. LTD.\nEst. 2025 • Unicorn Soon*"
	sign_lbl.font = ui_font
	sign_lbl.font_size = 36
	sign_lbl.pixel_size = 0.0040
	sign_lbl.modulate = Color(1.0, 0.92, 0.54)
	sign_lbl.outline_modulate = Color(0.25, 0.04, 0.04)
	sign_lbl.outline_size = 6
	sign_lbl.position = Vector3(-0.2, 3.05, -4.60)
	parent.add_child(sign_lbl)

	# Funny Q4 Goal Whiteboard on left of back wall
	add_box(parent, Vector3(-3.3, 2.25, -4.66), Vector3(1.65, 1.25, 0.05), frame_dark)
	add_box(parent, Vector3(-3.3, 2.25, -4.63), Vector3(1.54, 1.14, 0.02), white_card)
	var board_lbl := Label3D.new()
	board_lbl.text = "Q4 GOAL:\nUNICORN\n\nBudget: ₹500"
	board_lbl.font = ui_font
	board_lbl.font_size = 36
	board_lbl.pixel_size = 0.0040
	board_lbl.modulate = Color(0.12, 0.34, 0.78)
	board_lbl.outline_size = 0
	board_lbl.position = Vector3(-3.3, 2.25, -4.61)
	parent.add_child(board_lbl)

	# Cork Notice Board (dynamic per episode!)
	var cork_mat := make_mat(Color(0.76, 0.56, 0.36), 0.85)
	add_box(parent, Vector3(-1.35, 2.15, -4.66), Vector3(1.25, 0.95, 0.05), frame_dark)
	add_box(parent, Vector3(-1.35, 2.15, -4.63), Vector3(1.14, 0.84, 0.02), cork_mat)
	add_box(parent, Vector3(-1.35, 2.18, -4.615), Vector3(0.62, 0.48, 0.01), white_card)
	var notice_lbl := Label3D.new()
	notice_lbl.text = "NOTICE\nLeave = Half Day\nNo Excuses!"
	notice_lbl.font = ui_font
	notice_lbl.font_size = 26
	notice_lbl.pixel_size = 0.0032
	notice_lbl.modulate = Color(0.78, 0.12, 0.12)
	notice_lbl.outline_size = 0
	notice_lbl.position = Vector3(-1.35, 2.18, -4.605)
	parent.add_child(notice_lbl)

	# HUSTLE 24x7 dark poster
	add_box(parent, Vector3(1.85, 2.25, -4.66), Vector3(0.95, 1.15, 0.04), make_mat(Color(0.08, 0.12, 0.24)))
	var hustle_lbl := Label3D.new()
	hustle_lbl.text = "HUSTLE\n24x7 🔥"
	hustle_lbl.font = ui_font
	hustle_lbl.font_size = 44
	hustle_lbl.pixel_size = 0.0042
	hustle_lbl.modulate = Color(1.0, 0.86, 0.25)
	hustle_lbl.outline_size = 0
	hustle_lbl.position = Vector3(1.85, 2.25, -4.62)
	parent.add_child(hustle_lbl)

	# Wall Clock
	var clock_rim := make_mat(Color(0.18, 0.14, 0.12), 0.4)
	var clock_face := make_mat(Color(0.99, 0.99, 0.97), 0.6)
	var hand_mat := make_mat(Color(0.1, 0.1, 0.1), 0.3)
	add_cylinder(parent, Vector3(3.15, 2.85, -4.65), 0.34, 0.34, 0.06, clock_rim, Vector3(90.0, 0.0, 0.0))
	add_cylinder(parent, Vector3(3.15, 2.85, -4.62), 0.29, 0.29, 0.03, clock_face, Vector3(90.0, 0.0, 0.0))
	add_box(parent, Vector3(3.15, 2.94, -4.59), Vector3(0.025, 0.16, 0.02), hand_mat)
	add_box(parent, Vector3(3.23, 2.85, -4.59), Vector3(0.14, 0.025, 0.02), hand_mat)

	# Split AC unit on top-right wall
	var ac_mat := make_mat(Color(0.95, 0.96, 0.98), 0.35)
	var vent_mat := make_mat(Color(0.25, 0.27, 0.30), 0.6)
	add_box(parent, Vector3(4.35, 3.15, -4.52), Vector3(1.35, 0.36, 0.30), ac_mat)
	add_box(parent, Vector3(4.35, 3.01, -4.38), Vector3(1.18, 0.05, 0.04), vent_mat)

	return notice_lbl


static func _build_boss_zone(parent: Node3D, ui_font: Font) -> void:
	var desk := Node3D.new()
	desk.name = "BossDesk"
	desk.position = Vector3(-0.3, 0.0, -3.55)
	parent.add_child(desk)

	var teak := make_mat(Color(0.48, 0.26, 0.14), 0.45)
	var dark_wood := make_mat(Color(0.30, 0.16, 0.09), 0.55)
	var leather := make_mat(Color(0.16, 0.13, 0.12), 0.5)
	var chrome := make_mat(Color(0.76, 0.78, 0.82), 0.25, 0.8)

	add_box(desk, Vector3(0.0, 0.74, 0.0), Vector3(2.1, 0.07, 0.88), teak)
	add_box(desk, Vector3(0.0, 0.37, 0.35), Vector3(1.9, 0.70, 0.06), dark_wood)
	add_box(desk, Vector3(-0.78, 0.36, 0.0), Vector3(0.44, 0.70, 0.74), dark_wood)
	add_box(desk, Vector3(0.78, 0.36, 0.0), Vector3(0.44, 0.70, 0.74), dark_wood)

	# Boss chair
	add_box(desk, Vector3(0.0, 0.45, -0.74), Vector3(0.58, 0.09, 0.52), leather)
	add_box(desk, Vector3(0.0, 0.90, -0.98), Vector3(0.56, 0.82, 0.10), leather)
	add_cylinder(desk, Vector3(0.0, 0.23, -0.74), 0.04, 0.05, 0.40, chrome)
	add_cylinder(desk, Vector3(0.0, 0.04, -0.74), 0.28, 0.30, 0.05, chrome)

	# Monitor off to left side so it never blocks Malik Ji's torso/face in closeups
	add_box(desk, Vector3(-0.72, 0.95, -0.10), Vector3(0.52, 0.32, 0.03), make_mat(Color(0.10, 0.12, 0.16), 0.2))
	add_box(desk, Vector3(0.68, 0.80, -0.05), Vector3(0.28, 0.05, 0.34), make_mat(Color(0.84, 0.20, 0.18)))
	add_box(desk, Vector3(0.68, 0.85, -0.05), Vector3(0.26, 0.05, 0.32), make_mat(Color(0.18, 0.56, 0.34)))

	add_box(desk, Vector3(0.12, 0.81, 0.30), Vector3(0.46, 0.10, 0.07), dark_wood, Vector3(-18.0, 0.0, 0.0))
	var plate_lbl := Label3D.new()
	plate_lbl.text = "MALIK JI"
	plate_lbl.font = ui_font
	plate_lbl.font_size = 26
	plate_lbl.pixel_size = 0.0026
	plate_lbl.modulate = Color(0.98, 0.84, 0.34)
	plate_lbl.outline_size = 0
	plate_lbl.position = Vector3(0.12, 0.81, 0.345)
	desk.add_child(plate_lbl)


static func _build_cubicle_cluster(parent: Node3D, ui_font: Font) -> void:
	var panel_mat := make_mat(Color(0.55, 0.59, 0.63), 0.88)
	var trim_mat := make_mat(Color(0.22, 0.24, 0.28), 0.45)
	var desk_top := make_mat(Color(0.86, 0.78, 0.66), 0.45)
	var chair_mat := make_mat(Color(0.18, 0.22, 0.30), 0.72)
	var bezel_mat := make_mat(Color(0.12, 0.14, 0.18), 0.25)
	var screen_ui := make_mat(Color(0.95, 0.97, 0.99), 0.3)
	screen_ui.emission_enabled = true
	screen_ui.emission = Color(0.84, 0.90, 0.96)
	screen_ui.emission_energy_multiplier = 0.25
	var leg_mat := make_mat(Color(0.20, 0.22, 0.26), 0.4, 0.5)

	# Left & Right Workstation Cubicles leaving clean central walking aisle
	var stations := [
		{"pos": Vector3(-2.45, 0.0, -0.45), "yaw": 0.0},
		{"pos": Vector3(2.45, 0.0, -0.45), "yaw": 0.0},
		{"pos": Vector3(-2.45, 0.0, 2.05), "yaw": 0.0},
		{"pos": Vector3(2.45, 0.0, 2.05), "yaw": 0.0},
	]
	for st in stations:
		var c := Node3D.new()
		c.position = st["pos"]
		c.rotation_degrees = Vector3(0.0, st["yaw"], 0.0)
		parent.add_child(c)

		# Cubicle partition walls with crisp dark edge trim
		add_box(c, Vector3(0.0, 0.58, -0.46), Vector3(1.70, 1.16, 0.06), panel_mat)
		add_box(c, Vector3(0.0, 1.18, -0.46), Vector3(1.72, 0.05, 0.075), trim_mat)
		add_box(c, Vector3(-0.82, 0.58, 0.0), Vector3(0.06, 1.16, 0.92), panel_mat)
		add_box(c, Vector3(-0.82, 1.18, 0.0), Vector3(0.075, 0.05, 0.94), trim_mat)

		# Desk & spreadsheet monitor (offset slightly left so character faces stay unobstructed)
		add_box(c, Vector3(0.0, 0.72, -0.05), Vector3(1.50, 0.05, 0.72), desk_top)
		add_cylinder(c, Vector3(0.66, 0.35, 0.22), 0.025, 0.025, 0.70, leg_mat)
		add_cylinder(c, Vector3(0.66, 0.35, -0.32), 0.025, 0.025, 0.70, leg_mat)
		add_box(c, Vector3(-0.34, 0.94, -0.24), Vector3(0.50, 0.30, 0.03), bezel_mat, Vector3(0.0, 18.0, 0.0))
		add_box(c, Vector3(-0.33, 0.94, -0.22), Vector3(0.44, 0.24, 0.01), screen_ui, Vector3(0.0, 18.0, 0.0))
		var grid_lbl := Label3D.new()
		grid_lbl.text = "Q4 SHEET\n₹500  |  0%"
		grid_lbl.font = ui_font
		grid_lbl.font_size = 18
		grid_lbl.pixel_size = 0.0022
		grid_lbl.modulate = Color(0.14, 0.42, 0.22)
		grid_lbl.outline_size = 0
		grid_lbl.position = Vector3(-0.32, 0.94, -0.21)
		grid_lbl.rotation_degrees = Vector3(0.0, 18.0, 0.0)
		c.add_child(grid_lbl)
		add_cylinder(c, Vector3(-0.34, 0.77, -0.24), 0.03, 0.04, 0.08, leg_mat)
		_add_chai_cup(c, Vector3(0.48, 0.75, 0.12))

		# Swivel chair
		add_box(c, Vector3(0.0, 0.44, 0.56), Vector3(0.46, 0.07, 0.44), chair_mat)
		add_box(c, Vector3(0.0, 0.74, 0.76), Vector3(0.44, 0.50, 0.07), chair_mat)
		add_cylinder(c, Vector3(0.0, 0.22, 0.56), 0.03, 0.03, 0.40, leg_mat)
		add_cylinder(c, Vector3(0.0, 0.03, 0.56), 0.24, 0.24, 0.04, leg_mat)


static func _build_insert_laptop(parent: Node3D, ui_font: Font) -> Dictionary:
	# Dedicated desk-corner 3D laptop displaying live WhatsApp-style Office Family chat!
	var rig := Node3D.new()
	rig.name = "InsertLaptopRig"
	rig.position = Vector3(3.10, 0.0, -1.65)
	parent.add_child(rig)

	var desk_mat := make_mat(Color(0.88, 0.81, 0.70), 0.45)
	var body_mat := make_mat(Color(0.18, 0.19, 0.24), 0.35, 0.4)
	var edge_mat := make_mat(Color(0.10, 0.09, 0.16), 0.5)
	add_box(rig, Vector3(0.0, 0.72, 0.0), Vector3(1.15, 0.06, 0.78), desk_mat)
	add_box(rig, Vector3(0.0, 0.36, 0.0), Vector3(1.05, 0.70, 0.68), make_mat(Color(0.45, 0.30, 0.20)))

	# Laptop base + keyboard deck
	add_box(rig, Vector3(0.0, 0.762, 0.06), Vector3(0.50, 0.022, 0.34), edge_mat)
	add_box(rig, Vector3(0.0, 0.774, 0.06), Vector3(0.47, 0.008, 0.31), body_mat)

	# Laptop lid tilted slightly back
	var lid := Node3D.new()
	lid.position = Vector3(0.0, 0.77, -0.10)
	lid.rotation_degrees = Vector3(-12.0, 0.0, 0.0)
	rig.add_child(lid)

	add_box(lid, Vector3(0.0, 0.175, 0.0), Vector3(0.52, 0.35, 0.022), edge_mat)
	add_box(lid, Vector3(0.0, 0.175, 0.006), Vector3(0.49, 0.32, 0.014), body_mat)

	# Live SubViewport rendering crisp chat UI onto the laptop screen
	var vp := SubViewport.new()
	vp.size = Vector2i(520, 340)
	vp.transparent_bg = false
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	rig.add_child(vp)

	var bg := ColorRect.new()
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.color = Color(0.92, 0.90, 0.85)
	vp.add_child(bg)

	var vbox := VBoxContainer.new()
	vbox.set_anchors_preset(Control.PRESET_FULL_RECT)
	vbox.add_theme_constant_override("separation", 10)
	vp.add_child(vbox)

	var hdr := PanelContainer.new()
	var hdr_style := StyleBoxFlat.new()
	hdr_style.bg_color = Color(0.06, 0.24, 0.18)
	hdr_style.content_margin_left = 18
	hdr_style.content_margin_right = 18
	hdr_style.content_margin_top = 12
	hdr_style.content_margin_bottom = 12
	hdr.add_theme_stylebox_override("panel", hdr_style)
	vbox.add_child(hdr)

	var hdr_lbl := Label.new()
	hdr_lbl.text = "Office Family  (48)"
	hdr_lbl.add_theme_font_override("font", ui_font)
	hdr_lbl.add_theme_font_size_override("font_size", 24)
	hdr_lbl.modulate = Color.WHITE
	hdr.add_child(hdr_lbl)

	var msg_list := VBoxContainer.new()
	msg_list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	msg_list.add_theme_constant_override("separation", 10)
	var pad := MarginContainer.new()
	pad.add_theme_constant_override("margin_left", 16)
	pad.add_theme_constant_override("margin_right", 16)
	pad.add_theme_constant_override("margin_top", 8)
	pad.add_theme_constant_override("margin_bottom", 12)
	pad.size_flags_vertical = Control.SIZE_EXPAND_FILL
	pad.add_child(msg_list)
	vbox.add_child(pad)

	var screen_mesh := MeshInstance3D.new()
	var quad := QuadMesh.new()
	quad.size = Vector2(0.46, 0.295)
	screen_mesh.mesh = quad
	screen_mesh.position = Vector3(0.0, 0.175, 0.016)
	var scr_mat := StandardMaterial3D.new()
	scr_mat.albedo_texture = vp.get_texture()
	scr_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	screen_mesh.material_override = scr_mat
	lid.add_child(screen_mesh)

	var refs := {
		"rig": rig,
		"hdr_lbl": hdr_lbl,
		"msg_list": msg_list,
		"ui_font": ui_font,
	}
	update_insert_laptop_chat(refs, "Office Family (48)", [
		{"text": "Sir salary kab?", "mine": false},
		{"text": "Team lunch cancel", "mine": true},
		{"text": "Meeting at 9 pm", "mine": true},
		{"text": "Good morning", "mine": false},
	])
	return refs


static func update_insert_laptop_chat(refs: Dictionary, header_title: String, messages: Array) -> void:
	if refs.is_empty():
		return
	var hdr_lbl: Label = refs.get("hdr_lbl")
	var msg_list: VBoxContainer = refs.get("msg_list")
	var ui_font: Font = refs.get("ui_font")
	if hdr_lbl:
		hdr_lbl.text = header_title
	if not msg_list:
		return
	for ch in msg_list.get_children():
		ch.queue_free()

	for m in messages:
		var is_mine := false
		var txt := ""
		if m is Dictionary:
			txt = str((m as Dictionary).get("text", ""))
			is_mine = bool((m as Dictionary).get("mine", false))
		else:
			txt = str(m)
		if txt.is_empty():
			continue

		var row := HBoxContainer.new()
		row.alignment = BoxContainer.ALIGNMENT_END if is_mine else BoxContainer.ALIGNMENT_BEGIN
		var bubble := PanelContainer.new()
		var st := StyleBoxFlat.new()
		st.bg_color = Color(0.80, 0.96, 0.72) if is_mine else Color(1.0, 1.0, 1.0)
		st.set_corner_radius_all(12)
		st.content_margin_left = 14
		st.content_margin_right = 14
		st.content_margin_top = 8
		st.content_margin_bottom = 8
		bubble.add_theme_stylebox_override("panel", st)

		var lbl := Label.new()
		lbl.text = txt
		if ui_font:
			lbl.add_theme_font_override("font", ui_font)
		lbl.add_theme_font_size_override("font_size", 21)
		lbl.modulate = Color(0.08, 0.10, 0.12)
		bubble.add_child(lbl)
		row.add_child(bubble)
		msg_list.add_child(row)


static func _build_bookshelf_and_chai_station(parent: Node3D) -> void:
	var shelf_mat := make_mat(Color(0.42, 0.25, 0.14), 0.55)
	var shelf := Node3D.new()
	shelf.name = "OfficeStorage"
	shelf.position = Vector3(5.2, 0.0, -2.5)
	parent.add_child(shelf)

	add_box(shelf, Vector3(0.0, 0.95, 0.0), Vector3(0.55, 1.90, 1.35), shelf_mat)
	var binder_colors := [
		Color(0.85, 0.24, 0.20),
		Color(0.20, 0.55, 0.82),
		Color(0.22, 0.66, 0.38),
		Color(0.92, 0.68, 0.18),
	]
	for level in [0.55, 1.05, 1.55]:
		for i in range(5):
			var c: Color = binder_colors[(i + int(level * 10)) % binder_colors.size()]
			add_box(shelf, Vector3(-0.18, level, -0.45 + i * 0.22), Vector3(0.25, 0.32, 0.12), make_mat(c))

	# Chai & Water Station on right side
	var counter := Node3D.new()
	counter.name = "ChaiStation"
	counter.position = Vector3(5.15, 0.0, 1.2)
	parent.add_child(counter)
	add_box(counter, Vector3(0.0, 0.45, 0.0), Vector3(0.68, 0.90, 1.35), make_mat(Color(0.88, 0.85, 0.80)))
	add_box(counter, Vector3(0.0, 1.05, -0.35), Vector3(0.32, 0.32, 0.32), make_mat(Color(0.95, 0.96, 0.98)))
	add_cylinder(counter, Vector3(0.0, 1.38, -0.35), 0.14, 0.14, 0.38, make_mat(Color(0.45, 0.78, 0.96), 0.15, 0.0, 0.75))
	add_cylinder(counter, Vector3(0.0, 1.02, 0.18), 0.08, 0.10, 0.22, make_mat(Color(0.75, 0.77, 0.80), 0.25, 0.7))
	_add_chai_cup(counter, Vector3(-0.14, 0.90, 0.45))
	_add_chai_cup(counter, Vector3(0.08, 0.90, 0.45))


static func _add_chai_cup(parent: Node3D, pos: Vector3) -> void:
	var cup_mat := make_mat(Color(0.96, 0.95, 0.92), 0.3)
	var chai_mat := make_mat(Color(0.68, 0.42, 0.20), 0.2)
	add_cylinder(parent, pos + Vector3(0.0, 0.045, 0.0), 0.038, 0.030, 0.09, cup_mat)
	add_cylinder(parent, pos + Vector3(0.0, 0.085, 0.0), 0.034, 0.034, 0.01, chai_mat)


static func _build_potted_plant(parent: Node3D, pos: Vector3) -> void:
	var plant := Node3D.new()
	plant.position = pos
	parent.add_child(plant)

	var pot_mat := make_mat(Color(0.72, 0.36, 0.22), 0.85)
	var leaf_dark := make_mat(Color(0.16, 0.50, 0.22), 0.65)
	var leaf_light := make_mat(Color(0.24, 0.64, 0.28), 0.65)

	add_cylinder(plant, Vector3(0.0, 0.22, 0.0), 0.22, 0.15, 0.44, pot_mat)
	add_sphere(plant, Vector3(0.0, 0.68, 0.0), 0.25, leaf_dark, Vector3(1.0, 1.35, 1.0))
	add_sphere(plant, Vector3(-0.16, 0.62, 0.10), 0.18, leaf_light)
	add_sphere(plant, Vector3(0.17, 0.65, -0.08), 0.18, leaf_light)
	add_sphere(plant, Vector3(0.02, 0.92, 0.04), 0.16, leaf_light)


static func _build_ceiling_fan(parent: Node3D, pos: Vector3) -> Node3D:
	var fan_mount := Node3D.new()
	fan_mount.position = pos
	parent.add_child(fan_mount)

	var brown_metal := make_mat(Color(0.32, 0.20, 0.12), 0.35, 0.45)
	var blade_mat := make_mat(Color(0.84, 0.74, 0.58), 0.45)

	add_cylinder(fan_mount, Vector3(0.0, 0.08, 0.0), 0.025, 0.025, 0.30, brown_metal)

	var spinner := Node3D.new()
	spinner.position = Vector3(0.0, -0.07, 0.0)
	fan_mount.add_child(spinner)

	add_cylinder(spinner, Vector3.ZERO, 0.14, 0.14, 0.09, brown_metal)
	for i in range(3):
		var blade_holder := Node3D.new()
		blade_holder.rotation_degrees = Vector3(0.0, i * 120.0, 0.0)
		spinner.add_child(blade_holder)
		add_box(blade_holder, Vector3(0.48, 0.0, 0.0), Vector3(0.72, 0.015, 0.15), blade_mat, Vector3(8.0, 0.0, 0.0))

	return spinner


static func _build_meeting_room(root: Node3D, ui_font: Font) -> Dictionary:
	var room := Node3D.new()
	room.name = "MeetingRoom"
	root.add_child(room)

	var carpet_a := make_mat(Color(0.24, 0.27, 0.34), 0.92)
	var carpet_b := make_mat(Color(0.20, 0.23, 0.29), 0.94)
	var wall_mat := make_mat(Color(0.93, 0.92, 0.89), 0.85)
	var slat_wood := make_mat(Color(0.46, 0.27, 0.15), 0.58)
	var glass_mat := make_mat(Color(0.66, 0.86, 0.96), 0.08, 0.1, 0.32)
	var alu_frame := make_mat(Color(0.20, 0.22, 0.26), 0.35, 0.65)
	var ceiling_mat := make_mat(Color(0.97, 0.97, 0.96), 0.90)

	# Carpeted floor (10.6m x 9.6m)
	add_box(room, Vector3(0.0, -0.06, 0.0), Vector3(10.6, 0.1, 9.6), carpet_b, Vector3.ZERO, "MeetingFloor")
	for gx in range(-5, 5):
		for gz in range(-4, 5):
			if (gx + gz) % 2 == 0:
				add_box(room, Vector3(gx + 0.5, 0.002, gz + 0.5), Vector3(0.97, 0.008, 0.97), carpet_a)

	# Ceiling & modern LED strip grid
	add_box(room, Vector3(0.0, 3.85, 0.0), Vector3(10.6, 0.1, 9.6), ceiling_mat)
	var led_mat := make_mat(Color(0.98, 0.99, 1.0), 0.2)
	led_mat.emission_enabled = true
	led_mat.emission = Color(0.95, 0.98, 1.0)
	led_mat.emission_energy_multiplier = 1.5
	for px in [-2.2, 2.2]:
		for pz in [-2.0, 0.5]:
			add_box(room, Vector3(px, 3.78, pz), Vector3(0.22, 0.04, 1.85), led_mat)

	# Back wall + acoustic wood slats
	add_box(room, Vector3(0.0, 1.9, -4.50), Vector3(10.6, 3.8, 0.14), wall_mat)
	for sx in [-4.2, -3.85, -3.5, -3.15, 3.15, 3.5, 3.85, 4.2]:
		add_box(room, Vector3(sx, 1.85, -4.40), Vector3(0.14, 3.4, 0.05), slat_wood)

	# Left & right walls
	add_box(room, Vector3(-5.05, 1.9, 0.0), Vector3(0.14, 3.8, 9.6), wall_mat)
	add_box(room, Vector3(-4.97, 2.1, -0.8), Vector3(0.05, 1.8, 3.0), glass_mat)
	add_box(room, Vector3(-4.95, 2.1, -0.8), Vector3(0.06, 1.84, 0.07), alu_frame)

	add_box(room, Vector3(5.05, 1.9, 0.0), Vector3(0.10, 3.8, 9.6), glass_mat)
	add_box(room, Vector3(5.00, 0.35, 0.0), Vector3(0.12, 0.70, 9.6), alu_frame)
	add_box(room, Vector3(5.00, 3.65, 0.0), Vector3(0.12, 0.30, 9.6), alu_frame)
	for mz in [-3.2, -1.0, 1.2, 3.4]:
		add_box(room, Vector3(5.00, 1.9, mz), Vector3(0.12, 3.6, 0.08), alu_frame)

	# Presentation / Projector Screen on back wall
	var screen_frame := make_mat(Color(0.12, 0.13, 0.16), 0.35, 0.4)
	var screen_face := make_mat(Color(0.98, 0.99, 1.0), 0.45)
	screen_face.emission_enabled = true
	screen_face.emission = Color(0.92, 0.96, 1.0)
	screen_face.emission_energy_multiplier = 0.25
	add_box(room, Vector3(0.0, 2.38, -4.38), Vector3(3.15, 1.55, 0.06), screen_frame)
	add_box(room, Vector3(0.0, 2.38, -4.34), Vector3(2.96, 1.36, 0.02), screen_face)

	var board_lbl := Label3D.new()
	board_lbl.text = "Q4 BOARD MEETING\nTargets: +500%\nBudget: ₹500"
	board_lbl.font = ui_font
	board_lbl.font_size = 36
	board_lbl.pixel_size = 0.0042
	board_lbl.modulate = Color(0.12, 0.24, 0.56)
	board_lbl.outline_size = 0
	board_lbl.position = Vector3(0.0, 2.40, -4.31)
	room.add_child(board_lbl)

	# Conference Room Header Sign & Split AC
	add_box(room, Vector3(0.0, 3.40, -4.38), Vector3(2.8, 0.38, 0.05), make_mat(Color(0.76, 0.16, 0.14), 0.4))
	var room_sign := Label3D.new()
	room_sign.text = "CONFERENCE ROOM • WAR ROOM"
	room_sign.font = ui_font
	room_sign.font_size = 26
	room_sign.pixel_size = 0.0038
	room_sign.modulate = Color(1.0, 0.94, 0.72)
	room_sign.outline_size = 0
	room_sign.position = Vector3(0.0, 3.40, -4.34)
	room.add_child(room_sign)

	add_box(room, Vector3(3.55, 3.20, -4.30), Vector3(1.35, 0.34, 0.28), make_mat(Color(0.95, 0.96, 0.98), 0.35))

	# Large Walnut Conference Table
	var walnut := make_mat(Color(0.40, 0.22, 0.12), 0.40)
	var chrome := make_mat(Color(0.76, 0.78, 0.82), 0.22, 0.85)
	var dark_inlay := make_mat(Color(0.14, 0.15, 0.18), 0.4)
	add_box(room, Vector3(0.0, 0.74, -0.50), Vector3(1.80, 0.07, 3.30), walnut, Vector3.ZERO, "ConferenceTable")
	add_box(room, Vector3(0.0, 0.78, -0.50), Vector3(0.32, 0.015, 2.30), dark_inlay)
	add_cylinder(room, Vector3(0.0, 0.36, -1.35), 0.16, 0.22, 0.70, chrome)
	add_cylinder(room, Vector3(0.0, 0.36, 0.35), 0.16, 0.22, 0.70, chrome)

	# Laptops offset slightly off-center so they never block speakers' faces/chests
	add_cylinder(room, Vector3(0.0, 0.80, -0.50), 0.14, 0.16, 0.04, make_mat(Color(0.12, 0.14, 0.18), 0.3))
	_add_meeting_laptop(room, Vector3(-0.56, 0.78, 0.85), 55.0, chrome, dark_inlay)
	_add_meeting_laptop(room, Vector3(0.56, 0.78, 0.85), -55.0, chrome, dark_inlay)
	_add_meeting_laptop(room, Vector3(-0.46, 0.78, -1.65), 22.0, chrome, dark_inlay)
	_add_chai_cup(room, Vector3(-0.42, 0.78, -0.35))
	_add_chai_cup(room, Vector3(0.42, 0.78, -0.35))
	_add_chai_cup(room, Vector3(0.35, 0.78, -1.55))

	# Conference Chairs matching CORE_MEETING_LAYOUT & EXTRA_MEETING_SPOTS
	var leather := make_mat(Color(0.15, 0.14, 0.16), 0.48)
	var chair_seats := [
		{"pos": Vector3(0.0, 0.0, -2.25), "yaw": 0.0, "boss": true},
		{"pos": Vector3(-1.35, 0.0, -1.40), "yaw": 55.0, "boss": false},
		{"pos": Vector3(1.35, 0.0, -1.40), "yaw": -55.0, "boss": false},
		{"pos": Vector3(-1.35, 0.0, -0.35), "yaw": 70.0, "boss": false},
		{"pos": Vector3(1.35, 0.0, -0.35), "yaw": -70.0, "boss": false},
		{"pos": Vector3(-1.35, 0.0, 0.70), "yaw": 65.0, "boss": false},
		{"pos": Vector3(1.35, 0.0, 0.70), "yaw": -65.0, "boss": false},
	]
	for ch in chair_seats:
		_add_conference_chair(room, ch["pos"], float(ch["yaw"]), bool(ch["boss"]), leather, chrome)

	_build_potted_plant(room, Vector3(-4.1, 0.0, -3.7))
	_build_potted_plant(room, Vector3(4.1, 0.0, -3.7))

	return {
		"meeting_root": room,
		"board_lbl": board_lbl,
	}


static func _add_conference_chair(
		parent: Node3D,
		pos: Vector3,
		yaw_deg: float,
		is_boss: bool,
		seat_mat: Material,
		chrome_mat: Material
) -> void:
	var c := Node3D.new()
	c.position = pos
	c.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
	parent.add_child(c)

	var w := 0.56 if is_boss else 0.48
	var back_h := 0.78 if is_boss else 0.56
	add_box(c, Vector3(0.0, 0.44, 0.0), Vector3(w, 0.08, 0.46), seat_mat)
	add_box(c, Vector3(0.0, 0.44 + back_h * 0.5, -0.21), Vector3(w - 0.04, back_h, 0.08), seat_mat)
	add_cylinder(c, Vector3(0.0, 0.22, 0.0), 0.035, 0.035, 0.40, chrome_mat)
	add_cylinder(c, Vector3(0.0, 0.03, 0.0), 0.24, 0.26, 0.04, chrome_mat)


static func _add_meeting_laptop(
		parent: Node3D,
		pos: Vector3,
		yaw_deg: float,
		body_mat: Material,
		screen_mat: Material
) -> void:
	var lap := Node3D.new()
	lap.position = pos
	lap.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
	parent.add_child(lap)
	add_box(lap, Vector3(0.0, 0.012, 0.0), Vector3(0.30, 0.02, 0.20), body_mat)
	add_box(lap, Vector3(0.0, 0.085, -0.09), Vector3(0.30, 0.15, 0.014), screen_mat, Vector3(-24.0, 0.0, 0.0))
