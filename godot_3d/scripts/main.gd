extends Node3D

const OfficeBuilder = preload("res://scripts/office_builder.gd")
const CharacterBuilder = preload("res://scripts/character_builder.gd")


class SpeedLinesOverlay extends Control:
	var phase: float = 0.0

	func _draw() -> void:
		var sz := size
		if sz.x <= 1.0 or sz.y <= 1.0:
			return
		var center := Vector2(sz.x * 0.5, sz.y * 0.46)
		var outer_r := sz.length() * 0.65
		var count := 38
		for i in range(count):
			var ang := (TAU * float(i) / float(count)) + sin(phase * 1.7 + float(i) * 1.3) * 0.045
			var inner_r := lerpf(sz.x * 0.34, sz.x * 0.54, 0.5 + 0.5 * sin(float(i) * 2.9 + phase * 3.5))
			var dir := Vector2(cos(ang), sin(ang))
			var p1 := center + dir * inner_r
			var p2 := center + dir * outer_r
			var w := lerpf(3.6, 10.0, 0.5 + 0.5 * cos(float(i) * 1.7 + phase * 4.0))
			draw_line(p1, p2, Color(1.0, 1.0, 1.0, 0.72), w, true)


var ui_font: Font
var camera: Camera3D
var audio_player: AudioStreamPlayer
var sfx_player: AudioStreamPlayer
var bgm_player: AudioStreamPlayer
var fans: Array[Node3D] = []
var cast: Dictionary = {}
var bg_cast: Dictionary = {}
var office_root: Node3D
var meeting_root: Node3D
var meeting_board_lbl: Label3D
var notice_lbl: Label3D
var lighting_refs: Dictionary = {}
var insert_laptop_refs: Dictionary = {}
var default_location: String = "office"

# UI elements
var hud_layer: CanvasLayer
var speed_lines_overlay: SpeedLinesOverlay
var flash_rect: ColorRect
var time_card_box: VBoxContainer
var time_card_top_lbl: Label
var time_card_sub_panel: PanelContainer
var time_card_sub_lbl: Label
var stamp_panel: PanelContainer
var stamp_lbl: Label
var speaker_badge: PanelContainer
var speaker_lbl: Label
var title_lbl: Label
var subtitle_rtl: RichTextLabel
var status_lbl: Label

# Playback & Camera state
var shots: Array[Dictionary] = []
var shot_index: int = 0
var shot_time: float = 0.0
var shot_duration: float = 3.0
var total_time: float = 0.0
var paused: bool = false
var free_cam: bool = false
var auto_quit: bool = false
var cover_mode: bool = false
var cur_shot_poses: Dictionary = {}
var cur_shot_vfx: Dictionary = {}
var cur_shot_look: Dictionary = {}
var cur_shot_walks: Array = []
var cur_mouth_env: Array = []

# Free camera controls
var free_target := Vector3(0.0, 1.1, -0.5)
var free_yaw := 0.0
var free_pitch := -14.0
var free_dist := 6.2
var dragging := false


func _ready() -> void:
	ui_font = _create_font()
	var office_refs := OfficeBuilder.build_office(self, ui_font)
	var raw_fans = office_refs.get("fans", [])
	for f in raw_fans:
		fans.append(f)
	office_root = office_refs.get("office_root")
	meeting_root = office_refs.get("meeting_root")
	meeting_board_lbl = office_refs.get("meeting_board_lbl")
	notice_lbl = office_refs.get("notice_lbl")
	lighting_refs = office_refs.get("lighting", {})
	insert_laptop_refs = office_refs.get("insert_laptop", {})

	var extra_chars := _read_extra_characters("res://assets/episode.json")
	cast = CharacterBuilder.build_cast(self, ui_font, extra_chars)
	if office_root:
		bg_cast = CharacterBuilder.build_background_crew(office_root, extra_chars)

	camera = Camera3D.new()
	camera.name = "DirectorCamera"
	camera.fov = 50.0
	camera.current = true
	add_child(camera)

	audio_player = AudioStreamPlayer.new()
	add_child(audio_player)

	sfx_player = AudioStreamPlayer.new()
	sfx_player.volume_db = -4.0
	add_child(sfx_player)

	bgm_player = AudioStreamPlayer.new()
	bgm_player.volume_db = -20.0
	add_child(bgm_player)

	var cmd_args := OS.get_cmdline_user_args()
	if "--auto-quit" in cmd_args:
		auto_quit = true

	var cover_out_path := ""
	var cover_shot_override := -1
	for idx in range(cmd_args.size()):
		var arg := str(cmd_args[idx])
		if arg.begins_with("--cover-out="):
			cover_out_path = arg.substr("--cover-out=".length()).strip_edges()
		elif arg == "--cover-out" and idx + 1 < cmd_args.size():
			cover_out_path = str(cmd_args[idx + 1]).strip_edges()
		elif arg.begins_with("--cover-shot="):
			cover_shot_override = int(arg.substr("--cover-shot=".length()))
		elif arg == "--cover-shot" and idx + 1 < cmd_args.size():
			cover_shot_override = int(cmd_args[idx + 1])

	_build_shorts_hud()
	var ep_data := _load_episode_from_json("res://assets/episode.json")
	if ep_data.is_empty():
		_init_episode_shots()

	if not cover_out_path.is_empty():
		cover_mode = true
		if hud_layer:
			hud_layer.visible = false
		var target_shot_1based := cover_shot_override if cover_shot_override > 0 else int(ep_data.get("cover_shot_index", 2))
		var cov_idx := clampi(target_shot_1based - 1, 0, maxi(shots.size() - 1, 0))
		_prepare_cover_shot(cov_idx)
		_start_shot(cov_idx)
		audio_player.stop()
		sfx_player.stop()
		bgm_player.stop()
		paused = true
		shot_time = shot_duration * 0.45
		call_deferred("_capture_cover_and_quit", cover_out_path)
		return

	if not ep_data.is_empty():
		_start_bgm(str(ep_data.get("bgm_mood", "quirky")))
	_start_shot(0)


func _prepare_cover_shot(idx: int) -> void:
	if idx < 0 or idx >= shots.size():
		return
	var s: Dictionary = shots[idx]
	var sp := str(s.get("speaker", "")).strip_edges().to_lower()
	if sp == "narrator" or not cast.has(sp):
		for candidate_id in cast.keys():
			sp = str(candidate_id)
			break
	if not cast.has(sp):
		return

	var loc := str(s.get("location", default_location))
	var in_meeting := (loc == "meeting_room")
	var c: Dictionary = cast[sp]
	var char_pos: Vector3 = c["meeting_pos"] if in_meeting else c["base_pos"]
	var char_yaw := float(c["meeting_yaw"]) if in_meeting else float(c["base_yaw"])
	var seated := bool(c.get("meeting_seated", true)) if in_meeting else bool(c.get("office_seated", true))
	var placements: Dictionary = s.get("placements", {})
	if placements.has(sp) and placements[sp] is Dictionary:
		var pl: Dictionary = placements[sp]
		if pl.has("pos"):
			char_pos = _vec3_from_arr(pl["pos"], char_pos)
		if pl.has("yaw"):
			char_yaw = float(pl["yaw"])
		if pl.has("seated"):
			seated = bool(pl["seated"])

	var seat_drop := 0.28 if seated else 0.0
	var rad := deg_to_rad(char_yaw + 16.0)
	var dist := 2.08
	var cam_p := Vector3(char_pos.x + sin(rad) * dist, 1.28 - seat_drop, char_pos.z + cos(rad) * dist)
	var look_p := Vector3(char_pos.x, 1.04 - seat_drop, char_pos.z)

	s["cam_from"] = cam_p
	s["cam_to"] = cam_p
	s["look_from"] = look_p
	s["look_to"] = look_p
	s["fov_from"] = 46.0
	s["fov_to"] = 46.0
	s["fov_punch"] = 0.0
	s["track_char"] = ""
	s["walks"] = []
	s["shake"] = 0.0
	s["tilt"] = 0.0
	s["flash"] = false
	s["black_card"] = ""
	s["stamp"] = ""
	s["speed_lines"] = false
	s["actions"] = {}
	var lt: Dictionary = s.get("look_targets", {})
	lt[sp] = "camera"
	s["look_targets"] = lt
	shots[idx] = s


func _capture_cover_and_quit(out_path: String) -> void:
	for _i in range(10):
		await get_tree().process_frame
	var img := get_viewport().get_texture().get_image()
	if img != null:
		var err := img.save_png(out_path)
		if err != OK:
			push_error("Failed to save cover image to %s (err=%d)" % [out_path, err])
	get_tree().quit()


func _vec3_from_arr(arr: Variant, fallback: Vector3) -> Vector3:
	if arr is Array and arr.size() >= 3:
		return Vector3(float(arr[0]), float(arr[1]), float(arr[2]))
	return fallback


func _color_from_arr(arr: Variant, fallback: Color) -> Color:
	if arr is Array and arr.size() >= 3:
		return Color(float(arr[0]), float(arr[1]), float(arr[2]))
	return fallback


func _read_extra_characters(path: String) -> Array:
	if not FileAccess.file_exists(path):
		return []
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if parsed is Dictionary:
		var chars: Variant = (parsed as Dictionary).get("characters", [])
		if chars is Array:
			return chars
	return []


func _load_episode_from_json(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var raw_text := FileAccess.get_file_as_string(path)
	var parsed: Variant = JSON.parse_string(raw_text)
	if not (parsed is Dictionary):
		return {}
	var data := parsed as Dictionary
	default_location = str(data.get("location", "office"))
	if meeting_board_lbl and data.has("meeting_board"):
		meeting_board_lbl.text = str(data["meeting_board"])
	if notice_lbl and data.has("notice_board"):
		notice_lbl.text = str(data["notice_board"])
	if not insert_laptop_refs.is_empty() and data.has("laptop_chat") and data["laptop_chat"] is Dictionary:
		var lc: Dictionary = data["laptop_chat"]
		OfficeBuilder.update_insert_laptop_chat(
			insert_laptop_refs,
			str(lc.get("header", "Malik Ji Squad (32)")),
			lc.get("messages", [])
		)

	var raw_shots: Variant = data.get("shots", [])
	if not (raw_shots is Array) or raw_shots.is_empty():
		return {}

	if title_lbl:
		var screen_title := str(data.get("screen_title", "")).strip_edges()
		if not screen_title.is_empty():
			title_lbl.text = screen_title
		elif data.has("title"):
			title_lbl.text = str(data["title"])

	shots.clear()
	for item in raw_shots:
		if not (item is Dictionary):
			continue
		var s := item as Dictionary
		var shot_dict := {
			"speaker": str(s.get("speaker", "narrator")),
			"speaker_name": str(s.get("speaker_name", "NARRATOR")),
			"location": str(s.get("location", default_location)),
			"color": _color_from_arr(s.get("color"), Color.WHITE),
			"text": str(s.get("text", "")),
			"subtitle_phrases": s.get("subtitle_phrases", []) if s.get("subtitle_phrases") is Array else [],
			"duration": float(s.get("duration", 2.8)),
			"cam_from": _vec3_from_arr(s.get("cam_from"), Vector3(0.0, 2.2, 4.0)),
			"cam_to": _vec3_from_arr(s.get("cam_to"), Vector3(0.0, 2.2, 4.0)),
			"look_from": _vec3_from_arr(s.get("look_from"), Vector3(0.0, 1.2, -1.5)),
			"look_to": _vec3_from_arr(s.get("look_to"), Vector3(0.0, 1.2, -1.5)),
			"fov_from": float(s.get("fov_from", 48.0)),
			"fov_to": float(s.get("fov_to", 48.0)),
			"fov_punch": float(s.get("fov_punch", 0.0)),
			"speed_lines": bool(s.get("speed_lines", false)),
			"lights_dim": bool(s.get("lights_dim", false)),
			"stamp": str(s.get("stamp", "")),
			"stamp_color": _color_from_arr(s.get("stamp_color"), Color(1.0, 0.92, 0.58)),
			"black_card": str(s.get("black_card", "")),
			"expr": s.get("expr", {}) if s.get("expr") is Dictionary else {},
			"actions": s.get("actions", {}) if s.get("actions") is Dictionary else {},
			"poses": s.get("poses", {}) if s.get("poses") is Dictionary else {},
			"vfx": s.get("vfx", {}) if s.get("vfx") is Dictionary else {},
			"placements": s.get("placements", {}) if s.get("placements") is Dictionary else {},
			"look_targets": s.get("look_targets", {}) if s.get("look_targets") is Dictionary else {},
			"mouth_env": s.get("mouth_env", []) if s.get("mouth_env") is Array else [],
			"track_char": str(s.get("track_char", "")),
			"track_offset": _vec3_from_arr(s.get("track_offset"), Vector3.ZERO),
			"track_look_y": float(s.get("track_look_y", 1.38)),
			"shake": float(s.get("shake", 0.0)),
			"tilt": float(s.get("tilt", 0.0)),
			"flash": bool(s.get("flash", false)),
			"laptop_chat": s.get("laptop_chat", {}) if s.get("laptop_chat") is Dictionary else {},
		}
		var parsed_walks: Array = []
		if s.has("walks") and s["walks"] is Array:
			for rw in s["walks"]:
				if rw is Dictionary:
					var wd := rw as Dictionary
					parsed_walks.append({
						"char": str(wd.get("char", "")),
						"from": _vec3_from_arr(wd.get("from"), Vector3.ZERO),
						"to": _vec3_from_arr(wd.get("to"), Vector3.ZERO),
						"speed": float(wd.get("speed", 1.0)),
						"face_cam": bool(wd.get("face_cam", false)),
					})
		elif s.has("walk") and s["walk"] is Dictionary:
			var w: Dictionary = s["walk"]
			parsed_walks.append({
				"char": str(w.get("char", "")),
				"from": _vec3_from_arr(w.get("from"), Vector3.ZERO),
				"to": _vec3_from_arr(w.get("to"), Vector3.ZERO),
				"speed": float(w.get("speed", 1.0)),
				"face_cam": bool(w.get("face_cam", false)),
			})
		shot_dict["walks"] = parsed_walks
		shots.append(shot_dict)

	if shots.is_empty():
		return {}
	return data


const UNIFORM_FONT_PATH := "res://assets/fonts/Poppins-Bold.ttf"


func _create_font() -> Font:
	var emoji_fallback := SystemFont.new()
	emoji_fallback.font_names = PackedStringArray([
		"Noto Color Emoji",
		"Segoe UI Emoji",
		"Apple Color Emoji",
		"Noto Sans Devanagari",
		"Lohit Devanagari",
		"Nirmala UI",
	])
	if FileAccess.file_exists(UNIFORM_FONT_PATH):
		var font_bytes := FileAccess.get_file_as_bytes(UNIFORM_FONT_PATH)
		if not font_bytes.is_empty():
			var f := FontFile.new()
			f.data = font_bytes
			f.fallbacks = [emoji_fallback]
			return f
		var abs_font := ProjectSettings.globalize_path(UNIFORM_FONT_PATH)
		var f2 := FontFile.new()
		if f2.load_dynamic_font(abs_font) == OK:
			f2.fallbacks = [emoji_fallback]
			return f2
	var sys := SystemFont.new()
	sys.font_names = PackedStringArray([
		"Poppins",
		"Noto Sans",
		"Segoe UI",
		"Arial",
		"Noto Color Emoji",
		"Segoe UI Emoji",
		"DejaVu Sans",
	])
	return sys


func _init_episode_shots() -> void:
	shots = [
		{
			"speaker": "narrator",
			"speaker_name": "NARRATOR",
			"color": Color(0.95, 0.95, 0.98),
			"text": "Har company mein rules hote hain... Malik Ji ki company mein sirf chaos hota hai!",
			"duration": 3.4,
			"cam_from": Vector3(-2.6, 2.25, 3.8),
			"cam_to": Vector3(2.0, 2.15, 3.5),
			"look_from": Vector3(-0.5, 1.15, -1.6),
			"look_to": Vector3(0.4, 1.15, -1.4),
			"expr": {"shruti": "tired"},
			"poses": {"bunty": "typing", "shruti": "typing"},
		},
	]


func _build_shorts_hud() -> void:
	var layer := CanvasLayer.new()
	hud_layer = layer
	add_child(layer)

	# Radial Manga Speed Lines overlay (animated behind HUD pills)
	speed_lines_overlay = SpeedLinesOverlay.new()
	speed_lines_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	speed_lines_overlay.visible = false
	speed_lines_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(speed_lines_overlay)

	# Quick impact flash overlay
	flash_rect = ColorRect.new()
	flash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	flash_rect.color = Color(1.0, 1.0, 1.0, 0.0)
	flash_rect.visible = false
	flash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(flash_rect)

	# Top Shorts Header: Positioned well inside 1080x1920 safe zone (clear of top app buttons)
	var top_box := VBoxContainer.new()
	top_box.set_anchors_preset(Control.PRESET_TOP_WIDE)
	top_box.offset_top = 260
	top_box.offset_left = 72
	top_box.offset_right = -72
	top_box.add_theme_constant_override("separation", 12)
	top_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(top_box)

	var brand_pill := _make_pill_label("MALIK JI PRO MAX", Color(0.11, 0.12, 0.25, 0.92), Color(1.0, 0.88, 0.42), 26)
	top_box.add_child(brand_pill)

	title_lbl = Label.new()
	title_lbl.text = "1 tarikh ko salary ki jagah ye SMS aaya 😭"
	title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	title_lbl.add_theme_font_override("font", ui_font)
	title_lbl.add_theme_font_size_override("font_size", 44)
	title_lbl.add_theme_color_override("font_color", Color(1.0, 0.92, 0.28))
	title_lbl.add_theme_color_override("font_outline_color", Color(0.04, 0.04, 0.08))
	title_lbl.add_theme_constant_override("outline_size", 16)
	title_lbl.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.72))
	title_lbl.add_theme_constant_override("shadow_offset_x", 0)
	title_lbl.add_theme_constant_override("shadow_offset_y", 4)
	title_lbl.add_theme_constant_override("shadow_outline_size", 6)
	top_box.add_child(title_lbl)

	# Floating Time-Skip / Context Double-Pill over live 3D scene (replaces full-screen blackout)
	time_card_box = VBoxContainer.new()
	time_card_box.set_anchors_preset(Control.PRESET_CENTER)
	time_card_box.offset_top = -24
	time_card_box.offset_bottom = 188
	time_card_box.grow_horizontal = Control.GROW_DIRECTION_BOTH
	time_card_box.add_theme_constant_override("separation", 16)
	time_card_box.visible = false
	time_card_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(time_card_box)

	var tc_top_center := CenterContainer.new()
	time_card_box.add_child(tc_top_center)
	var tc_top_panel := PanelContainer.new()
	var tc_top_style := StyleBoxFlat.new()
	tc_top_style.bg_color = Color(0.97, 0.97, 0.98)
	tc_top_style.border_color = Color(0.18, 0.19, 0.25)
	tc_top_style.set_border_width_all(6)
	tc_top_style.set_corner_radius_all(32)
	tc_top_style.content_margin_left = 36
	tc_top_style.content_margin_right = 36
	tc_top_style.content_margin_top = 12
	tc_top_style.content_margin_bottom = 12
	tc_top_panel.add_theme_stylebox_override("panel", tc_top_style)
	tc_top_center.add_child(tc_top_panel)

	time_card_top_lbl = Label.new()
	time_card_top_lbl.add_theme_font_override("font", ui_font)
	time_card_top_lbl.add_theme_font_size_override("font_size", 38)
	time_card_top_lbl.modulate = Color(0.14, 0.15, 0.22)
	tc_top_panel.add_child(time_card_top_lbl)

	var tc_sub_center := CenterContainer.new()
	time_card_box.add_child(tc_sub_center)
	time_card_sub_panel = PanelContainer.new()
	var tc_sub_style := StyleBoxFlat.new()
	tc_sub_style.bg_color = Color(1.0, 0.91, 0.56)
	tc_sub_style.border_color = Color(0.24, 0.22, 0.28)
	tc_sub_style.set_border_width_all(6)
	tc_sub_style.set_corner_radius_all(28)
	tc_sub_style.content_margin_left = 40
	tc_sub_style.content_margin_right = 40
	tc_sub_style.content_margin_top = 16
	tc_sub_style.content_margin_bottom = 16
	time_card_sub_panel.add_theme_stylebox_override("panel", tc_sub_style)
	tc_sub_center.add_child(time_card_sub_panel)

	time_card_sub_lbl = Label.new()
	time_card_sub_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	time_card_sub_lbl.add_theme_font_override("font", ui_font)
	time_card_sub_lbl.add_theme_font_size_override("font_size", 36)
	time_card_sub_lbl.modulate = Color(0.14, 0.14, 0.20)
	time_card_sub_panel.add_child(time_card_sub_lbl)

	# Tilted Reaction Stamp Pill (placed cleanly above speaker pill, clear of faces & subtitle box)
	stamp_panel = PanelContainer.new()
	stamp_panel.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	stamp_panel.offset_top = -840
	stamp_panel.offset_bottom = -744
	stamp_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	var st_style := StyleBoxFlat.new()
	st_style.bg_color = Color(1.0, 0.93, 0.58)
	st_style.border_color = Color(0.14, 0.14, 0.20)
	st_style.set_border_width_all(6)
	st_style.set_corner_radius_all(28)
	st_style.content_margin_left = 38
	st_style.content_margin_right = 38
	st_style.content_margin_top = 12
	st_style.content_margin_bottom = 12
	stamp_panel.add_theme_stylebox_override("panel", st_style)
	stamp_panel.visible = false
	layer.add_child(stamp_panel)

	stamp_lbl = Label.new()
	stamp_lbl.add_theme_font_override("font", ui_font)
	stamp_lbl.add_theme_font_size_override("font_size", 38)
	stamp_lbl.modulate = Color(0.14, 0.12, 0.18)
	stamp_panel.add_child(stamp_lbl)

	# Bottom Karaoke Subtitle Area (high-contrast pill box clear of bottom & right Reels/Shorts buttons)
	var sub_box := VBoxContainer.new()
	sub_box.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	sub_box.offset_top = -720
	sub_box.offset_bottom = -470
	sub_box.offset_left = 72
	sub_box.offset_right = -144
	sub_box.add_theme_constant_override("separation", 12)
	sub_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(sub_box)

	var badge_center := CenterContainer.new()
	sub_box.add_child(badge_center)

	speaker_badge = PanelContainer.new()
	var sp_style := StyleBoxFlat.new()
	sp_style.bg_color = Color(0.95, 0.94, 0.90)
	sp_style.border_color = Color(0.12, 0.12, 0.16)
	sp_style.set_border_width_all(4)
	sp_style.set_corner_radius_all(26)
	sp_style.content_margin_left = 28
	sp_style.content_margin_right = 28
	sp_style.content_margin_top = 6
	sp_style.content_margin_bottom = 6
	speaker_badge.add_theme_stylebox_override("panel", sp_style)
	badge_center.add_child(speaker_badge)

	speaker_lbl = Label.new()
	speaker_lbl.add_theme_font_override("font", ui_font)
	speaker_lbl.add_theme_font_size_override("font_size", 26)
	speaker_lbl.modulate = Color(0.08, 0.08, 0.12)
	speaker_badge.add_child(speaker_lbl)

	var sub_pill := PanelContainer.new()
	var sub_style := StyleBoxFlat.new()
	sub_style.bg_color = Color(0.05, 0.06, 0.12, 0.82)
	sub_style.border_color = Color(0.24, 0.28, 0.42, 0.85)
	sub_style.set_border_width_all(4)
	sub_style.set_corner_radius_all(28)
	sub_style.content_margin_left = 28
	sub_style.content_margin_right = 28
	sub_style.content_margin_top = 16
	sub_style.content_margin_bottom = 16
	sub_pill.add_theme_stylebox_override("panel", sub_style)
	sub_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	sub_box.add_child(sub_pill)

	subtitle_rtl = RichTextLabel.new()
	subtitle_rtl.bbcode_enabled = true
	subtitle_rtl.fit_content = true
	subtitle_rtl.scroll_active = false
	subtitle_rtl.add_theme_font_override("normal_font", ui_font)
	subtitle_rtl.add_theme_font_override("bold_font", ui_font)
	subtitle_rtl.add_theme_font_size_override("normal_font_size", 46)
	subtitle_rtl.add_theme_font_size_override("bold_font_size", 46)
	subtitle_rtl.add_theme_color_override("default_color", Color.WHITE)
	subtitle_rtl.add_theme_color_override("font_outline_color", Color(0.03, 0.03, 0.06))
	subtitle_rtl.add_theme_constant_override("outline_size", 16)
	sub_pill.add_child(subtitle_rtl)

	# Tiny bottom control hint (hidden in Movie Maker)
	status_lbl = Label.new()
	status_lbl.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	status_lbl.offset_top = -56
	status_lbl.offset_bottom = -12
	status_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	status_lbl.add_theme_font_override("font", ui_font)
	status_lbl.add_theme_font_size_override("font_size", 24)
	status_lbl.modulate = Color(0.95, 0.95, 0.98, 0.72)
	status_lbl.text = "Space: Pause/Play | Left/Right: Shot | R: Replay | F: Free Camera"
	status_lbl.visible = not auto_quit
	layer.add_child(status_lbl)


func _make_pill_label(txt: String, bg: Color, fg: Color, fsize: int) -> CenterContainer:
	var cc := CenterContainer.new()
	var p := PanelContainer.new()
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.border_color = Color(0.08, 0.09, 0.16, 0.92)
	s.set_border_width_all(4)
	s.set_corner_radius_all(32)
	s.content_margin_left = 34
	s.content_margin_right = 34
	s.content_margin_top = 8
	s.content_margin_bottom = 8
	p.add_theme_stylebox_override("panel", s)
	var l := Label.new()
	l.text = txt
	l.add_theme_font_override("font", ui_font)
	l.add_theme_font_size_override("font_size", fsize)
	l.modulate = fg
	p.add_child(l)
	cc.add_child(p)
	return cc


func _start_bgm(mood: String) -> void:
	var candidates := [
		"res://assets/audio/bgm_%s.wav" % mood,
		"res://assets/audio/bgm_quirky.wav",
		"res://assets/audio/bgm.wav",
	]
	for path in candidates:
		if FileAccess.file_exists(path):
			var wav := _load_wav_stream(path)
			if wav != null:
				wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
				wav.loop_begin = 0
				if wav.data.size() >= 2:
					wav.loop_end = wav.data.size() / 2
				bgm_player.stream = wav
				bgm_player.play()
				return


func _start_shot(idx: int) -> void:
	shot_index = wrapi(idx, 0, shots.size())
	shot_time = 0.0
	var s: Dictionary = shots[shot_index]
	shot_duration = float(s.get("duration", 2.8))
	var loc: String = str(s.get("location", default_location))
	var in_meeting := (loc == "meeting_room")
	if office_root:
		office_root.visible = not in_meeting
	if meeting_root:
		meeting_root.visible = in_meeting

	OfficeBuilder.set_lighting_dim(lighting_refs, bool(s.get("lights_dim", false)))

	var lc: Dictionary = s.get("laptop_chat", {})
	if not lc.is_empty() and not insert_laptop_refs.is_empty():
		OfficeBuilder.update_insert_laptop_chat(
			insert_laptop_refs,
			str(lc.get("header", "Malik Ji Squad (32)")),
			lc.get("messages", [])
		)

	# Reset characters to office or meeting room defaults, then apply custom per-shot placements
	var placements: Dictionary = s.get("placements", {})
	for cid in cast.keys():
		var c: Dictionary = cast[cid]
		var r: Node3D = c["root"]
		var target_pos: Vector3 = c["meeting_pos"] if in_meeting else c["base_pos"]
		var target_yaw: float = float(c["meeting_yaw"]) if in_meeting else float(c["base_yaw"])
		var seated: bool = bool(c.get("meeting_seated", true)) if in_meeting else bool(c.get("office_seated", true))

		if placements.has(cid) and placements[cid] is Dictionary:
			var pl: Dictionary = placements[cid]
			if pl.has("pos"):
				target_pos = _vec3_from_arr(pl["pos"], target_pos)
			if pl.has("yaw"):
				target_yaw = float(pl["yaw"])
			if pl.has("seated"):
				seated = bool(pl["seated"])

		r.position = target_pos
		r.rotation_degrees = Vector3(0.0, target_yaw, 0.0)
		c["_shot_seated"] = seated

		var bp: Node3D = c["body_pivot"]
		bp.position = Vector3(0.0, -0.28, 0.0) if seated else Vector3.ZERO
		bp.rotation_degrees = Vector3.ZERO
		var hp: Node3D = c["head_pivot"]
		hp.scale = Vector3.ONE

	cur_shot_poses = s.get("poses", {})
	cur_shot_vfx = s.get("vfx", {})
	cur_shot_look = s.get("look_targets", {})
	cur_shot_walks = s.get("walks", [])
	cur_mouth_env = s.get("mouth_env", [])

	# Pre-orient walking characters along their travel vector unless face_cam is set
	for w in cur_shot_walks:
		if not (w is Dictionary):
			continue
		var wcid := str(w.get("char", ""))
		if cast.has(wcid):
			var c: Dictionary = cast[wcid]
			c["_shot_seated"] = false
			var p_from: Vector3 = w["from"]
			var p_to: Vector3 = w["to"]
			var delta_p := p_to - p_from
			if not bool(w.get("face_cam", false)) and delta_p.length() > 0.05:
				var move_yaw := rad_to_deg(atan2(delta_p.x, delta_p.z))
				(c["root"] as Node3D).rotation_degrees = Vector3(0.0, move_yaw, 0.0)

	# Audio playback
	audio_player.stop()
	var audio_path := "res://assets/audio/shot_%02d.mp3" % (shot_index + 1)
	if FileAccess.file_exists(audio_path):
		var mp3 := AudioStreamMP3.new()
		mp3.data = FileAccess.get_file_as_bytes(audio_path)
		audio_player.stream = mp3
		audio_player.play()
		var len_sec := mp3.get_length()
		if len_sec > 0.35:
			shot_duration = maxf(len_sec + 0.14, 1.20)

	# Synthesized comedy SFX
	sfx_player.stop()
	var sfx_path := "res://assets/audio/sfx_%02d.wav" % (shot_index + 1)
	if FileAccess.file_exists(sfx_path):
		var wav := _load_wav_stream(sfx_path)
		if wav != null:
			sfx_player.stream = wav
			sfx_player.play()

	speaker_lbl.text = s["speaker_name"]
	var sp_style := speaker_badge.get_theme_stylebox("panel") as StyleBoxFlat
	sp_style.bg_color = s.get("color", Color.WHITE)
	var bg_col: Color = sp_style.bg_color
	var lum := bg_col.r * 0.299 + bg_col.g * 0.587 + bg_col.b * 0.114
	speaker_lbl.modulate = Color(0.08, 0.08, 0.12) if lum > 0.55 else Color.WHITE

	speed_lines_overlay.visible = bool(s.get("speed_lines", false))

	if bool(s.get("flash", false)):
		flash_rect.visible = true
		flash_rect.color = Color(1.0, 0.98, 0.92, 0.65)
	else:
		flash_rect.visible = false

	# Floating Time-Skip / Context Card
	var bc_text: String = str(s.get("black_card", "")).strip_edges()
	if bc_text.is_empty():
		time_card_box.visible = false
	else:
		time_card_box.visible = true
		var lines := bc_text.split("\n", false)
		time_card_top_lbl.text = lines[0]
		if lines.size() >= 2:
			time_card_sub_panel.visible = true
			time_card_sub_lbl.text = " ".join(lines.slice(1))
		else:
			time_card_sub_panel.visible = false

	var st_text: String = s.get("stamp", "")
	stamp_panel.visible = not st_text.is_empty()
	stamp_lbl.text = st_text
	var st_style := stamp_panel.get_theme_stylebox("panel") as StyleBoxFlat
	st_style.bg_color = s.get("stamp_color", Color(1.0, 0.93, 0.58))
	stamp_panel.scale = Vector2(0.35, 0.35)


func _load_wav_stream(path: String) -> AudioStreamWAV:
	var bytes := FileAccess.get_file_as_bytes(path)
	if bytes.size() < 44:
		return null
	var channels := bytes.decode_u16(22)
	var sample_rate := bytes.decode_u32(24)
	var bits_per_sample := bytes.decode_u16(34)
	if bits_per_sample != 16 or sample_rate <= 0:
		return null
	var pos := 12
	while pos + 8 <= bytes.size():
		var chunk_id := bytes.slice(pos, pos + 4).get_string_from_ascii()
		var chunk_size := bytes.decode_u32(pos + 4)
		pos += 8
		if chunk_id == "data":
			var end_idx := mini(pos + chunk_size, bytes.size())
			var wav := AudioStreamWAV.new()
			wav.format = AudioStreamWAV.FORMAT_16_BITS
			wav.mix_rate = sample_rate
			wav.stereo = (channels == 2)
			wav.data = bytes.slice(pos, end_idx)
			return wav
		pos += chunk_size
	return null


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and free_cam:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_LEFT or mb.button_index == MOUSE_BUTTON_RIGHT:
			dragging = mb.pressed
		elif mb.pressed and mb.button_index == MOUSE_BUTTON_WHEEL_UP:
			free_dist = clampf(free_dist - 0.5, 1.8, 11.0)
		elif mb.pressed and mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			free_dist = clampf(free_dist + 0.5, 1.8, 11.0)
	elif event is InputEventMouseMotion and free_cam and dragging:
		var mm := event as InputEventMouseMotion
		free_yaw -= mm.relative.x * 0.35
		free_pitch = clampf(free_pitch - mm.relative.y * 0.28, -70.0, -3.0)
	elif event is InputEventKey and event.pressed and not event.echo:
		var ke := event as InputEventKey
		match ke.keycode:
			KEY_SPACE:
				paused = not paused
				audio_player.stream_paused = paused
			KEY_RIGHT:
				_start_shot(shot_index + 1)
			KEY_LEFT:
				_start_shot(shot_index - 1)
			KEY_R:
				_start_shot(0)
			KEY_F:
				free_cam = not free_cam
				status_lbl.text = "FREE CAM (Drag/Scroll/WASD) | F: Back to Director" if free_cam else "Space: Pause/Play | Left/Right: Shot | R: Replay | F: Free Camera"


func _process(delta: float) -> void:
	total_time += delta
	for f in fans:
		f.rotate_y(delta * 4.8)

	if shots.is_empty():
		return

	if not paused:
		shot_time += delta
		if shot_time >= shot_duration:
			if auto_quit and shot_index + 1 >= shots.size():
				get_tree().quit()
				return
			_start_shot(shot_index + 1)

	var s: Dictionary = shots[shot_index]
	var progress := clampf(shot_time / maxf(shot_duration, 0.1), 0.0, 1.0)

	# Duck BGM subtly while dialogue plays, loud enough to give energetic bounce
	var target_bgm_db := -18.5 if audio_player.playing else -14.5
	bgm_player.volume_db = lerpf(bgm_player.volume_db, target_bgm_db, clampf(delta * 6.0, 0.0, 1.0))

	if speed_lines_overlay.visible:
		speed_lines_overlay.phase = total_time
		speed_lines_overlay.queue_redraw()

	if flash_rect.visible:
		var flash_alpha := clampf(1.0 - (shot_time / 0.16), 0.0, 1.0) * 0.65
		flash_rect.color.a = flash_alpha
		if flash_alpha <= 0.01:
			flash_rect.visible = false

	# Elastic overshoot bounce for reaction stamps
	if stamp_panel.visible:
		stamp_panel.pivot_offset = stamp_panel.size * 0.5
		var t_pop := clampf(shot_time * 6.5, 0.0, 1.0)
		var sc := lerpf(0.35, 1.08, ease(minf(t_pop * 1.4, 1.0), 0.35))
		if t_pop > 0.7:
			sc = lerpf(1.08, 1.0, (t_pop - 0.7) / 0.3)
		stamp_panel.scale = Vector2(sc, sc)
		stamp_panel.rotation_degrees = -4.5

	_update_karaoke_subtitle(s["text"], progress, s.get("subtitle_phrases", []))

	# Update character walking positions BEFORE computing camera tracking & gaze!
	var active_speaker: String = s["speaker"]
	var walking_set: Dictionary = {}
	for w in cur_shot_walks:
		if not (w is Dictionary):
			continue
		var wcid := str(w.get("char", ""))
		if cast.has(wcid):
			var c_root: Node3D = cast[wcid]["root"]
			c_root.position = (w["from"] as Vector3).lerp(w["to"] as Vector3, progress)
			walking_set[wcid] = float(w.get("speed", 1.0))

	# Camera update (Auto-Director with tracking, FOV punch, handheld drift & whip ease)
	if free_cam:
		camera.fov = 50.0
		_process_free_camera(delta)
	else:
		var cam_p := Vector3.ZERO
		var look_p := Vector3.ZERO
		var track_cid := str(s.get("track_char", ""))
		if not track_cid.is_empty() and cast.has(track_cid):
			var tracked_pos: Vector3 = (cast[track_cid]["root"] as Node3D).position
			var offset: Vector3 = s.get("track_offset", Vector3(0.35, 1.50, 2.05))
			cam_p = tracked_pos + offset
			look_p = tracked_pos + Vector3(0.0, float(s.get("track_look_y", 1.38)), 0.0)
		else:
			var eased_t := ease(progress, -1.6) if progress < 0.25 else progress
			cam_p = (s["cam_from"] as Vector3).lerp(s["cam_to"] as Vector3, eased_t)
			look_p = (s["look_from"] as Vector3).lerp(s["look_to"] as Vector3, eased_t)

		# Subtle organic handheld sway
		cam_p += Vector3(sin(total_time * 1.9) * 0.012, cos(total_time * 2.4) * 0.008, 0.0)

		var shake_amp := float(s.get("shake", 0.0))
		if shake_amp > 0.0:
			var decay := lerpf(1.0, 0.30, progress)
			var sx := sin(total_time * 47.0) * shake_amp * decay
			var sy := cos(total_time * 53.0) * shake_amp * decay
			cam_p += Vector3(sx, sy, 0.0)
			look_p += Vector3(sx * 0.4, sy * 0.4, 0.0)

		camera.position = cam_p
		camera.look_at(look_p, Vector3.UP)
		var tilt_deg := float(s.get("tilt", 0.0))
		if absf(tilt_deg) > 0.01:
			camera.rotate_z(deg_to_rad(tilt_deg))

		var fov_from := float(s.get("fov_from", 48.0))
		var fov_to := float(s.get("fov_to", fov_from))
		var fov_punch := float(s.get("fov_punch", 0.0))
		if absf(fov_punch) > 0.05 and absf(fov_to - fov_from) < 0.05:
			fov_to = clampf(fov_from - fov_punch, 32.0, 68.0)
		var fov_t := clampf(shot_time / maxf(shot_duration * 0.45, 0.25), 0.0, 1.0)
		camera.fov = lerpf(fov_from, fov_to, ease(fov_t, 0.35))

	# Sample real speech audio RMS envelope for speaker mouth
	var sampled_mouth := -1.0
	if not cur_mouth_env.is_empty():
		var env_idx := clampi(int(shot_time * 20.0), 0, cur_mouth_env.size() - 1)
		sampled_mouth = float(cur_mouth_env[env_idx])

	# Animate every character with poses, gaze tracking, and comic VFX
	var expr_map: Dictionary = s.get("expr", {})
	var action_map: Dictionary = s.get("actions", {})
	var phase := 0.0

	for cid in cast.keys():
		var c: Dictionary = cast[cid]
		var is_walking := walking_set.has(cid) and progress < 0.98
		var walk_spd := float(walking_set.get(cid, 1.0))
		var is_speaking: bool = (cid == active_speaker and not paused)
		var is_seated: bool = bool(c.get("_shot_seated", false)) and not is_walking
		var expr: String = expr_map.get(cid, "normal")
		var act: String = action_map.get(cid, "")
		var pose: String = str(cur_shot_poses.get(cid, ""))
		var vfx_kind: String = str(cur_shot_vfx.get(cid, ""))

		var look_yaw := 0.0
		var look_pitch := 0.0
		var target_id: String = str(cur_shot_look.get(cid, ""))
		if target_id == "camera":
			var c_root: Node3D = c["root"]
			var to_cam := camera.position - (c_root.position + Vector3(0.0, 1.55, 0.0))
			var world_yaw := atan2(to_cam.x, to_cam.z)
			look_yaw = clampf(rad_to_deg(wrapf(world_yaw - deg_to_rad(c_root.rotation_degrees.y), -PI, PI)), -34.0, 34.0)
		elif not target_id.is_empty() and cast.has(target_id) and target_id != cid:
			var c_root: Node3D = c["root"]
			var t_root: Node3D = cast[target_id]["root"]
			var to_t := t_root.position - c_root.position
			if to_t.length() > 0.1:
				var world_yaw := atan2(to_t.x, to_t.z)
				look_yaw = clampf(rad_to_deg(wrapf(world_yaw - deg_to_rad(c_root.rotation_degrees.y), -PI, PI)), -36.0, 36.0)

		CharacterBuilder.animate_character(
			c,
			delta,
			total_time,
			is_speaking,
			is_walking,
			expr,
			phase,
			act,
			is_seated,
			pose,
			vfx_kind,
			sampled_mouth if is_speaking else -1.0,
			look_yaw,
			look_pitch,
			walk_spd
		)
		phase += 1.4

	if office_root and office_root.visible:
		var bg_phase := 0.7
		for bg_id in bg_cast.keys():
			var bg_c: Dictionary = bg_cast[bg_id]
			var bg_pose: String = str(bg_c.get("bg_pose", "typing"))
			CharacterBuilder.animate_character(
				bg_c,
				delta,
				total_time,
				false,
				false,
				"normal",
				bg_phase,
				"",
				true,
				bg_pose,
				"",
				-1.0,
				0.0,
				0.0,
				1.0
			)
			bg_phase += 1.9


func _split_subtitle_phrases(full_text: String) -> Array:
	var cleaned := full_text.strip_edges()
	if cleaned.is_empty():
		return []

	var clauses: Array[String] = []
	var buf := ""
	var i := 0
	while i < cleaned.length():
		var ch := cleaned[i]
		buf += ch
		var is_delim := ch in [".", "!", "?", "।", ",", ";", ":", "—", "–"]
		if is_delim:
			while i + 1 < cleaned.length() and cleaned[i + 1] in [".", "!", "?", "।"]:
				i += 1
				buf += cleaned[i]
			var next_is_space := (i + 1 >= cleaned.length()) or cleaned[i + 1] == " "
			if next_is_space:
				var piece := buf.strip_edges()
				if not piece.is_empty():
					clauses.append(piece)
				buf = ""
		i += 1
	var tail := buf.strip_edges()
	if not tail.is_empty():
		clauses.append(tail)

	var merged_clauses: Array[String] = []
	var carry := ""
	for cl in clauses:
		var combined := ("%s %s" % [carry, cl]).strip_edges() if not carry.is_empty() else cl
		carry = ""
		if combined.split(" ", false).size() == 1 and (combined.ends_with(",") or combined.ends_with(":") or combined.ends_with(";")):
			carry = combined
			continue
		merged_clauses.append(combined)
	if not carry.is_empty():
		if not merged_clauses.is_empty():
			merged_clauses[merged_clauses.size() - 1] = "%s %s" % [merged_clauses[merged_clauses.size() - 1], carry]
		else:
			merged_clauses.append(carry)

	var break_before := {"aur": true, "par": true, "lekin": true, "kyunki": true, "magar": true, "jab": true, "tab": true, "agar": true, "ya": true, "toh": true, "phir": true, "warna": true, "ye": true, "woh": true}
	var never_break_before := {"hi": true, "bhi": true, "toh": true, "na": true, "hai": true, "hain": true, "tha": true, "the": true, "thi": true, "ho": true, "ki": true, "ka": true, "ke": true, "ko": true, "mein": true, "pe": true, "se": true}
	var phrases: Array = []
	for cl in merged_clauses:
		var cw := cl.split(" ", false)
		if cw.size() <= 6 and cl.length() <= 38:
			if cw.size() == 1 and not phrases.is_empty():
				phrases[phrases.size() - 1] = "%s %s" % [phrases[phrases.size() - 1], cl]
			else:
				phrases.append(cl)
			continue

		var start := 0
		while start < cw.size():
			var rem := cw.size() - start
			if rem <= 6:
				var seg := " ".join(cw.slice(start, cw.size()))
				if rem == 1 and not phrases.is_empty():
					phrases[phrases.size() - 1] = "%s %s" % [phrases[phrases.size() - 1], seg]
				else:
					phrases.append(seg)
				break
			var split_at := mini(start + 5, cw.size() - 2)
			for cand in range(start + 3, mini(start + 7, cw.size() - 1)):
				var tok := cw[cand].to_lower().trim_prefix("'").trim_suffix(",").trim_suffix(".")
				if never_break_before.has(tok):
					continue
				if break_before.has(tok):
					split_at = cand
					break
			phrases.append(" ".join(cw.slice(start, split_at)))
			start = split_at
	return phrases


func _update_karaoke_subtitle(full_text: String, progress: float, custom_phrases: Array = []) -> void:
	var raw_phrases: Array = custom_phrases if not custom_phrases.is_empty() else _split_subtitle_phrases(full_text)
	if raw_phrases.is_empty():
		subtitle_rtl.text = ""
		return

	var phrase_words: Array = []
	var weights: Array[float] = []
	var total_weight := 0.0
	for p in raw_phrases:
		var ps := str(p).strip_edges()
		if ps.is_empty():
			continue
		var pw := ps.split(" ", false)
		if pw.is_empty():
			continue
		phrase_words.append(pw)
		var last_word := str(pw[pw.size() - 1])
		var pause_bonus := 0.5 if (last_word.ends_with(".") or last_word.ends_with("!") or last_word.ends_with("?") or last_word.ends_with("।") or last_word.ends_with(",")) else 0.0
		var w := float(pw.size()) + pause_bonus
		weights.append(w)
		total_weight += w

	if phrase_words.is_empty() or total_weight <= 0.0:
		subtitle_rtl.text = ""
		return

	var target := clampf(progress, 0.0, 0.9999) * total_weight
	var acc := 0.0
	var active_p_idx := phrase_words.size() - 1
	var local_t := 0.0
	for idx in range(phrase_words.size()):
		var w := weights[idx]
		if acc + w > target or idx == phrase_words.size() - 1:
			active_p_idx = idx
			local_t = clampf((target - acc) / maxf(w, 0.01), 0.0, 0.9999)
			break
		acc += w

	var words: PackedStringArray = phrase_words[active_p_idx]
	var active_word := mini(int(local_t * float(words.size())), words.size() - 1)
	var out := PackedStringArray()
	for i in range(words.size()):
		if i == active_word:
			out.append("[color=#FFD93D]%s[/color]" % words[i])
		else:
			out.append(words[i])
	subtitle_rtl.text = "[center][b]%s[/b][/center]" % " ".join(out)


func _process_free_camera(delta: float) -> void:
	var pan := Vector2.ZERO
	if Input.is_key_pressed(KEY_A):
		pan.x -= 1.0
	if Input.is_key_pressed(KEY_D):
		pan.x += 1.0
	if Input.is_key_pressed(KEY_W):
		pan.y -= 1.0
	if Input.is_key_pressed(KEY_S):
		pan.y += 1.0
	if pan != Vector2.ZERO:
		pan = pan.normalized() * delta * 3.8
		var yaw_rad := deg_to_rad(free_yaw)
		free_target += Vector3(cos(yaw_rad), 0.0, -sin(yaw_rad)) * pan.x + Vector3(sin(yaw_rad), 0.0, cos(yaw_rad)) * pan.y

	var yr := deg_to_rad(free_yaw)
	var pr := deg_to_rad(free_pitch)
	var offset := Vector3(sin(yr) * cos(pr), -sin(pr), cos(yr) * cos(pr)) * free_dist
	camera.position = free_target + offset
	camera.look_at(free_target, Vector3.UP)
