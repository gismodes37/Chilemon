"""
Behaviour of the wrapper's EchoLink verbs, which run as root on the node.

The real script runs against scratch copies of the two Asterisk files and a fake
`asterisk` binary that remembers whether the module is loaded.

Run with: python -m pytest tests/install/echolink_wrapper_test.py -v
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WRAPPER = (ROOT / "bin" / "chilemon-rpt").read_text(encoding="utf-8")

ECHOLINK = """; header
[el0]
call = INVALID\t; Change this!
pwd = INVALID\t; Change this!
name = YOUR NAME
qth = INVALID
email = INVALID
node = 000000
maxstns = 20
astnode = 1999
; deny = w6xxx
#tryinclude "custom/echolink.conf"
"""
MODULES = """[modules]
autoload = no
noload  = chan_dahdi.so
noload  = chan_echolink.so               ; Echolink Channel Driver
require = chan_iax2.so
"""
ACCOUNT = {
    "call": "CA2ABC-L",
    "pwd": "S3cr&t=/x",
    "name": "Juan Perez",
    "qth": "La Serena, Chile",
    "email": "ca2abc@example.com",
    "node": "123456",
}
FAKE_ASTERISK = """#!/bin/bash
state="$(dirname "$0")/loaded"
echo "$2" >> "$(dirname "$0")/calls"
case "$2" in
    "module show like"*)
        [ -e "$state" ] && echo "chan_echolink.so  Echolink Channel Driver  0  Running  core"
        echo "modules loaded" ;;
    "module load"*) [ -e "$(dirname "$0")/broken" ] || touch "$state" ;;
    "module unload"*) [ -e "$(dirname "$0")/stuck" ] || rm -f "$state" ;;
esac
"""


def _posix(path: Path) -> str:
    value = path.as_posix()
    if re.match(r"^[A-Za-z]:/", value):
        return "/mnt/" + value[0].lower() + value[2:]
    return value


class Node:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.echolink = tmp / "echolink.conf"
        self.modules = tmp / "modules.conf"
        self._write(self.echolink, ECHOLINK)
        self._write(self.modules, MODULES)
        self._write(tmp / "asterisk", FAKE_ASTERISK)
        base = _posix(tmp)
        script = WRAPPER
        for old, new in (
            ("/usr/sbin/asterisk", f"{base}/asterisk"),
            ("/etc/asterisk/", f"{base}/"),
            ("/run/chilemon-echolink.lock", f"{base}/lock"),
        ):
            assert old in script
            script = script.replace(old, new)
        self._write(tmp / "wrapper", script)
        subprocess.run(["bash", "-c", f"chmod +x '{base}/asterisk'"], check=True)

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8", newline="\n")

    def run(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
        result = subprocess.run(
            ["bash", _posix(self.tmp / "wrapper"), *args],
            input=stdin.encode(), capture_output=True,
        )
        result.out = result.stdout.decode().splitlines()
        return result

    def save(self, **changes: str) -> subprocess.CompletedProcess:
        fields = {**ACCOUNT, **changes}
        return self.run(
            "echolink-save", "61916",
            stdin="".join(f"{k}={v}\n" for k, v in fields.items()),
        )


@pytest.fixture
def node(tmp_path: Path) -> Node:
    return Node(tmp_path)


def test_save_writes_only_the_account_and_loads_the_module(node: Node) -> None:
    result = node.save()
    assert result.returncode == 0, result.stderr
    assert result.out == ["loaded=1", "restart_needed=0"]
    assert node.echolink.read_text() == """; header
[el0]
call = CA2ABC-L
pwd = S3cr&t=/x
name = Juan Perez
qth = La Serena, Chile
email = ca2abc@example.com
node = 123456
astnode = 61916
maxstns = 20
; deny = w6xxx
#tryinclude "custom/echolink.conf"
"""
    assert node.modules.read_text() == """[modules]
load = chan_echolink.so
autoload = no
noload  = chan_dahdi.so
require = chan_iax2.so
"""
    assert (node.tmp / "echolink.conf.chilemon-orig").read_text() == ECHOLINK
    assert (node.tmp / "modules.conf.chilemon-orig").read_text() == MODULES
    assert not list(node.tmp.glob(".chilemon.*"))


def test_status_never_reveals_the_password(node: Node) -> None:
    assert node.run("echolink-status").out[-3:] == ["has_password=0", "enabled=0", "loaded=0"]
    saved = node.save()
    status = node.run("echolink-status")
    assert status.out == [
        "call=CA2ABC-L", "node=123456", "name=Juan Perez", "qth=La Serena, Chile",
        "email=ca2abc@example.com", "has_password=1", "enabled=1", "loaded=1",
    ]
    for output in (saved, status):
        assert ACCOUNT["pwd"].encode() not in output.stdout + output.stderr
    assert ACCOUNT["pwd"] not in (node.tmp / "calls").read_text()


def test_an_empty_password_keeps_the_stored_one(node: Node) -> None:
    assert node.save(pwd="").returncode == 1
    assert node.echolink.read_text() == ECHOLINK
    node.save()
    assert node.save(pwd="", name="Ana").returncode == 0
    text = node.echolink.read_text()
    assert "pwd = S3cr&t=/x\n" in text and "name = Ana\n" in text
    assert text.count("pwd =") == 1


@pytest.mark.parametrize("field,value", [
    ("call", "CA2ABC"), ("call", "ca2abc-l"), ("call", "CA2ABC-X"), ("call", "TOOLONGCALL-L"),
    ("pwd", "a;b"), ("pwd", "a\\b"), ("pwd", "a b"), ("pwd", "x" * 16),
    ("name", "a;b"), ("name", "[x]"), ("name", ""), ("name", "x" * 32), ("name", "José"),
    ("qth", "#exec x"), ("qth", "$(id)"),
    ("email", "nope"), ("email", "a@b\r"), ("email", "a" * 30 + "@b.cl"),
    ("node", "0123"), ("node", "12345678"), ("node", "12a"),
    ("extra", "1"), ("call", "CA2ABC-L\nserver1=evil.example"),
])
def test_invalid_values_change_nothing(node: Node, field: str, value: str) -> None:
    result = node.save(**{field: value})
    assert result.returncode == 1
    assert result.stderr.decode().startswith("ERROR:")
    assert node.echolink.read_text() == ECHOLINK
    assert node.modules.read_text() == MODULES
    assert not (node.tmp / "calls").exists()


def test_the_local_node_must_be_digits(node: Node) -> None:
    assert node.run("echolink-save", "1; id").returncode == 1
    assert node.echolink.read_text() == ECHOLINK


def test_saving_again_reloads_the_module(node: Node) -> None:
    node.save()
    (node.tmp / "calls").unlink()
    node.save(name="Ana")
    actions = [c for c in (node.tmp / "calls").read_text().splitlines() if "show" not in c]
    assert actions == ["module unload chan_echolink.so", "module load chan_echolink.so"]


def test_reports_when_a_restart_is_needed(node: Node) -> None:
    (node.tmp / "broken").touch()
    assert node.save().out == ["loaded=0", "restart_needed=1"]
    (node.tmp / "broken").unlink()
    node.save()
    (node.tmp / "stuck").touch()
    assert node.save().out == ["loaded=1", "restart_needed=1"]
    assert node.run("echolink-disable").out == ["loaded=1", "restart_needed=1"]


@pytest.mark.parametrize("pwd", ["abc=", "=", "ab==", "=abc"])
def test_passwords_with_equal_signs_are_stored_whole(node: Node, pwd: str) -> None:
    assert node.save(pwd=pwd).returncode == 0
    assert f"\npwd = {pwd}\n" in node.echolink.read_text()


@pytest.mark.parametrize("modules", [None, "load = x.so\n"])
def test_a_broken_modules_conf_leaves_the_account_untouched(node: Node, modules) -> None:
    node.modules.unlink()
    if modules is not None:
        node._write(node.modules, modules)
    result = node.save()
    assert result.returncode == 1
    assert "modules.conf" in result.stderr.decode()
    assert node.echolink.read_text() == ECHOLINK


def test_enabled_but_not_loaded_is_reported(node: Node) -> None:
    (node.tmp / "broken").touch()
    node.save()
    assert node.run("echolink-status").out[-2:] == ["enabled=1", "loaded=0"]
    node.run("echolink-disable")
    assert node.run("echolink-status").out[-2:] == ["enabled=0", "loaded=0"]


def test_keys_written_in_another_case_are_replaced(node: Node) -> None:
    node._write(node.echolink, "[el0]\nCall = OLD\nPWD = old\n")
    node.save()
    text = node.echolink.read_text()
    assert "OLD" not in text and "old" not in text


def _as_root(node: Node, prepare: str, inspect: str) -> str:
    """Run a save as namespace root on tmpfs, where modes and links are real."""
    account = "".join(f"{k}={v}\n" for k, v in ACCOUNT.items())
    base = _posix(node.tmp)
    script = f"""
set -e
mount -t tmpfs tmpfs /srv 2>/dev/null || {{ echo SKIP; exit 0; }}
cp '{base}'/asterisk '{base}'/echolink.conf '{base}'/modules.conf /srv/
sed 's#{base}#/srv#g' '{base}/wrapper' > /srv/wrapper
chmod 755 /srv/asterisk; chmod 644 /srv/*.conf
cd /srv
# Stand in for the node's asterisk group, which this machine does not have.
mkdir bin; printf '#!/bin/sh\n' | tee bin/getent > bin/chgrp; chmod 755 bin/*
export PATH="/srv/bin:$PATH"
{prepare}
bash wrapper echolink-save 61916 <<'ACCOUNT' || true
{account}ACCOUNT
{inspect}
"""
    path = node.tmp / "root.sh"
    node._write(path, script)
    result = subprocess.run(
        ["bash", "-c", f"unshare -rm true || {{ echo SKIP; exit; }}; unshare -rm bash '{_posix(path)}' 2>&1"],
        capture_output=True,
    )
    output = result.stdout.decode()
    if "SKIP" in output:
        pytest.skip("user namespaces are not available: " + output)
    return output


def test_the_password_file_and_its_backup_are_not_world_readable(node: Node) -> None:
    output = _as_root(node, "", "stat -c '%n %a' *.conf *.chilemon-orig; ls -A")
    assert "echolink.conf 640" in output
    assert "echolink.conf.chilemon-orig 640" in output
    assert "modules.conf 644" in output
    assert ".chilemon." not in output


def test_symlinks_are_never_followed(node: Node) -> None:
    victim = "echo secret > /srv/victim; chmod 644 /srv/victim;"
    show = "stat -c '%n %a' victim; cat victim"
    for link in ("echolink.conf.chilemon-orig", "echolink.conf", "modules.conf"):
        output = _as_root(node, f"{victim} ln -sf /srv/victim {link}", show)
        assert "victim 644\nsecret\n" in output, link


def test_disable_keeps_the_account(node: Node) -> None:
    node.save()
    before = node.echolink.read_text()
    assert node.run("echolink-disable").out == ["loaded=0", "restart_needed=0"]
    assert node.echolink.read_text() == before
    modules = node.modules.read_text()
    assert "noload = chan_echolink.so\n" in modules
    assert modules.count("chan_echolink") == 1


def test_missing_file_is_created_and_a_foreign_layout_is_refused(node: Node) -> None:
    node.echolink.unlink()
    assert node.save().returncode == 0
    text = node.echolink.read_text()
    assert text.startswith("[el0]\ncall = CA2ABC-L\n") and "server1 = " in text
    node._write(node.echolink, "[other]\ncall = X\n")
    assert node.save().returncode == 1
    assert node.echolink.read_text() == "[other]\ncall = X\n"
