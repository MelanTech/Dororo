"""Playback, cross-fading, layering, and mixing for Dororo animations."""

from __future__ import annotations

from dataclasses import dataclass, field

from dororo.animation.sampler import sample_track
from dororo.animation.types import (
    AnimationClip,
    AnimationEvent,
    AnimationFrame,
    AnimationPack,
    AnimationPhase,
    BlendMode,
    GraphLayer,
    GraphLayerType,
    ParameterMetadata,
    PlaybackMode,
    TargetType,
)


@dataclass
class _Player:
    clip: AnimationClip
    layer: str
    priority: int
    speed: float
    requested_weight: float
    fade_in: float
    layer_blend: BlendMode | None = None
    elapsed: float = 0.0
    age: float = 0.0
    previous_elapsed: float = 0.0
    stop_elapsed: float | None = None
    stop_duration: float = 0.0
    sequence: int = 0

    def advance(self, delta_seconds: float) -> None:
        self.previous_elapsed = self.elapsed
        delta_seconds = max(0.0, delta_seconds)
        self.age += delta_seconds
        self.elapsed += delta_seconds * self.speed
        if self.stop_elapsed is not None:
            self.stop_elapsed += delta_seconds

    def stop(self, duration: float) -> None:
        if self.stop_elapsed is None:
            self.stop_elapsed = 0.0
            self.stop_duration = max(0.0, duration)

    @property
    def finished(self) -> bool:
        if self.stop_elapsed is not None:
            return self.stop_duration == 0.0 or self.stop_elapsed >= self.stop_duration
        return (
            self.clip.playback is PlaybackMode.ONCE
            and not self.clip.hold_end
            and self.elapsed >= self.clip.duration
        )

    @property
    def sample_time(self) -> float:
        if self.clip.duration <= 0.0:
            return 0.0
        if self.clip.playback is PlaybackMode.LOOP:
            return self.elapsed % self.clip.duration
        if self.clip.playback is PlaybackMode.PING_PONG:
            cycle_time = self.elapsed % (self.clip.duration * 2.0)
            if cycle_time > self.clip.duration:
                return self.clip.duration * 2.0 - cycle_time
            return cycle_time
        return min(self.elapsed, self.clip.duration)

    @property
    def weight(self) -> float:
        weight = self.requested_weight
        if self.fade_in > 0.0:
            weight *= min(1.0, self.age / self.fade_in)
        if self.stop_elapsed is not None:
            if self.stop_duration <= 0.0:
                return 0.0
            weight *= max(0.0, 1.0 - self.stop_elapsed / self.stop_duration)
        elif (
            self.clip.playback is PlaybackMode.ONCE
            and not self.clip.hold_end
            and self.clip.fade_out > 0.0
            and self.elapsed > self.clip.duration - self.clip.fade_out
        ):
            weight *= max(0.0, (self.clip.duration - self.elapsed) / self.clip.fade_out)
        return max(0.0, min(1.0, weight))


@dataclass
class _BlendBucket:
    overrides: list[tuple[float, float]] = field(default_factory=list)
    additions: list[tuple[float, float]] = field(default_factory=list)
    multipliers: list[tuple[float, float]] = field(default_factory=list)

    def add(self, mode: BlendMode, value: float, weight: float) -> None:
        if mode is BlendMode.OVERRIDE:
            self.overrides.append((value, weight))
        elif mode is BlendMode.ADD:
            self.additions.append((value, weight))
        else:
            self.multipliers.append((value, weight))

    def apply(self, base: float) -> float:
        value = base
        total_override = sum(weight for _, weight in self.overrides)
        if total_override > 0.0:
            normalized = sum(sample * weight for sample, weight in self.overrides)
            normalized /= total_override
            value += (normalized - value) * min(1.0, total_override)
        value += sum(sample * weight for sample, weight in self.additions)
        for sample, weight in self.multipliers:
            value *= 1.0 + (sample - 1.0) * weight
        return value


class AnimationRuntime:
    """Evaluate a loaded animation pack without depending on Qt or live2d-py."""

    def __init__(
        self,
        pack: AnimationPack,
        parameter_metadata: dict[str, ParameterMetadata],
        parameter_groups: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self._pack = pack
        self._parameter_metadata = parameter_metadata
        self._parameter_groups = parameter_groups or {}
        self._players: list[_Player] = []
        self._states: dict[str, str] = {}
        self._last_targets: set[tuple[AnimationPhase, TargetType, str]] = set()
        self._sequence = 0
        self._initialize_graph()

    @property
    def clip_ids(self) -> frozenset[str]:
        """Return all stable clip IDs in the loaded pack."""
        return frozenset(self._pack.clips)

    def has_layer(
        self,
        layer_id: str,
        layer_type: GraphLayerType | None = None,
    ) -> bool:
        """Return whether the graph exposes a compatible named layer."""
        graph = self._pack.graph
        if graph is None:
            return False
        return any(
            layer.id == layer_id and (layer_type is None or layer.type is layer_type)
            for layer in graph.layers
        )

    def request_state(
        self,
        layer_id: str,
        state_id: str,
        *,
        force: bool = False,
        blend: BlendMode | None = None,
    ) -> bool:
        """Cross-fade one graph layer to a named state."""
        graph = self._pack.graph
        if graph is None:
            return False
        layer = next((item for item in graph.layers if item.id == layer_id), None)
        if (
            layer is None
            or layer.type is not GraphLayerType.STATE_MACHINE
            or state_id not in layer.states
        ):
            return False
        if not force and self._states.get(layer_id) == state_id:
            return True
        state = layer.states[state_id]
        self.play_clip(
            state.clip,
            layer=layer.id,
            priority=layer.priority,
            speed=state.speed,
            weight=layer.weight,
            blend=layer.blend if blend is None else blend,
            fade_in=layer.transition,
            fade_out_existing=layer.transition,
        )
        self._states[layer_id] = state_id
        return True

    def play_clip(
        self,
        clip_id: str,
        *,
        layer: str,
        priority: int = 0,
        speed: float = 1.0,
        weight: float = 1.0,
        blend: BlendMode | None = None,
        fade_in: float | None = None,
        fade_out_existing: float | None = None,
    ) -> bool:
        """Play a clip on a layer and fade out existing players on that layer."""
        clip = self._pack.clips.get(clip_id)
        if clip is None or speed <= 0.0:
            return False
        transition_out = clip.fade_out if fade_out_existing is None else fade_out_existing
        for player in self._players:
            if player.layer == layer:
                player.stop(transition_out)
        self._start_player(
            clip,
            layer=layer,
            priority=priority,
            speed=speed,
            weight=weight,
            blend=blend,
            fade_in=fade_in,
        )
        return True

    def trigger(self, layer_id: str) -> bool:
        """Trigger a graph one-shot layer."""
        layer = self._graph_layer(layer_id, GraphLayerType.ONE_SHOT)
        if layer is None or layer.clip is None:
            return False
        return self.play_clip(
            layer.clip,
            layer=layer.id,
            priority=layer.priority,
            speed=layer.speed,
            weight=layer.weight,
            blend=layer.blend,
            fade_in=layer.transition,
            fade_out_existing=layer.transition,
        )

    def set_blend_position(self, layer_id: str, x: float, y: float) -> bool:
        """Update the weights of a two-dimensional graph blend space."""
        layer = self._graph_layer(layer_id, GraphLayerType.BLEND_SPACE_2D)
        if layer is None:
            return False
        players = [player for player in self._players if player.layer == layer.id]
        if len(players) != len(layer.points):
            return False
        weights = self._grid_blend_weights(layer, x, y)
        for index, player in enumerate(players):
            player.requested_weight = weights.get(index, 0.0) * layer.weight
        return True

    @staticmethod
    def _grid_blend_weights(layer: GraphLayer, x: float, y: float) -> dict[int, float]:
        """Bilinearly blend a regular -1/0/1 grid with an implicit neutral center."""
        x = max(-1.0, min(1.0, x))
        y = max(-1.0, min(1.0, y))
        axis_x = {-1.0: max(-x, 0.0), 0.0: 1.0 - abs(x), 1.0: max(x, 0.0)}
        axis_y = {-1.0: max(-y, 0.0), 0.0: 1.0 - abs(y), 1.0: max(y, 0.0)}
        weights: dict[int, float] = {}
        for index, point in enumerate(layer.points):
            point_x, point_y = point.position
            if point_x not in axis_x or point_y not in axis_y:
                return AnimationRuntime._inverse_distance_weights(layer, x, y)
            weights[index] = axis_x[point_x] * axis_y[point_y]
        return weights

    @staticmethod
    def _inverse_distance_weights(
        layer: GraphLayer,
        x: float,
        y: float,
    ) -> dict[int, float]:
        """Fallback for arbitrary point clouds outside the regular head grid."""
        distances = [
            ((point.position[0] - x) ** 2 + (point.position[1] - y) ** 2, index)
            for index, point in enumerate(layer.points)
        ]
        distances.sort()
        if distances[0][0] <= 1e-12:
            return {distances[0][1]: 1.0}
        inverse_total = sum(1.0 / distance for distance, _ in distances)
        return {index: (1.0 / distance) / inverse_total for distance, index in distances}

    def _start_player(
        self,
        clip: AnimationClip,
        *,
        layer: str,
        priority: int,
        speed: float,
        weight: float,
        blend: BlendMode | None,
        fade_in: float | None,
    ) -> _Player:
        self._sequence += 1
        player = _Player(
            clip=clip,
            layer=layer,
            priority=priority,
            speed=speed,
            requested_weight=max(0.0, min(1.0, weight)),
            fade_in=clip.fade_in if fade_in is None else max(0.0, fade_in),
            layer_blend=blend,
            sequence=self._sequence,
        )
        self._players.append(player)
        return player

    def stop_layer(self, layer: str, fade_out: float = 0.0) -> None:
        """Fade out every active player on one logical layer."""
        for player in self._players:
            if player.layer == layer:
                player.stop(fade_out)
        self._states.pop(layer, None)

    def set_layer_speed(self, layer: str, speed: float) -> bool:
        """Adjust playback speed for all active players on one layer."""
        speed = max(0.05, float(speed))
        players = [
            player
            for player in self._players
            if player.layer == layer and player.stop_elapsed is None
        ]
        for player in players:
            player.speed = speed
        return bool(players)

    def stop_all(self, fade_out: float = 0.0) -> None:
        """Fade out every custom animation player."""
        for player in self._players:
            player.stop(fade_out)
        self._states.clear()

    def advance(self, delta_seconds: float) -> AnimationFrame:
        """Advance active players and return fully mixed frame values."""
        for player in self._players:
            player.advance(delta_seconds)
        events = self._collect_events(self._players)
        live_players = [player for player in self._players if not player.finished]
        frame = self._mix(live_players)
        frame.events.extend(events)
        self._players = live_players
        return frame

    def _initialize_graph(self) -> None:
        graph = self._pack.graph
        if graph is None:
            return
        for layer in graph.layers:
            if layer.type is GraphLayerType.STATE_MACHINE and layer.initial is not None:
                self.request_state(layer.id, layer.initial, force=True)
            elif layer.type is GraphLayerType.CLIP and layer.clip is not None:
                self.play_clip(
                    layer.clip,
                    layer=layer.id,
                    priority=layer.priority,
                    speed=layer.speed,
                    weight=layer.weight,
                    blend=layer.blend,
                    fade_in=layer.transition,
                )
            elif layer.type is GraphLayerType.BLEND_SPACE_2D:
                for point in layer.points:
                    clip = self._pack.clips[point.clip]
                    self._start_player(
                        clip,
                        layer=layer.id,
                        priority=layer.priority,
                        speed=layer.speed,
                        weight=0.0,
                        blend=layer.blend,
                        fade_in=0.0,
                    )
                self.set_blend_position(layer.id, 0.0, 0.0)

    def _graph_layer(
        self,
        layer_id: str,
        expected_type: GraphLayerType,
    ) -> GraphLayer | None:
        graph = self._pack.graph
        if graph is None:
            return None
        return next(
            (
                layer
                for layer in graph.layers
                if layer.id == layer_id and layer.type is expected_type
            ),
            None,
        )

    def _mix(self, players: list[_Player]) -> AnimationFrame:
        layers: dict[
            tuple[int, str], dict[tuple[AnimationPhase, TargetType, str], _BlendBucket]
        ] = {}
        for player in sorted(players, key=lambda item: item.sequence):
            player_weight = player.weight
            if player_weight <= 0.0:
                continue
            layer_buckets = layers.setdefault((player.priority, player.layer), {})
            for track in player.clip.tracks:
                weight = player_weight * self._track_weight(player, track.fade_in, track.fade_out)
                if weight <= 0.0:
                    continue
                sampled = sample_track(track, player.sample_time)
                target_ids = self._expand_target(track.target.type, track.target.id)
                for target_id in target_ids:
                    key = (track.phase, track.target.type, target_id)
                    layer_buckets.setdefault(key, _BlendBucket()).add(
                        player.layer_blend or track.blend, sampled, weight
                    )

        values: dict[tuple[AnimationPhase, TargetType, str], float] = {}
        for layer_key in sorted(layers):
            for target_key, bucket in layers[layer_key].items():
                base = values.get(target_key, self._default_value(target_key[1], target_key[2]))
                values[target_key] = bucket.apply(base)

        current_targets = set(values)
        for stale_target in self._last_targets - current_targets:
            values[stale_target] = self._default_value(stale_target[1], stale_target[2])
        self._last_targets = current_targets

        frame = AnimationFrame()
        for (phase, target_type, target_id), value in values.items():
            value = self._clamp(target_type, target_id, value)
            if target_type in {TargetType.PARAMETER, TargetType.PARAMETER_GROUP}:
                destination = (
                    frame.pre_parameters
                    if phase is AnimationPhase.PRE_PHYSICS
                    else frame.post_parameters
                )
            elif target_type is TargetType.PART_OPACITY:
                destination = (
                    frame.pre_parts if phase is AnimationPhase.PRE_PHYSICS else frame.post_parts
                )
            else:
                destination = (
                    frame.pre_transforms
                    if phase is AnimationPhase.PRE_PHYSICS
                    else frame.post_transforms
                )
            destination[target_id] = value
        return frame

    def _collect_events(self, players: list[_Player]) -> list[AnimationEvent]:
        events: list[AnimationEvent] = []
        for player in players:
            clip = player.clip
            if not clip.events or clip.duration <= 0.0:
                continue
            if clip.playback is PlaybackMode.LOOP:
                previous_loop = int(player.previous_elapsed / clip.duration)
                current_loop = int(player.elapsed / clip.duration)
                for loop_index in range(previous_loop, current_loop + 1):
                    start = player.previous_elapsed - loop_index * clip.duration
                    end = player.elapsed - loop_index * clip.duration
                    events.extend(event for event in clip.events if start < event.time <= end)
            elif clip.playback is PlaybackMode.ONCE:
                events.extend(
                    event
                    for event in clip.events
                    if player.previous_elapsed < event.time <= player.elapsed
                )
        return events

    def _expand_target(self, target_type: TargetType, target_id: str) -> tuple[str, ...]:
        if target_type is TargetType.PARAMETER_GROUP:
            return self._parameter_groups.get(target_id, ())
        return (target_id,)

    def _default_value(self, target_type: TargetType, target_id: str) -> float:
        if target_type in {TargetType.PARAMETER, TargetType.PARAMETER_GROUP}:
            metadata = self._parameter_metadata.get(target_id)
            return metadata.default if metadata is not None else 0.0
        if target_type is TargetType.PART_OPACITY:
            return 1.0
        if target_id in {"scale_x", "scale_y"}:
            return 1.0
        return 0.0

    def _clamp(self, target_type: TargetType, target_id: str, value: float) -> float:
        if target_type in {TargetType.PARAMETER, TargetType.PARAMETER_GROUP}:
            metadata = self._parameter_metadata.get(target_id)
            if metadata is not None:
                return max(metadata.minimum, min(metadata.maximum, value))
        elif target_type is TargetType.PART_OPACITY:
            return max(0.0, min(1.0, value))
        return value

    @staticmethod
    def _track_weight(
        player: _Player,
        fade_in: float | None,
        fade_out: float | None,
    ) -> float:
        weight = 1.0
        if fade_in is not None and fade_in > 0.0:
            weight *= min(1.0, player.age / fade_in)
        if (
            fade_out is not None
            and fade_out > 0.0
            and player.clip.playback is PlaybackMode.ONCE
            and not player.clip.hold_end
            and player.elapsed > player.clip.duration - fade_out
        ):
            weight *= max(0.0, (player.clip.duration - player.elapsed) / fade_out)
        return weight
