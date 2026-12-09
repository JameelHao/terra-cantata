"""Globe opening, terrain-following travel and a complete panorama ending."""

import math

import numpy as np
from mathutils import Vector

from terra_cantata.geography.surface import Globe, smooth


class JourneyCamera:
    def __init__(self, cfg, geo, prepared, data_root):
        self.cfg, self.geo, self.prepared = cfg, geo, prepared
        self.center = Vector((0, 0, -geo["radius"]))
        self.stops = cfg["stops"]
        self.positions = prepared["stops"]
        self.start = self.stops[0]["travel_start"]
        self.closing = cfg["closing_start"]
        self.regional_target = Vector(cfg["camera"]["regional_target"])
        self.regional_camera = self.regional_target + Vector(cfg["camera"]["regional_offset"])
        self.globe = Globe(geo)
        self.routes = []
        kernel = np.exp(-(np.linspace(-3, 3, 151) ** 2) / 2)
        kernel /= kernel.sum()
        for record in prepared["routes"]:
            with np.load(data_root / "assets/production-v11" / record["file"]) as data:
                paths = {k: data[k].copy() for k in data.files if k != "lonlat"}
            cameras = {
                k: np.column_stack(
                    [
                        np.convolve(np.pad(path[:, d], (75, 75), mode="edge"), kernel, mode="valid")
                        for d in range(3)
                    ]
                )
                for k, path in paths.items()
            }
            self.routes.append({"paths": paths, "camera_paths": cameras})

    def focus(self, t):
        if t < self.start:
            return 0, 0.0
        if t < self.stops[0]["arrival"]:
            p = (t - self.start) / (self.stops[0]["arrival"] - self.start)
            return self.positions[0]["region"], float(smooth((p - 0.60) / 0.40))
        if t >= self.closing:
            return self.positions[-1]["region"], 1 - float(smooth((t - self.closing) / 1.2))
        for i in range(len(self.stops) - 1, -1, -1):
            st = self.stops[i]
            if i and st["travel_start"] <= t < st["arrival"]:
                a, b = self.positions[i - 1]["region"], self.positions[i]["region"]
                p = (t - st["travel_start"]) / (st["arrival"] - st["travel_start"])
                if a == b:
                    return a, 1.0
                if p < 0.28:
                    return a, 1 - float(smooth(p / 0.28))
                if p > 0.72:
                    return b, float(smooth((p - 0.72) / 0.28))
                return 0, 0.0
            if t >= st["arrival"]:
                return self.positions[i]["region"], 1.0
        return 0, 0.0

    def stop(self, i, t):
        region, blend = self.focus(t)
        p = self.positions[i]
        return Vector(p["base"]).lerp(Vector(p["fine"]), blend if region == p["region"] else 0)

    @staticmethod
    def point(path, u):
        v = min(len(path) - 1.00001, max(0, u) * (len(path) - 1))
        i = int(v)
        a = v - i
        return Vector(path[i] * (1 - a) + path[i + 1] * a)

    def route(self, i, u, t, camera=False):
        paths = self.routes[i]["camera_paths" if camera else "paths"]
        point = self.point(paths["base"], u)
        region, blend = self.focus(t)
        return (
            point.lerp(self.point(paths[f"focus_{region}"], u), blend)
            if region and blend
            else point
        )

    def axes(self, point):
        up = (point - self.center).normalized()
        east = Vector((1, 0, 0))
        east = (east - up * east.dot(up)).normalized()
        return east, up.cross(east).normalized(), up

    def close(self, point, distance=None):
        cfg = self.cfg["camera"]
        distance = distance or cfg["close_distance"]
        east, north, up = self.axes(point)
        az, pitch = map(math.radians, (cfg["azimuth_degrees"], cfg["pitch_degrees"]))
        direction = (east * math.sin(az) + north * math.cos(az)) * math.cos(pitch) + up * math.sin(
            pitch
        )
        rotation = (-direction).to_track_quat("-Z", "Y")
        target = (
            point
            + (rotation @ Vector((1, 0, 0))) * distance * 0.09
            + (rotation @ Vector((0, 1, 0))) * distance * 0.008
        )
        return target + direction * distance, target

    def evaluate(self, t):
        if t < self.start:
            stages = self.cfg["opening"]
            hold = float(stages[0]["seconds"])
            approach = float(stages[1]["seconds"])
            front = Vector(self.globe.xyz(*self.cfg["camera"]["front_lonlat"])) - self.center
            front.normalize()
            h0 = self.geo["radius"] * self.cfg["camera"]["earth_altitude_radii"]
            if t < hold:
                return self.center + front * (self.geo["radius"] + h0), self.center
            if t < hold + approach:
                u = float(smooth((t - hold) / approach))
                direction = front.lerp(
                    (self.regional_camera - self.center).normalized(), u
                ).normalized()
                h1 = (self.regional_camera - self.center).length - self.geo["radius"]
                altitude = math.exp(math.log(h0) * (1 - u) + math.log(h1) * u)
                return self.center + direction * (self.geo["radius"] + altitude), self.center.lerp(
                    self.regional_target, u
                )
            return self.regional_camera, self.regional_target
        if t < self.stops[0]["arrival"]:
            u = float(smooth((t - self.start) / (self.stops[0]["arrival"] - self.start)))
            location, target = self.close(self.stop(0, t))
            return self.regional_camera.lerp(location, u), self.regional_target.lerp(target, u)
        if t >= self.closing:
            u = float(smooth((t - self.closing) / float(self.cfg["closing"][0]["seconds"])))
            location, target = self.close(self.stop(len(self.stops) - 1, t))
            return location.lerp(self.regional_camera, u), target.lerp(self.regional_target, u)
        for i in range(len(self.stops) - 1, -1, -1):
            stop = self.stops[i]
            if i and stop["travel_start"] <= t < stop["arrival"]:
                u = float(
                    smooth((t - stop["travel_start"]) / (stop["arrival"] - stop["travel_start"]))
                )
                point = self.route(i - 1, u, t, True)
                point += (self.stop(i - 1, t) - self.route(i - 1, 0, t, True)).lerp(
                    self.stop(i, t) - self.route(i - 1, 1, t, True), u
                )
                distance = (self.stop(i, t) - self.stop(i - 1, t)).length
                rise = min(5.0, max(1.0, distance * 0.55)) * math.sin(math.pi * u)
                return self.close(point, self.cfg["camera"]["close_distance"] + rise)
            if t >= stop["arrival"]:
                return self.close(self.stop(i, t))
        return self.close(self.stop(0, t))
