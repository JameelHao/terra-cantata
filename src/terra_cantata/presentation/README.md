# Photos, captions and the film timeline

Status: **The Traveller's Almanac is the selected direction, with an approved independent date-rotation study.** See the [motion study](../../../design/date-design-v3/MOTION.md). The six-stop host connects photo reveal signals and the date wheel. Current presentation copy is English; historical videos retain their original copy until regenerated. The older quarter wheel remains a behavioral reference.

Presentation is separate from terrain, routes and weather. A theme can change the appearance of the same itinerary without changing its facts. V12 photo borders, caption panels and timeline styling are migration references rather than mandatory defaults.

## Responsibilities

```text
presentation/
  photos/       Photo display and transitions
  captions/     English place names; descriptive and narration captions planned
  timeline/     Independent date digits, quarter drums and arrival state
  layout.py     Shared canvas, safe-area and avoidance boundaries
  themes.py     Shared typography, colors, spacing and motion
```

| Part | Inputs | Output | Boundary |
| --- | --- | --- | --- |
| photos | Asset IDs, dimensions, order, PhotoCue and theme | Layout, visibility and transitions | Does not import or alter originals or generate weather |
| captions | Text, locale, photo/visit associations and event references | Type hierarchy and visibility | Place captions implemented; narration remains future work |
| timeline | Visit dates and precision, sequence and arrivals | Date/quarter state and visited status | Film display, separate from the editor timeline |
| layout | Plans, output specification and map focus regions | Shared positions, sizes and safe areas | Must report composition conflicts rather than silently moving the camera |
| themes | Versioned visual configuration | Shared presentation settings | Separate from terrain style |

Import, EXIF, hashes, proxies and filesystem bindings belong to media. Presentation references registered assets; changing text or order does not change image files.

## Interfaces

Current implementations include `compile_wheel(project, theme) -> WheelPlan`, `WheelPlan.evaluate_frame(frame) -> WheelState` and `caption_for_stop(stop) -> PlaceCaption`. The following generalized interfaces remain proposed:

```text
plan_photos(photo_cues, asset_metadata, theme) -> PhotoPlan
plan_captions(caption_cues, locale, theme) -> CaptionPlan
plan_timeline(visits, arrival_cues, theme) -> TimelinePlan
resolve_layout(plans, canvas, reserved_regions) -> PresentationPlan
```

Blender adapters consume these plans. Module separation does not guarantee independent video passes; caching depends on actual occlusion, transparency and other dependencies.

The components share director events such as `arrival`, `photo_start`, `photo_end` and `photo_exit`, rather than maintaining separate absolute clocks. The [weather composer](../../../docs/weather-composer.md) supplies `content_ready` and `weather_settled` without reading an album. Changing a photo does not restart sustained weather. V12 photo-linked weather intervals remain a historical baseline.

## Constraints

- The current schema allows one displayed photo per clip. Multiple-photo support needs an explicit subtrack and schema change.
- Keep real date precision separate from edit time. Do not invent exact dates for quarter-only visits.
- Arrival determines current place and visited status; listing a destination does not mark it visited.
- Preserve original image aspect ratios and show the complete photograph by default. Future cropping must be explicit.
- Validate long place names, landscape photos and portrait photos.
- Rebuild only affected presentation when composition is unchanged. Camera, shared shadows and weather changes can expand invalidation.
- Keep private bindings, original photos, frames and videos outside Git.

Year, month, day and quarter drums are independent. `2026 Q1 → Q2` moves only the quarter; `2025 Q4 → 2026 Q1` moves only the changed year digit and quarter. Captions appear after arrival and collapse after departure. The English hierarchy is place name, country, then season. Exact date digits follow the same unchanged-digit rule.

Remaining design work includes multi-photo composition, portrait adaptation, descriptive caption hierarchy, common safe areas, reusable themes and editor controls.
