"""Tests for hermes_lemonade.register() — the plugin entry point.

Uses a minimal fake ctx object (no dependency on hermes-agent's registry
internals) to verify register() wires all three providers to the right
ctx methods, each exactly once, and that every registered provider
reports itself as the "lemonade" provider.
"""

from hermes_lemonade import (
    LemonadeImageGenProvider,
    LemonadeTranscriptionProvider,
    LemonadeTTSProvider,
    register,
)


class _FakeCtx:
    def __init__(self):
        self.image_gen_providers = []
        self.tts_providers = []
        self.transcription_providers = []

    def register_image_gen_provider(self, provider):
        self.image_gen_providers.append(provider)

    def register_tts_provider(self, provider):
        self.tts_providers.append(provider)

    def register_transcription_provider(self, provider):
        self.transcription_providers.append(provider)


def test_register_registers_image_gen_provider_once():
    ctx = _FakeCtx()
    register(ctx)
    assert len(ctx.image_gen_providers) == 1
    assert isinstance(ctx.image_gen_providers[0], LemonadeImageGenProvider)


def test_register_registers_tts_provider_once():
    ctx = _FakeCtx()
    register(ctx)
    assert len(ctx.tts_providers) == 1
    assert isinstance(ctx.tts_providers[0], LemonadeTTSProvider)


def test_register_registers_transcription_provider_once():
    ctx = _FakeCtx()
    register(ctx)
    assert len(ctx.transcription_providers) == 1
    assert isinstance(ctx.transcription_providers[0], LemonadeTranscriptionProvider)


def test_register_all_providers_report_lemonade_as_their_name():
    ctx = _FakeCtx()
    register(ctx)
    assert ctx.image_gen_providers[0].name == "lemonade"
    assert ctx.tts_providers[0].name == "lemonade"
    assert ctx.transcription_providers[0].name == "lemonade"
