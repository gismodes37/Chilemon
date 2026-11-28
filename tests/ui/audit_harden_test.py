"""Contract tests for the hardening pass of the UI audit.

Static checks in the style of the other tests/ui suites: PHP and a browser are
not available in every environment, so these pin the source-level contracts.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def table_columns(schema: str, table: str) -> set[str]:
    body = re.search(
        rf"CREATE TABLE IF NOT EXISTS {table}\s*\((.*?)\);", schema, re.S
    ).group(1)
    return {line.split()[0] for line in body.strip().splitlines() if line.strip()}


def test_admin_queries_only_use_columns_from_the_schema() -> None:
    schema = read("install/sql/schema.sql")
    admin = read("public/admin.php")
    for table in ("nodes", "node_events"):
        columns = table_columns(schema, table)
        selects = [s for s in re.findall(rf"SELECT ([^\"]*?) FROM {table}\b", admin) if "COUNT(" not in s]
        assert selects, f"no column SELECT on {table} found in admin.php"
        for select in selects:
            used = {c.strip() for c in select.split(",")}
            assert used <= columns, f"{table}: {used - columns} not in schema"


def test_admin_event_rows_read_the_selected_columns() -> None:
    admin = read("public/admin.php")
    assert "$e['node_id']" not in admin
    assert "$e['username']" not in admin
    assert "$e['node_number']" in admin


def test_login_labels_are_bound_to_their_inputs() -> None:
    view = read("app/Views/auth/login.view.php")
    for field in ("username", "password"):
        assert f'<label class="form-label" for="login-{field}">' in view
        assert re.search(rf'<input[^>]*id="login-{field}"[^>]*name="{field}"', view, re.S)


def test_keyboard_focus_is_visible() -> None:
    css = read("public/assets/css/dashboard.css")
    assert re.search(r":root :focus-visible\s*\{[^}]*outline:\s*\d", css)


def test_dashboard_sections_do_not_skip_heading_levels() -> None:
    view = read("public/views/dashboard.php")
    for title in ("Accesos rápidos", "Conexión rápida", "Actividad reciente", '<i class="bi bi-cpu"></i> Sistema', "Estadísticas"):
        line = next(l for l in view.splitlines() if title in l and "<h" in l)
        assert "<h2" in line or "</h2>" in line, line.strip()
    assert '<h3 class="h5 mb-0">' not in view


def test_admin_sections_do_not_skip_heading_levels() -> None:
    admin = read("public/admin.php")
    assert "<h5" not in admin
    assert not re.search(r'<h2 class="text-', admin)


def test_dashboard_user_count_is_not_hardcoded() -> None:
    controller = read("app/Controllers/DashboardController.php")
    assert "$estadisticas['total_usuarios'] = 0;" not in controller
    assert "SELECT COUNT(*) FROM users" in controller


def test_login_and_admin_show_keyboard_focus() -> None:
    for page in ("app/Views/auth/login.view.php", "public/admin.php"):
        assert re.search(r":root :focus-visible\s*\{[^}]*outline:\s*3px solid", read(page)), page
