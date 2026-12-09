# Historical weather evidence

## Review outcome

The user rejected the three-place ten-second preview on 2026-12-09: Hallstatt was not overcast, and the pacing was too fast. Como and Salzburg remain user-confirmed overcast. Hallstatt now uses the existing sunlit rendering profile, inferred from the photograph, the user's exclusion of overcast and nearby station sunshine. This does not claim a completely clear sky or a measured cloud fraction at the lake.

The Hallstatt configuration inherited `snow-cold-air`, which maps to `overcast`, without a weather observation. This is an unsupported visual choice and must not be reused for the next render. Ground snow is independent of cloudiness and active snowfall.

The encoded preview gave the three fully visible photographs 26, 27 and 26 frames at 24 fps: approximately 1.1 seconds each. The revised preview code now allocates exactly 24 seconds and reserves three uninterrupted seconds per photograph without foreground cloud banks. Entrance, photo hold and exit use separate timing segments. The revised 24-second movie has been rendered and verified; see [the preview](journey-preview.md).

## Live API investigation

Five data requests succeeded without API keys: three Open-Meteo daily hourly series, and two GeoSphere requests containing four station series. Raw responses, request URLs, retrieval times and SHA-256 hashes are in `artifacts/historical-weather-research/requests.json`. The normalized findings are in `research-summary.json` in that directory. A separate station-metadata response records names, coordinates, elevations, units and quality codes.

| Provider | Use | Qualification |
| --- | --- | --- |
| [Open-Meteo Historical Weather](https://open-meteo.com/en/docs/historical-weather-api) | Cross-country hourly cloud layers, sunshine, radiation, wind and precipitation | Model archive/reanalysis; not a measurement at the photograph's location. The prototype explicitly requests ECMWF IFS, approximately 9 km. |
| [GeoSphere Austria hourly station data](https://data.hub.geosphere.at/en/dataset/klima-v2-1h?lang=en) | Austrian station sunshine, radiation and precipitation with quality flags | Station observations; distance and elevation still matter, particularly in Alpine valleys. |
| [Meteostat point hourly](https://meteostat.net/docs/api/point/hourly) | Possible additional station comparison outside Austria | The JSON service requires a RapidAPI key. Model substitution defaults to enabled; disable it for observation-only comparisons. Researched, not called in this investigation. |

Open-Meteo's personal evaluation/prototype tier can be used without a key. Recheck its [usage terms](https://open-meteo.com/en/pricing) before offering a commercial application. Preserve attribution for Open-Meteo and GeoSphere with the cached evidence.

Queried photo dates: Como 2025-12-07, Salzburg 2026-01-24 and Hallstatt 2026-01-25. All three original local photographs have `DateTimeOriginal`, but no `OffsetTimeOriginal` or GPS IFD data. Dates are camera-recorded calendar dates; their location association comes from the itinerary, not EXIF GPS.

| Place | Recorded camera time | Inferred destination time |
| --- | --- | --- |
| Como | 2025-12-07 23:02:33 | 2025-12-07 16:02:33 CET |
| Salzburg | 2026-01-24 21:40:58 | 2026-01-24 14:40:58 CET |
| Hallstatt | 2026-01-25 17:13:45 | 2026-01-25 10:13:45 CET |

On 2026-12-09 the user explicitly requested inference from camera timestamps and visible daylight. All six original photographs were visually reviewed. Asia/Shanghai is the working camera-clock hypothesis: it places the preview photographs between the cached local sunrise and sunset, and converts the sunlit Turin photograph from 22:21 camera time to 16:21 CEST. The local-clock interpretation places Como and Salzburg in the night and Hallstatt after sunset. Daylight alone does not uniquely prove UTC+8; the manifest labels it `inferred_from_photo_daylight`, not user-confirmed or EXIF-provided. The input file records each photo hash, timestamp, conversion and visual observation. ZoneInfo handles winter and summer offsets.

### Findings that affect the design

- Bad Goisern station 9 is approximately 6.67 km from the configured Hallstatt coordinate. On 2026-01-25, its hour ending at 10:00 Europe/Vienna reports 0.6 hours of sunshine; the hour ending at 11:00 reports 1.0 hour. The sunshine quality flag is 10, meaning automatically checked. These are 36 and 60 minutes in the preceding hourly intervals. They are nearby observations, not proof of the exact conditions at the lake when the photo was taken.
- Bad Ischl station 132, approximately 16.03 km away, also reports sunshine during that morning. Salzburg Freisaal station 145, approximately 1.20 km from the Salzburg coordinate, reports zero sunshine for the inspected daylight hours on 2026-01-24. Zero sunshine alone does not establish a precise cloud-cover category.
- The Hallstatt IFS archive returns high total cloud cover and code 3 during hours which also have modeled direct radiation and sunshine. It selects a grid coordinate approximately north of the target village. A single categorical code is insufficient to author the lighting, low clouds and foreground curtain.
- Do not replace the user's Hallstatt correction with the model's overcast code. Keep the disagreement visible in the evidence review. Under the documented timezone hypothesis, the Hallstatt capture lies in the 10:00–11:00 CET interval: Bad Goisern reports 1.0 hour of sunshine with quality flag 10. The raw IFS code 3 remains unchanged in the evidence, and its conflict with the sunlit interpretation is explicit.

## Integration contract

Keep historical data acquisition outside the existing weather-animation core. The current core already accepts a target weather state independently of photographs.

1. **Capture identity:** photo hash, camera timestamp, explicit camera timezone, documented photo-based hypothesis or EXIF offset, destination timezone, location source and coordinates. Missing timezone or unknown date precision blocks automatic hourly selection.
2. **Provider adapters:** an Open-Meteo model adapter and a GeoSphere station adapter return a common evidence envelope. Record provider, model/station ID, requested and returned coordinates, distance, elevation, UTC timestamp, units, quality flags, retrieval time and raw-response hash.
3. **Evidence resolver:** retain user observations and exclusions as independent constraints. Flag conflicts instead of silently replacing either the API data or user recollection. Missing data remains unknown. An unsupported WMO code is not mapped to sunny or overcast by default.
4. **Weather intent:** only resolved evidence produces the chosen condition plus separate cloud-layer coverage, direct/diffuse light, precipitation phase, wind and time-of-day parameters. A renderer-supported approximation must be marked as an approximation. Snow depth never triggers falling snow by itself.
5. **Existing animation adapters:** the preview now uses the resolved condition to drive shared terrain/cloud lighting and the coordinated 2D and native 3D effects. Continuous weather metrics remain recorded evidence rather than calibrated physical shader inputs. Preserve arrival-before-weather, the 2D lead, the native 3D reveal, and unobscured geographic flights. Use wind consistently for clouds, flags and precipitation.
6. **Offline render input:** render from a frozen, reviewed weather manifest; never query the network per frame. Changes to selected weather or lighting invalidate the affected native scene/frame cache.

For timing, instant variables and previous-hour totals must retain different semantics. Discrete weather codes must not be interpolated as numbers. Sunshine and precipitation are hourly intervals, not exact capture-second observations. Request epoch timestamps and convert using IANA timezones, keeping daylight-saving ambiguity explicit.

## Current boundary

The Open-Meteo request builder/client, capture-time normalization, cache verification, evidence resolver and preview integration are implemented in `weather/history.py`, `tools/prepare_weather_history.py` and `tools/build_journey_preview.py`. GeoSphere hour-ending station observations are selected for the interval containing the inferred capture time, with distances, units and quality flags retained. Station-to-weather classification is not automatic; the reviewed Hallstatt interpretation requires the recorded nearby sunshine support. A changed time assumption is rechecked against that evidence. Compatible supported model conditions can be selected automatically once the capture time is resolved. Conflicts and unsupported conditions remain unresolved.

The camera timezone hypothesis and Hallstatt sunlit interpretation are now recorded in `examples/alps-six-stops/weather-inputs.json`. All three preview destinations have frozen evidence and pass preparation. Como remains user-confirmed overcast despite a model drizzle code; Salzburg is consistent with overcast and zero nearby sunshine. No provider values have been rewritten. The historical six-place film pipeline has not been migrated to these evidence controls or shared preview lighting. The rejected ten-second MP4 remains a historical output. The corrected 24-second preview is rendered and verified with the frozen evidence; the full six-place film remains pending.
