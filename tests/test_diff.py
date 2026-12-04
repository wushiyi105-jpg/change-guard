from __future__ import annotations

from change_guard.app.diff import parse_diff


def test_parse_add_remove_and_line_numbers():
    text = """diff --git a/app.py b/app.py
index 1111111..2222222 100644
--- a/app.py
+++ b/app.py
@@ -1,3 +1,3 @@
 def cancel(order_id):
-    return order_id
+    return str(order_id)
 
"""
    files = parse_diff(text)
    assert len(files) == 1
    file = files[0]
    assert file.path == "app.py"
    assert file.additions == 1
    assert file.deletions == 1
    assert file.hunks[0].old_start == 1
    assert file.hunks[0].new_start == 1
    assert [line.kind for line in file.hunks[0].lines] == ["context", "remove", "add", "context"]


def test_parse_added_and_deleted_files():
    text = """diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+ONE = 1
+TWO = 2
diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1,1 +0,0 @@
-OLD = 1
"""
    files = parse_diff(text)
    assert [(file.path, file.status) for file in files] == [("new.py", "added"), ("old.py", "deleted")]
    assert files[0].additions == 2
    assert files[1].deletions == 1
