"""Downloading battle sprites over a bad connection: a try that fails is
repeated, the blob gives way to the sprite when it arrives, and the game is
never held up for long. A little server on this machine plays the internet."""
import io
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")
import pygame  # noqa: E402

from pkmn.game import sprites                       # noqa: E402
from pkmn.game.assets import Assets                 # noqa: E402

RED = (200, 40, 40)


@pytest.fixture(scope="module", autouse=True)
def _pygame():
    pygame.init()
    pygame.display.set_mode((32, 32))
    yield
    pygame.quit()


@pytest.fixture(scope="module")
def png():
    surf = pygame.Surface((96, 96), pygame.SRCALPHA)
    surf.fill((*RED, 255), (28, 28, 40, 40))
    out = io.BytesIO()
    pygame.image.save(surf, out, "a.png")
    return out.getvalue()


class Server:
    """Answers from `script`, one entry a request, then with `png` for good.
    An entry is a status, (status, headers), bytes, or seconds to wait."""

    def __init__(self, png):
        self.png, self.script, self.asked = png, [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.asked.append(self.path)
                step = outer.script.pop(0) if outer.script else outer.png
                if isinstance(step, float):
                    time.sleep(step)
                    step = outer.png
                status, headers, body = 200, {}, b"no"
                if isinstance(step, bytes):
                    body = step
                elif isinstance(step, tuple):
                    status, headers = step
                else:
                    status = step
                try:
                    self.send_response(status)
                    for k, v in headers.items():
                        self.send_header(k, v)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def server(png, tmp_path, monkeypatch):
    s = Server(png)
    monkeypatch.setattr(sprites, "BW", s.url)
    monkeypatch.setattr(sprites, "FETCH_ENABLED", True)
    monkeypatch.delenv("PKMN_NO_SPRITE_FETCH", raising=False)
    monkeypatch.setattr(sprites, "RETRY", (.05, .1))
    monkeypatch.setattr(sprites, "_downloads", {})
    monkeypatch.setattr(sprites, "_poor", False)
    monkeypatch.setattr(sprites, "_hold_until", 0.0)
    monkeypatch.setenv("PKMN_SPRITE_CACHE", str(tmp_path))
    yield s
    s.http.shutdown()
    s.http.server_close()


def until(what, seconds=5.0):
    """Ask again and again, as a scene that is drawn every frame does."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(.01)
    raise AssertionError("it never came")


def is_real(surf):
    return surf.get_at(surf.get_rect().center)[:3] == RED


def test_a_working_connection_shows_no_blob(server, tmp_path):
    a = Assets("game/assets")
    assert is_real(a.battler("spinarak", "Spinarak", dex=167))
    assert server.asked == ["/167.png"]
    assert is_real(a.battler("flaaffy", "Flaaffy", dex=180, back=True))
    assert server.asked == ["/167.png", "/back/180.png"]
    assert (tmp_path / "gen5" / "back" / "180.png").exists()


def test_a_failed_download_is_tried_again_and_saved(server, tmp_path, capfd):
    server.script = [500, 503]
    a = Assets("game/assets")

    def fit():
        return a.battler_fit("spinarak", "Spinarak", (300, 300), dex=167)

    def icon():
        return a.icon("spinarak", "Spinarak", 40, dex=167)

    assert not is_real(fit()) and not is_real(icon())
    assert a.coming("spinarak", dex=167)
    until(lambda: is_real(fit()))
    assert not a.coming("spinarak", dex=167)
    assert is_real(icon())                  # every size of it, not only one
    assert len(server.asked) == 3
    assert (tmp_path / "gen5" / "front" / "167.png").read_bytes() == server.png
    assert not list(tmp_path.rglob("*.tmp"))
    said = capfd.readouterr().err
    assert "front/167.png: HTTP Error 500" in said       # the reason is told
    assert "front/167.png: here now" in said
    # the next game finds it on the disk
    assert is_real(Assets("game/assets").battler("spinarak", "S", dex=167))
    assert len(server.asked) == 3


def test_a_slow_download_does_not_hold_up_the_game(server, monkeypatch):
    monkeypatch.setattr(sprites, "PATIENCE", .1)
    server.script = [.6]
    a = Assets("game/assets")
    t = time.monotonic()
    for _ in range(5):                      # waited for once, not every frame
        assert not is_real(a.battler("venonat", "Venonat", dex=48))
    assert time.monotonic() - t < .4
    until(lambda: is_real(a.battler("venonat", "Venonat", dex=48)))
    assert server.asked == ["/48.png"]      # the one download, not a second


def test_a_slow_connection_is_waited_for_once(server, monkeypatch):
    monkeypatch.setattr(sprites, "PATIENCE", .1)
    server.script = [.3] * 4
    t = time.monotonic()
    assert [sprites.sprite_path(d) for d in (1, 2)] == [None] * 2
    assert time.monotonic() - t < .19
    until(lambda: sprites.sprite_path(1) and sprites.sprite_path(2))
    t = time.monotonic()                    # here, but it took too long
    assert sprites.sprite_path(3) is None
    assert time.monotonic() - t < .09
    until(lambda: sprites.sprite_path(3))


def test_nothing_is_waited_for_while_downloads_fail(server, monkeypatch):
    server.script = [500]
    assert sprites.sprite_path(1) is None
    server.script = [.5, .5, .5]
    t = time.monotonic()
    assert [sprites.sprite_path(d) for d in (2, 3, 4)] == [None] * 3
    assert time.monotonic() - t < .3
    until(lambda: sprites.sprite_path(2) and sprites.sprite_path(3)
          and sprites.sprite_path(4))
    server.script = [.2]
    assert sprites.sprite_path(5)           # it works again: waited for


def test_menus_do_not_wait(server):
    server.script = [.4] * 6
    a = Assets("game/assets")
    t = time.monotonic()
    for d in range(1, 7):
        a.icon(f"mon{d}", "M", 40, dex=d)
    assert time.monotonic() - t < .3
    until(lambda: all(is_real(a.icon(f"mon{d}", "M", 40, dex=d))
                      for d in range(1, 7)))


def test_a_sprite_that_does_not_exist_is_asked_for_once(server):
    server.script = [404]
    a = Assets("game/assets")
    for _ in range(3):
        assert not is_real(a.battler("nomon", "N", dex=9999))
        time.sleep(.1)
    assert server.asked == ["/9999.png"]
    assert not sprites.coming(9999)
    assert is_real(a.battler("abra", "Abra", dex=63))    # others still come


def test_only_a_whole_picture_is_saved(server, tmp_path):
    server.script = [b"<html>Sign in to this network</html>", server.png[:-20]]
    assert sprites.sprite_path(63) is None
    assert not list(tmp_path.rglob("*.png"))
    until(lambda: sprites.sprite_path(63))
    assert len(server.asked) == 3


def test_a_server_that_asks_for_a_pause_gets_it(server):
    server.script = [(429, {"Retry-After": "1"})]
    t = time.monotonic()
    assert sprites.sprite_path(1) is None
    for d in (1, 2, 3):                     # no other sprite is asked for
        assert sprites.sprite_path(d) is None
    time.sleep(.3)
    assert sprites.sprite_path(2) is None and len(server.asked) == 1
    until(lambda: sprites.sprite_path(1) and sprites.sprite_path(2))
    assert time.monotonic() - t > .9


def test_a_damaged_file_is_downloaded_again(server, tmp_path, monkeypatch):
    path = tmp_path / "gen5" / "front" / "63.png"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")                   # the computer lost power
    monkeypatch.setattr(sprites, "FETCH_ENABLED", False)
    a = Assets("game/assets")
    assert not is_real(a.battler("abra", "Abra", dex=63))
    assert path.exists()                    # offline it is left alone
    monkeypatch.setattr(sprites, "FETCH_ENABLED", True)
    a = Assets("game/assets")
    until(lambda: is_real(a.battler("abra", "Abra", dex=63)))
    assert path.read_bytes() == server.png


def test_a_folder_that_cannot_be_written_does_not_stop_the_game(
        server, tmp_path, monkeypatch):
    (tmp_path / "file").write_bytes(b"")
    monkeypatch.setenv("PKMN_SPRITE_CACHE", str(tmp_path / "file"))
    a = Assets("game/assets")
    assert not is_real(a.battler("abra", "Abra", dex=63))
    assert sprites.coming(63)


def test_scenes_take_a_sprite_that_arrives_on_the_way(server, monkeypatch):
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.evolution import EvolutionScene
    from pkmn.game.raising import HatchScene
    from pkmn.game.scene import Game
    monkeypatch.setattr(sprites, "PATIENCE", 0)
    g = Game(headless=True, mute=True)
    mon = PokemonState.generate(g.data, "bulbasaur", 16)
    server.script = [500] * 4
    ev = EvolutionScene(g, mon, "ivysaur")
    assert not is_real(ev._old_sprite) and not is_real(ev._new_sprite)

    def frame():
        ev.update()
        ev.draw(g.canvas)
        return is_real(ev._old_sprite) and is_real(ev._new_sprite)
    until(frame)
    assert ev._white_new.get_size() == ev._new_sprite.get_size()

    server.script = [500]
    egg = HatchScene(g, PokemonState.generate(g.data, "pichu", 1))
    assert not is_real(egg.sprite)
    until(lambda: egg.update() or is_real(egg.sprite))
