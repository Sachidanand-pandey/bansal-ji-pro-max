extends Node3D

const OfficeBuilder = preload("res://scripts/office_builder.gd")
const CharacterBuilder = preload("res://scripts/character_builder.gd")


var ui_font: Font
var camera: Camera3D
var audio_player: AudioStreamPlayer
var sfx_player: AudioStreamPlayer
var fans: Array[Node3D] = []
var cast: Dictionary = {}
var office_root: Node3D
var meeting_root: Node3D
var meeting_board_lbl: Label3D
var default_location: String = "office"

# UI elements
var flash_rect: ColorRect
var black_card: ColorRect
var black_card_lbl: Label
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

	var extra_chars := _read_extra_characters("res://assets/episode.json")
	cast = CharacterBuilder.build_cast(self, ui_font, extra_chars)

	camera = Camera3D.new()
	camera.name = "DirectorCamera"
	camera.fov = 50.0
	camera.current = true
	add_child(camera)

	audio_player = AudioStreamPlayer.new()
	add_child(audio_player)

	sfx_player = AudioStreamPlayer.new()
	sfx_player.volume_db = -5.0
	add_child(sfx_player)

	if "--auto-quit" in OS.get_cmdline_user_args():
		auto_quit = true

	_build_shorts_hud()
	if not _load_episode_from_json("res://assets/episode.json"):
		_init_episode_shots()
	_start_shot(0)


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


func _load_episode_from_json(path: String) -> bool:
	if not FileAccess.file_exists(path):
		return false
	var raw_text := FileAccess.get_file_as_string(path)
	var parsed: Variant = JSON.parse_string(raw_text)
	if not (parsed is Dictionary):
		return false
	var data := parsed as Dictionary
	default_location = str(data.get("location", "office"))
	if meeting_board_lbl and data.has("meeting_board"):
		meeting_board_lbl.text = str(data["meeting_board"])
	var raw_shots: Variant = data.get("shots", [])
	if not (raw_shots is Array) or raw_shots.is_empty():
		return false

	if title_lbl and data.has("title"):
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
			"duration": float(s.get("duration", 3.2)),
			"cam_from": _vec3_from_arr(s.get("cam_from"), Vector3(0.0, 2.2, 4.0)),
			"cam_to": _vec3_from_arr(s.get("cam_to"), Vector3(0.0, 2.2, 4.0)),
			"look_from": _vec3_from_arr(s.get("look_from"), Vector3(0.0, 1.2, -1.5)),
			"look_to": _vec3_from_arr(s.get("look_to"), Vector3(0.0, 1.2, -1.5)),
			"speed_lines": bool(s.get("speed_lines", false)),
			"stamp": str(s.get("stamp", "")),
			"stamp_color": _color_from_arr(s.get("stamp_color"), Color(1.0, 0.92, 0.65)),
			"black_card": str(s.get("black_card", "")),
			"expr": s.get("expr", {}) if s.get("expr") is Dictionary else {},
			"actions": s.get("actions", {}) if s.get("actions") is Dictionary else {},
			"shake": float(s.get("shake", 0.0)),
			"fov_punch": float(s.get("fov_punch", 0.0)),
			"tilt": float(s.get("tilt", 0.0)),
			"flash": bool(s.get("flash", false)),
		}
		if s.has("walk") and s["walk"] is Dictionary:
			var w: Dictionary = s["walk"]
			shot_dict["walk"] = {
				"char": str(w.get("char", "")),
				"from": _vec3_from_arr(w.get("from"), Vector3.ZERO),
				"to": _vec3_from_arr(w.get("to"), Vector3.ZERO),
			}
		shots.append(shot_dict)
	return not shots.is_empty()


func _create_font() -> Font:
	var f := SystemFont.new()
	f.font_names = PackedStringArray([
		"Segoe UI",
		"Nirmala UI",
		"Noto Sans Devanagari",
		"Lohit Devanagari",
		"Arial",
		"Noto Sans",
		"Noto Color Emoji",
		"DejaVu Sans",
	])
	return f


func _init_episode_shots() -> void:
	shots = [
		{
			"speaker": "narrator",
			"speaker_name": "NARRATOR",
			"color": Color(0.95, 0.95, 0.98),
			"text": "Har company mein rules hote hain... Malik Ji ki company mein sirf chaos hota hai!",
			"duration": 4.2,
			"cam_from": Vector3(-2.8, 2.35, 3.9),
			"cam_to": Vector3(2.2, 2.25, 3.6),
			"look_from": Vector3(-0.6, 1.15, -1.6),
			"look_to": Vector3(0.4, 1.15, -1.4),
			"expr": {"tanvi": "tired"},
		},
		{
			"speaker": "malik",
			"speaker_name": "MALIK JI",
			"color": Color(0.96, 0.56, 0.24),
			"text": "9 baj ke 1 minute! Half day!",
			"duration": 2.8,
			"cam_from": Vector3(-0.10, 1.52, -0.16),
			"cam_to": Vector3(-0.11, 1.52, -0.28),
			"look_from": Vector3(-0.3, 1.46, -2.05),
			"look_to": Vector3(-0.3, 1.46, -2.05),
			"stamp": "HALF DAY!",
			"expr": {"malik": "angry"},
		},
		{
			"speaker": "mona",
			"speaker_name": "MONA (PA)",
			"color": Color(0.96, 0.40, 0.62),
			"text": "Yes Sir! Chintu ka half day register mein note ho gaya!",
			"duration": 3.0,
			"cam_from": Vector3(0.75, 1.42, -0.29),
			"cam_to": Vector3(0.78, 1.42, -0.41),
			"look_from": Vector3(1.15, 1.36, -2.15),
			"look_to": Vector3(1.15, 1.36, -2.15),
			"stamp": "NOTED SIR! 📋",
			"expr": {"mona": "smug"},
		},
		{
			"speaker": "chintu",
			"speaker_name": "CHINTU",
			"color": Color(0.36, 0.76, 1.0),
			"text": "Sir, lift band thi! 8 floor seedhi chadh ke aaya hoon!",
			"duration": 3.6,
			"cam_from": Vector3(-0.96, 1.44, 0.46),
			"cam_to": Vector3(-1.00, 1.44, 1.89),
			"look_from": Vector3(-1.55, 1.38, -1.35),
			"look_to": Vector3(-1.55, 1.38, 0.20),
			"walk": {"char": "chintu", "from": Vector3(-1.55, 0.0, -1.35), "to": Vector3(-1.55, 0.0, 0.20)},
			"expr": {"chintu": "shocked"},
		},
		{
			"speaker": "malik",
			"speaker_name": "MALIK JI",
			"color": Color(0.96, 0.56, 0.24),
			"text": "Achha? Toh exercise bhi ho gayi! Gym ka paisa bacha. Quarter day!",
			"duration": 3.8,
			"cam_from": Vector3(-0.10, 1.52, -0.16),
			"cam_to": Vector3(-0.11, 1.52, -0.28),
			"look_from": Vector3(-0.3, 1.46, -2.05),
			"look_to": Vector3(-0.3, 1.46, -2.05),
			"stamp": "QUARTER DAY",
			"expr": {"malik": "angry"},
		},
		{
			"speaker": "tanvi",
			"speaker_name": "TANVI",
			"color": Color(0.76, 0.58, 0.98),
			"text": "Chacha Ji, chai mein ek chammach cheeni...",
			"duration": 3.0,
			"cam_from": Vector3(1.00, 1.41, 1.94),
			"cam_to": Vector3(1.04, 1.41, 1.82),
			"look_from": Vector3(1.65, 1.35, 0.15),
			"look_to": Vector3(1.65, 1.35, 0.15),
			"expr": {"tanvi": "tired"},
		},
		{
			"speaker": "chacha",
			"speaker_name": "CHACHA JI",
			"color": Color(0.32, 0.86, 0.52),
			"text": "Naam, Employee ID aur reason likho! Zindagi kadwi hai, chai bhi kadwi piyo!",
			"duration": 4.2,
			"cam_from": Vector3(1.86, 1.47, 1.60),
			"cam_to": Vector3(1.98, 1.47, 1.56),
			"look_from": Vector3(3.65, 1.41, 0.95),
			"look_to": Vector3(3.65, 1.41, 0.95),
			"stamp": "REJECTED!",
			"expr": {"chacha": "angry"},
		},
		{
			"speaker": "narrator",
			"speaker_name": "NARRATOR",
			"color": Color(0.95, 0.95, 0.98),
			"text": "5 minute ki meeting... 3 ghante baad!",
			"duration": 2.4,
			"cam_from": Vector3(0.0, 2.1, 3.6),
			"cam_to": Vector3(0.0, 2.1, 3.6),
			"look_from": Vector3(0.0, 1.2, -1.5),
			"look_to": Vector3(0.0, 1.2, -1.5),
			"black_card": "5 MINUTE KI MEETING\n...\n3 GHANTE BAAD ⏰",
		},
		{
			"speaker": "malik",
			"speaker_name": "MALIK JI",
			"color": Color(0.96, 0.56, 0.24),
			"text": "Kal subah 10 baje... is office mein se EK aadmi ki naukri jaayegi!",
			"duration": 4.2,
			"cam_from": Vector3(-0.10, 1.52, -0.16),
			"cam_to": Vector3(-0.11, 1.52, -0.28),
			"look_from": Vector3(-0.3, 1.46, -2.05),
			"look_to": Vector3(-0.3, 1.46, -2.05),
			"stamp": "DUN DUN DUN.",
			"expr": {"malik": "shocked"},
		},
		{
			"speaker": "malik",
			"speaker_name": "MALIK JI",
			"color": Color(0.96, 0.56, 0.24),
			"text": "Wo aadmi jo sabse kam kaam karta hai, aur din bhar sirf garam hawa phenkta hai!",
			"duration": 4.4,
			"cam_from": Vector3(-0.10, 1.52, -0.16),
			"cam_to": Vector3(-0.11, 1.52, -0.28),
			"look_from": Vector3(-0.3, 1.46, -2.05),
			"look_to": Vector3(-0.3, 1.46, -2.05),
			"expr": {"malik": "angry"},
		},
		{
			"speaker": "chacha",
			"speaker_name": "CHACHA JI",
			"color": Color(0.32, 0.86, 0.52),
			"text": "Mujhe kyun dekh rahe ho? Main toh sirf samosa khata hoon!",
			"duration": 3.6,
			"cam_from": Vector3(1.86, 1.47, 1.60),
			"cam_to": Vector3(1.98, 1.47, 1.56),
			"look_from": Vector3(3.65, 1.41, 0.95),
			"look_to": Vector3(3.65, 1.41, 0.95),
			"expr": {"chacha": "shocked", "chintu": "shocked"},
		},
		{
			"speaker": "narrator",
			"speaker_name": "NARRATOR",
			"color": Color(0.95, 0.95, 0.98),
			"text": "Ab kya hoga? Jaanne ke liye dekhiye Part 2!",
			"duration": 3.6,
			"cam_from": Vector3(0.0, 2.45, 4.4),
			"cam_to": Vector3(0.4, 2.65, 5.2),
			"look_from": Vector3(0.0, 1.15, -1.2),
			"look_to": Vector3(0.0, 1.15, -1.2),
			"stamp": "PART 2 KAL 8 BAJE!",
		},
	]


func _build_shorts_hud() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)

	# Quick white/impact flash overlay for brainrot cuts
	flash_rect = ColorRect.new()
	flash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	flash_rect.color = Color(1.0, 1.0, 1.0, 0.0)
	flash_rect.visible = false
	flash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(flash_rect)

	# Black time-skip card
	black_card = ColorRect.new()
	black_card.set_anchors_preset(Control.PRESET_FULL_RECT)
	black_card.color = Color(0.03, 0.03, 0.05, 0.96)
	black_card.visible = false
	black_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(black_card)

	black_card_lbl = Label.new()
	black_card_lbl.set_anchors_preset(Control.PRESET_CENTER)
	black_card_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	black_card_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	black_card_lbl.grow_horizontal = Control.GROW_DIRECTION_BOTH
	black_card_lbl.grow_vertical = Control.GROW_DIRECTION_BOTH
	black_card_lbl.add_theme_font_override("font", ui_font)
	black_card_lbl.add_theme_font_size_override("font_size", 32)
	black_card_lbl.modulate = Color(1.0, 0.90, 0.35)
	black_card.add_child(black_card_lbl)

	# Top Shorts Header Pills (kept inside Shorts/Reels top safe zone)
	var top_box := VBoxContainer.new()
	top_box.set_anchors_preset(Control.PRESET_TOP_WIDE)
	top_box.offset_top = 54
	top_box.offset_left = 20
	top_box.offset_right = -20
	top_box.add_theme_constant_override("separation", 6)
	top_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(top_box)

	var brand_pill := _make_pill_label("MALIK JI PRO MAX", Color(0.95, 0.45, 0.14), Color.WHITE, 18)
	top_box.add_child(brand_pill)

	var title_pill := _make_pill_label("OFFICE KA NAYA NIYAM • PART 1 😱", Color(1.0, 1.0, 1.0, 0.96), Color(0.10, 0.10, 0.14), 19)
	top_box.add_child(title_pill)
	title_lbl = title_pill.get_child(0).get_child(0) as Label

	# Reaction Stamp Badge (upper-center, clear of character faces)
	stamp_panel = PanelContainer.new()
	stamp_panel.set_anchors_preset(Control.PRESET_CENTER)
	stamp_panel.offset_top = -310
	stamp_panel.offset_bottom = -258
	stamp_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	var st_style := StyleBoxFlat.new()
	st_style.bg_color = Color(1.0, 0.92, 0.65)
	st_style.border_color = Color(0.15, 0.10, 0.08)
	st_style.set_border_width_all(3)
	st_style.set_corner_radius_all(14)
	st_style.content_margin_left = 18
	st_style.content_margin_right = 18
	st_style.content_margin_top = 6
	st_style.content_margin_bottom = 6
	stamp_panel.add_theme_stylebox_override("panel", st_style)
	stamp_panel.visible = false
	layer.add_child(stamp_panel)

	stamp_lbl = Label.new()
	stamp_lbl.add_theme_font_override("font", ui_font)
	stamp_lbl.add_theme_font_size_override("font_size", 24)
	stamp_lbl.modulate = Color(0.75, 0.10, 0.10)
	stamp_panel.add_child(stamp_lbl)

	# Bottom Karaoke Subtitle Area (kept clear of Shorts/Reels bottom & right UI overlays)
	var sub_box := VBoxContainer.new()
	sub_box.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	sub_box.offset_top = -305
	sub_box.offset_bottom = -125
	sub_box.offset_left = 24
	sub_box.offset_right = -78
	sub_box.add_theme_constant_override("separation", 8)
	sub_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(sub_box)

	var badge_center := CenterContainer.new()
	sub_box.add_child(badge_center)

	speaker_badge = PanelContainer.new()
	var sp_style := StyleBoxFlat.new()
	sp_style.bg_color = Color(0.95, 0.94, 0.90)
	sp_style.border_color = Color(0.12, 0.12, 0.14)
	sp_style.set_border_width_all(2)
	sp_style.set_corner_radius_all(12)
	sp_style.content_margin_left = 14
	sp_style.content_margin_right = 14
	sp_style.content_margin_top = 4
	sp_style.content_margin_bottom = 4
	speaker_badge.add_theme_stylebox_override("panel", sp_style)
	badge_center.add_child(speaker_badge)

	speaker_lbl = Label.new()
	speaker_lbl.add_theme_font_override("font", ui_font)
	speaker_lbl.add_theme_font_size_override("font_size", 16)
	speaker_lbl.modulate = Color(0.10, 0.10, 0.12)
	speaker_badge.add_child(speaker_lbl)

	subtitle_rtl = RichTextLabel.new()
	subtitle_rtl.bbcode_enabled = true
	subtitle_rtl.fit_content = true
	subtitle_rtl.scroll_active = false
	subtitle_rtl.add_theme_font_override("normal_font", ui_font)
	subtitle_rtl.add_theme_font_override("bold_font", ui_font)
	subtitle_rtl.add_theme_font_size_override("normal_font_size", 28)
	subtitle_rtl.add_theme_font_size_override("bold_font_size", 28)
	subtitle_rtl.add_theme_color_override("default_color", Color.WHITE)
	subtitle_rtl.add_theme_color_override("font_outline_color", Color(0.04, 0.04, 0.06))
	subtitle_rtl.add_theme_constant_override("outline_size", 10)
	sub_box.add_child(subtitle_rtl)

	# Tiny bottom control hint
	status_lbl = Label.new()
	status_lbl.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	status_lbl.offset_top = -28
	status_lbl.offset_bottom = -6
	status_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	status_lbl.add_theme_font_override("font", ui_font)
	status_lbl.add_theme_font_size_override("font_size", 12)
	status_lbl.modulate = Color(0.95, 0.95, 0.98, 0.72)
	status_lbl.text = "Space: Pause/Play | Left/Right: Shot | R: Replay | F: Free Camera"
	status_lbl.visible = not auto_quit
	layer.add_child(status_lbl)


func _make_pill_label(txt: String, bg: Color, fg: Color, fsize: int) -> CenterContainer:
	var cc := CenterContainer.new()
	var p := PanelContainer.new()
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.border_color = Color(0.12, 0.12, 0.16, 0.85)
	s.set_border_width_all(2)
	s.set_corner_radius_all(16)
	s.content_margin_left = 16
	s.content_margin_right = 16
	s.content_margin_top = 4
	s.content_margin_bottom = 4
	p.add_theme_stylebox_override("panel", s)
	var l := Label.new()
	l.text = txt
	l.add_theme_font_override("font", ui_font)
	l.add_theme_font_size_override("font_size", fsize)
	l.modulate = fg
	p.add_child(l)
	cc.add_child(p)
	return cc


func _start_shot(idx: int) -> void:
	shot_index = wrapi(idx, 0, shots.size())
	shot_time = 0.0
	var s: Dictionary = shots[shot_index]
	shot_duration = float(s.get("duration", 3.2))
	var loc: String = str(s.get("location", default_location))
	var in_meeting := (loc == "meeting_room")
	if office_root:
		office_root.visible = not in_meeting
	if meeting_root:
		meeting_root.visible = in_meeting

	# Reset all characters to office or meeting room positions and poses before applying any shot walk
	for cid in cast.keys():
		var c: Dictionary = cast[cid]
		var r: Node3D = c["root"]
		r.position = c["meeting_pos"] if in_meeting else c["base_pos"]
		r.rotation_degrees = Vector3(0.0, float(c["meeting_yaw"]) if in_meeting else float(c["base_yaw"]), 0.0)
		var bp: Node3D = c["body_pivot"]
		bp.position = Vector3(0.0, -0.28, 0.0) if (in_meeting and bool(c.get("meeting_seated", true))) else Vector3.ZERO
		bp.rotation_degrees = Vector3.ZERO
		var hp: Node3D = c["head_pivot"]
		hp.scale = Vector3.ONE

	# Optional pre-generated MP3 audio in res://assets/audio/shot_01.mp3 ...
	audio_player.stop()
	var audio_path := "res://assets/audio/shot_%02d.mp3" % (shot_index + 1)
	if FileAccess.file_exists(audio_path):
		var mp3 := AudioStreamMP3.new()
		mp3.data = FileAccess.get_file_as_bytes(audio_path)
		audio_player.stream = mp3
		audio_player.play()
		var len_sec := mp3.get_length()
		if len_sec > 0.4:
			shot_duration = maxf(len_sec + 0.18, 1.35)

	# Optional synthesized meme SFX in res://assets/audio/sfx_01.wav ...
	sfx_player.stop()
	var sfx_path := "res://assets/audio/sfx_%02d.wav" % (shot_index + 1)
	if FileAccess.file_exists(sfx_path):
		var wav := _load_wav_stream(sfx_path)
		if wav != null:
			sfx_player.stream = wav
			sfx_player.play()

	speaker_lbl.text = s["speaker_name"]
	var style := speaker_badge.get_theme_stylebox("panel") as StyleBoxFlat
	style.bg_color = s.get("color", Color.WHITE)

	if bool(s.get("flash", false)):
		flash_rect.visible = true
		flash_rect.color = Color(1.0, 0.98, 0.92, 0.72)
	else:
		flash_rect.visible = false

	var bc_text: String = s.get("black_card", "")
	black_card.visible = not bc_text.is_empty()
	black_card_lbl.text = bc_text

	var st_text: String = s.get("stamp", "")
	stamp_panel.visible = not st_text.is_empty()
	stamp_lbl.text = st_text
	var st_style := stamp_panel.get_theme_stylebox("panel") as StyleBoxFlat
	st_style.bg_color = s.get("stamp_color", Color(1.0, 0.92, 0.65))
	stamp_panel.scale = Vector2(0.4, 0.4)


func _load_wav_stream(path: String) -> AudioStreamWAV:
	var bytes := FileAccess.get_file_as_bytes(path)
	if bytes.size() < 44:
		return null
	var channels := bytes.decode_u16(22)
	var sample_rate := bytes.decode_u32(24)
	var bits_per_sample := bytes.decode_u16(34)
	if bits_per_sample != 16 or sample_rate <= 0:
		return null
	# Locate "data" chunk cleanly in case extra subchunks exist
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

	if not paused:
		shot_time += delta
		if shot_time >= shot_duration:
			if auto_quit and shot_index + 1 >= shots.size():
				get_tree().quit()
				return
			_start_shot(shot_index + 1)

	var s: Dictionary = shots[shot_index]
	var progress := clampf(shot_time / maxf(shot_duration, 0.1), 0.0, 1.0)

	# Fade out impact flash overlay
	if flash_rect.visible:
		var flash_alpha := clampf(1.0 - (shot_time / 0.18), 0.0, 1.0) * 0.72
		flash_rect.color.a = flash_alpha
		if flash_alpha <= 0.01:
			flash_rect.visible = false

	# Animate stamp pop bounce
	if stamp_panel.visible:
		stamp_panel.pivot_offset = stamp_panel.size * 0.5
		var bounce := clampf(shot_time * 7.5, 0.0, 1.0)
		var sc := lerpf(0.4, 1.0, ease(bounce, 0.35))
		stamp_panel.scale = Vector2(sc, sc)
		stamp_panel.rotation_degrees = -6.0

	# Update karaoke yellow-highlighted subtitles
	_update_karaoke_subtitle(s["text"], progress)

	# Camera update (Auto-Director with consistent character focus OR Free Cam)
	var active_speaker: String = s["speaker"]
	if free_cam:
		camera.fov = 50.0
		_process_free_camera(delta)
	else:
		var cam_p := (s["cam_from"] as Vector3).lerp(s["cam_to"] as Vector3, progress)
		var look_p := (s["look_from"] as Vector3).lerp(s["look_to"] as Vector3, progress)
		var shake_amp := float(s.get("shake", 0.0))
		if active_speaker == "malik":
			shake_amp = 0.0
		if shake_amp > 0.0:
			var decay := lerpf(1.0, 0.35, progress)
			var sx := sin(total_time * 47.0) * shake_amp * decay
			var sy := cos(total_time * 53.0) * shake_amp * decay
			cam_p += Vector3(sx, sy, 0.0)
			look_p += Vector3(sx * 0.4, sy * 0.4, 0.0)
		camera.position = cam_p
		camera.look_at(look_p, Vector3.UP)
		var tilt_deg := float(s.get("tilt", 0.0))
		if absf(tilt_deg) > 0.01 and active_speaker == "narrator":
			camera.rotate_z(deg_to_rad(tilt_deg))
		camera.fov = 50.0

	# Character walking & facial animation
	var walk_info: Dictionary = s.get("walk", {})
	var walk_char: String = walk_info.get("char", "")
	var expr_map: Dictionary = s.get("expr", {})
	var action_map: Dictionary = s.get("actions", {})
	var phase := 0.0

	var in_meeting_now := (str(s.get("location", default_location)) == "meeting_room")
	for cid in cast.keys():
		var c: Dictionary = cast[cid]
		var is_walking := false
		if cid == walk_char:
			var walk_t := progress
			var c_root: Node3D = c["root"]
			c_root.position = (walk_info["from"] as Vector3).lerp(walk_info["to"] as Vector3, walk_t)
			is_walking = walk_t < 0.98
		var is_speaking: bool = (cid == active_speaker and not paused)
		var is_seated: bool = (in_meeting_now and bool(c.get("meeting_seated", true)) and not is_walking)
		var expr: String = expr_map.get(cid, "normal")
		var act: String = action_map.get(cid, "")
		CharacterBuilder.animate_character(c, delta, total_time, is_speaking, is_walking, expr, phase, act, is_seated)
		phase += 1.4


func _update_karaoke_subtitle(full_text: String, progress: float) -> void:
	var words := full_text.split(" ", false)
	if words.is_empty():
		subtitle_rtl.text = ""
		return
	var active_word := mini(int(progress * float(words.size())), words.size() - 1)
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
