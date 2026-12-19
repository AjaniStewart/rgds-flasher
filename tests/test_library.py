from rgds_flasher.library import scan_games, summarize_games


def touch(path, size=10):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_maps_folders_aliases_and_extensions(tmp_path):
    touch(tmp_path / "gba" / "Metroid Fusion (USA).gba")
    touch(tmp_path / "Nintendo DS" / "Mario Kart DS (USA).nds")
    touch(tmp_path / "PlayStation" / "Final Fantasy VII (USA)" / "FF7 (Disc 1).chd")
    touch(tmp_path / "Sonic the Hedgehog (USA).md")
    touch(tmp_path / "Zelda.3ds")
    touch(tmp_path / "mystery.zip")
    touch(tmp_path / ".DS_Store")
    touch(tmp_path / "gba" / "._Metroid Fusion (USA).gba")
    items, unknown = scan_games(str(tmp_path))
    by_name = {it["name"]: it for it in items}
    assert by_name["Metroid Fusion (USA).gba"]["candidates"][0] == "gba"
    assert "nds" in by_name["Mario Kart DS (USA).nds"]["candidates"]
    ff7 = by_name["FF7 (Disc 1).chd"]
    assert "psx" in ff7["candidates"] and ff7["subdir"] == "Final Fantasy VII (USA)"
    assert by_name["Sonic the Hedgehog (USA).md"]["candidates"] == ["genesis", "megadrive"]
    assert by_name["Zelda.3ds"]["candidates"] == ["3ds"]
    assert unknown == ["mystery.zip"]
    assert not any(n.startswith(".") for n in by_name)


def test_summary_groups_by_system(tmp_path):
    touch(tmp_path / "gba" / "a.gba", 100)
    touch(tmp_path / "gba" / "b.gba", 50)
    touch(tmp_path / "c.nds", 7)
    s = summarize_games(str(tmp_path))
    groups = {g["name"]: g for g in s["groups"]}
    assert groups["gba"]["files"] == 2 and groups["gba"]["bytes"] == 150
    assert groups["nds"]["how"] == "extension"
    assert s["files"] == 3 and s["unknown"] == 0
