extends RefCounted

const OB = preload("res://scripts/office_builder.gd")

# Builds animated 3D characters with blinking/expressive eyes, talking mouths, and walking limbs.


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
			"pos": Vector3(-0.3, 0.0, -2.05),
			"yaw": 6.0,
			"meeting_pos": Vector3(0.0, 0.0, -2.25),
			"meeting_yaw": 0.0,
			"meeting_seated": true,
			"height_scale": 1.03,
			"accent": Color(0.95, 0.45, 0.18),
			"skin": Color(0.86, 0.66, 0.50),
			"shirt": Color(0.94, 0.89, 0.80),
			"pants": Color(0.42, 0.36, 0.32),
			"shoes": Color(0.40, 0.20, 0.10),
			"hair": Color(0.10, 0.10, 0.12),
			"style": "malik",
		},
		{
			"id": "chintu",
			"label": "CHINTU",
			"pos": Vector3(-1.55, 0.0, 0.20),
			"yaw": 18.0,
			"meeting_pos": Vector3(-1.35, 0.0, 0.70),
			"meeting_yaw": 65.0,
			"meeting_seated": true,
			"height_scale": 0.97,
			"accent": Color(0.28, 0.68, 0.96),
			"skin": Color(0.88, 0.69, 0.54),
			"shirt": Color(0.36, 0.69, 0.94),
			"pants": Color(0.13, 0.17, 0.27),
			"shoes": Color(0.10, 0.10, 0.12),
			"hair": Color(0.08, 0.08, 0.10),
			"style": "chintu",
		},
		{
			"id": "tanvi",
			"label": "TANVI",
			"pos": Vector3(1.65, 0.0, 0.15),
			"yaw": -20.0,
			"meeting_pos": Vector3(1.35, 0.0, 0.70),
			"meeting_yaw": -65.0,
			"meeting_seated": true,
			"height_scale": 0.95,
			"accent": Color(0.72, 0.52, 0.94),
			"skin": Color(0.90, 0.72, 0.58),
			"shirt": Color(0.64, 0.52, 0.84),
			"pants": Color(0.16, 0.16, 0.19),
			"shoes": Color(0.12, 0.11, 0.13),
			"hair": Color(0.16, 0.11, 0.09),
			"style": "tanvi",
		},
		{
			"id": "chacha",
			"label": "CHACHA JI",
			"pos": Vector3(3.65, 0.0, 0.95),
			"yaw": -70.0,
			"meeting_pos": Vector3(-1.35, 0.0, -0.35),
			"meeting_yaw": 70.0,
			"meeting_seated": true,
			"height_scale": 0.99,
			"accent": Color(0.24, 0.76, 0.45),
			"skin": Color(0.75, 0.53, 0.39),
			"shirt": Color(0.18, 0.64, 0.38),
			"pants": Color(0.72, 0.70, 0.75),
			"shoes": Color(0.32, 0.18, 0.10),
			"hair": Color(0.10, 0.10, 0.11),
			"style": "chacha",
		},
		{
			"id": "mona",
			"label": "MONA (PA)",
			"pos": Vector3(1.15, 0.0, -2.15),
			"yaw": -12.0,
			"meeting_pos": Vector3(1.35, 0.0, -1.40),
			"meeting_yaw": -55.0,
			"meeting_seated": true,
			"height_scale": 0.96,
			"accent": Color(0.92, 0.28, 0.52),
			"skin": Color(0.91, 0.74, 0.60),
			"shirt": Color(0.98, 0.96, 0.96),
			"pants": Color(0.14, 0.14, 0.19),
			"shoes": Color(0.18, 0.10, 0.12),
			"hair": Color(0.18, 0.10, 0.08),
			"style": "mona",
		},
	]

	var core_ids := {"malik": true, "chintu": true, "tanvi": true, "chacha": true, "mona": true}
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
			"pos": _vec3_from_arr(d.get("office_pos"), Vector3(0.0, 0.0, 0.6)),
			"yaw": float(d.get("office_yaw", 0.0)),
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
		result[spec["id"]] = _build_character(cast_root, spec, ui_font)
	return result


static func _build_character(parent: Node3D, spec: Dictionary, ui_font: Font) -> Dictionary:
	var char_root := Node3D.new()
	var id_str: String = spec["id"]
	char_root.name = id_str.capitalize()
	char_root.position = spec["pos"]
	char_root.rotation_degrees = Vector3(0.0, spec["yaw"], 0.0)
	char_root.scale = Vector3.ONE * float(spec["height_scale"])
	parent.add_child(char_root)

	var body_pivot := Node3D.new()
	char_root.add_child(body_pivot)

	var skin_mat := OB.make_mat(spec["skin"], 0.62)
	var shirt_mat := OB.make_mat(spec["shirt"], 0.78)
	var pants_mat := OB.make_mat(spec["pants"], 0.80)
	var shoe_mat := OB.make_mat(spec["shoes"], 0.45)
	var hair_mat := OB.make_mat(spec["hair"], 0.65)
	var style: String = spec["style"]

	# Articulated Legs pivoted at hip (Y = 0.78)
	var leg_r := 0.092 if style == "chacha" else 0.074
	var left_leg := _build_leg(body_pivot, Vector3(-0.11, 0.78, 0.0), leg_r, pants_mat, shoe_mat)
	var right_leg := _build_leg(body_pivot, Vector3(0.11, 0.78, 0.0), leg_r, pants_mat, shoe_mat)

	# Torso & outfit-specific details
	if style == "chacha":
		_add_capsule(body_pivot, Vector3(0.0, 1.00, 0.0), 0.21, 0.74, shirt_mat)
		OB.add_cylinder(body_pivot, Vector3(0.0, 0.76, 0.0), 0.21, 0.23, 0.34, shirt_mat)
		OB.add_cylinder(body_pivot, Vector3(0.0, 1.32, 0.0), 0.075, 0.085, 0.06, shirt_mat)
		OB.add_box(body_pivot, Vector3(0.0, 1.18, 0.195), Vector3(0.04, 0.16, 0.02), OB.make_mat(Color(0.11, 0.42, 0.24)))
	else:
		var torso_r := 0.175 if (style == "tanvi" or style == "mona") else 0.195
		_add_capsule(body_pivot, Vector3(0.0, 1.08, 0.0), torso_r, 0.58, shirt_mat)
		var belt_color := Color(0.36, 0.20, 0.12) if style == "malik" else Color(0.10, 0.10, 0.12)
		OB.add_cylinder(body_pivot, Vector3(0.0, 0.81, 0.0), torso_r + 0.006, torso_r + 0.006, 0.06, OB.make_mat(belt_color, 0.45))
		OB.add_box(body_pivot, Vector3(0.0, 0.81, torso_r + 0.012), Vector3(0.06, 0.055, 0.02), OB.make_mat(Color(0.84, 0.78, 0.62), 0.25, 0.8))

	if style == "malik":
		var jacket_mat := OB.make_mat(Color(0.84, 0.34, 0.18), 0.72)
		OB.add_box(body_pivot, Vector3(-0.145, 1.06, 0.02), Vector3(0.13, 0.50, 0.34), jacket_mat)
		OB.add_box(body_pivot, Vector3(0.145, 1.06, 0.02), Vector3(0.13, 0.50, 0.34), jacket_mat)
		OB.add_box(body_pivot, Vector3(0.0, 1.06, -0.09), Vector3(0.39, 0.50, 0.19), jacket_mat)
		for by in [0.92, 1.02, 1.12, 1.22]:
			OB.add_sphere(body_pivot, Vector3(0.0, by, 0.195), 0.013, jacket_mat)
	elif style == "mona":
		var blazer_mat := OB.make_mat(Color(0.76, 0.20, 0.42), 0.65)
		OB.add_box(body_pivot, Vector3(-0.132, 1.06, 0.02), Vector3(0.115, 0.48, 0.31), blazer_mat)
		OB.add_box(body_pivot, Vector3(0.132, 1.06, 0.02), Vector3(0.115, 0.48, 0.31), blazer_mat)
		OB.add_box(body_pivot, Vector3(0.0, 1.06, -0.085), Vector3(0.35, 0.48, 0.18), blazer_mat)
		# Formal secretary scarf/ribbon & ID badge
		OB.add_box(body_pivot, Vector3(0.0, 1.28, 0.172), Vector3(0.06, 0.12, 0.02), OB.make_mat(Color(0.95, 0.36, 0.58), 0.5))
		OB.add_box(body_pivot, Vector3(0.10, 1.14, 0.182), Vector3(0.065, 0.085, 0.018), OB.make_mat(Color(0.98, 0.98, 0.99), 0.4))
	elif style == "chintu":
		OB.add_cylinder(body_pivot, Vector3(0.0, 1.31, 0.02), 0.09, 0.10, 0.05, shirt_mat)
		OB.add_box(body_pivot, Vector3(0.09, 1.15, 0.185), Vector3(0.08, 0.09, 0.02), OB.make_mat(Color(0.28, 0.60, 0.86)))
	elif style == "dynamic":
		var outfit: String = str(spec.get("outfit_style", "formal"))
		var accent_mat := OB.make_mat(spec["accent"], 0.62)
		if outfit == "blazer":
			OB.add_box(body_pivot, Vector3(-0.140, 1.06, 0.02), Vector3(0.125, 0.49, 0.32), accent_mat)
			OB.add_box(body_pivot, Vector3(0.140, 1.06, 0.02), Vector3(0.125, 0.49, 0.32), accent_mat)
			OB.add_box(body_pivot, Vector3(0.0, 1.06, -0.088), Vector3(0.37, 0.49, 0.18), accent_mat)
		elif outfit == "hoodie":
			OB.add_box(body_pivot, Vector3(0.0, 1.24, -0.14), Vector3(0.28, 0.18, 0.14), accent_mat)
			OB.add_box(body_pivot, Vector3(0.0, 0.92, 0.175), Vector3(0.22, 0.13, 0.04), accent_mat)
		elif outfit == "kurta":
			OB.add_cylinder(body_pivot, Vector3(0.0, 0.76, 0.0), 0.20, 0.22, 0.34, shirt_mat)
			OB.add_box(body_pivot, Vector3(0.0, 1.18, 0.195), Vector3(0.04, 0.16, 0.02), accent_mat)
		elif outfit == "uniform":
			OB.add_box(body_pivot, Vector3(-0.15, 1.32, 0.0), Vector3(0.12, 0.03, 0.12), accent_mat)
			OB.add_box(body_pivot, Vector3(0.15, 1.32, 0.0), Vector3(0.12, 0.03, 0.12), accent_mat)
			OB.add_box(body_pivot, Vector3(0.10, 1.14, 0.192), Vector3(0.065, 0.075, 0.018), OB.make_mat(Color(0.95, 0.80, 0.20), 0.25, 0.8))
		elif outfit == "robot":
			OB.add_box(body_pivot, Vector3(0.0, 1.12, 0.188), Vector3(0.14, 0.14, 0.02), accent_mat)
		if bool(spec.get("tie", false)):
			OB.add_box(body_pivot, Vector3(0.0, 1.14, 0.198), Vector3(0.045, 0.26, 0.018), accent_mat)

	# Neck
	OB.add_cylinder(body_pivot, Vector3(0.0, 1.37, 0.0), 0.065, 0.075, 0.12, skin_mat)

	# Articulated Arms
	var sleeve_mat := shirt_mat
	if style == "malik":
		sleeve_mat = OB.make_mat(Color(0.84, 0.34, 0.18), 0.72)
	elif style == "mona":
		sleeve_mat = OB.make_mat(Color(0.76, 0.20, 0.42), 0.65)
	elif style == "dynamic" and str(spec.get("outfit_style", "")) == "blazer":
		sleeve_mat = OB.make_mat(spec["accent"], 0.62)
	var prop_str := str(spec.get("prop", "none"))
	var left_arm := _build_arm(body_pivot, Vector3(-0.24, 1.28, 0.0), sleeve_mat, skin_mat, style == "chintu", false, style == "mona" or prop_str == "clipboard")
	var right_arm := _build_arm(body_pivot, Vector3(0.24, 1.28, 0.0), sleeve_mat, skin_mat, false, style == "chacha" or prop_str == "register", false)

	# Head & Expressive Face
	var face := _build_head(body_pivot, spec, skin_mat, hair_mat)

	# Subtle 3D name badge above character
	var name_lbl := Label3D.new()
	name_lbl.text = spec["label"]
	name_lbl.font = ui_font
	name_lbl.font_size = 28
	name_lbl.pixel_size = 0.0036
	name_lbl.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	name_lbl.modulate = Color(0.98, 0.98, 0.98)
	name_lbl.outline_modulate = Color(0.08, 0.08, 0.10)
	name_lbl.outline_size = 8
	name_lbl.position = Vector3(0.0, 2.02, 0.0)
	body_pivot.add_child(name_lbl)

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
		"left_brow": face["left_brow"],
		"right_brow": face["right_brow"],
		"mouth": face["mouth"],
		"name_lbl": name_lbl,
		"base_pos": spec["pos"],
		"base_yaw": float(spec["yaw"]),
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
) -> Node3D:
	var pivot := Node3D.new()
	pivot.position = hip_pos
	parent.add_child(pivot)
	_add_capsule(pivot, Vector3(0.0, -0.36, 0.0), leg_r, 0.74, pants_mat)
	OB.add_box(pivot, Vector3(0.0, -0.725, 0.045), Vector3(0.13, 0.09, 0.23), shoe_mat)
	return pivot


static func _build_arm(
		parent: Node3D,
		shoulder_pos: Vector3,
		sleeve_mat: Material,
		skin_mat: Material,
		with_watch: bool,
		with_register: bool,
		with_clipboard: bool = false
) -> Node3D:
	var pivot := Node3D.new()
	pivot.position = shoulder_pos
	parent.add_child(pivot)

	_add_capsule(pivot, Vector3(0.0, -0.11, 0.0), 0.055, 0.22, sleeve_mat)
	_add_capsule(pivot, Vector3(0.0, -0.30, 0.0), 0.045, 0.24, skin_mat)
	OB.add_sphere(pivot, Vector3(0.0, -0.44, 0.0), 0.048, skin_mat)

	if with_watch:
		OB.add_cylinder(pivot, Vector3(0.0, -0.38, 0.0), 0.050, 0.050, 0.035, OB.make_mat(Color(0.82, 0.84, 0.88), 0.2, 0.85))
	if with_register:
		var reg_mat := OB.make_mat(Color(0.76, 0.14, 0.14), 0.65)
		OB.add_box(pivot, Vector3(0.0, -0.44, 0.12), Vector3(0.06, 0.24, 0.18), reg_mat)
	if with_clipboard:
		var board_mat := OB.make_mat(Color(0.14, 0.16, 0.22), 0.45)
		var paper_mat := OB.make_mat(Color(0.98, 0.98, 0.96), 0.75)
		OB.add_box(pivot, Vector3(0.0, -0.42, 0.13), Vector3(0.03, 0.24, 0.18), board_mat)
		OB.add_box(pivot, Vector3(0.018, -0.42, 0.13), Vector3(0.008, 0.20, 0.14), paper_mat)
	return pivot


static func _build_head(
		parent: Node3D,
		spec: Dictionary,
		skin_mat: Material,
		hair_mat: Material
) -> Dictionary:
	var head_pivot := Node3D.new()
	head_pivot.position = Vector3(0.0, 1.43, 0.0)
	parent.add_child(head_pivot)

	var style: String = spec["style"]
	OB.add_sphere(head_pivot, Vector3(0.0, 0.17, 0.0), 0.178, skin_mat, Vector3(0.98, 1.06, 0.96))
	OB.add_sphere(head_pivot, Vector3(-0.17, 0.16, 0.0), 0.036, skin_mat)
	OB.add_sphere(head_pivot, Vector3(0.17, 0.16, 0.0), 0.036, skin_mat)

	# Eyes, pupils, expressive eyelids & eyebrows
	var sclera := OB.make_mat(Color(0.99, 0.99, 0.99), 0.18)
	var pupil := OB.make_mat(Color(0.08, 0.06, 0.05), 0.12)

	var left_eye_x := -0.064
	var right_eye_x := 0.064
	for ex in [left_eye_x, right_eye_x]:
		OB.add_sphere(head_pivot, Vector3(ex, 0.195, 0.142), 0.032, sclera)
		OB.add_sphere(head_pivot, Vector3(ex, 0.195, 0.165), 0.017, pupil)

	# Upper eyelids for blinking & tired/angry expressions
	var left_lid := OB.add_box(head_pivot, Vector3(left_eye_x, 0.222, 0.158), Vector3(0.068, 0.036, 0.034), skin_mat)
	var right_lid := OB.add_box(head_pivot, Vector3(right_eye_x, 0.222, 0.158), Vector3(0.068, 0.036, 0.034), skin_mat)

	var left_brow := OB.add_box(head_pivot, Vector3(left_eye_x, 0.248, 0.156), Vector3(0.058, 0.016, 0.018), hair_mat)
	var right_brow := OB.add_box(head_pivot, Vector3(right_eye_x, 0.248, 0.156), Vector3(0.058, 0.016, 0.018), hair_mat)

	# Nose & Animated Talking Mouth
	OB.add_sphere(head_pivot, Vector3(0.0, 0.155, 0.176), 0.022, skin_mat)
	var mouth_mat := OB.make_mat(Color(0.24, 0.07, 0.08), 0.45)
	var mouth := OB.add_sphere(head_pivot, Vector3(0.0, 0.095, 0.164), 0.026, mouth_mat, Vector3(1.35, 0.28, 0.45))

	# Style-specific hair & accessories
	if style == "malik":
		OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.02), 0.168, hair_mat, Vector3(1.02, 0.62, 1.04))
		OB.add_box(head_pivot, Vector3(0.0, 0.345, 0.04), Vector3(0.24, 0.06, 0.18), hair_mat)
		var rim_mat := OB.make_mat(Color(0.14, 0.10, 0.09), 0.3, 0.4)
		for ex in [left_eye_x, right_eye_x]:
			OB.add_cylinder(head_pivot, Vector3(ex, 0.195, 0.176), 0.042, 0.042, 0.010, rim_mat, Vector3(90.0, 0.0, 0.0))
			var lens_mat := OB.make_mat(Color(0.86, 0.94, 0.98), 0.1, 0.1, 0.30)
			OB.add_cylinder(head_pivot, Vector3(ex, 0.195, 0.177), 0.034, 0.034, 0.012, lens_mat, Vector3(90.0, 0.0, 0.0))
		OB.add_box(head_pivot, Vector3(0.0, 0.20, 0.178), Vector3(0.034, 0.010, 0.012), rim_mat)
	elif style == "chintu":
		OB.add_sphere(head_pivot, Vector3(0.0, 0.305, -0.015), 0.180, hair_mat, Vector3(1.05, 0.68, 1.06))
		OB.add_sphere(head_pivot, Vector3(-0.07, 0.34, 0.05), 0.082, hair_mat)
		OB.add_sphere(head_pivot, Vector3(0.06, 0.35, 0.04), 0.086, hair_mat)
	elif style == "tanvi":
		OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.025), 0.192, hair_mat, Vector3(1.12, 0.72, 1.08))
		OB.add_sphere(head_pivot, Vector3(-0.155, 0.14, -0.04), 0.102, hair_mat, Vector3(0.75, 1.55, 0.95))
		OB.add_sphere(head_pivot, Vector3(0.155, 0.14, -0.04), 0.102, hair_mat, Vector3(0.75, 1.55, 0.95))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.13, -0.14), 0.155, hair_mat, Vector3(1.15, 1.45, 0.68))
	elif style == "chacha":
		OB.add_sphere(head_pivot, Vector3(-0.14, 0.21, -0.03), 0.068, hair_mat, Vector3(0.65, 1.1, 1.0))
		OB.add_sphere(head_pivot, Vector3(0.14, 0.21, -0.03), 0.068, hair_mat, Vector3(0.65, 1.1, 1.0))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.19, -0.13), 0.135, hair_mat, Vector3(1.05, 0.75, 0.6))
		OB.add_box(head_pivot, Vector3(0.0, 0.125, 0.172), Vector3(0.088, 0.024, 0.024), hair_mat)
	elif style == "mona":
		# Sleek office hair + top secretary bun + rectangular glasses + headset mic
		OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.015), 0.184, hair_mat, Vector3(1.06, 0.68, 1.05))
		OB.add_sphere(head_pivot, Vector3(0.0, 0.355, -0.115), 0.092, hair_mat)
		OB.add_sphere(head_pivot, Vector3(0.0, 0.16, -0.135), 0.145, hair_mat, Vector3(1.05, 0.95, 0.65))
		var glass_mat := OB.make_mat(Color(0.22, 0.12, 0.18), 0.3, 0.4)
		for ex in [left_eye_x, right_eye_x]:
			OB.add_box(head_pivot, Vector3(ex, 0.195, 0.176), Vector3(0.072, 0.044, 0.010), glass_mat)
			OB.add_box(head_pivot, Vector3(ex, 0.195, 0.177), Vector3(0.056, 0.030, 0.012), OB.make_mat(Color(0.92, 0.96, 1.0), 0.1, 0.1, 0.28))
		OB.add_box(head_pivot, Vector3(0.0, 0.20, 0.178), Vector3(0.032, 0.008, 0.010), glass_mat)
		# Bluetooth secretary earpiece
		OB.add_box(head_pivot, Vector3(0.185, 0.155, 0.035), Vector3(0.022, 0.030, 0.065), OB.make_mat(Color(0.10, 0.10, 0.12), 0.3, 0.6))
	elif style == "dynamic":
		var h_style := str(spec.get("hair_style", "short"))
		if h_style == "spiky":
			OB.add_sphere(head_pivot, Vector3(0.0, 0.305, -0.015), 0.180, hair_mat, Vector3(1.05, 0.68, 1.06))
			OB.add_sphere(head_pivot, Vector3(-0.07, 0.34, 0.05), 0.082, hair_mat)
			OB.add_sphere(head_pivot, Vector3(0.06, 0.35, 0.04), 0.086, hair_mat)
		elif h_style == "long":
			OB.add_sphere(head_pivot, Vector3(0.0, 0.295, -0.025), 0.192, hair_mat, Vector3(1.12, 0.72, 1.08))
			OB.add_sphere(head_pivot, Vector3(-0.155, 0.14, -0.04), 0.102, hair_mat, Vector3(0.75, 1.55, 0.95))
			OB.add_sphere(head_pivot, Vector3(0.155, 0.14, -0.04), 0.102, hair_mat, Vector3(0.75, 1.55, 0.95))
			OB.add_sphere(head_pivot, Vector3(0.0, 0.13, -0.14), 0.155, hair_mat, Vector3(1.15, 1.45, 0.68))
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
			var glass_mat := OB.make_mat(Color(0.14, 0.14, 0.18), 0.3, 0.4)
			for ex in [left_eye_x, right_eye_x]:
				OB.add_box(head_pivot, Vector3(ex, 0.195, 0.176), Vector3(0.072, 0.044, 0.010), glass_mat)
				OB.add_box(head_pivot, Vector3(ex, 0.195, 0.177), Vector3(0.056, 0.030, 0.012), OB.make_mat(Color(0.90, 0.96, 1.0), 0.1, 0.1, 0.28))
			OB.add_box(head_pivot, Vector3(0.0, 0.20, 0.178), Vector3(0.032, 0.008, 0.010), glass_mat)

		if bool(spec.get("mustache", false)):
			OB.add_box(head_pivot, Vector3(0.0, 0.125, 0.172), Vector3(0.088, 0.024, 0.024), hair_mat)

	return {
		"head_pivot": head_pivot,
		"left_lid": left_lid,
		"right_lid": right_lid,
		"left_brow": left_brow,
		"right_brow": right_brow,
		"mouth": mouth,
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
		is_seated: bool = false
) -> void:
	var body_pivot: Node3D = c["body_pivot"]
	var head_pivot: Node3D = c["head_pivot"]
	var left_arm: Node3D = c["left_arm"]
	var right_arm: Node3D = c["right_arm"]
	var left_leg: Node3D = c["left_leg"]
	var right_leg: Node3D = c["right_leg"]
	var left_lid: MeshInstance3D = c["left_lid"]
	var right_lid: MeshInstance3D = c["right_lid"]
	var left_brow: MeshInstance3D = c["left_brow"]
	var right_brow: MeshInstance3D = c["right_brow"]
	var mouth: MeshInstance3D = c["mouth"]

	var cid: String = c.get("id", "")
	var is_malik := (cid == "malik")

	# Keep head size consistent across all characters for uniform focus
	head_pivot.scale = head_pivot.scale.lerp(Vector3.ONE, clampf(delta * 10.0, 0.0, 1.0))

	if (action == "spin" or action == "hype") and not is_malik:
		body_pivot.rotation_degrees.y = sin(elapsed * 2.5 + phase) * 8.0
	else:
		body_pivot.rotation_degrees.y = lerpf(body_pivot.rotation_degrees.y, 0.0, clampf(delta * 6.0, 0.0, 1.0))

	var target_lean_x := -10.0 if action == "sigma_lean" else 0.0
	body_pivot.rotation_degrees.x = lerpf(body_pivot.rotation_degrees.x, target_lean_x, clampf(delta * 6.0, 0.0, 1.0))

	# Body bob & limbs
	var blend := clampf(delta * 5.0, 0.0, 1.0)
	if is_walking:
		var walk_swing := sin(elapsed * 7.0) * 24.0
		left_leg.rotation_degrees.x = walk_swing
		right_leg.rotation_degrees.x = -walk_swing
		left_arm.rotation_degrees.x = -walk_swing * 0.75
		right_arm.rotation_degrees.x = walk_swing * 0.75
		body_pivot.position.y = (0.5 + 0.5 * sin(elapsed * 7.0)) * 0.03
	elif action == "panic" and not is_malik:
		var panic_wave := sin(elapsed * 7.5 + phase)
		left_leg.rotation_degrees.x = panic_wave * 10.0
		right_leg.rotation_degrees.x = -panic_wave * 10.0
		left_arm.rotation_degrees.x = panic_wave * 24.0 - 35.0
		right_arm.rotation_degrees.x = -panic_wave * 24.0 - 35.0
		left_arm.rotation_degrees.z = -24.0
		right_arm.rotation_degrees.z = 24.0
		head_pivot.rotation_degrees.y = sin(elapsed * 8.0) * 8.0
		head_pivot.rotation_degrees.x = cos(elapsed * 6.0) * 4.5
		body_pivot.position.y = (0.5 + 0.5 * sin(elapsed * 6.0 + phase)) * 0.025
	elif action == "float" and not is_malik:
		left_leg.rotation_degrees.x = lerpf(left_leg.rotation_degrees.x, 8.0, blend)
		right_leg.rotation_degrees.x = lerpf(right_leg.rotation_degrees.x, -8.0, blend)
		body_pivot.position.y = 0.26 + sin(elapsed * 3.0 + phase) * 0.05
		left_arm.rotation_degrees.z = -46.0
		right_arm.rotation_degrees.z = 46.0
		left_arm.rotation_degrees.x = -12.0
		right_arm.rotation_degrees.x = -12.0
		head_pivot.rotation_degrees.y = sin(elapsed * 1.8) * 6.0
	else:
		var target_leg_x := -86.0 if is_seated else 0.0
		var seat_y := -0.28 if is_seated else 0.0
		left_leg.rotation_degrees.x = lerpf(left_leg.rotation_degrees.x, target_leg_x, blend)
		right_leg.rotation_degrees.x = lerpf(right_leg.rotation_degrees.x, target_leg_x, blend)
		if is_speaking and is_malik:
			# Extra calm/low-shake speaking animation for Malik Ji
			body_pivot.position.y = seat_y + (0.5 + 0.5 * sin(elapsed * 1.5 + phase)) * 0.002
			head_pivot.rotation_degrees.x = lerpf(head_pivot.rotation_degrees.x, sin(elapsed * 1.6 + phase) * 1.0, blend)
			head_pivot.rotation_degrees.y = lerpf(head_pivot.rotation_degrees.y, sin(elapsed * 1.0 + phase) * 1.0, blend)
			left_arm.rotation_degrees.x = lerpf(left_arm.rotation_degrees.x, sin(elapsed * 1.8 + phase) * 3.0 - 10.0, blend)
			right_arm.rotation_degrees.x = lerpf(right_arm.rotation_degrees.x, -sin(elapsed * 1.8 + phase) * 3.0 - 10.0, blend)
			left_arm.rotation_degrees.z = lerpf(left_arm.rotation_degrees.z, -9.0, blend)
			right_arm.rotation_degrees.z = lerpf(right_arm.rotation_degrees.z, 9.0, blend)
		elif is_speaking:
			body_pivot.position.y = seat_y + (0.5 + 0.5 * sin(elapsed * 1.8 + phase)) * 0.008
			head_pivot.rotation_degrees.x = lerpf(head_pivot.rotation_degrees.x, sin(elapsed * 2.0 + phase) * 3.0, blend)
			head_pivot.rotation_degrees.y = lerpf(head_pivot.rotation_degrees.y, sin(elapsed * 1.2 + phase) * 4.0, blend)
			left_arm.rotation_degrees.x = lerpf(left_arm.rotation_degrees.x, sin(elapsed * 2.2 + phase) * 6.0 - 12.0, blend)
			right_arm.rotation_degrees.x = lerpf(right_arm.rotation_degrees.x, -sin(elapsed * 2.2 + phase) * 6.0 - 12.0, blend)
			left_arm.rotation_degrees.z = lerpf(left_arm.rotation_degrees.z, -10.0, blend)
			right_arm.rotation_degrees.z = lerpf(right_arm.rotation_degrees.z, 10.0, blend)
		else:
			body_pivot.position.y = seat_y + (0.5 + 0.5 * sin(elapsed * 1.8 + phase)) * 0.004
			head_pivot.rotation_degrees.x = lerpf(head_pivot.rotation_degrees.x, 0.0, blend)
			head_pivot.rotation_degrees.y = lerpf(head_pivot.rotation_degrees.y, 0.0, blend)
			left_arm.rotation_degrees.x = lerpf(left_arm.rotation_degrees.x, 0.0, blend)
			right_arm.rotation_degrees.x = lerpf(right_arm.rotation_degrees.x, 0.0, blend)
			left_arm.rotation_degrees.z = lerpf(left_arm.rotation_degrees.z, -8.0, blend)
			right_arm.rotation_degrees.z = lerpf(right_arm.rotation_degrees.z, 8.0, blend)

	# Talking mouth animation
	if is_speaking:
		var open_amt := 0.40 + (0.5 + 0.5 * sin(elapsed * 10.0 + phase)) * 1.25
		mouth.scale = Vector3(1.35, open_amt, 0.45)
	else:
		mouth.scale = Vector3(1.35, 0.25 if expression != "shocked" else 1.25, 0.45)

	# Eyelid blinking & expressions
	var blink_cycle := fmod(elapsed + phase * 1.7, 3.4)
	var is_blinking := blink_cycle > 3.26
	var lid_y := 0.222
	var lid_scale_y := 0.65
	var brow_tilt := 0.0
	var brow_y := 0.248

	match expression:
		"angry":
			lid_y = 0.214
			lid_scale_y = 1.05
			brow_tilt = 15.0
			brow_y = 0.242
		"tired":
			lid_y = 0.208
			lid_scale_y = 1.35
			brow_tilt = -6.0
			brow_y = 0.244
		"shocked":
			lid_y = 0.232
			lid_scale_y = 0.35
			brow_tilt = -8.0
			brow_y = 0.264
		"smug":
			lid_y = 0.210
			lid_scale_y = 1.20
			brow_tilt = 9.0
			brow_y = 0.252

	if is_blinking:
		lid_y = 0.196
		lid_scale_y = 2.1

	left_lid.position.y = lid_y
	right_lid.position.y = lid_y
	left_lid.scale.y = lid_scale_y
	right_lid.scale.y = lid_scale_y
	left_brow.position.y = brow_y
	right_brow.position.y = brow_y
	left_brow.rotation_degrees.z = -brow_tilt
	right_brow.rotation_degrees.z = brow_tilt
