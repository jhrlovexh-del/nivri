import pytest

from nivri.voice import Voice


class Decoder:
    def create_stream(self):
        return object()


def test_closed_by_default_and_sessions_do_not_mix(tmp_path):
    start = dict(op="voice_start")
    with pytest.raises(ValueError):
        Voice(None).action(start)
    voice = Voice(tmp_path)
    with pytest.raises(ValueError):
        voice.action(start)
    voice.decoder = Decoder()
    first = voice.action(start)
    with pytest.raises(ValueError):
        voice.action(start)
    with pytest.raises(ValueError):
        voice.action(dict(op="voice_chunk", index=1, final=True, pcm="", **first))
    assert voice.action(dict(op="voice_cancel", **first))["stopped"]
    second = voice.action(start)
    voice._expire(first["session"], 0)
    with pytest.raises(ValueError):
        voice.action(dict(op="voice_cancel", **first))
    assert second["session"] == voice.session
    voice._expire(second["session"], 0)
    assert voice.stream is None
