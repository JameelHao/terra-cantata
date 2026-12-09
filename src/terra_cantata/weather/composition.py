"""Album-independent effect contracts and seek-safe weather composition.

This module produces control values, not rendered pixels. Renderer bindings are
explicit so an unavailable world-space effect cannot silently become an overlay.
"""

import hashlib
import math
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from .cloud_passage import smooth


def seconds(value):
    return value if isinstance(value, Fraction) else Fraction(str(value))


@dataclass(frozen=True)
class Parameter:
    name: str
    default: float
    minimum: float
    maximum: float

    def check(self, value):
        if not math.isfinite(value) or not self.minimum <= value <= self.maximum:
            raise ValueError(f"Parameter {self.name} is outside its declared range")


@dataclass(frozen=True)
class EffectType:
    id: str
    version: str
    role: str
    space: str
    layer: str
    parameters: tuple[Parameter, ...] = ()
    capabilities: tuple[str, ...] = ()

    def resolve(self, values):
        fields = {p.name: p for p in self.parameters}
        if values.keys() - fields.keys():
            raise ValueError(f"Unknown parameters for {self.id}: {values.keys() - fields.keys()}")
        result = []
        for name, field in sorted(fields.items()):
            value = float(values.get(name, field.default))
            field.check(value)
            result.append((name, value))
        return tuple(result)


class EffectRegistry:
    def __init__(self):
        self._effects = {}

    def register(self, effect):
        if effect.id in self._effects:
            raise ValueError(f"Effect already registered: {effect.id}")
        if not effect.id or not effect.version or not effect.role:
            raise ValueError("Effects need stable identity, version and semantic role")
        layers = {"world_3d": {"world"}, "screen_2d": {"behind_content", "in_front_of_content"}}
        if effect.space not in layers or effect.layer not in layers[effect.space]:
            raise ValueError("Effect space and composition layer disagree")
        if len({p.name for p in effect.parameters}) != len(effect.parameters):
            raise ValueError("Duplicate effect parameter")
        effect.resolve({})
        self._effects[effect.id] = effect

    def get(self, effect_id):
        if effect_id not in self._effects:
            raise ValueError(f"Effect is not registered: {effect_id}")
        return self._effects[effect_id]

    def replacement(self, original, replacement_id):
        target = self.get(replacement_id)
        if (target.role, target.space, target.layer) != (
            original.role,
            original.space,
            original.layer,
        ):
            raise ValueError("Replacement must preserve the effect's role, space and layer")
        return target


@dataclass(frozen=True)
class Component:
    instance_id: str
    effect: EffectType
    strength: float
    parameters: tuple[tuple[str, float], ...]


@dataclass(frozen=True)
class EffectSample:
    instance_id: str
    effect_id: str
    effect_version: str
    role: str
    space: str
    layer: str
    strength: float
    parameters: tuple[tuple[str, float], ...]
    time_seconds: float
    seed: int
    capabilities: tuple[str, ...]


@dataclass(frozen=True)
class Track:
    source: Component
    target: Component
    begin: Fraction
    end: Fraction


@dataclass(frozen=True)
class Pulse:
    component: Component
    begin: Fraction
    peak: Fraction
    release: Fraction
    end: Fraction


@dataclass(frozen=True)
class WeatherFrame:
    source_state: str
    target_state: str
    phase: str
    effects: tuple[EffectSample, ...]
    content_ready: bool
    weather_settled: bool

    @property
    def active_effects(self):
        return tuple(effect for effect in self.effects if effect.strength > 0)


@dataclass(frozen=True)
class WeatherPlan:
    source_state: str
    target_state: str
    recipe_id: str
    start: Fraction
    lead_end: Fraction
    duration: Fraction
    content_open: Fraction
    seed: int
    tracks: tuple[Track, ...]
    pulses: tuple[Pulse, ...]
    fingerprint: str

    def evaluate(self, time):
        time = seconds(time)
        relative = time - self.start
        samples = []

        def emit(component, strength, parameters):
            effect = component.effect
            # Stable instance IDs and absolute time preserve wind/particle phase
            # when the same component appears in another weather recipe.
            seed = int.from_bytes(
                hashlib.sha256(f"{self.seed}:{component.instance_id}".encode()).digest()[:8], "big"
            )
            samples.append(
                EffectSample(
                    component.instance_id,
                    effect.id,
                    effect.version,
                    effect.role,
                    effect.space,
                    effect.layer,
                    float(strength),
                    parameters,
                    float(time),
                    seed,
                    effect.capabilities,
                )
            )

        for track in self.tracks:
            progress = (
                (1.0 if relative >= track.end else 0.0)
                if track.end == track.begin
                else smooth(float((relative - track.begin) / (track.end - track.begin)))
            )
            old, new = track.source, track.target
            if progress <= 0:
                strength, values = old.strength, old.parameters
            elif progress >= 1:
                strength, values = new.strength, new.parameters
            else:
                strength = old.strength + (new.strength - old.strength) * progress
                values = tuple(
                    (name, a + (b - a) * progress)
                    for (name, a), (_, b) in zip(old.parameters, new.parameters)
                )
            emit(new, strength, values)
        for pulse in self.pulses:
            entry = smooth(float((relative - pulse.begin) / (pulse.peak - pulse.begin)))
            exit = 1 - smooth(float((relative - pulse.release) / (pulse.end - pulse.release)))
            emit(
                pulse.component, pulse.component.strength * entry * exit, pulse.component.parameters
            )
        order = {"world": 0, "behind_content": 1, "in_front_of_content": 2}
        samples.sort(key=lambda sample: (order[sample.layer], sample.instance_id))
        phase = (
            "before"
            if relative < 0
            else "lead_2d"
            if relative < self.lead_end
            else "handoff"
            if relative < self.duration
            else "hold"
        )
        return WeatherFrame(
            self.source_state,
            self.target_state,
            phase,
            tuple(samples),
            relative >= self.content_open,
            relative >= self.duration,
        )

    def evaluate_frame(self, frame, fps=24):
        if not isinstance(frame, int) or seconds(fps) <= 0:
            raise ValueError("Frame must be an integer and fps positive")
        return self.evaluate(Fraction(frame, 1) / seconds(fps))


class RendererBindings:
    """Bind concrete effect implementations without importing them in the core.

    Callbacks may close over a Blender scene or a compositor. A plan is not a
    renderer; all required handlers/capabilities are checked before dispatch.
    Zero-strength samples are dispatched too, so old clouds/rain can deactivate.
    """

    def __init__(self, capabilities):
        self.capabilities = frozenset(capabilities)
        self._handlers: dict[tuple[str, str], Callable] = {}

    def bind(self, effect: EffectType, handler: Callable):
        key = (effect.id, effect.version)
        if key in self._handlers or not callable(handler):
            raise ValueError("Binding must be unique and callable")
        self._handlers[key] = handler

    def _check(self, effects):
        for effect in effects:
            effect_id = effect.effect_id if isinstance(effect, EffectSample) else effect.id
            version = effect.effect_version if isinstance(effect, EffectSample) else effect.version
            if (effect_id, version) not in self._handlers:
                raise ValueError(f"Missing renderer for {effect_id}@{version}")
            missing = set(effect.capabilities) - self.capabilities
            if missing:
                raise ValueError(f"Renderer lacks capabilities for {effect_id}: {sorted(missing)}")

    def validate_plan(self, plan):
        self._check(
            [track.target.effect for track in plan.tracks]
            + [pulse.component.effect for pulse in plan.pulses]
        )

    def dispatch(self, frame):
        self._check(frame.effects)
        return tuple(
            self._handlers[(sample.effect_id, sample.effect_version)](sample)
            for sample in frame.effects
        )
