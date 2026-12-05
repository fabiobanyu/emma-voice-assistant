import os
import time

from jarvis.pc import FileIndex, explorer_search_uri, known_folder


def make_tree(tmp_path):
    (tmp_path / "Kuliah" / "Deep Learning").mkdir(parents=True)
    (tmp_path / "Kuliah" / "Deep Learning" / "laporan_capstone_final.pdf").write_text("x")
    (tmp_path / "Kuliah" / "catatan capstone.docx").write_text("x")
    (tmp_path / "Capstone").mkdir()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "capstone.js").write_text("x")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "capstone").write_text("x")
    return tmp_path


def built(tmp_path):
    root = make_tree(tmp_path / "data")
    index = FileIndex([root], tmp_path / "index.txt")
    index.build()
    return index, root


def test_index_finds_files_and_folders_by_all_words(tmp_path):
    index, root = built(tmp_path)
    found = index.search("laporan capstone")
    assert found == [str(root / "Kuliah" / "Deep Learning" / "laporan_capstone_final.pdf")]


def test_index_skips_node_modules_and_hidden_dirs(tmp_path):
    index, root = built(tmp_path)
    rel = [p[len(str(root)):] for p in index.search("capstone", limit=20)]
    assert rel and not any("node_modules" in p or ".git" in p for p in rel)


def test_index_ranks_exact_name_first_and_filters_kind(tmp_path):
    index, root = built(tmp_path)
    assert index.search("capstone")[0] == str(root / "Capstone")
    assert set(index.search("capstone", kind="file")) == {
        str(root / "Kuliah" / "catatan capstone.docx"),
        str(root / "Kuliah" / "Deep Learning" / "laporan_capstone_final.pdf"),
    }
    assert index.search("capstone", kind="folder") == [str(root / "Capstone")]


def test_index_prefers_recent_files_among_equal_matches(tmp_path):
    root = tmp_path / "d"
    root.mkdir()
    old, new = root / "tugas_a.pdf", root / "tugas_b.pdf"
    old.write_text("x")
    new.write_text("x")
    past = time.time() - 86400 * 30
    os.utime(old, (past, past))
    index = FileIndex([root], tmp_path / "i.txt")
    index.build()
    assert index.search("tugas")[0] == str(new)


def test_index_partial_word_match_when_no_full_match(tmp_path):
    index, root = built(tmp_path)
    assert str(root / "Kuliah" / "Deep Learning" / "laporan_capstone_final.pdf") in index.search("laporan akhir capstone")


def test_search_before_build_returns_empty(tmp_path):
    assert FileIndex([tmp_path], tmp_path / "none.txt").search("x") == []


def test_known_folder_aliases(tmp_path):
    home = tmp_path
    assert known_folder("downloads", home) == str(home / "Downloads")
    assert known_folder("Unduhan", home) == str(home / "Downloads")
    assert known_folder("dokumen", home) == str(home / "Documents")
    assert known_folder("drive D", home) == "D:\\"
    assert known_folder("this pc", home) == "shell:MyComputerFolder"
    assert known_folder("folder tugas", home) is None


def test_explorer_search_uri_encodes_query_and_locations():
    uri = explorer_search_uri("laporan akhir", ["D:\\", "C:\\Users\\me"])
    assert uri == "search-ms:query=laporan%20akhir&crumb=location:D%3A%5C&crumb=location:C%3A%5CUsers%5Cme"
