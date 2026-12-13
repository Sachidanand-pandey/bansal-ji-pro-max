extends RefCounted

const OB = preload("res://scripts/office_builder.gd")

# Builds expressive, articulated 3D cartoon characters with elbow/knee joints,
# multi-part mouth (tongue/teeth/smile), emotion VFX (raincloud/sweatdrop/anger),
# and rich acting poses.


static func _add_capsule(
		parent: Node3D,
		pos: Vector3,
		radius: float,
		height: float,
		mat: Material,
		rot_deg: Vector3 = Vector3.ZERO
) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var mesh := CapsuleMesh.new()
	mesh.radius = radius
	mesh.height = height
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot_deg
	parent.add_child(mi)
	return mi


static func _vec3_from_arr(arr: Variant, fallback: Vector3) -> Vector3:
	if arr is Array and arr.size() >= 3:
		return Vector3(float(arr[0]), float(arr[1]), float(arr[2]))
	return fallback


static func _color_from_arr(arr: Variant, fallback: Color) -> Color:
	if arr is Array and arr.size() >= 3:
		return Color(float(arr[0]), float(arr[1]), float(arr[2]))
	return fallback


static func build_cast(root: Node3D, ui_font: Font, extra_specs: Array = []) -> Dictionary:
	var cast_root := Node3D.new()
	cast_root.name = "Cast"
	root.add_child(cast_root)

	var specs := [
		{
			"id": "malik",
			"label": "MALIK JI",
			"pos": Vector3(-0.35, 0.0, -4.02),
			"yaw": 4.0,
			"office_seated": true,
			"meeting_pos": Vector3(0.0, 0.0, -2.25),
			"meeting_yaw": 0.0,
			"meeting_seated": true,
			"height_scale": 1.03,
			"accent": Color(0.86, 0.24, 0.24),
			"skin": Color(0.84, 0.62, 0.46),
			"shirt": Color(0.76, 0.14, 0.18),
			"pants": Color(0.22, 0.23, 0.27),
			"shoes": Color(0.14, 0.12, 0.12),
			"hair": Color(0.11, 0.10, 0.12),
			"style": "malik",
		},
		{
			"id": "bunty",
			"label": "BUNTY",
			"pos": Vector3(-1.90, 0.0, 0.45),
			"yaw": 35.0,
			"office_seated": true,
			"meeting_pos": Vector3(-1.35, 0.0, 0.70),
			"meeting_yaw": 65.0,
			"meeting_seated": true,
			"height_scale": 0.97,
			"accent": Color(0.22, 0.78, 0.48),
			"skin": Color(0.84, 0.61, 0.45),
			"shirt": Color(0.16, 0.80, 0.46),
			"pants": Color(0.20, 0.22, 0.28),
			"shoes": Color(0.10, 0.10, 0.12),
			"hair": Color(0.09, 0.09, 0.11),
			"style": "bunty",
		},
		{
			"id": "shruti",
			"label": "SHRUTI",
			"pos": Vector3(1.90, 0.0, 0.45),
			"yaw": -35.0,
			"office_seated": true,
			"meeting_pos": Vector3(1.35, 0.0, 0.70),
			"meeting_yaw": -65.0,
			"meeting_seated": true,
			"height_scale": 0.96,
			"accent": Color(0.24, 0.44, 0.86),
			"skin": Color(0.90, 0.72, 0.58),
			"shirt": Color(0.14, 0.28, 0.58),
			"pants": Color(0.18, 0.19, 0.23),
			"shoes": Color(0.12, 0.11, 0.13),
			"hair": Color(0.09, 0.09, 0.11),
			"style": "shruti",
		},
		{
			"id": "chacha",
			"label": "CHACHA JI",
			"pos": Vector3(1.90, 0.0, -1.55),
			"yaw": -32.0,
			"office_seated": true,
			"meeting_pos": Vector3(-1.35, 0.0, -0.35),
			"meeting_yaw": 70.0,
			"meeting_seated": true,
			"height_scale": 0.99,
			"accent": Color(0.56, 0.42, 0.28),
			"skin": Color(0.77, 0.55, 0.40),
			"shirt": Color(0.58, 0.42, 0.28),
			"pants": Color(0.24, 0.25, 0.30),
			"shoes": Color(0.24, 0.16, 0.10),
			"hair": Color(0.52, 0.52, 0.56),
			"style": "chacha",
		},
		{
			"id": "kajal",
			"label": "KAJAL (PA)",
			"pos": Vector3(1.55, 0.0, -3.25),
			"yaw": -22.0,
			"office_seated": true,
			"meeting_pos": Vector3(1.35, 0.0, -1.40),
			"meeting_yaw": -55.0,
			"meeting_seated": true,
			"height_scale": 0.96,
			"accent": Color(0.90, 0.30, 0.54),
			"skin": Color(0.91, 0.74, 0.60),
			"shirt": Color(0.84, 0.24, 0.48),
			"pants": Color(0.15, 0.15, 0.20),
			"shoes": Color(0.16, 0.10, 0.12),
			"hair": Color(0.15, 0.09, 0.08),
			"style": "kajal",
		},
		{
			"id": "monty",
			"label": "MONTY (HR)",
			"pos": Vector3(-1.90, 0.0, -1.55),
			"yaw": 32.0,
			"office_seated": true,
			"meeting_pos": Vector3(1.35, 0.0, -0.35),
			"meeting_yaw": -70.0,
			"meeting_seated": true,
			"height_scale": 1.00,
			"accent": Color(0.95, 0.66, 0.16),
			"skin": Color(0.85, 0.65, 0.49),
			"shirt": Color(0.14, 0.46, 0.56),
			"pants": Color(0.17, 0.19, 0.24),
			"shoes": Color(0.12, 0.10, 0.10),
			"hair": Color(0.10, 0.08, 0.08),
			"style": "monty",
		},
		{
			"id": "goli",
			"label": "GOLI",
			"pos": Vector3(-3.75, 0.0, 0.55),
			"yaw": 22.0,
			"office_seated": true,
			"meeting_pos": Vector3(-1.35, 0.0, -1.40),
			"meeting_yaw": 55.0,
			"meeting_seated": true,
			"height_scale": 0.98,
			"accent": Color(1.0, 0.72, 0.18),
			"skin": Color(0.83, 0.60, 0.44),
			"shirt": Color(0.92, 0.44, 0.14),
			"pants": Color(0.16, 0.18, 0.24),
			"shoes": Color(0.94, 0.94, 0.96),
			"hair": Color(0.08, 0.08, 0.10),
			"style": "goli",
		},
	]

	var core_ids := {"malik": true, "bunty": true, "shruti": true, "chacha": true, "kajal": true, "monty": true, "goli": true}
	for raw_extra in extra_specs:
		if not (raw_extra is Dictionary):
			continue
		var d := raw_extra as Dictionary
		var eid := str(d.get("id", "")).strip_edges().to_lower()
		if eid.is_empty() or core_ids.has(eid):
			continue
		specs.append({
			"id": eid,
			"label": str(d.get("label", eid.to_upper())),
			"pos": _vec3_from_arr(d.get("office_pos"), Vector3(-3.75, 0.0, 0.55)),
			"yaw": float(d.get("office_yaw", 22.0)),
			"office_seated": bool(d.get("office_seated", true)),
			"meeting_pos": _vec3_from_arr(d.get("meeting_pos"), Vector3(1.35, 0.0, -0.35)),
			"meeting_yaw": float(d.get("meeting_yaw", -70.0)),
			"meeting_seated": bool(d.get("meeting_seated", true)),
			"height_scale": float(d.get("height_scale", 0.98)),
			"accent": _color_from_arr(d.get("accent"), Color(0.30, 0.72, 0.92)),
			"skin": _color_from_arr(d.get("skin"), Color(0.86, 0.67, 0.52)),
			"shirt": _color_from_arr(d.get("shirt"), Color(0.28, 0.55, 0.85)),
			"pants": _color_from_arr(d.get("pants"), Color(0.15, 0.16, 0.22)),
			"shoes": _color_from_arr(d.get("shoes"), Color(0.12, 0.10, 0.12)),
			"hair": _color_from_arr(d.get("hair"), Color(0.12, 0.09, 0.08)),
			"style": "dynamic",
			"outfit_style": str(d.get("outfit_style", "formal")),
			"hair_style": str(d.get("hair_style", "short")),
			"glasses": bool(d.get("glasses", false)),
			"tie": bool(d.get("tie", false)),
			"mustache": bool(d.get("mustache", false)),
			"prop": str(d.get("prop", "none")),
		})

	var result := {}
	for spec in specs:
		result[spec["id"]] = _build_character(cast_root, spec)
	return result


static func build_background_crew(office_root: Node3D, extra_specs: Array = []) -> Dictionary:
	# Persistent seated coworkers filling the office sitting area cubicles
	var bg_root := Node3D.new()
	bg_root.name = "BackgroundSittingCrew"
	office_root.add_child(bg_root)

	var occupied_xz: Array[Vector2] = [
		Vector2(-0.35, -4.02),
		Vector2(-1.90, 0.45),
		Vector2(1.90, 0.45),
		Vector2(1.90, -1.55),
		Vector2(1.55, -3.25),
		Vector2(-1.90, -1.55),
		Vector2(-3.75, 0.55),
	]
	for raw_extra in extra_specs:
		if raw_extra is Dictionary:
			var p := _vec3_from_arr((raw_extra as Dictionary).get("office_pos"), Vector3(99.0, 0.0, 99.0))
			occupied_xz.append(Vector2(p.x, p.z))

	var bg_specs := [
		{
			"id": "bg_emp_1",
			"label": "RIYA",
			"pos": Vector3(4.65, 0.0, -3.12),
			"yaw": 180.0,
			"height_scale": 0.95,
			"accent": Color(0.18, 0.72, 0.66),
			"skin": Color(0.89, 0.70, 0.56),
			"shirt": Color(0.14, 0.62, 0.58),
			"pants": Color(0.18, 0.20, 0.26),
			"shoes": Color(0.12, 0.12, 0.14),
			"hair": Color(0.10, 0.08, 0.09),
			"style": "dynamic",
			"outfit_style": "formal",
			"hair_style": "bun",
			"glasses": true,
			"tie": false,
			"mustache": false,
			"prop": "none",
			"bg_pose": "typing",
		},
		{
			"id": "bg_emp_2",
			"label": "ROHAN",
			"pos": Vector3(3.85, 0.0, -3.12),
			"yaw": 180.0,
			"height_scale": 0.98,
			"accent": Color(0.24, 0.52, 0.88),
			"skin": Color(0.82, 0.59, 0.44),
			"shirt": Color(0.22, 0.46, 0.78),
			"pants": Color(0.16, 0.18, 0.24),
			"shoes": Color(0.10, 0.10, 0.12),
			"hair": Color(0.08, 0.08, 0.10),
			"style": "dynamic",
			"outfit_style": "formal",
			"hair_style": "spiky",
			"glasses": false,
			"tie": true,
			"mustache": false,
			"prop": "none",
			"bg_pose": "typing",
		},
		{
			"id": "bg_emp_3",
			"label": "NEHA",
			"pos": Vector3(-3.75, 0.0, -1.45),
			"yaw": 22.0,
			"height_scale": 0.95,
			"accent": Color(0.92, 0.56, 0.20),
			"skin": Color(0.90, 0.72, 0.58),
			"shirt": Color(0.88, 0.50, 0.18),
			"pants": Color(0.18, 0.19, 0.24),
			"shoes": Color(0.12, 0.11, 0.12),
			"hair": Color(0.12, 0.08, 0.07),
			"style": "dynamic",
			"outfit_style": "formal",
			"hair_style": "ponytail",
			"glasses": false,
			"tie": false,
			"mustache": false,
			"prop": "none",
			"bg_pose": "typing",
		},
		{
			"id": "bg_emp_4",
			"label": "AMIT",
			"pos": Vector3(3.75, 0.0, 0.55),
			"yaw": -22.0,
			"height_scale": 0.99,
			"accent": Color(0.32, 0.42, 0.68),
			"skin": Color(0.80, 0.58, 0.42),
			"shirt": Color(0.28, 0.34, 0.48),
			"pants": Color(0.16, 0.17, 0.22),
			"shoes": Color(0.11, 0.11, 0.13),
			"hair": Color(0.10, 0.10, 0.12),
			"style": "dynamic",
			"outfit_style": "blazer",
			"hair_style": "short",
			"glasses": true,
			"tie": true,
			"mustache": false,
			"prop": "none",
			"bg_pose": "typing",
		},
		{
			"id": "bg_emp_5",
			"label": "POOJA",
			"pos": Vector3(3.75, 0.0, -1.45),
			"yaw": -22.0,
			"height_scale": 0.96,
			"accent": Color(0.62, 0.34, 0.82),
			"skin": Color(0.88, 0.68, 0.54),
			"shirt": Color(0.54, 0.28, 0.72),
			"pants": Color(0.16, 0.17, 0.22),
			"shoes": Color(0.12, 0.10, 0.12),
			"hair": Color(0.09, 0.08, 0.10),
			"style": "dynamic",
			"outfit_style": "formal",
			"hair_style": "long",
			"glasses": false,
			"tie": false,
			"mustache": false,
			"prop": "none",
			"bg_pose": "typing",
		},
	]

	var crew := {}
	for bspec in bg_specs:
		var bp: Vector3 = bspec["pos"]
		var conflict := false
		for oxz in occupied_xz:
			if oxz.distance_to(Vector2(bp.x, bp.z)) < 0.75:
				conflict = true
				break
		if conflict:
			continue
		var c := _build_character(bg_root, bspec)
		c["bg_pose"] = bspec.get("bg_pose", "typing")
		(c["body_pivot"] as Node3D).position = Vector3(0.0, -0.28, 0.0)
		crew[bspec["id"]] = c
	return crew


static func _build_character(parent: Node3D, spec: Dictionary) -> Dictionary:
	var char_root := Node3D.new()
	var id_str: String = spec["id"]
	char_root.name = id_str.capitalize()
	char_root.position = spec["pos"]
	char_root.rotation_degrees = Vector3(0.0, spec["yaw"], 0.0)
	char_root.scale = Vector3.ONE * float(spec["height_scale"])
	parent.add_child(char_root)

	var body_pivot := Node3D.new()
	char_root.add_child(body_pivot)

	var skin_mat := OB.make_mat(spec["skin"], 0.65)
	var shirt_mat := OB.make_mat(spec["shirt"], 0.78)
	var pants_mat := OB.make_mat(spec["pants"], 0.82)
	var shoe_mat := OB.make_mat(spec["shoes"], 0.45)
	var hair_mat := OB.make_mat(spec["hair"], 0.68)
	var style: String = spec["style"]

	# Articulated Legs (Hip + Knee pivot)
	var leg_r := 0.082 if style == "chacha" else 0.072
	var left_leg := _build_leg(body_pivot, Vector3(-0.105, 0.78, 0.0), leg_r, pants_mat, shoe_mat)
	var right_leg := _build_leg(body_pivot, Vector3(0.105, 0.78, 0.0), leg_r, pants_mat, shoe_mat)

	# Smooth Contoured Torso & Wardrobe Details
	var torso_r := 0.175 if (style == "shruti" or style == "kajal") else 0.195
	_add_capsule(body_pivot, Vector3(0.0, 1.08, 0.0), torso_r, 0.60, shirt_mat)
	if style == "malik":
		# Tailored maroon coat with flush V-neck shirt prism, gold chain & buttons
		var cream_mat := OB.make_mat(Color(0.97, 0.94, 0.84), 0.70)
		var gold_mat := OB.make_mat(Color(0.95, 0.78, 0.24), 0.25, 0.75)
		OB.add_prism(body_pivot, Vector3(0.0, 1.17, 0.184), Vector3(0.114, 0.20, 0.036), cream_mat, Vector3(-12.0, 0.0, 180.0))
		# Clean flush collar lapels framing the V-neck
		OB.add_box(body_pivot, Vector3(-0.044, 1.17, 0.190), Vector3(0.022, 0.19, 0.024), shirt_mat, Vector3(-12.0, 0.0, -15.0))
		OB.add_box(body_pivot, Vector3(0.044, 1.17, 0.190), Vector3(0.022, 0.19, 0.024), shirt_mat, Vector3(-12.0, 0.0, 15.0))
		# Gold chain & medallion proud of cream shirt surface
		OB.add_box(body_pivot, Vector3(-0.026, 1.23, 0.196), Vector3(0.008, 0.078, 0.012), gold_mat, Vector3(-12.0, 0.0, -26.0))
		OB.add_box(body_pivot, Vector3(0.026, 1.23, 0.196), Vector3(0.008, 0.078, 0.012), gold_mat, Vector3(-12.0, 0.0, 26.0))
		OB.add_cylinder(body_pivot, Vector3(0.0, 1.19, 0.204), 0.016, 0.016, 0.008, gold_mat, Vector3(78.0, 0.0, 0.0))
		for by in [1.05, 0.96]:
			OB.add_sphere(body_pivot, Vector3(0.0, by, 0.198), 0.009, gold_mat)
		# Pocket glasses clip
		OB.add_box(body_pivot, Vector3(0.105, 1.08, 0.198), Vector3(0.055, 0.014, 0.010), OB.make_mat(Color(0.16, 0.16, 0.18), 0.3))
	elif style == "bunty":
		# Green hoodie collar + white drawstrings
		var hood_mat := OB.make_mat(Color(0.08, 0.09, 0.12), 0.75)
		var cord_mat := OB.make_mat(Color(0.96, 0.96, 0.98), 0.5)
		OB.add_cylinder(body_pivot, Vector3(0.0, 1.32, -0.01), 0.135, 0.155, 0.09, hood_mat)
		OB.add_box(body_pivot, Vector3(-0.045, 1.19, 0.195), Vector3(0.016, 0.18, 0.014), cord_mat)
		OB.add_box(body_pivot, Vector3(0.045, 1.19, 0.195), Vector3(0.016, 0.18, 0.014), cord_mat)
		OB.add_box(body_pivot, Vector3(0.0, 0.92, 0.180), Vector3(0.24, 0.13, 0.03), OB.make_mat(Color(0.12, 0.68, 0.38), 0.8))
	elif style == "chacha":
		# Kurta flap & dark pocket trim
		OB.add_cylinder(body_pivot, Vector3(0.0, 0.78, 0.0), 0.195, 0.21, 0.28, shirt_mat)
		OB.add_box(body_pivot, Vector3(0.0, 1.18, 0.195), Vector3(0.038, 0.18, 0.018), OB.make_mat(Color(0.42, 0.28, 0.18)))
		OB.add_box(body_pivot, Vector3(0.09, 1.14, 0.185), Vector3(0.075, 0.085, 0.016), OB.make_mat(Color(0.44, 0.30, 0.20)))
	elif style == "kajal":
		var blouse := OB.make_mat(Color(0.98, 0.96, 0.96), 0.72)
		OB.add_prism(body_pivot, Vector3(0.0, 1.23, 0.138), Vector3(0.10, 0.20, 0.032), blouse, Vector3(-16.0, 0.0, 180.0))
		OB.add_box(body_pivot, Vector3(0.0, 1.28, 0.145), Vector3(0.048, 0.08, 0.014), OB.make_mat(Color(0.95, 0.36, 0.58), 0.5), Vector3(-16.0, 0.0, 0.0))
		OB.add_box(body_pivot, Vector3(0.092, 1.14, 0.170), Vector3(0.054, 0.072, 0.014), OB.make_mat(Color(0.98, 0.98, 0.99), 0.4))
	elif style == "shruti":
		# Clean sweater neckline + white collar peek
		OB.add_cylinder(body_pivot, Vector3(0.0, 1.32, 0.0), 0.085, 0.098, 0.05, OB.make_mat(Color(0.95, 0.95, 0.97), 0.7))
	elif style == "monty":
		# Crisp HR blazer + golden tie + lanyard ID badge
		var white_shirt := OB.make_mat(Color(0.96, 0.96, 0.98), 0.70)
		var tie_mat := OB.make_mat(Color(0.95, 0.66, 0.16), 0.45)
		OB.add_box(body_pivot, Vector3(0.0, 1.15, 0.174), Vector3(0.12, 0.32, 0.038), white_shirt)
		OB.add_box(body_pivot, Vector3(-0.070, 1.18, 0.186), Vector3(0.050, 0.30, 0.022), shirt_mat, Vector3(0.0, 0.0, -14.0))
		OB.add_box(body_pivot, Vector3(0.070, 1.18, 0.186), Vector3(0.050, 0.30, 0.022), shirt_mat, Vector3(0.0, 0.0, 14.0))
		OB.add_box(body_pivot, Vector3(0.0, 1.14, 0.196), Vector3(0.040, 0.24, 0.016), tie_mat)
		OB.add_box(body_pivot, Vector3(0.105, 1.14, 0.188), Vector3(0.052, 0.072, 0.014), OB.make_mat(Color(0.98, 0.98, 0.99), 0.4))
	elif style == "goli":
		# Cool street-smart burnt-orange hoodie with navy trim + front chest pocket
		var trim_navy := OB.make_mat(Color(0.14, 0.18, 0.30), 0.65)
		var stripe_white := OB.make_mat(Color(0.97, 0.97, 0.98), 0.5)
		OB.add_cylinder(body_pivot, Vector3(0.0, 1.32, -0.01), 0.138, 0.156, 0.09, trim_navy)
		OB.add_box(body_pivot, Vector3(0.0, 1.18, 0.184), Vector3(0.26, 0.042, 0.024), stripe_white)
		OB.add_box(body_pivot, Vector3(0.0, 0.92, 0.180), Vector3(0.24, 0.13, 0.03), OB.make_mat(Color(0.76, 0.34, 0.10), 0.8))
	elif style == "dynamic":
		var outfit: String = str(spec.get("outfit_style", "formal"))
		var accent_mat := OB.make_mat(spec["accent"], 0.65)
		if outfit == "blazer":
			OB.add_box(body_pivot, Vector3(0.0, 1.15, 0.172), Vector3(0.12, 0.32, 0.04), OB.make_mat(Color(0.96, 0.96, 0.98), 0.7))
			OB.add_box(body_pivot, Vector3(-0.072, 1.18, 0.184), Vector3(0.05, 0.30, 0.022), accent_mat, Vector3(0.0, 0.0, -14.0))
			OB.add_box(body_pivot, Vector3(0.072, 1.18, 0.184), Vector3(0.05, 0.30, 0.022), accent_mat, Vector3(0.0, 0.0, 14.0))
		elif outfit == "hoodie":
			OB.add_cylinder(body_pivot, Vector3(0.0, 1.32, -0.01), 0.135, 0.15, 0.08, accent_mat)
			OB.add_box(body_pivot, Vector3(0.0, 0.92, 0.175), Vector3(0.22, 0.12, 0.03), accent_mat)
		elif outfit == "kurta":
			OB.add_cylinder(body_pivot, Vector3(0.0, 0.78, 0.0), 0.195, 0.21, 0.28, shirt_mat)
			OB.add_box(body_pivot, Vector3(0.0, 1.18, 0.195), Vector3(0.038, 0.16, 0.018), accent_mat)
		if bool(spec.get("tie", false)):
			OB.add_box(body_pivot, Vector3(0.0, 1.14, 0.196), Vector3(0.042, 0.24, 0.016), accent_mat)

	# Belt
	if style != "chacha":
		OB.add_cylinder(body_pivot, Vector3(0.0, 0.81, 0.0), torso_r + 0.004, torso_r + 0.004, 0.05, OB.make_mat(Color(0.12, 0.12, 0.14), 0.45))

	# Neck
	OB.add_cylinder(body_pivot, Vector3(0.0, 1.38, 0.0), 0.064, 0.074, 0.12, skin_mat)

	# Articulated Arms (Shoulder + Elbow + Hand + Toggleable Props)
	var sleeve_mat := shirt_mat
	var prop_str := str(spec.get("prop", "none"))
	var left_arm := _build_arm(
		body_pivot,
		Vector3(-0.225, 1.29, 0.0),
		sleeve_mat,
		skin_mat,
		style == "bunty",
		false,
		style == "kajal" or style == "monty" or prop_str == "clipboard",
		false
	)
	var right_arm := _build_arm(
		body_pivot,
		Vector3(0.225, 1.29, 0.0),
		sleeve_mat,
		skin_mat,
		false,
		style == "chacha" or prop_str == "register",
		false,
		style == "bunty" or style == "goli" or prop_str == "phone"
	)

	# Head & Rich Expressive Face
	var face := _build_head(body_pivot, spec, skin_mat, hair_mat)

	# Attached Emotion VFX Nodes (hidden unless active on shot)
	var vfx_nodes := _build_vfx_nodes(char_root, face["head_pivot"])

	return {
		"id": id_str,
		"label": spec["label"],
		"root": char_root,
		"body_pivot": body_pivot,
		"head_pivot": face["head_pivot"],
		"left_arm": left_arm,
		"right_arm": right_arm,
		"left_leg": left_leg,
		"right_leg": right_leg,
		"left_lid": face["left_lid"],
		"right_lid": face["right_lid"],
		"left_under": face["left_under"],
		"right_under": face["right_under"],
		"left_brow": face["left_brow"],
		"right_brow": face["right_brow"],
		"mouth_closed": face["mouth_closed"],
		"mouth_cavity": face["mouth_cavity"],
		"mouth_tongue": face["mouth_tongue"],
		"mouth_teeth": face["mouth_teeth"],
		"vfx": vfx_nodes,
		"base_pos": spec["pos"],
		"base_yaw": float(spec["yaw"]),
		"office_seated": bool(spec.get("office_seated", true)),
		"meeting_pos": spec.get("meeting_pos", spec["pos"]),
		"meeting_yaw": float(spec.get("meeting_yaw", spec["yaw"])),
		"meeting_seated": bool(spec.get("meeting_seated", true)),
		"accent": spec["accent"],
	}


static func _build_leg(
		parent: Node3D,
		hip_pos: Vector3,
		leg_r: float,
		pants_mat: Material,
		shoe_mat: Material
) -> Dictionary:
	var hip := Node3D.new()
	hip.position = hip_pos
	parent.add_child(hip)

	_add_capsule(hip, Vector3(0.0, -0.18, 0.0), leg_r, 0.40, pants_mat)

	var knee := Node3D.new()
	knee.position = Vector3(0.0, -0.36, 0.0)
	hip.add_child(knee)
	_add_capsule(knee, Vector3(0.0, -0.18, 0.0), leg_r * 0.92, 0.38, pants_mat)
	OB.add_box(knee, Vector3(0.0, -0.37, 0.042), Vector3(0.125, 0.085, 0.22), shoe_mat)

	return {"hip": hip, "knee": knee}


static func _build_arm(
		parent: Node3D,
		shoulder_pos: Vector3,
		sleeve_mat: Material,
		skin_mat: Material,
		with_watch: bool,
		with_register: bool,
		with_clipboard: bool,
		with_phone: bool
) -> Dictionary:
	var shoulder := Node3D.new()
	shoulder.position = shoulder_pos
	parent.add_child(shoulder)

	# Shoulder cap + Upper arm
	OB.add_sphere(shoulder, Vector3(0.0, -0.01, 0.0), 0.060, sleeve_mat)
	_add_capsule(shoulder, Vector3(0.0, -0.11, 0.0), 0.056, 0.22, sleeve_mat)

	# Elbow joint
	var elbow := Node3D.new()
	elbow.position = Vector3(0.0, -0.21, 0.0)
	shoulder.add_child(elbow)

	_add_capsule(elbow, Vector3(0.0, -0.10, 0.0), 0.046, 0.22, skin_mat)
	OB.add_sphere(elbow, Vector3(0.0, -0.22, 0.0), 0.046, skin_mat, Vector3(0.95, 1.05, 0.82))

	if with_watch:
		OB.add_cylinder(elbow, Vector3(0.0, -0.17, 0.0), 0.048, 0.048, 0.032, OB.make_mat(Color(0.82, 0.84, 0.88), 0.2, 0.85))

	var prop_reg: Node3D = null
	if with_register:
		var reg_mat := OB.make_mat(Color(0.76, 0.14, 0.14), 0.55)
		var pages_mat := OB.make_mat(Color(0.96, 0.95, 0.92), 0.7)
		prop_reg = Node3D.new()
		prop_reg.position = Vector3(0.0, -0.23, 0.11)
		elbow.add_child(prop_reg)
		OB.add_box(prop_reg, Vector3.ZERO, Vector3(0.045, 0.24, 0.18), reg_mat)
		OB.add_box(prop_reg, Vector3(0.0, 0.0, 0.085), Vector3(0.036, 0.22, 0.015), pages_mat)

	var prop_clip: Node3D = null
	if with_clipboard:
		var board_mat := OB.make_mat(Color(0.14, 0.16, 0.22), 0.45)
		var paper_mat := OB.make_mat(Color(0.98, 0.98, 0.96), 0.75)
		prop_clip = Node3D.new()
		prop_clip.position = Vector3(0.0, -0.22, 0.12)
		elbow.add_child(prop_clip)
		OB.add_box(prop_clip, Vector3.ZERO, Vector3(0.025, 0.23, 0.17), board_mat)
		OB.add_box(prop_clip, Vector3(0.016, 0.0, 0.0), Vector3(0.008, 0.19, 0.14), paper_mat)

	var prop_phone: Node3D = null
	if with_phone:
		prop_phone = Node3D.new()
		prop_phone.position = Vector3(0.0, -0.22, 0.05)
		prop_phone.visible = false
		elbow.add_child(prop_phone)
		OB.add_box(prop_phone, Vector3.ZERO, Vector3(0.075, 0.135, 0.014), OB.make_mat(Color(0.16, 0.68, 0.36), 0.35))
		OB.add_box(prop_phone, Vector3(0.0, 0.0, 0.008), Vector3(0.062, 0.115, 0.004), OB.make_mat(Color(0.86, 0.95, 1.0), 0.15))

	return {
		"shoulder": shoulder,
		"elbow": elbow,
		"prop_reg": prop_reg,
		"prop_clip": prop_clip,
		"prop_phone": prop_phone,
	}


static func _build_head(
		parent: Node3D,
		spec: Dictionary,
		skin_mat: Material,
		hair_mat: Material
) -> Dictionary:
	var head_pivot := Node3D.new()
	head_pivot.position = Vector3(0.0, 1.44, 0.0)
	parent.add_child(head_pivot)

	var style: String = spec["style"]
	# Smooth slightly rounded cartoon head + ears
	OB.add_sphere(head_pivot, Vector3(0.0, 0.175, 0.0), 0.182, skin_mat, Vector3(0.98, 1.06, 0.95))
	OB.add_sphere(head_pivot, Vector3(-0.174, 0.165, 0.0), 0.036, skin_mat)
	OB.add_sphere(head_pivot, Vector3(0.174, 0.165, 0.0), 0.036, skin_mat)

	# Expressive Eyes with specular catchlight + upper & tired under-eyelids
	var sclera := OB.make_mat(Color(0.99, 0.99, 0.99), 0.16)
	var pupil := OB.make_mat(Color(0.07, 0.06, 0.06), 0.10)
	var shine := OB.make_mat(Color(1.0, 1.0, 1.0), 0.05)
	shine.emission_enabled = true
	shine.emission = Color.WHITE
	shine.emission_energy_multiplier = 0.6

	var left_eye_x := -0.064
	var right_eye_x := 0.064
	for ex in [left_eye_x, right_eye_x]:
		OB.add_sphere(head_pivot, Vector3(ex, 0.198, 0.140), 0.034, sclera, Vector3(1.0, 1.08, 0.65))
		OB.add_sphere(head_pivot, Vector3(ex, 0.198, 0.158), 0.017, pupil, Vector3(1.0, 1.0, 0.65))
		OB.add_sphere(head_pivot, Vector3(ex + 0.007, 0.205, 0.167), 0.005, shine)

	# Upper eyelids + under-eye tired crescents
	var left_lid := OB.add_box(head_pivot, Vector3(left_eye_x, 0.228, 0.156), Vector3(0.072, 0.034, 0.036), skin_mat)
	var right_lid := OB.add_box(head_pivot, Vector3(right_eye_x, 0.228, 0.156), Vector3(0.072, 0.034, 0.036), skin_mat)

	var bag_mat := OB.make_mat(Color(0.55, 0.36, 0.28), 0.7)
	var left_under := OB.add_box(head_pivot, Vector3(left_eye_x, 0.162, 0.166), Vector3(0.052, 0.009, 0.010), bag_mat)
	var right_under := OB.add_box(head_pivot, Vector3(right_eye_x, 0.162, 0.166), Vector3(0.052, 0.009, 0.010), bag_mat)
	left_under.visible = false
	right_under.visible = false

	var left_brow := OB.add_box(head_pivot, Vector3(left_eye_x, 0.252, 0.158), Vector3(0.060, 0.014, 0.016), hair_mat)
	var right_brow := OB.add_box(head_pivot, Vector3(right_eye_x, 0.252, 0.158), Vector3(0.060, 0.014, 0.016), hair_mat)

	# Subtle curved cartoon J-nose
	var nose_mat := OB.make_mat(Color(spec["skin"].r * 0.88, spec["skin"].g * 0.84, spec["skin"].b * 0.80), 0.6)
	OB.add_sphere(head_pivot, Vector3(0.0, 0.158, 0.175), 0.015, nose_mat, Vector3(0.65, 1.45, 0.85))
	OB.add_sphere(head_pivot, Vector3(0.0, 0.142, 0.180), 0.014, nose_mat, Vector3(0.95, 0.70, 0.80))

	# Multi-part Expressive Mouth (closed smile/line + open cavity + pink tongue + upper teeth)
	var closed_mat := OB.make_mat(Color(0.18, 0.08, 0.08), 0.45)
	var cavity_mat := OB.make_mat(Color(0.20, 0.05, 0.07), 0.45)
	var tongue_mat := OB.make_mat(Color(0.88, 0.36, 0.44), 0.40)
	var teeth_mat := OB.make_mat(Color(0.98, 0.98, 0.96), 0.20)

	var mouth_closed := OB.add_box(head_pivot, Vector3(0.0, 0.095, 0.168), Vector3(0.058, 0.009, 0.010), closed_mat)
	var mouth_cavity := OB.add_sphere(head_pivot, Vector3(0.0, 0.095, 0.162), 0.024, cavity_mat, Vector3(1.30, 0.70, 0.42))
	var mouth_tongue := OB.add_sphere(head_pivot, Vector3(0.0, 0.084, 0.167), 0.014, tongue_mat, Vector3(1.25, 0.55, 0.40))
	var mouth_teeth := OB.add_box(head_pivot, Vector3(0.0, 0.106, 0.168), Vector3(0.044, 0.012, 0.008), teeth_mat)
	mouth_cavity.visible = false
	mouth_tongue.visible = false
	mouth_teeth.visible = false

	# Signature Character Hair, Tilak, Mustache & Glasses
	if style == "malik":
		# Bald top with side/back hair fringe + red tilak + curved handlebar mustache
		OB.add_sphere(head_pivot, Vector3(-0.142, 0.215, -0.02), 0.068, hair_mat, Vector3(0.65, 1.15, 1.05))
		OB.add_sphere(head_pivot, Vector3(0.142, 0.215, -0.02), 0.068, hair_mat, Vector3(0.65, 1.15, 1.05))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.20, -0.125), 0.145, hair_mat, Vector3(1.06, 0.85, 0.65))
		# Thin combover line + red tilak on forehead
		OB.add_box(head_pivot, Vector3(0.0, 0.325, 0.02), Vector3(0.22, 0.010, 0.016), hair_mat)
		var tilak_mat := OB.make_mat(Color(0.86, 0.14, 0.12), 0.35)
		OB.add_box(head_pivot, Vector3(0.0, 0.286, 0.162), Vector3(0.012, 0.042, 0.012), tilak_mat)
		# Curved handlebar mustache
		_add_capsule(head_pivot, Vector3(-0.036, 0.122, 0.172), 0.014, 0.088, hair_mat, Vector3(0.0, 0.0, 76.0))
		_add_capsule(head_pivot, Vector3(0.036, 0.122, 0.172), 0.014, 0.088, hair_mat, Vector3(0.0, 0.0, -76.0))
	elif style == "bunty":
		# Spiky Gen-Z hair tufts
		OB.add_sphere(head_pivot, Vector3(0.0, 0.300, -0.015), 0.175, hair_mat, Vector3(1.02, 0.64, 1.02))
		for sx in [-0.075, -0.025, 0.025, 0.075]:
			_add_capsule(head_pivot, Vector3(sx, 0.385, 0.02), 0.018, 0.085, hair_mat, Vector3(0.0, 0.0, sx * -140.0))
	elif style == "shruti":
		# Sleek parted dark hair tucked smoothly behind ears & back curtain
		OB.add_sphere(head_pivot, Vector3(0.0, 0.285, -0.025), 0.188, hair_mat, Vector3(1.06, 0.74, 1.06))
		_add_capsule(head_pivot, Vector3(-0.140, 0.14, -0.065), 0.048, 0.24, hair_mat, Vector3(6.0, 0.0, -8.0))
		_add_capsule(head_pivot, Vector3(0.140, 0.14, -0.065), 0.048, 0.24, hair_mat, Vector3(6.0, 0.0, 8.0))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.13, -0.115), 0.145, hair_mat, Vector3(1.05, 1.35, 0.55))
		_add_glasses(head_pivot, left_eye_x, right_eye_x, Color(0.68, 0.14, 0.22))
	elif style == "chacha":
		# Wise gray-haired uncle + sleek side hair + round glasses + thick mustache
		OB.add_sphere(head_pivot, Vector3(-0.148, 0.20, -0.04), 0.048, hair_mat, Vector3(0.55, 1.05, 1.05))
		OB.add_sphere(head_pivot, Vector3(0.148, 0.20, -0.04), 0.048, hair_mat, Vector3(0.55, 1.05, 1.05))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.19, -0.128), 0.125, hair_mat, Vector3(1.02, 0.72, 0.55))
		OB.add_box(head_pivot, Vector3(0.0, 0.126, 0.172), Vector3(0.094, 0.022, 0.022), hair_mat)
		_add_round_glasses(head_pivot, left_eye_x, right_eye_x, Color(0.28, 0.24, 0.20))
	elif style == "kajal":
		OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.015), 0.184, hair_mat, Vector3(1.06, 0.68, 1.05))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.355, -0.115), 0.092, hair_mat)
		OB.add_sphere(head_pivot, Vector3(0.0, 0.16, -0.135), 0.145, hair_mat, Vector3(1.05, 0.95, 0.65))
		_add_glasses(head_pivot, left_eye_x, right_eye_x, Color(0.22, 0.12, 0.18))
		OB.add_box(head_pivot, Vector3(0.185, 0.155, 0.035), Vector3(0.022, 0.030, 0.065), OB.make_mat(Color(0.10, 0.10, 0.12), 0.3, 0.6))
	elif style == "monty":
		# Slick side-swept HR Manager hair + sharp gold-rimmed glasses
		OB.add_sphere(head_pivot, Vector3(0.0, 0.298, -0.018), 0.176, hair_mat, Vector3(1.04, 0.62, 1.04))
		OB.add_box(head_pivot, Vector3(0.055, 0.345, 0.055), Vector3(0.13, 0.040, 0.11), hair_mat, Vector3(-8.0, 0.0, -14.0))
		_add_glasses(head_pivot, left_eye_x, right_eye_x, Color(0.18, 0.20, 0.26))
	elif style == "goli":
		# Bold spiky undercut + sleek mustache + sunglasses look
		OB.add_sphere(head_pivot, Vector3(0.0, 0.296, -0.015), 0.175, hair_mat, Vector3(1.02, 0.64, 1.02))
		for sx in [-0.06, 0.0, 0.06]:
			_add_capsule(head_pivot, Vector3(sx, 0.388, 0.03), 0.020, 0.095, hair_mat, Vector3(14.0, 0.0, sx * -150.0))
		OB.add_box(head_pivot, Vector3(0.0, 0.124, 0.172), Vector3(0.072, 0.014, 0.016), hair_mat)
		OB.add_box(head_pivot, Vector3(0.0, 0.068, 0.165), Vector3(0.038, 0.016, 0.016), hair_mat)
	elif style == "dynamic":
		var h_style := str(spec.get("hair_style", "short"))
		if h_style == "spiky":
			OB.add_sphere(head_pivot, Vector3(0.0, 0.300, -0.015), 0.176, hair_mat, Vector3(1.03, 0.66, 1.04))
			for sx in [-0.07, 0.0, 0.07]:
				_add_capsule(head_pivot, Vector3(sx, 0.38, 0.02), 0.018, 0.08, hair_mat, Vector3(0.0, 0.0, sx * -120.0))
		elif h_style == "long":
			OB.add_sphere(head_pivot, Vector3(0.0, 0.292, -0.022), 0.190, hair_mat, Vector3(1.10, 0.72, 1.08))
			OB.add_sphere(head_pivot, Vector3(-0.152, 0.14, -0.04), 0.095, hair_mat, Vector3(0.70, 1.50, 0.92))
			OB.add_sphere(head_pivot, Vector3(0.152, 0.14, -0.04), 0.095, hair_mat, Vector3(0.70, 1.50, 0.92))
		elif h_style == "bun" or h_style == "ponytail":
			OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.015), 0.184, hair_mat, Vector3(1.06, 0.68, 1.05))
			OB.add_sphere(head_pivot, Vector3(0.0, 0.355 if h_style == "bun" else 0.22, -0.135), 0.092, hair_mat)
		elif h_style == "cap":
			var cap_mat := OB.make_mat(Color(0.14, 0.20, 0.36), 0.6)
			OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.01), 0.182, cap_mat, Vector3(1.05, 0.58, 1.05))
			OB.add_box(head_pivot, Vector3(0.0, 0.275, 0.155), Vector3(0.22, 0.024, 0.16), cap_mat)
		elif h_style == "bald_side":
			OB.add_sphere(head_pivot, Vector3(-0.14, 0.21, -0.03), 0.068, hair_mat, Vector3(0.65, 1.1, 1.0))
			OB.add_sphere(head_pivot, Vector3(0.14, 0.21, -0.03), 0.068, hair_mat, Vector3(0.65, 1.1, 1.0))
		elif h_style == "robot":
			var visor_mat := OB.make_mat(spec["accent"], 0.15, 0.5)
			OB.add_box(head_pivot, Vector3(0.0, 0.195, 0.172), Vector3(0.22, 0.055, 0.03), visor_mat)
			OB.add_cylinder(head_pivot, Vector3(0.0, 0.40, 0.0), 0.012, 0.016, 0.14, visor_mat)
			OB.add_sphere(head_pivot, Vector3(0.0, 0.48, 0.0), 0.032, visor_mat)
		else:
			OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.02), 0.172, hair_mat, Vector3(1.02, 0.64, 1.04))

		if bool(spec.get("glasses", false)) and h_style != "robot":
			_add_glasses(head_pivot, left_eye_x, right_eye_x, Color(0.16, 0.16, 0.20))
		if bool(spec.get("mustache", false)):
			OB.add_box(head_pivot, Vector3(0.0, 0.126, 0.172), Vector3(0.090, 0.022, 0.022), hair_mat)

	return {
		"head_pivot": head_pivot,
		"left_lid": left_lid,
		"right_lid": right_lid,
		"left_under": left_under,
		"right_under": right_under,
		"left_brow": left_brow,
		"right_brow": right_brow,
		"mouth_closed": mouth_closed,
		"mouth_cavity": mouth_cavity,
		"mouth_tongue": mouth_tongue,
		"mouth_teeth": mouth_teeth,
	}


static func _add_glasses(head_pivot: Node3D, left_x: float, right_x: float, frame_col: Color) -> void:
	var frame_mat := OB.make_mat(frame_col, 0.3, 0.35)
	for ex in [left_x, right_x]:
		# Hollow rectangular glasses frame (4 thin edges instead of solid block!)
		OB.add_box(head_pivot, Vector3(ex, 0.224, 0.175), Vector3(0.074, 0.008, 0.008), frame_mat)
		OB.add_box(head_pivot, Vector3(ex, 0.172, 0.175), Vector3(0.074, 0.008, 0.008), frame_mat)
		OB.add_box(head_pivot, Vector3(ex - 0.034, 0.198, 0.175), Vector3(0.008, 0.056, 0.008), frame_mat)
		OB.add_box(head_pivot, Vector3(ex + 0.034, 0.198, 0.175), Vector3(0.008, 0.056, 0.008), frame_mat)
	OB.add_box(head_pivot, Vector3(0.0, 0.204, 0.175), Vector3(0.048, 0.008, 0.008), frame_mat)


static func _add_round_glasses(head_pivot: Node3D, left_x: float, right_x: float, frame_col: Color) -> void:
	var rim_mat := OB.make_mat(frame_col, 0.3, 0.5)
	for ex in [left_x, right_x]:
		var mi := MeshInstance3D.new()
		var torus := TorusMesh.new()
		torus.inner_radius = 0.034
		torus.outer_radius = 0.041
		mi.mesh = torus
		mi.material_override = rim_mat
		mi.position = Vector3(ex, 0.198, 0.175)
		mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		head_pivot.add_child(mi)
	OB.add_box(head_pivot, Vector3(0.0, 0.204, 0.175), Vector3(0.040, 0.007, 0.007), rim_mat)


static func _build_vfx_nodes(char_root: Node3D, head_pivot: Node3D) -> Dictionary:
	# 1. Storm Raincloud + falling drops above head
	var rain_root := Node3D.new()
	rain_root.position = Vector3(0.0, 2.02, 0.0)
	rain_root.visible = false
	char_root.add_child(rain_root)

	var cloud_mat := OB.make_mat(Color(0.28, 0.33, 0.42), 0.85)
	OB.add_sphere(rain_root, Vector3(0.0, 0.05, 0.0), 0.12, cloud_mat, Vector3(1.2, 0.75, 0.75))
	OB.add_sphere(rain_root, Vector3(-0.12, 0.02, 0.0), 0.09, cloud_mat, Vector3(1.1, 0.75, 0.75))
	OB.add_sphere(rain_root, Vector3(0.12, 0.02, 0.0), 0.09, cloud_mat, Vector3(1.1, 0.75, 0.75))

	var drop_mat := OB.make_mat(Color(0.24, 0.56, 0.98), 0.2)
	drop_mat.emission_enabled = true
	drop_mat.emission = Color(0.24, 0.56, 0.98)
	drop_mat.emission_energy_multiplier = 0.45
	var drops: Array[MeshInstance3D] = []
	for dx in [-0.11, -0.05, 0.01, 0.07, 0.12]:
		var d := _add_capsule(rain_root, Vector3(dx, -0.10, 0.04), 0.011, 0.055, drop_mat)
		drops.append(d)

	# 2. Anime Sweatdrop on temple
	var sweat_root := Node3D.new()
	sweat_root.position = Vector3(0.17, 0.31, 0.11)
	sweat_root.visible = false
	head_pivot.add_child(sweat_root)
	var sweat_mat := OB.make_mat(Color(0.32, 0.78, 0.98), 0.15)
	sweat_mat.emission_enabled = true
	sweat_mat.emission = Color(0.32, 0.78, 0.98)
	sweat_mat.emission_energy_multiplier = 0.35
	_add_capsule(sweat_root, Vector3.ZERO, 0.024, 0.075, sweat_mat)
	OB.add_sphere(sweat_root, Vector3(0.0, -0.022, 0.0), 0.028, sweat_mat)

	# 3. Red Anger Vein above temple
	var anger_root := Node3D.new()
	anger_root.position = Vector3(0.14, 0.39, 0.12)
	anger_root.visible = false
	head_pivot.add_child(anger_root)
	var anger_mat := OB.make_mat(Color(0.92, 0.16, 0.16), 0.3)
	anger_mat.emission_enabled = true
	anger_mat.emission = Color(0.92, 0.16, 0.16)
	anger_mat.emission_energy_multiplier = 0.5
	OB.add_box(anger_root, Vector3(-0.022, 0.0, 0.0), Vector3(0.024, 0.010, 0.010), anger_mat, Vector3(0.0, 0.0, 35.0))
	OB.add_box(anger_root, Vector3(0.022, 0.0, 0.0), Vector3(0.024, 0.010, 0.010), anger_mat, Vector3(0.0, 0.0, -35.0))
	OB.add_box(anger_root, Vector3(0.0, 0.022, 0.0), Vector3(0.010, 0.024, 0.010), anger_mat, Vector3(0.0, 0.0, 35.0))
	OB.add_box(anger_root, Vector3(0.0, -0.022, 0.0), Vector3(0.010, 0.024, 0.010), anger_mat, Vector3(0.0, 0.0, -35.0))

	return {
		"rain_root": rain_root,
		"drops": drops,
		"sweat_root": sweat_root,
		"anger_root": anger_root,
	}


static func _set_pose_targets(
		pose: String,
		elapsed: float,
		phase: float,
		is_speaking: bool,
		is_seated: bool
) -> Dictionary:
	# Default relaxed idle
	var l_sh := Vector3(0.0, 0.0, -8.0)
	var r_sh := Vector3(0.0, 0.0, 8.0)
	var l_el := Vector3(-16.0, 0.0, 0.0)
	var r_el := Vector3(-16.0, 0.0, 0.0)
	var torso_x := 0.0
	var torso_y := 0.0
	var head_x := 0.0
	var head_y := 0.0
	var show_phone := false

	if is_seated:
		l_sh = Vector3(-14.0, 0.0, -10.0)
		r_sh = Vector3(-14.0, 0.0, 10.0)
		l_el = Vector3(-52.0, 0.0, 0.0)
		r_el = Vector3(-52.0, 0.0, 0.0)

	match pose:
		"explain", "talk_hands":
			var g := sin(elapsed * 4.2 + phase)
			l_sh = Vector3(-28.0 + g * 8.0, 10.0, -16.0)
			r_sh = Vector3(-34.0 - g * 10.0, -12.0, 18.0)
			l_el = Vector3(-68.0 + g * 12.0, 0.0, 14.0)
			r_el = Vector3(-76.0 - g * 14.0, 0.0, -16.0)
		"plead", "shrug":
			var p_bob := sin(elapsed * 3.5 + phase) * 4.0
			l_sh = Vector3(-22.0 + p_bob, 0.0, -34.0)
			r_sh = Vector3(-22.0 - p_bob, 0.0, 34.0)
			l_el = Vector3(-72.0, -18.0, 12.0)
			r_el = Vector3(-72.0, 18.0, -12.0)
			head_x = 6.0
		"point", "scold":
			var jab := sin(elapsed * 6.5 + phase) * 7.0
			r_sh = Vector3(-72.0 + jab, -8.0, 10.0)
			r_el = Vector3(-18.0, 0.0, 0.0)
			l_sh = Vector3(-10.0, 0.0, -16.0)
			l_el = Vector3(-42.0, 0.0, 0.0)
			torso_x = 5.0
		"raise_hand", "wave":
			var w := sin(elapsed * 6.0 + phase) * 14.0
			r_sh = Vector3(-115.0, 0.0, 26.0 + w)
			r_el = Vector3(-28.0, 0.0, 0.0)
			l_sh = Vector3(0.0, 0.0, -10.0)
			l_el = Vector3(-18.0, 0.0, 0.0)
		"angry_fist", "desk_slam":
			var slam := absf(sin(elapsed * 6.0 + phase)) * 14.0
			l_sh = Vector3(-48.0 + slam, 0.0, -18.0)
			r_sh = Vector3(-48.0 + slam, 0.0, 18.0)
			l_el = Vector3(-78.0, 0.0, 0.0)
			r_el = Vector3(-78.0, 0.0, 0.0)
			torso_x = 7.0
		"hold_register":
			r_sh = Vector3(-38.0, -14.0, 12.0)
			r_el = Vector3(-68.0, 0.0, -14.0)
			l_sh = Vector3(-18.0, 0.0, -12.0)
			l_el = Vector3(-48.0, 0.0, 0.0)
		"hold_phone":
			show_phone = true
			r_sh = Vector3(-42.0, -18.0, 12.0)
			r_el = Vector3(-76.0, 0.0, -24.0)
			head_x = 12.0
			head_y = -10.0
		"typing":
			var tap := sin(elapsed * 14.0 + phase) * 5.0
			l_sh = Vector3(-34.0, 0.0, -10.0)
			r_sh = Vector3(-34.0, 0.0, 10.0)
			l_el = Vector3(-60.0 + tap, 0.0, 0.0)
			r_el = Vector3(-60.0 - tap, 0.0, 0.0)
			head_x = 8.0
		"facepalm", "head_shake":
			r_sh = Vector3(-86.0, -22.0, 16.0)
			r_el = Vector3(-92.0, 0.0, -18.0)
			head_y = sin(elapsed * 5.0 + phase) * 14.0
		"crossed_arms":
			l_sh = Vector3(-24.0, 18.0, -14.0)
			r_sh = Vector3(-24.0, -18.0, 14.0)
			l_el = Vector3(-84.0, 0.0, 42.0)
			r_el = Vector3(-84.0, 0.0, -42.0)
		"sigma_lean":
			torso_x = -9.0
			l_sh = Vector3(-16.0, 14.0, -14.0)
			r_sh = Vector3(-16.0, -14.0, 14.0)
			l_el = Vector3(-76.0, 0.0, 32.0)
			r_el = Vector3(-76.0, 0.0, -32.0)
		"hype":
			torso_y = sin(elapsed * 3.0 + phase) * 8.0
			l_sh = Vector3(-35.0, 0.0, -24.0)
			r_sh = Vector3(-35.0, 0.0, 24.0)
			l_el = Vector3(-60.0 + sin(elapsed * 8.0) * 15.0, 0.0, 0.0)
			r_el = Vector3(-60.0 - sin(elapsed * 8.0) * 15.0, 0.0, 0.0)
		_:
			if is_speaking:
				var g := sin(elapsed * 3.8 + phase)
				l_sh = Vector3(-22.0 + g * 7.0, 6.0, -14.0)
				r_sh = Vector3(-26.0 - g * 8.0, -6.0, 14.0)
				l_el = Vector3(-56.0 + g * 10.0, 0.0, 10.0)
				r_el = Vector3(-60.0 - g * 10.0, 0.0, -10.0)

	return {
		"l_sh": l_sh, "r_sh": r_sh,
		"l_el": l_el, "r_el": r_el,
		"torso_x": torso_x, "torso_y": torso_y,
		"head_x": head_x, "head_y": head_y,
		"show_phone": show_phone,
	}


static func animate_character(
		c: Dictionary,
		delta: float,
		elapsed: float,
		is_speaking: bool,
		is_walking: bool,
		expression: String,
		phase: float,
		action: String = "",
		is_seated: bool = false,
		pose: String = "",
		vfx_kind: String = "",
		mouth_amp: float = -1.0,
		look_offset_yaw: float = 0.0,
		look_offset_pitch: float = 0.0,
		walk_speed: float = 1.0
) -> void:
	var body_pivot: Node3D = c["body_pivot"]
	var head_pivot: Node3D = c["head_pivot"]
	var left_arm: Dictionary = c["left_arm"]
	var right_arm: Dictionary = c["right_arm"]
	var left_leg: Dictionary = c["left_leg"]
	var right_leg: Dictionary = c["right_leg"]
	var left_lid: MeshInstance3D = c["left_lid"]
	var right_lid: MeshInstance3D = c["right_lid"]
	var left_under: MeshInstance3D = c["left_under"]
	var right_under: MeshInstance3D = c["right_under"]
	var left_brow: MeshInstance3D = c["left_brow"]
	var right_brow: MeshInstance3D = c["right_brow"]
	var mouth_closed: MeshInstance3D = c["mouth_closed"]
	var mouth_cavity: MeshInstance3D = c["mouth_cavity"]
	var mouth_tongue: MeshInstance3D = c["mouth_tongue"]
	var mouth_teeth: MeshInstance3D = c["mouth_teeth"]

	var l_sh_n: Node3D = left_arm["shoulder"]
	var r_sh_n: Node3D = right_arm["shoulder"]
	var l_el_n: Node3D = left_arm["elbow"]
	var r_el_n: Node3D = right_arm["elbow"]
	var l_hip_n: Node3D = left_leg["hip"]
	var r_hip_n: Node3D = right_leg["hip"]
	var l_knee_n: Node3D = left_leg["knee"]
	var r_knee_n: Node3D = right_leg["knee"]

	# Toggle phone prop if needed
	if right_arm.get("prop_phone"):
		(right_arm["prop_phone"] as Node3D).visible = (pose == "hold_phone")

	# Head pop scale for big_head comic beats
	var target_head_scale := Vector3.ONE * 1.24 if action == "big_head" else Vector3.ONE
	head_pivot.scale = head_pivot.scale.lerp(target_head_scale, clampf(delta * 10.0, 0.0, 1.0))

	var effective_pose := pose
	if effective_pose.is_empty() and not action.is_empty():
		effective_pose = action

	var blend := clampf(delta * 9.0, 0.0, 1.0)
	var target_pose := _set_pose_targets(effective_pose, elapsed, phase, is_speaking, is_seated)

	if is_walking:
		var freq := 8.5 * walk_speed
		var walk_swing := sin(elapsed * freq + phase) * 28.0
		l_hip_n.rotation_degrees.x = walk_swing
		r_hip_n.rotation_degrees.x = -walk_swing
		l_knee_n.rotation_degrees.x = maxf(0.0, -cos(elapsed * freq + phase) * 32.0)
		r_knee_n.rotation_degrees.x = maxf(0.0, cos(elapsed * freq + phase) * 32.0)

		if effective_pose in ["explain", "talk_hands", "point", "scold", "raise_hand", "wave", "hold_phone"]:
			# Walk-and-talk: legs walk while arms gesture expressively!
			l_sh_n.rotation_degrees = l_sh_n.rotation_degrees.lerp(target_pose["l_sh"], blend)
			r_sh_n.rotation_degrees = r_sh_n.rotation_degrees.lerp(target_pose["r_sh"], blend)
			l_el_n.rotation_degrees = l_el_n.rotation_degrees.lerp(target_pose["l_el"], blend)
			r_el_n.rotation_degrees = r_el_n.rotation_degrees.lerp(target_pose["r_el"], blend)
		else:
			l_sh_n.rotation_degrees = l_sh_n.rotation_degrees.lerp(Vector3(-walk_swing * 0.72, 0.0, -8.0), blend)
			r_sh_n.rotation_degrees = r_sh_n.rotation_degrees.lerp(Vector3(walk_swing * 0.72, 0.0, 8.0), blend)
			l_el_n.rotation_degrees = l_el_n.rotation_degrees.lerp(Vector3(-22.0, 0.0, 0.0), blend)
			r_el_n.rotation_degrees = r_el_n.rotation_degrees.lerp(Vector3(-22.0, 0.0, 0.0), blend)

		body_pivot.position.y = (0.5 + 0.5 * absf(sin(elapsed * freq + phase))) * 0.04
		body_pivot.rotation_degrees.x = lerpf(body_pivot.rotation_degrees.x, 4.0 if walk_speed > 1.2 else 1.5, blend)
		body_pivot.rotation_degrees.y = lerpf(body_pivot.rotation_degrees.y, 0.0, blend)
	elif action == "panic":
		var panic_wave := sin(elapsed * 9.5 + phase)
		l_hip_n.rotation_degrees.x = panic_wave * 12.0
		r_hip_n.rotation_degrees.x = -panic_wave * 12.0
		l_knee_n.rotation_degrees.x = 12.0
		r_knee_n.rotation_degrees.x = 12.0
		l_sh_n.rotation_degrees = Vector3(-42.0 + panic_wave * 28.0, 0.0, -32.0)
		r_sh_n.rotation_degrees = Vector3(-42.0 - panic_wave * 28.0, 0.0, 32.0)
		l_el_n.rotation_degrees = Vector3(-55.0, 0.0, 0.0)
		r_el_n.rotation_degrees = Vector3(-55.0, 0.0, 0.0)
		body_pivot.position.y = (0.5 + 0.5 * sin(elapsed * 8.0 + phase)) * 0.03
		body_pivot.rotation_degrees.x = lerpf(body_pivot.rotation_degrees.x, -4.0, blend)
	elif action == "float":
		l_hip_n.rotation_degrees.x = lerpf(l_hip_n.rotation_degrees.x, 10.0, blend)
		r_hip_n.rotation_degrees.x = lerpf(r_hip_n.rotation_degrees.x, -10.0, blend)
		l_knee_n.rotation_degrees.x = lerpf(l_knee_n.rotation_degrees.x, 14.0, blend)
		r_knee_n.rotation_degrees.x = lerpf(r_knee_n.rotation_degrees.x, 14.0, blend)
		body_pivot.position.y = 0.24 + sin(elapsed * 3.0 + phase) * 0.05
		l_sh_n.rotation_degrees = l_sh_n.rotation_degrees.lerp(Vector3(-18.0, 0.0, -48.0), blend)
		r_sh_n.rotation_degrees = r_sh_n.rotation_degrees.lerp(Vector3(-18.0, 0.0, 48.0), blend)
	else:
		var target_hip_x := -86.0 if is_seated else 0.0
		var target_knee_x := 84.0 if is_seated else 0.0
		var seat_y := -0.28 if is_seated else 0.0
		l_hip_n.rotation_degrees.x = lerpf(l_hip_n.rotation_degrees.x, target_hip_x, blend)
		r_hip_n.rotation_degrees.x = lerpf(r_hip_n.rotation_degrees.x, target_hip_x, blend)
		l_knee_n.rotation_degrees.x = lerpf(l_knee_n.rotation_degrees.x, target_knee_x, blend)
		r_knee_n.rotation_degrees.x = lerpf(r_knee_n.rotation_degrees.x, target_knee_x, blend)

		var breath := sin(elapsed * 2.1 + phase) * 0.006
		body_pivot.position.y = seat_y + breath
		body_pivot.rotation_degrees.x = lerpf(body_pivot.rotation_degrees.x, float(target_pose["torso_x"]), blend)
		body_pivot.rotation_degrees.y = lerpf(body_pivot.rotation_degrees.y, float(target_pose["torso_y"]), blend)

		l_sh_n.rotation_degrees = l_sh_n.rotation_degrees.lerp(target_pose["l_sh"], blend)
		r_sh_n.rotation_degrees = r_sh_n.rotation_degrees.lerp(target_pose["r_sh"], blend)
		l_el_n.rotation_degrees = l_el_n.rotation_degrees.lerp(target_pose["l_el"], blend)
		r_el_n.rotation_degrees = r_el_n.rotation_degrees.lerp(target_pose["r_el"], blend)

	# Head motion + conversational gaze
	var talk_nod_x := sin(elapsed * 3.8 + phase) * 2.8 if is_speaking else sin(elapsed * 1.4 + phase) * 0.9
	var talk_nod_y := sin(elapsed * 2.1 + phase) * 3.5 if is_speaking else 0.0
	if action == "panic":
		talk_nod_y = sin(elapsed * 9.0) * 10.0
		talk_nod_x = cos(elapsed * 7.0) * 5.0
	var target_head_x := clampf(float(target_pose["head_x"]) + talk_nod_x + look_offset_pitch, -22.0, 22.0)
	var target_head_y := clampf(float(target_pose["head_y"]) + talk_nod_y + look_offset_yaw, -38.0, 38.0)
	head_pivot.rotation_degrees.x = lerpf(head_pivot.rotation_degrees.x, target_head_x, blend)
	head_pivot.rotation_degrees.y = lerpf(head_pivot.rotation_degrees.y, target_head_y, blend)

	# Audio-driven Mouth & Expressive Shapes (tongue + teeth + closed smile/frown)
	var amp := 0.0
	if is_speaking:
		if mouth_amp >= 0.0:
			amp = clampf(mouth_amp, 0.0, 1.0)
		else:
			amp = clampf(0.25 + 0.70 * absf(sin(elapsed * 9.5 + phase) * cos(elapsed * 4.3)), 0.0, 1.0)

	if is_speaking and amp > 0.14:
		mouth_closed.visible = false
		mouth_cavity.visible = true
		mouth_tongue.visible = amp > 0.28
		mouth_teeth.visible = (amp > 0.48 or expression == "angry")
		var open_y := lerpf(0.26, 1.15, amp)
		var open_x := lerpf(1.22, 1.38, amp)
		mouth_cavity.scale = Vector3(open_x, open_y, 0.42)
		mouth_tongue.position.y = lerpf(0.088, 0.079, amp)
		mouth_teeth.position.y = lerpf(0.102, 0.111, amp)
	elif expression == "shocked":
		mouth_closed.visible = false
		mouth_cavity.visible = true
		mouth_tongue.visible = true
		mouth_teeth.visible = false
		mouth_cavity.scale = Vector3(0.95, 1.10, 0.42)
		mouth_tongue.position.y = 0.081
	elif expression == "angry":
		mouth_closed.visible = false
		mouth_cavity.visible = true
		mouth_tongue.visible = false
		mouth_teeth.visible = true
		mouth_cavity.scale = Vector3(1.35, 0.45, 0.42)
		mouth_teeth.position.y = 0.097
	else:
		mouth_closed.visible = true
		mouth_cavity.visible = false
		mouth_tongue.visible = false
		mouth_teeth.visible = false
		if expression == "smug":
			mouth_closed.rotation_degrees.z = 8.0
			mouth_closed.scale = Vector3(1.05, 1.0, 1.0)
		elif expression == "tired":
			mouth_closed.rotation_degrees.z = -5.0
			mouth_closed.scale = Vector3(0.85, 1.0, 1.0)
		else:
			mouth_closed.rotation_degrees.z = 0.0
			mouth_closed.scale = Vector3(0.95, 1.0, 1.0)

	# Eyelid blinking, tired under-eyes & brows
	var blink_cycle := fmod(elapsed + phase * 1.7, 3.3)
	var is_blinking := blink_cycle > 3.16
	var lid_y := 0.230
	var lid_scale_y := 0.55
	var brow_tilt := 0.0
	var brow_y := 0.252
	var show_tired_bags := false

	match expression:
		"angry":
			lid_y = 0.217
			lid_scale_y = 1.05
			brow_tilt = 16.0
			brow_y = 0.244
		"tired":
			lid_y = 0.209
			lid_scale_y = 1.38
			brow_tilt = -8.0
			brow_y = 0.247
			show_tired_bags = true
		"shocked":
			lid_y = 0.237
			lid_scale_y = 0.30
			brow_tilt = -10.0
			brow_y = 0.266
		"smug":
			lid_y = 0.213
			lid_scale_y = 1.18
			brow_tilt = 8.0
			brow_y = 0.254

	if is_blinking:
		lid_y = 0.198
		lid_scale_y = 2.15

	left_lid.position.y = lid_y
	right_lid.position.y = lid_y
	left_lid.scale.y = lid_scale_y
	right_lid.scale.y = lid_scale_y
	left_under.visible = show_tired_bags
	right_under.visible = show_tired_bags
	left_brow.position.y = brow_y
	right_brow.position.y = brow_y
	left_brow.rotation_degrees.z = -brow_tilt
	right_brow.rotation_degrees.z = brow_tilt

	# Animate Attached Comic VFX
	var vfx: Dictionary = c.get("vfx", {})
	var rain_root: Node3D = vfx.get("rain_root")
	var sweat_root: Node3D = vfx.get("sweat_root")
	var anger_root: Node3D = vfx.get("anger_root")
	if rain_root:
		rain_root.visible = (vfx_kind == "raincloud")
		if rain_root.visible:
			rain_root.position.y = 2.02 + sin(elapsed * 3.5) * 0.025
			var drops: Array = vfx.get("drops", [])
			for di in range(drops.size()):
				var drop := drops[di] as MeshInstance3D
				var fall := fmod(elapsed * 2.2 + float(di) * 0.27, 1.0)
				drop.position.y = -0.05 - fall * 0.28
	if sweat_root:
		sweat_root.visible = (vfx_kind == "sweatdrop")
		if sweat_root.visible:
			var slide := fmod(elapsed * 1.4, 1.0)
			sweat_root.position.y = 0.32 - slide * 0.045
			sweat_root.scale = Vector3.ONE * (0.92 + 0.14 * sin(elapsed * 6.0))
	if anger_root:
		anger_root.visible = (vfx_kind == "anger_vein")
		if anger_root.visible:
			anger_root.scale = Vector3.ONE * (0.90 + 0.22 * absf(sin(elapsed * 8.0)))
