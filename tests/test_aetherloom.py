import asyncio
import json
import sys
from pathlib import Path

import pytest
from aiohttp import web

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from rpg_framework.core.backends import LLMAuthError
from rpg_framework.core.backends.openai_compatible import (
    OpenAICompatibleEngine,
    _close_open_brackets,
    _object_span,
    _repair_punctuation,
    _salvage_actions,
)
from rpg_framework.core.compiler import PromptCompiler, _trim_excerpt
from rpg_framework.core.config import Settings
from rpg_framework.core.schema import InventoryItem, Quest, StateDelta, Turn
from rpg_framework.core.state import StateManager, format_delta_summary
from rpg_framework.tui.app import App
from rpg_framework.tui.widgets.narrative import render_inline_markdown
from rpg_framework.tui.widgets.stat_pane import StatPane


# --- JSON repair helpers ----------------------------------------------------

def test_object_span_complete_and_truncated():
    assert _object_span('prefix {"a": 1} suffix') == '{"a": 1}'
    assert _object_span('prefix {"a": 1, "b": "cut') == '{"a": 1, "b": "cut'
    assert _object_span("no braces here") == ""


def test_repair_punctuation_commas():
    broken = '{\n  "xp_gained": 10,\n  "actions": ["a", "b",]\n}'
    assert json.loads(_repair_punctuation(broken)) == {"xp_gained": 10, "actions": ["a", "b"]}

    missing = '{\n  "xp_gained": 10\n  "actions": ["a"]\n}'
    assert json.loads(_repair_punctuation(missing)) == {"xp_gained": 10, "actions": ["a"]}


def test_close_open_brackets_drops_partial_string():
    truncated = '{"xp_gained": 5, "actions": ["run", "wai'
    repaired = json.loads(_close_open_brackets(truncated))
    assert repaired == {"xp_gained": 5, "actions": ["run"]}


def test_salvage_actions_from_corrupt_json():
    corrupt = '{broken: stuff, "actions": ["run", "hide"], trailing garbage'
    assert _salvage_actions(corrupt) == ["run", "hide"]


def test_extract_json_lossy_flag(tmp_path):
    engine = OpenAICompatibleEngine(Settings(config_dir=str(tmp_path)))

    # Code fence + trailing comma recovers cleanly without lossy flag
    data = engine._extract_json('```json\n{"xp_gained": 5,}\n```')
    assert data == {"xp_gained": 5}
    assert engine._parse_lossy is False

    # Truncated object recovers partial state and marks lossy
    data = engine._extract_json('{"xp_gained": 5, "actions": ["go", "wa')
    assert data == {"xp_gained": 5, "actions": ["go"]}
    assert engine._parse_lossy is True

    # Missing JSON entirely
    assert engine._extract_json("just prose") == {}
    assert engine._parse_lossy is True


# --- StateManager -----------------------------------------------------------

def test_apply_delta_clears_quest_and_encounter_only_when_explicitly_null():
    sm = StateManager()
    sm.apply_delta(StateDelta(
        current_quest=Quest(title="T", objective="O", completed=False),
        active_encounter="A roaming drone",
    ))
    assert sm.state.world.current_quest is not None
    assert sm.state.world.active_encounter == "A roaming drone"

    # Omitted fields stay untouched
    sm.apply_delta(StateDelta(xp_gained=5))
    assert sm.state.world.current_quest is not None
    assert sm.state.world.active_encounter == "A roaming drone"

    # Explicit null clears both
    sm.apply_delta(StateDelta.model_validate({"current_quest": None, "active_encounter": None}))
    assert sm.state.world.current_quest is None
    assert sm.state.world.active_encounter is None


def test_apply_delta_clamps_negative_maxes_level_and_xp():
    sm = StateManager()
    sm.apply_delta(StateDelta(
        level_change=-10,
        max_health_change=-500,
        max_mana_change=-500,
        max_stamina_change=-500,
        xp_gained=-50,
    ))
    c = sm.state.character
    assert c.level == 1
    assert c.max_health == 1 and c.health == 1
    assert c.max_mana == 1 and c.mana == 1
    assert c.max_stamina == 1 and c.stamina == 1
    assert c.xp == 0


def test_save_load_utf8_roundtrip(tmp_path):
    sm = StateManager()
    sm.SAVE_DIR = tmp_path
    sm.state.world.location_description = "M. Vance — roof array ✓ 🌿"
    sm.save("utf8test")

    sm2 = StateManager()
    sm2.SAVE_DIR = tmp_path
    sm2.load("utf8test")
    assert sm2.state.world.location_description == "M. Vance — roof array ✓ 🌿"


def test_record_turn_false_does_not_advance_turn_count():
    sm = StateManager()
    sm.apply_delta(StateDelta(narrative="Answer", character_name="Kael"), record_turn=False)
    assert sm.state.character.name == "Kael"
    assert sm.state.world.turn_count == 0
    assert sm.state.world.narrative_history == []


def test_checkpoint_and_rollback():
    sm = StateManager()
    sm.checkpoint("first move")
    sm.state.world.turns.append(Turn(user_input="first move", narrative="result"))
    sm.apply_delta(StateDelta(health_change=-10))
    assert sm.state.character.health == 90
    assert sm.rollback() == "first move"
    assert sm.state.character.health == 100
    assert sm.state.world.turns == []


# --- PromptCompiler ---------------------------------------------------------

def test_trim_excerpt_word_boundary():
    text = "alpha beta gamma delta epsilon"
    assert _trim_excerpt(text, 100) == text
    trimmed = _trim_excerpt(text, 17)
    assert trimmed == "alpha beta gamma..."


def test_story_so_far_preserves_full_150_word_turn_in_chronological_order():
    sm = StateManager()
    long_turn = ("You step across the rusted terrace. " * 18) + "A hidden brass valve glints by the hatch."
    sm.state.world.turns = [
        Turn(user_input="Look around", narrative=long_turn),
        Turn(user_input="Walk north", narrative="You reach the northern parapet."),
    ]
    story = PromptCompiler()._fmt_story_so_far(sm.state)
    assert "A hidden brass valve glints by the hatch." in story
    assert "oldest to newest" in story
    assert story.index("Look around") < story.index("Walk north")


def test_first_turn_note_only_on_opening_turn():
    sm = StateManager()
    compiler = PromptCompiler()
    p0 = compiler.compile(sm.state, "wake up", profile="lean")
    assert "This is the very first turn" in p0
    sm.state.world.current_location = "Rooftop Garden"
    p1 = compiler.compile(sm.state, "look", profile="lean")
    assert "This is the very first turn" not in p1


# --- OpenAICompatibleEngine over real aiohttp SSE ---------------------------

async def _serve_sse(raw_bytes_chunks: list[bytes], status: int = 200):
    async def handler(request):
        if status != 200:
            return web.json_response({"error": {"message": "API key expired."}}, status=status)
        resp = web.StreamResponse(status=200, headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for chunk in raw_bytes_chunks:
            await resp.write(chunk)
        await resp.write_eof()
        return resp

    app = web.Application()
    app.router.add_post("/v1/chat/completions", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, f"http://127.0.0.1:{port}/v1"


def test_engine_handles_split_utf8_and_delimiter_and_done(tmp_path):
    async def run():
        payload = (
            "Wind hums — a soft echo 🌿.\n"
            "---JSON---\n"
            '{"location_change": "Spire", "actions": ["Climb"]}'
        )
        # Emit SSE events, then slice raw bytes right through a multibyte UTF-8 char
        events = []
        for i in range(0, len(payload), 5):
            evt = {"model": "test-model", "choices": [{"delta": {"content": payload[i:i + 5]}}]}
            events.append(f"data: {json.dumps(evt, ensure_ascii=False)}\n\n")
        events.append("data: [DONE]\n\n")
        events.append('data: {"choices": [{"delta": {"content": "SHOULD_NOT_APPEAR"}}]}\n\n')
        raw = "".join(events).encode("utf-8")
        # Force 1-byte / 17-byte cuts across UTF-8 sequences
        chunks = [raw[i:i + 17] for i in range(0, len(raw), 17)]

        runner, base_url = await _serve_sse(chunks)
        try:
            settings = Settings(
                config_dir=str(tmp_path),
                llm_provider="custom",
                llm_base_url=base_url,
                llm_api_key="test",
                llm_model="test-model",
                debug_log=str(tmp_path / "debug.log"),
            )
            engine = OpenAICompatibleEngine(settings)
            streamed = []
            delta = None
            async for item in engine.generate("prompt"):
                if "narrative" in item:
                    streamed.append(item["narrative"])
                if "delta" in item:
                    delta = item["delta"]
            full_narrative = "".join(streamed)
            assert "---JSON---" not in full_narrative
            assert "SHOULD_NOT_APPEAR" not in full_narrative
            assert "🌿" in full_narrative
            assert "—" in full_narrative
            assert delta.location_change == "Spire"
            assert delta.actions == ["Climb"]
        finally:
            await runner.cleanup()

    asyncio.run(run())


def test_engine_raises_llm_auth_error_on_401(tmp_path):
    async def run():
        runner, base_url = await _serve_sse([], status=401)
        try:
            settings = Settings(
                config_dir=str(tmp_path),
                llm_provider="custom",
                llm_base_url=base_url,
                llm_api_key="bad",
                llm_model="test-model",
                debug_log=str(tmp_path / "debug.log"),
            )
            engine = OpenAICompatibleEngine(settings)
            with pytest.raises(LLMAuthError, match="API key expired"):
                async for _ in engine.generate("prompt"):
                    pass
        finally:
            await runner.cleanup()

    asyncio.run(run())


# --- App integration (Textual run_test) -------------------------------------

def test_app_failed_turn_leaves_no_phantom_turn(tmp_path, monkeypatch):
    async def run():
        runner, base_url = await _serve_sse([], status=401)
        try:
            monkeypatch.setattr(StateManager, "SAVE_DIR", tmp_path / "saves")
            orig_load = Settings.load

            @classmethod
            def patched_load(cls, config_dir: str = str(tmp_path)):
                s = orig_load.__func__(cls, str(tmp_path))
                s.llm_provider = "custom"
                s.llm_base_url = base_url
                s.llm_api_key = "bad"
                s.llm_model = "test-model"
                s.debug_log = str(tmp_path / "debug.log")
                return s

            monkeypatch.setattr(Settings, "load", patched_load)

            app = App()
            async with app.run_test(size=(100, 35)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.1)
                await app._process_input("Wake up")
                await pilot.pause(0.1)
                assert app.state_manager.get_state().world.turns == []
                assert not app.state_manager.can_rollback()
                assert app._last_failed_input == "Wake up"
        finally:
            await runner.cleanup()

    asyncio.run(run())


def test_app_slash_command_boundaries_and_name_intent(tmp_path, monkeypatch):
    async def run():
        seen_prompts = []

        async def handler(request):
            body = await request.json()
            seen_prompts.append(body["messages"][0]["content"])
            reply = 'Done.\n---JSON---\n{"character_name": "Hard", "actions": ["Continue"]}'
            resp = web.StreamResponse(status=200, headers={"Content-Type": "text/event-stream"})
            await resp.prepare(request)
            evt = {"model": "test-model", "choices": [{"delta": {"content": reply}}]}
            await resp.write(f"data: {json.dumps(evt)}\n\n".encode("utf-8"))
            await resp.write(b"data: [DONE]\n\n")
            await resp.write_eof()
            return resp

        web_app = web.Application()
        web_app.router.add_post("/v1/chat/completions", handler)
        runner = web.AppRunner(web_app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]

        try:
            monkeypatch.setattr(StateManager, "SAVE_DIR", tmp_path / "saves")
            orig_load = Settings.load

            @classmethod
            def patched_load(cls, config_dir: str = str(tmp_path)):
                s = orig_load.__func__(cls, str(tmp_path))
                s.llm_provider = "custom"
                s.llm_base_url = f"http://127.0.0.1:{port}/v1"
                s.llm_api_key = "test"
                s.llm_model = "test-model"
                s.debug_log = str(tmp_path / "debug.log")
                return s

            monkeypatch.setattr(Settings, "load", patched_load)

            app = App()
            async with app.run_test(size=(100, 35)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.1)

                # Unknown prefix collision should NOT trigger /name or /ask
                await app._process_input("/nameplate")
                await pilot.pause(0.05)
                assert seen_prompts == []
                rendered = "\n".join(str(w.render()) for w in app._get_narrative().children if hasattr(w, "render"))
                assert "Unknown command: /nameplate" in rendered

                # Bare /name should print usage, not call LLM
                await app._process_input("/name")
                await pilot.pause(0.05)
                assert seen_prompts == []
                rendered = "\n".join(str(w.render()) for w in app._get_narrative().children if hasattr(w, "render"))
                assert "Usage: /name <value>" in rendered

                # /name Hard is now deterministic: updates name instantly, zero LLM calls, keeps actions
                app._get_actions().set_actions(["Keep exploring"])
                await app._process_input("/name Hard")
                await pilot.pause(0.05)
                assert seen_prompts == []
                assert app.state_manager.get_state().character.name == "Hard"
                assert app._get_actions().actions == ["Keep exploring"]

                # /difficulty validates enum values deterministically
                await app._process_input("/difficulty impossible")
                await pilot.pause(0.05)
                assert seen_prompts == []
                rendered = "\n".join(str(w.render()) for w in app._get_narrative().children if hasattr(w, "render"))
                assert "Usage: /difficulty" in rendered

                await app._process_input("/difficulty hard")
                await pilot.pause(0.05)
                assert seen_prompts == []
                assert app.state_manager.get_state().config.difficulty.value == "hard"

                # /playstyle works deterministically too
                await app._process_input("/playstyle tactical")
                await pilot.pause(0.05)
                assert seen_prompts == []
                assert app.state_manager.get_state().config.playstyle.value == "tactical"
        finally:
            await runner.cleanup()

    asyncio.run(run())


def test_render_inline_markdown_escapes_and_styles():
    assert render_inline_markdown("A *quiet* hall and **bold** door") == "A [italic]quiet[/italic] hall and [bold]bold[/bold] door"
    assert render_inline_markdown("A ***stark*** warning") == "A [bold italic]stark[/bold italic] warning"
    assert render_inline_markdown("[red]not markup[/red] and *unmatched") == "\\[red]not markup\\[/red] and *unmatched"


def test_format_delta_summary_and_multi_item_inventory():
    delta = StateDelta.model_validate({
        "health_change": -4,
        "stamina_change": -6,
        "xp_gained": 15,
        "inventory_added": [
            {"name": "Lamp", "quantity": 1},
            {"name": "Vellum", "quantity": 2},
        ],
        "key_facts_added": ["Fact A", "Fact B"],
        "current_quest": {"title": "Lower Stacks", "objective": "Escape", "completed": True},
    })
    summary = format_delta_summary(delta)
    assert "−4 HP" in summary
    assert "−6 STM" in summary
    assert "+15 XP" in summary
    assert "+ Lamp" in summary
    assert "+ Vellum x2" in summary
    assert "+ 2 facts noted" in summary
    assert "✓ Lower Stacks" in summary

    sm = StateManager()
    sm.apply_delta(delta)
    assert [i.name for i in sm.state.character.inventory] == ["Lamp", "Vellum"]
    assert sm.state.world.key_facts == ["Fact A", "Fact B"]


def test_stat_pane_bars_encounter_and_journal():
    sm = StateManager()
    sm.state.character.health = 25
    sm.state.world.active_encounter = "Shelf Stalker"
    sm.state.world.key_facts = ["Do not answer the creak."]
    pane = StatPane()
    pane.update_state(sm.state)
    rendered = pane._build()
    assert "█" in rendered and "░" in rendered
    assert "25/100" in rendered
    assert "Shelf Stalker" in rendered
    assert "Journal" in rendered
    assert "Turn 0" in rendered


def test_settings_key_source(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("rpg_framework.core.config._keychain_password", lambda _: "")
    s = Settings(config_dir=str(tmp_path), llm_api_key="")
    assert s.key_source() == "missing"
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    assert s.key_source() == "env (OPENROUTER_API_KEY)"
    s.llm_api_key = "inline-dummy"
    assert s.key_source() == "inline (config.json)"


def test_app_quick_number_pick_and_replay_preserves_summary(tmp_path, monkeypatch):
    async def run():
        reply = 'Steps echo on *wet stone*.\n---JSON---\n{"location_change": "Cistern", "xp_gained": 10, "actions": ["Light the lamp", "Listen quietly"]}'
        evt = {"model": "test-model", "choices": [{"delta": {"content": reply}}]}
        raw = (f"data: {json.dumps(evt)}\n\ndata: [DONE]\n\n").encode("utf-8")
        runner, base_url = await _serve_sse([raw])
        try:
            monkeypatch.setattr(StateManager, "SAVE_DIR", tmp_path / "saves")
            orig_load = Settings.load

            @classmethod
            def patched_load(cls, config_dir: str = str(tmp_path)):
                s = orig_load.__func__(cls, str(tmp_path))
                s.llm_provider = "custom"
                s.llm_base_url = base_url
                s.llm_api_key = "test"
                s.llm_model = "test-model"
                s.debug_log = str(tmp_path / "debug.log")
                return s

            monkeypatch.setattr(Settings, "load", patched_load)

            app = App()
            async with app.run_test(size=(110, 35)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.1)
                await app._process_input("Descend")
                await pilot.pause(0.1)

                turn = app.state_manager.get_state().world.turns[-1]
                assert turn.location == "Cistern"
                assert "+10 XP" in turn.summary

                # Replay keeps location header, summary pill, and separator
                app._get_narrative().replay_history(app.state_manager.get_state())
                await pilot.pause(0.05)
                lines = [str(w.render()) for w in app._get_narrative().children if hasattr(w, "render")]
                assert any("Cistern" in l for l in lines)
                assert any("+10 XP" in l for l in lines)
                assert any("────" in l for l in lines)
                assert "[1]" in str(app._get_actions().render())
        finally:
            await runner.cleanup()

    asyncio.run(run())


def test_app_places_location_header_before_narrative(tmp_path, monkeypatch):
    async def run():
        reply = 'Rain hammers the glass.\n---JSON---\n{"location_change": "Glass Spire", "actions": ["Wait"]}'
        evt = {"model": "test-model", "choices": [{"delta": {"content": reply}}]}
        raw = (f"data: {json.dumps(evt)}\n\ndata: [DONE]\n\n").encode("utf-8")
        runner, base_url = await _serve_sse([raw])
        try:
            monkeypatch.setattr(StateManager, "SAVE_DIR", tmp_path / "saves")
            orig_load = Settings.load

            @classmethod
            def patched_load(cls, config_dir: str = str(tmp_path)):
                s = orig_load.__func__(cls, str(tmp_path))
                s.llm_provider = "custom"
                s.llm_base_url = base_url
                s.llm_api_key = "test"
                s.llm_model = "test-model"
                s.debug_log = str(tmp_path / "debug.log")
                return s

            monkeypatch.setattr(Settings, "load", patched_load)

            app = App()
            async with app.run_test(size=(100, 35)) as pilot:
                await pilot.press("enter")
                await pilot.pause(0.1)
                await app._process_input("Look outside")
                await pilot.pause(0.1)
                lines = [str(w.render()) for w in app._get_narrative().children if hasattr(w, "render")]
                loc_idx = next(i for i, l in enumerate(lines) if "Glass Spire" in l)
                nar_idx = next(i for i, l in enumerate(lines) if "Rain hammers" in l)
                assert loc_idx < nar_idx
        finally:
            await runner.cleanup()

    asyncio.run(run())
