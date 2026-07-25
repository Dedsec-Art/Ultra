import sys, tempfile
from pathlib import Path
_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))
import segments, chapter_split, jellyfin, subtitles_dl, watchfolder, presets, transcode

def test_guess_play_all():
    pls = [{"stem":"00801","clips":["a"],"items":1},
           {"stem":"00802","clips":["b"],"items":1},
           {"stem":"00900","clips":["a","b","c","d"],"items":4}]
    assert segments.guess_play_all(pls) == "00900"
    assert segments.guess_play_all(pls[:2]) is None

def test_shared_and_bodies():
    pls = [{"stem":"E1","clips":["INTRO","BODY1"],"items":2},
           {"stem":"E2","clips":["INTRO","BODY2"],"items":2},
           {"stem":"ALL","clips":["INTRO","BODY1","INTRO","BODY2"],"items":4}]
    pa = segments.guess_play_all(pls)
    shared = segments.shared_segments(pls, play_all=pa)
    assert "INTRO" in shared and "BODY1" not in shared
    bodies = segments.episode_bodies(pls, shared, play_all=pa)
    assert bodies["E1"]==["BODY1"] and bodies["E2"]==["BODY2"]

def test_order_from_play_all_shuffled_example():
    bodies = {"E1":["B1"],"E2":["B2"],"E3":["B3"]}
    assert segments.order_from_play_all(["B3","B1","B2"], bodies)==["E3","E1","E2"]

def test_order_from_play_all_requires_every_body_exactly_once():
    bodies = {"E1":["B1"],"E2":["B2"],"E3":["B3"]}
    # Fehlende Bodies werden niemals alphabetisch angehängt.
    assert segments.order_from_play_all(["B2","B1"], bodies) is None
    # Wiederholte Treffer und nur teilweise enthaltene Mehrclip-Bodies sind
    # ebenfalls kein eindeutiger Beweis.
    assert segments.order_from_play_all(["B1","B2","B1","B3"], bodies) is None
    assert segments.order_from_play_all(
        ["A1","B2"], {"E1":["A1","A2"],"E2":["B2"]}) is None
    assert segments.order_from_play_all(
        ["A","B","X"], {"E1":["A","X"],"E2":["B","X"]}) is None
    # Verschachtelte Mehrclip-Bodies sind keine lineare Play-All-Kette.
    assert segments.order_from_play_all(
        ["A1","B1","B2","A2"],
        {"E1":["A1","A2"],"E2":["B1","B2"]}) is None
    # Unbeanspruchtes Bonusmaterial ist keine exakte Episodenkette; nur explizit
    # als geteilt bekannte Intro-/Outro-Clips duerfen zusaetzlich vorkommen.
    assert segments.order_from_play_all(
        ["B1", "BONUS", "B2"], {"E1":["B1"], "E2":["B2"]}) is None
    assert segments.order_from_play_all(
        ["INTRO", "B1", "INTRO", "B2"],
        {"E1":["B1"], "E2":["B2"]}, {"INTRO"}) == ["E1", "E2"]
    assert segments.order_from_play_all(None, bodies) is None
    assert segments.order_from_play_all(["B1"], "kaputt") is None

def test_analyze_endtoend_and_split_hint():
    pls = [{"stem":"E1","clips":["OP","B1"],"items":2},
           {"stem":"E2","clips":["OP","B2"],"items":2},
           {"stem":"ALL","clips":["OP","B2","OP","B1"],"items":4}]
    a = segments.analyze(pls, expected_count=4)
    assert a["play_all"]=="ALL" and a["method"]=="play_all"
    assert a["order"]==["E2","E1"] and a["confidence"]=="hoch"
    assert a["needs_split"] is True
    assert segments.order_as_method(a)==("E2","E1")

def test_analyze_incomplete_play_all_exposes_no_order():
    pls = [{"stem":"E1","clips":["B1"],"items":1},
           {"stem":"E2","clips":["B2"],"items":1},
           {"stem":"ALL","clips":["B1","X","Y"],"items":3}]
    a = segments.analyze(pls)
    assert a["play_all"] == "ALL"
    assert a["order"] is None and a["method"] is None
    assert a["confidence"] == "niedrig"
    assert segments.order_as_method(a) is None
    assert any("keine Reihenfolge" in note for note in a["notes"])

def test_order_adapter_rejects_unproven_or_forged_analysis():
    assert segments.order_as_method({
        "method":"play_all", "confidence":"mittel",
        "order":["E1","E2"], "bodies":{"E1":["B1"],"E2":["B2"]}
    }) is None
    assert segments.order_as_method({
        "method":"body_clip", "confidence":"hoch",
        "order":["E1","E2"], "bodies":{"E1":["B1"],"E2":["B2"]}
    }) is None

def test_segment_analysis_malformed_inputs_never_throw_or_guess():
    for malformed in (None, 7, object(), [None],
                      [{"stem":"E1", "clips":object()}]):
        a = segments.analyze(malformed)
        assert isinstance(a, dict)
        assert a["order"] is None and a["method"] is None
    assert a["confidence"] == "niedrig"
    assert segments.guess_play_all(7) is None
    assert segments.from_mpls_playlists(7) == []

def test_analyze_accepts_raw_mpls_tuples():
    raw = [("E1",{"items":1,"clips":["X"]}),("E2",{"items":1,"clips":["Y"]})]
    a = segments.analyze(raw)
    assert set(a["bodies"].keys())=={"E1","E2"}
    assert a["play_all"] is None and a["order"] is None
    assert a["method"] is None and a["confidence"] == "niedrig"
    assert segments.order_as_method(a) is None

def test_needs_split_and_boundaries():
    assert chapter_split.needs_chapter_split(3,6) is True
    assert chapter_split.needs_chapter_split(6,6) is False
    assert chapter_split.episodes_per_playlist(3,6)==2
    assert chapter_split.even_boundaries(12,2)==[7]
    assert chapter_split.even_boundaries(12,3)==[5,9]
    assert chapter_split.even_boundaries(4,5)==[]

def test_split_arg_and_cmd():
    assert chapter_split.split_chapters_arg([7])=="chapters:7"
    assert chapter_split.split_chapters_arg([])=="chapters:all"
    cmd = chapter_split.build_split_cmd("mkvmerge","in.mkv","out.mkv",[7])
    assert cmd[:3]==["mkvmerge","-o","out.mkv"] and "--split" in cmd and "chapters:7" in cmd

def test_chapter_count_parse():
    assert chapter_split.chapter_count('{"chapters":[{"num_entries":6}]}')==6
    assert chapter_split.chapter_count("kaputt")==0

def test_rename_plan():
    plan = chapter_split.rename_plan(["p-001.mkv","p-002.mkv"],1,5,lambda s,e:f"S{s:02d}E{e:02d}")
    assert plan==[("p-001.mkv","S01E05"),("p-002.mkv","S01E06")]

def test_jellyfin_urls():
    assert jellyfin.normalize_base_url("http://x:8096/")=="http://x:8096"
    assert jellyfin.build_refresh_url("http://x:8096/","K")=="http://x:8096/Library/Refresh"
    assert "K" not in jellyfin.build_media_updated_url("http://x:8096/", "K")
    assert jellyfin.build_media_updated_payload(["/m/a.mkv"],"Created")=={"Updates":[{"Path":"/m/a.mkv","UpdateType":"Created"}]}

def test_jellyfin_path_map():
    pm = jellyfin.parse_path_map(
        r"D:\Media\Ultra=>/media/serien; E:\F=>/media/f")
    assert pm[0][0] == r"D:\Media\Ultra"
    assert jellyfin.map_local_path(
        r"D:\Media\Ultra\ExampleSeries\S01E01.mkv",
        pm) == "/media/serien/ExampleSeries/S01E01.mkv"
    assert jellyfin.map_local_path(r"X:\a\b.mkv", pm)=="X:/a/b.mkv"

def test_sub_lang_logic():
    assert subtitles_dl.parse_langs("de, en; fr")==["de","en","fr"]
    have = subtitles_dl.existing_sub_langs([{"type":"subtitles","lang":"ger"},{"type":"audio","lang":"eng"}])
    assert "de" in have
    assert subtitles_dl.missing_langs(["de","en"], have)==["en"]

def test_subliminal_cmd_and_parse():
    cmd = subtitles_dl.build_subliminal_cmd(["subliminal"],"v.mkv",["de","en"],provider="opensubtitlescom")
    assert cmd[0]=="subliminal" and cmd[1]=="download" and cmd[-1]=="v.mkv"
    assert "-p" in cmd and "opensubtitlescom" in cmd
    assert subtitles_dl.parse_downloaded_count("Downloaded 2 subtitle(s)")==2
    assert subtitles_dl.parse_downloaded_count("nichts")==-1

def test_subliminal_env():
    env = subtitles_dl.build_env({}, provider="opensubtitlescom", username="u", password="p")
    assert env.get("OPENSUBTITLESCOM_USERNAME")=="u" and env.get("OPENSUBTITLESCOM_PASSWORD")=="p"

def test_classify_and_stable():
    assert watchfolder.classify_path("x.iso")=="iso"
    assert watchfolder.classify_path("x.mkv")=="video"
    assert watchfolder.classify_path("x.txt")=="other"
    prev = {"size":100,"first_seen":1000.0}
    assert watchfolder.is_stable(prev,100,1005.0,30)[0] is False
    assert watchfolder.is_stable(prev,100,1040.0,30)[0] is True
    st,entry = watchfolder.is_stable(prev,200,1040.0,30)
    assert st is False and entry["size"]==200

def test_scan_for_ready():
    d = Path(tempfile.mkdtemp())
    iso = d / "ExampleAlpha_D1.iso"
    iso.write_bytes(b"0" * 2048)
    bdmv = d / "ExampleAlpha_D2"
    (bdmv / "BDMV").mkdir(parents=True)
    (bdmv / "BDMV" / "index.bdmv").write_bytes(b"INDX")
    assert watchfolder.classify_path(bdmv)=="bdmv"
    assert sorted(c["kind"] for c in watchfolder.scan_folder(d))==["bdmv","iso"]
    ready1, state = watchfolder.scan_for_ready(d, {}, now=100.0, min_stable_s=30)
    assert ready1==[]
    ready2, state = watchfolder.scan_for_ready(d, state, now=200.0, min_stable_s=30)
    assert len(ready2)==2
    state = watchfolder.mark_processed(state, str(iso), iso.stat().st_size)
    ready3, _ = watchfolder.scan_for_ready(d, state, now=300.0, min_stable_s=30)
    assert all(c["kind"]!="iso" for c in ready3)

def test_preset_validate_apply():
    allowed = {"TranscodeCodec","TranscodeQuality"}
    assert presets.validate_preset({"TranscodeCodec":"hevc_nvenc","BOESE":"x"}, allowed)=={"TranscodeCodec":"hevc_nvenc"}
    cfg = {"TranscodeCodec":"x265","TranscodeQuality":"22","Other":"1"}
    out = presets.apply_preset(cfg, {"TranscodeCodec":"hevc_nvenc"}, allowed)
    assert out["TranscodeCodec"]=="hevc_nvenc" and cfg["TranscodeCodec"]=="x265"

def test_preset_diff_and_store():
    assert presets.current_as_preset({"A":"1","B":"9"}, base={"A":"1","B":"2"})=={"B":"9"}
    store = presets.upsert_preset({}, "Mein Profil", {"A":"5"}, allowed={"A"})
    assert "Mein Profil" in presets.list_presets(store)
    assert presets.get_preset(store,"Mein Profil")=={"A":"5"}
    assert "🎌 Anime – japanischer Ton + Untertitel" in presets.list_presets(store)
    # alte Namen der mitgelieferten Profile loesen weiter auf (Umbenennung)
    assert presets.get_preset(store, "Anime-JP") is not None
    assert presets.describe_preset("Anime-JP")            # Beschreibung da
    assert presets.resolve_name("Anime-JP").startswith("🎌")
    assert "Mein Profil" not in presets.delete_preset(store,"Mein Profil")

def test_preset_persistence():
    # load_presets filtert bewusst ueber die known_keys()-Whitelist (Schutz
    # gegen manipulierte presets.json) -> mit ECHTEM Schluessel testen.
    key = "TranscodeCodec"
    assert key in presets.known_keys()
    f = Path(tempfile.mkdtemp())/"presets.json"
    assert presets.save_presets(f, {"P": {key: "x265", "Boese": "1"}}) is True
    assert presets.load_presets(f) == {"P": {key: "x265"}}   # "Boese" gefiltert
    assert presets.load_presets(Path("/does/not/exist.json")) == {}

def test_pick_encoder_nvenc():
    assert transcode.pick_encoder("hevc_nvenc")=="nvenc_h265"
    assert transcode.pick_encoder("hevc_nvenc", hdr=True)=="nvenc_h265_10bit"
    assert transcode.pick_encoder("av1_nvenc")=="nvenc_av1"
    assert transcode.pick_encoder("h264_nvenc")=="nvenc_h264"
    assert transcode.pick_encoder("hevc_qsv", hdr=True)=="qsv_h265_10bit"
    assert transcode.pick_encoder("x265")=="x265"
    assert transcode.pick_encoder("av1", hdr=True)=="svt_av1_10bit"

def test_preset_mapping_and_cmd():
    assert transcode.is_hardware_encoder("nvenc_h265") is True
    assert transcode.is_hardware_encoder("x265") is False
    assert transcode.map_encoder_preset("veryslow","nvenc_h265")=="slowest"
    assert transcode.map_encoder_preset("medium","nvenc_h265")=="medium"
    assert transcode.map_encoder_preset("slow","x265")=="slow"
    cmd = transcode.build_handbrake_cmd("HandBrakeCLI","in.mkv","out.mkv",codec="hevc_nvenc",quality=24,preset="veryslow",hdr=True)
    assert "nvenc_h265_10bit" in cmd
    assert cmd[cmd.index("--encoder-preset")+1]=="slowest"
    assert "--aencoder" in cmd and "copy" in cmd

def test_parse_encoders():
    enc = transcode.parse_encoders("Select video encoder: x264 x265 nvenc_h265 nvenc_h265_10bit svt_av1")
    assert "nvenc_h265" in enc and "x265" in enc and "qsv_h265" not in enc

def _run():
    fns=[g for n,g in sorted(globals().items()) if n.startswith("test_") and callable(g)]
    p=f=0
    for fn in fns:
        try: fn(); print("  PASS  "+fn.__name__); p+=1
        except Exception as e: print("  FAIL  "+fn.__name__+": "+type(e).__name__+": "+str(e)); f+=1
    print("\n%d bestanden, %d fehlgeschlagen, %d gesamt"%(p,f,len(fns)))
    return f
if __name__=="__main__":
    sys.exit(1 if _run() else 0)
