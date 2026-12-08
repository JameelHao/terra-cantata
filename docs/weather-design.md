# Layered weather design requirements

Every weather effect must combine **native 3D weather, 2D treatment and recognizable far, middle and near depth**. Dates and captions are presentation, not weather. Static terrain alone is not a 3D weather effect.

## Cloud choreography

The user confirmed overcast weather in Como and Salzburg and required formation, entry, gathering, parting and departure in both layers.

- The 2D foreground needs recognizable banks, independent layered movement and occlusion. Haze, cloud shadows and whole-layer fades are not sufficient.
- Native terrain clouds must gather, open and leave through real space, with volume evolution, different depth/speed and mountain occlusion.
- Gathering and parting are separately authored motions. Layers share wind and phases while 2D leads and 3D performs its own subsequent action.
- An overcast reveal clears the foreground curtain while retaining low clouds. Parting does not automatically mean sunshine; do not add sunny shafts to overcast.
- Weather continuity and arrival presentation are independent. A new arrival may trigger a curtain while overcast continues; changing a photo alone does not repeat arrival.

The [16-second study](cloud-choreography.md) demonstrates these motions. Its fixed camera omitted geographic travel, so it is a study only. The complete host now reconnects the original route, flights, flags, date and photos in code. The revised complete MP4 has not yet been rendered.

Sunny holds must retain 2D light shafts and small native terrain clouds after the initial transition. Directed changes must depend on both source and target weather; reverse transitions are not the same animation played backwards. See the [weather composer](weather-composer.md).

## Spatial relationships

| Layer | Requirement |
| --- | --- |
| Native terrain weather | Clouds, fog, precipitation or spatial light belong to the terrain scene and use an appropriate scale and altitude. Foreground curtains do not replace small floating terrain clouds. |
| Around the photograph | Cloud banks, particles or light occupy distinct layers before and behind content, using occlusion, perspective, speed and distance. |
| 2D atmosphere | Light shafts, soft color, haze and near particles coordinate with the 3D state while keeping photographs and terrain legible. |

Depth layers differ in size, speed and sharpness. Native weather must remain visible after the main curtain clears and while the photograph is shown. Keep the selected English typography and independent date behavior.

## Weather directions

These directions are design constraints, not claims of final visual acceptance.

| State | Native 3D | 2D treatment |
| --- | --- | --- |
| Sunny | Directional light, mountain shading and a small amount of drifting cloud | Two or three sustained soft light shafts and restrained atmosphere |
| Partly cloudy | Sparse cloud groups with local occlusion and distinct photo-adjacent depths | Moving light/shadow and soft ambient changes |
| Snow | Volumetric clouds, fog and snow particles with depth and differing speeds | A few larger soft near flakes, cool atmosphere and photo reveal |
| Rain/fog | Appropriate native precipitation or volume fog and local lighting | Near rain streaks, wet light or layered haze |

All layers share weather state, wind, light direction and time. Weather observations remain separate from artistic presets. Snow visible in a photo does not establish active snowfall.

## Choreography and acceptance

- Preserve original map travel, trails and arrival flags. Local weather and photo effects begin after arrival.
- 2D establishes the change before new 3D weather develops. Existing weather persists until replaced; settled weather lasts until a new command or host departure.
- Recipes read source and target states. Effect types can have multiple instances and replaceable rendering styles; optional components may be disabled without breaking required layers.
- Verify visible 2D and 3D cooperation in the final video, not merely objects or pass files.
- Inspect terrain weather before the curtain, during the photo and after the curtain clears. World clouds must respond correctly to camera motion.
- Record missing cross-pass shadows or lighting interactions honestly. Screen-space treatment is not proof of physical terrain interaction.
- Continue with Blender and one sequential rendering task at a time.

## Historical implementation notes

`layered-weather-v1` had clouds around the photo but used a V11.2 base without local weather, losing terrain clouds. It remains a rejected reference.

`terrain-weather-v2` restored V12 native weather, shortened the large curtain and reduced brightness. Encoded pixels confirmed terrain clouds in six checks around two regions. Its animation order was still rejected because 3D preceded the 2D lead and it lacked a complete transition library.

The current weather core, native handlers, complete route and new cloud controller are connected in code. The latest instruction is to complete and publish code before rerendering the film. Generalized editor UI remains separate work. See [layered weather](layered-weather.md), [composition](weather-composer.md) and [cloud motion](cloud-choreography.md).
