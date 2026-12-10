"""Compile state pairs and authored transition recipes into immutable plans."""

import copy
import hashlib
import json
from dataclasses import asdict

from .composition import (
    Component,
    EffectRegistry,
    EffectType,
    Parameter,
    Pulse,
    Track,
    WeatherPlan,
    seconds,
)


def _strength(value):
    result = float(value)
    if not 0 <= result <= 1:
        raise ValueError("Component strength must be between zero and one")
    return result


class WeatherLibrary:
    def __init__(self, specification):
        self._spec = copy.deepcopy(specification)
        if self._spec["version"] != "1":
            raise ValueError("Unsupported weather library version")
        self.registry = EffectRegistry()
        for item in self._spec["effects"]:
            parameters = tuple(
                Parameter(name, value["default"], value["min"], value["max"])
                for name, value in sorted(item.get("parameters", {}).items())
            )
            self.registry.register(
                EffectType(
                    item["id"],
                    item["version"],
                    item["role"],
                    item["space"],
                    item["layer"],
                    parameters,
                    tuple(item.get("capabilities", [])),
                )
            )
        self.states = tuple(self._spec["states"])
        self._routes = {}
        for route in self._spec["routes"]:
            pair = (route["from"], route["to"])
            if pair in self._routes or any(state not in self.states for state in pair):
                raise ValueError(f"Duplicate or unknown weather route: {pair}")
            if route["recipe"] not in self._spec["recipes"]:
                raise ValueError("Unknown transition recipe")
            self._routes[pair] = route["recipe"]
        for old in self.states:
            for new in self.states:
                if old != new and (old, new) not in self._routes:
                    raise ValueError(f"Missing directed weather transition: {old} -> {new}")
        for state in self.states:
            self._components(state, {}, frozenset())

    def _component(self, instance_id, value, replacements):
        original = self.registry.get(value["effect"])
        effect = (
            self.registry.replacement(original, replacements[instance_id])
            if instance_id in replacements
            else original
        )
        return Component(
            instance_id,
            effect,
            _strength(value["strength"]),
            effect.resolve(value.get("parameters", {})),
        )

    def _components(self, state, replacements, disabled):
        definition = self._spec["states"][state]
        components = {
            key: self._component(key, value, replacements)
            for key, value in definition["components"].items()
            if key not in disabled
        }
        active = [component for component in components.values() if component.strength > 0]
        if {component.effect.space for component in active} != {"screen_2d", "world_3d"}:
            raise ValueError(f"Weather {state} needs both 2D and 3D components")
        required = set(definition["required_roles"])
        if required - {component.effect.role for component in active}:
            raise ValueError(f"Weather {state} is missing required roles")
        return components

    def cloud_coverage(self, state):
        """Coverage of the state's native terrain clouds, 0 when it has none."""
        for value in self._spec["states"][state]["components"].values():
            if value["effect"] == "world.cloud_volume":
                return float(value.get("parameters", {}).get("coverage", 0))
        return 0.0

    def compile(self, source, target, *, at=0, seed=1, replacements=None, disabled=()):
        if source not in self.states or target not in self.states:
            raise ValueError("Source and target must be explicit known weather states")
        return self._compile(
            source, target, at=at, seed=seed, replacements=replacements, disabled=disabled
        )

    def compile_entry(self, target, *, at=0, seed=1, replacements=None, disabled=()):
        """Enter the first scene without inventing a previous weather observation."""
        if target not in self.states:
            raise ValueError("Target must be an explicit known weather state")
        return self._compile(
            None, target, at=at, seed=seed, replacements=replacements, disabled=disabled
        )

    def _compile(self, source, target, *, at, seed, replacements, disabled):
        start = seconds(at)
        if start < 0 or not isinstance(seed, int):
            raise ValueError("Start must be nonnegative and seed an integer")
        replacements, disabled = dict(replacements or {}), frozenset(disabled)
        old = self._components(source, replacements, disabled) if source else {}
        new = self._components(target, replacements, disabled)
        entry_recipes = {
            "sunny": "break_clouds",
            "partly_cloudy": "gather_clouds",
            "overcast": "gather_clouds",
            "rain": "rain_entry",
            "snow": "snow_entry",
        }
        recipe_id = (
            entry_recipes[target]
            if source is None
            else "continue"
            if source == target
            else self._routes[(source, target)]
        )
        recipe = self._spec["recipes"][recipe_id]
        lead, duration, content_open = (
            seconds(recipe[key])
            for key in ("lead_seconds", "duration_seconds", "content_open_seconds")
        )
        if not 0 <= lead <= content_open <= duration or (source != target and lead <= 0):
            raise ValueError("Recipe must lead with 2D, then open content and settle")
        windows = recipe.get("windows", {})
        tracks = []
        for key in sorted(old.keys() | new.keys()):
            a, b = old.get(key), new.get(key)
            component = b or a
            if a and b and a.effect != b.effect:
                raise ValueError("A stable component instance cannot silently change effect type")
            # A born/dying component retains its own shape/speed parameters;
            # only its contribution grows or decays. Rain never morphs into snow.
            a = a or Component(key, b.effect, 0, b.parameters)
            b = b or Component(key, a.effect, 0, a.parameters)
            default = [0, 0] if source == target else recipe[component.effect.space + "_window"]
            begin, end = map(seconds, windows.get(component.effect.role, default))
            if not 0 <= begin <= end <= duration:
                raise ValueError("Invalid component change window")
            if a != b and begin == end:
                raise ValueError("Changing weather components needs a nonzero blend window")
            if component.effect.space == "world_3d" and begin < lead:
                raise ValueError("New 3D weather cannot change before the 2D lead")
            tracks.append(Track(a, b, begin, end))
        pulses = []
        pulse_ids = set()
        for value in recipe.get("pulses", []):
            key = value["instance_id"]
            if key in old or key in new or key in pulse_ids:
                raise ValueError("Transient and persistent component IDs must be distinct")
            pulse_ids.add(key)
            if key in disabled:
                continue
            component = self._component(key, value, replacements)
            if component.effect.space != "screen_2d":
                raise ValueError("Opening pulses must be 2D effects")
            begin, peak, release, end = map(seconds, value["envelope"])
            if not 0 <= begin < peak <= release < end <= duration:
                raise ValueError("Invalid transition pulse envelope")
            pulses.append(Pulse(component, begin, peak, release, end))
        available = (
            set(old)
            | set(self._spec["states"][target]["components"])
            | {x["instance_id"] for x in recipe.get("pulses", [])}
        )
        if source:
            available |= set(self._spec["states"][source]["components"])
        if (set(replacements) | disabled) - available or set(replacements) & disabled:
            raise ValueError("Overrides must refer to enabled, known component instances")
        if source != target:
            persistent_lead = any(
                t.source.effect.space == "screen_2d" and t.begin < lead and t.source != t.target
                for t in tracks
            )
            if not persistent_lead and not any(p.begin < lead for p in pulses):
                raise ValueError("Removing these effects would leave no 2D transition lead")
        payload = {
            "library": self._spec,
            "source": source,
            "target": target,
            "start": str(start),
            "seed": seed,
            "tracks": [asdict(track) for track in tracks],
            "pulses": [asdict(pulse) for pulse in pulses],
        }
        fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode()
        ).hexdigest()
        return WeatherPlan(
            source or "entry",
            target,
            recipe_id,
            start,
            lead,
            duration,
            content_open,
            seed,
            tuple(tracks),
            tuple(pulses),
            fingerprint,
        )
