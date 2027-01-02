# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Applying IK, grant, and external parent changes in the Bone tab is much faster and keeps the edited bone selected. Syncing bones is faster too.
- MMD Control Rig setup is faster on models with many keys, with or without animation layers.
- Select All, Mirror Pose, and picker selection in the Animator Toolset respond much faster on models that have an MMD Control Rig.
- VMD export, range bakes between the Control Rig and MMD bones, and PMX import are faster. The exported and baked motion is unchanged.
- Models and motions are now imported from Python with two plain functions, `mmd_tools.io.import_model()` and `import_vmd()`. Options are ordinary keyword arguments, their defaults no longer depend on the saved UI settings, and failures raise `MMDImportException`. They replace `ImportModelAction`, `ImportVmdAction` and their request and result classes.
- Materials, bones and morphs can be edited from Python with `update_material()`, `update_bone()` and `update_morph()` of `mmd_tools.model_editor.ModelEditor`. The MMD Editor calls the same functions.
- Rigid bodies and joints can be read, edited, created, duplicated and deleted from Python with the functions in `mmd_tools.physics`, and physics can be turned on and off with `set_physics_enabled()`. The Physics tab calls the same functions.
- Export settings are now named, typed fields of `mmd_tools.io.ExportRequest` instead of an `options` dictionary. A misspelled name raises `TypeError`.
- Public Python names now say what they do: models are passed as `model_root` everywhere, `import_vmd()` takes `bake_motion` and `bake_physics`, `ImportResult.profile` is `diagnostics`, and `SceneModelService` is `mmd_tools.scene.SceneModels`. The old names are gone; saved settings and scenes are not affected.
- More of what the windows do can be called from Python: switching arms and legs between IK and FK and baking a range on the Control Rig, physics controls, Time Editor clips, creating a model from a template, translating names, and the MMD light and camera. `parse_mmd_file()` reads PMX, PMD, VMD and VPD files without importing them.
- VPD poses can be applied from Python with `mmd_tools.io.import_vpd()`. Dropping a VPD on a model that the MMD Control Rig drives is now refused instead of posing only a few bones.
- Bones can be registered and unregistered, materials, bones and morphs reordered, and display frames edited from Python with `ModelEditor`.
- Poses can be copied, pasted, reset and mirrored from Python with `mmd_tools.pose`, morphs keyed through `get_morph_weight_plugs()`, and leg IK switched with `set_leg_ik_enabled()`. The Animator calls the same functions.
- Textures that Maya cannot load can be repaired from Python, one model at a time, with `mmd_tools.core.maya_material_utils.repair_texture_paths()`.
- More of the MMD Editor and the Control Rig, HumanIK and Time Editor windows can be used from Python: editing the model name and comments (`ModelEditor.update_model_info()`), syncing bones with the joints in the scene (`reset_bones()`), repairing group morph data, finding the joint of each controller (`read_control_joints()`), renaming and hiding groups of physics controllers, checking a model before a HumanIK preview, and checking whether clips drive a model.
- Scripts can check whether physics is on with `is_physics_enabled()`, set all morphs back to 0 with `reset_morph_weights()`, and list the characters HumanIK can copy motion from with `HumanIkSession.list_source_candidates()`.
- MMD Control Rig functions are imported from `mmd_tools.control_rig`, for example `from mmd_tools.control_rig import setup_mmd_control_rig`, instead of the `mmd_tools.core.mmd_control_rig_*` modules. The old paths are gone.
- Physics, pose and Time Editor modules moved out of `mmd_tools.core` to `mmd_tools.physics`, `mmd_tools.pose` and `mmd_tools.time_editor`. The old paths are gone.
- HumanIK functions are imported from `mmd_tools.humanik`, for example `from mmd_tools.humanik import HumanIkSession`, instead of the `mmd_tools.core.humanik_*` modules. The old paths are gone.
- `import_model()` now reads models at 0.1 scale by default. The scale is kept on the model, and VMD import, VMD export and Time Editor clips use it unless `motion_scale` is given.
- Files can be written from Python with `mmd_tools.io.export_model()`, `export_vmd()` and `export_vpd()`, which raise `MMDExportException` with the reasons when nothing was written.
- `SceneModels.find_model()` finds a model by Maya node or MMD name, and `get_joints()` returns its joints by bone name. `ModelEditor.read_material()`, `read_bone()` and `read_morph()` read one item by name or number.
- Import and export functions accept `pathlib.Path`. `import_vmd(bake_physics=True)` also bakes the motion and warns when the physics could not be used, and `bake_physics_controls()` uses the playback range by default.
- MMD Render can draw with your own `.fx` file: `mmd_tools.render.set_render_shader()` switches it while Maya is running, and a short `CustomLook` function is enough to change the look. When a shader cannot be used, the message has the file name and the compiler error.
- Added a [Python API](docs/api/index.md) reference generated from the function signatures.

### Fixed

- Renaming a bone that IK, grants, or bone connections refer to no longer makes later Bone tab edits, bone sync, and PMX export fail. Models already in that state work again.
- Syncing bones and registering a joint in the Bone tab can be undone with one Undo, and syncing keeps what is selected in the viewport. Before, the first Undo only changed the selection.
- Restoring or deleting the MMD Control Rig from Python is refused while Time Editor clips drive the model, as in the Control Rig window. Before, it reported success and the motion stopped.
- Resetting the whole pose in the Animator works on models imported with physics. Joints that physics moves are left out.
- Vertex morphs work on models with several meshes made in Maya. Before, a morph sculpted on two of them could make the export fail, and one created from Python moved vertices on every mesh.
- A refused Mirror Pose, name translation or physics controller change no longer undoes the action before it.
- Paste Pose works on legs that IK drives after a VMD import. Before, it was refused with "unsupported driver".
- Renaming Maya nodes while translating names keeps their namespace.
- A rigid body or physics joint edit that fails, for example on a locked attribute, leaves the values as they were.
- Creating the MMD camera or light is one undo step.
- Applying a VPD pose to a model with motion changes only the current frame. Before, the whole motion shifted. When a pose is refused, the warning now says why.
- Switching leg IK that has keys is visible right away instead of after the next time change.
- Importing a VMD with the existing motion cleared returns every bone to its rest position. Before, some bones and Control Rig controls kept the pose of the frame you were on.
- Importing a VMD that matches no bone or morph of the model is refused when the existing motion would be cleared, and that motion is kept. Before, only the old motion was removed.
- Importing a VMD names the bones whose motion could not be read because their names are longer than the 15 bytes VMD stores.
- VMD export warns when bones share the first 15 bytes of their names, because VMD stores them under one name.
- VMD export explains that keys before frame 0 cannot be stored. Before, it stopped with only a bone name.
- Replacing a motion keeps IK switching at its exact frame, and a motion without IK keys turns every IK on again.
- Replacing a motion on a model with a Control Rig, morphs, and the default animation layer no longer fails.
- A motion that replaces another one on a Control Rig stays on the model after the rig is restored or deleted. Before, the model went back to the first motion, and with animation layers the two were mixed.
- Clearing the existing motion removes every `VMD_Motion` layer of the model, not only the first. Setting up a Control Rig on a model with several of them explains why it is refused.
- The Control Rig can be restored and deleted after all keys of a control are deleted, and baked when no animation layer is used. Before, each of them failed.
- VPD poses move bones by the right amount on models that were not imported at scale 1. Before, both import and export ignored the scale.
- MMD Editor moves models imported at another scale by the right amount when it reads a VMD, and PMX and VMD files are written at their original size. Before, the motion was too large or small and the PMX kept the import scale. Models already in a scene keep the old behavior until they are imported again.
- Exporting an MMD camera that was imported with a motion scale writes the original distances again.
- Grant ratios, IK loop counts and IK angle limits changed on the Bone tab take effect on the rig in the scene. Before, they only reached the exported PMX. Changing the grant parent or the IK bones still needs an export and a new import, and the status bar says so.
- Hair and skirts move the same at any import scale, both in live physics and in the physics bake. Before, physics was only right for models imported at scale 1. The gravity of the physics world is in MMD units (-98) at every scale.

## [0.9.4] - 2026-12-30

### Changed

- Newly created models now apply rotation grants by default, so D bones follow FK leg rotations. Importing VMD bone motion removes live follow from that model and bakes the grants into animation keys.
- Reading the VMD you last imported again after creating physics controllers now replaces that import and keeps layers you added.
- VMD export is faster on models that have a Control Rig and animation layers.

### Fixed

**Opening scenes and importing models**

- Scenes with an MMD rig can now be opened right after Maya starts, or by double-clicking the file. Previously Maya could not find the C++ plug-in yet, so the rig's IK and rotation-grant nodes were lost. Reinstall with the drag-and-drop installer to apply this fix. (#216)
- PMX models with bones whose local axis has a zero-length X or Z vector now import with a warning instead of being refused. Those bones are imported without a local axis. (#200)

**Control Rig and HumanIK**

- MMD Control Rig controls are no longer huge on models that keep unused vertices far away from the body, such as TDA Rabbit Hole Miku. (#200)
- Restore MMD Rig in the HumanIK window no longer stops with "MMD-native ownership changed while active" after the MMD Control Rig was added or deleted. Setup in the Control Rig window is now refused with an explanation while HumanIK drives the model. (#199, #220)
- Control Rig setup keeps the pose of a motion that was imported without animation layers, and of fingers and sleeves that have a single key.
- Control Rig setup is one undo step, works when another model in the scene already has a rig, and no longer leaves duplicate curves behind.
- Restoring or deleting a Control Rig after saving and reopening the scene returns the original motion.
- Baking physics keeps the simulated pose on animation layers and eased keys. Bones that an active IK also drives are left out of the bake and named in the window.
- Physics controllers can be created on hair that is driven by its own IK.
- Baking a leg from IK to FK keeps the leg pose after a VMD import, and arm IK works on models whose arms have a bone morph.
- Mirroring all controls while IK is active no longer writes the solved leg pose onto the opposite controls.
- Refused rig operations explain the reason and the next step in the language of the window.

**VMD and VPD import**

- VMD import no longer fails on models whose bone morphs contain a zero rotation, or on IK names with characters such as circled digits.
- Bone morphs that move physics bones no longer block VMD import, VMD export or bone morph edits.
- Rotation easing is no longer lost on motions with many keys.
- Reading or replacing a motion on a model that already has one keeps rotations and morphs correct, with and without animation layers. With Clear Existing Motion, bones the new motion does not key return to their rest pose.
- VMD import without animation layers now applies IK on/off to models that have an MMD Control Rig. Previously leg IK stayed on for motions that turn it off, so the feet were in the wrong place.
- Replacing a light motion or a baked camera motion no longer adds the previous one on top.
- Morph tracks whose names were cut to 15 bytes are applied when they match exactly one morph.
- VPD import and export include bones that are driven by IK, rotation grants or bone morphs.

**VMD and PMX export**

- VMD export no longer stops on models whose bone names standard VMD cannot hold, such as Chinese names. Those bones are left out and named in a warning.
- Models that use one morph name twice can be exported. PMX keeps both morphs. VMD writes the first one and warns when the other one moves differently.
- VMD export keeps arm motion while arm IK is active, and accepts layers added to bones that have no controller.
- Camera export keeps turns past 180 degrees and the interpolation in scenes that do not run at 30 fps. Baked cameras and lights are sampled at whole VMD frames, so 24 fps and 60 fps scenes no longer skip or repeat frames.

## [0.9.3] - 2026-12-27

### Changed

- Speed up entering Control Rig editing, rig setup on models with many bones, VMD import and vertex morph offset edits by removing repeated Maya queries.

### Fixed

**Control Rig, HumanIK and motion import**

- VMD import with MMD Control Rig and animation layers no longer refuses a third motion, motions with morph keys, a second model in the scene, or a model that already had a motion before its Control Rig was built. Layers it still cannot support are named in the message. (#197, #215)
- Adding a second motion on a new layer with MMD Control Rig no longer removes the rotation interpolation of the first one, and deleting a motion's layer no longer blocks the next import or the removal of the rig.
- A Control Rig built on an existing motion can be restored or deleted after another motion was added, and a failed restore leaves the edited pose unchanged.
- HumanIK setup no longer reports a failed T-pose restore when Control Rig values were merely out of date. (#219)
- HumanIK characterizes a model from its rest pose even when a VMD is already loaded, so retargeted motion is no longer turned by the current rotation of センター and other parent bones.
- Deleting a Control Rig now also removes its physics controls and returns their keys to the bones. (#220)
- Arm IK accepts rounding-level scale differences, and otherwise names the scaled node to reset. (#220)
- VMD import keeps UV morph keys and the vertex morphs of models authored in Maya, and evaluates IK and append bones on models without a live rig.
- Deleting the only animation curve of a morph no longer disables every morph of the model.

**Poses and the Animator Toolset**

- Mirror works after a VMD import, including keys on animation layers, and keeps limbs attached when the body has moved or turned.
- Reset Pose and clearing a motion return every bone to its rest pose, including ankles on a Control Rig and joints with an orientation.
- The Animator Toolset and Display Pane list the morphs of models authored in Maya.

**PMX, VMD and VPD export**

- PMX export writes textures the right way up, preserves authored normals, and splits vertices at UV seams and hard edges.
- PMX export and the Morph tab now work on models whose mesh was edited after import. Faces with a plain Maya material are exported as a new PMX material with its color; its texture is not exported.
- Morphs left on in the scene are no longer baked into the exported PMX mesh.
- Exported texture paths are relative to the PMX file, and a texture that replaces an existing one is exported.
- PMX export warns about joints that have no rigid body instead of attaching them to another one.
- VMD export no longer stops on motion that VMD curves cannot reproduce exactly. It writes the closest curve and reports the largest difference.
- VMD export handles more Control Rig and layered motion, keeps IK disabled when its only key is on the first frame, and no longer applies IK and append twice to scenes without a live MMD rig.
- VPD and VMD use the correct rest positions for bones authored in Maya.

**Model editing, physics and scene units**

- Models, physics, VMD and VPD keep their correct size and position in scenes that do not use centimeters.
- Imported bones with a fixed or local axis, IK or grant values can be edited, and bones can be synchronized after joints are deleted.
- New, duplicated and deleted physics items take effect in the live simulation immediately, and refreshing the physics list no longer fills the undo queue.
- Models created from the template keep their knee angle limits and deform IK and D bones after the legs.
- Morph editing keeps the 表情 display frame in sync and works on models with unassigned display frame entries. Newly created morphs can be exported.
- A rejected edit no longer undoes the previous operation.
- Materials can be renamed in Japanese on Japanese Windows.

**Display and installation**

- MMD Render keeps drawing a model after its mesh is edited or a plain Maya material is assigned to its faces, instead of falling back to the standard display. This also works after saving and reopening the scene.
- The plug-in loads automatically on Maya 2024 again.
- The drag-and-drop installer now stops with a link to the releases page when it is run from GitHub's "Download ZIP", which lacks the plug-in binaries, and leaves an existing installation untouched.

## [0.9.2] - 2026-12-23

### Changed

- Reduce repeated calculations and copies during VMD import, key reduction and export. Performance varies by model and Maya version (#217).
- Reduce the time spent baking Time Editor clips and resolving channels in scenes with existing clips.
- On Windows with DirectX 11, MMD Render now transfers positions and normals on the GPU for supported single meshes. Set `MMD_TOOLS_VP2_STREAMS=0` before starting Maya to use the CPU path.
- Expand the Japanese, English and Chinese guides with screenshots and an Animator Toolset walkthrough.

## [0.9.1] - 2026-12-16

### Changed

- Interactive VMD import now offers to add a clip for models driven by the Time Editor and lets you choose the target when multiple models are available (#215).
- Reuse static control values during VMD import and check triangles for repeated vertex indices in the native mesh loader.

### Fixed

- Allow physics initialization with Control Rig arm IK by excluding its registered helper joints from skeleton validation (#213).
- Keep separate VMD motions on their own animation layers when importing with MMD Control Rig and clearing existing motion is disabled. Earlier layers no longer offset the new motion. (#197)
- Restore shoulder P controls in FK and hide them on the active arm IK side. Thigh and upper-arm controls now follow IK poses.
- Clear unkeyed master-control offsets on playback so the skeleton stays aligned with the controls. (#207)
- Let Animator Toolset paste IK poses onto an empty override layer without freezing the joint. Protect existing rotation keys. (#194)
- Keep weighted leg bones in sync with HumanIK when a model uses native IK-driven rotation grants. (#199)
- Reset physics on rewind, avoid stale poses when physics is disabled, and prevent evaluation cycles on affected IK chains. (#110, #202)
- Handle PMX files with non-finite collider rotations, repeated vertex indices in triangles, zero-length fixed axes, or zero bone morph quaternions. Exclude zero-iteration IK chains from physics evaluation. (#203, #204, #205)

## [0.9.0] - 2026-12-14

### Added
- Import VMD motion into Maya's Time Editor. Facial and lip clips can play alongside body motion.
- Bake arm and leg poses between IK and FK with editable frame ranges. The unified bake dialog also covers rig transfer and physics.

### Changed
- Updated the bundled mmd-anim runtime to v0.5.8 for faster IK evaluation and VMD scanning.
- Control Rig operations that would discard Time Editor motion now stop with a warning.
- The Control Rig picker places the combined eye control on the face and hides arm IK controls while FK is active.

### Fixed
- Use the saved bind translation for VMD keys and preserve leg IK link rotations as quaternion tracks.
- Resolve VMD proxy channels during Control Rig editing and direct VMD export, including IK enable keys on animation layers.
- Keep model morph metadata in sync when editing morphs. Adding a morph could previously prevent physics initialization (#209). Adding or reordering morphs also restores missing trailing entries from registered nodes.

### Compatibility
- Restored universal macOS plug-ins and the mmd-anim runtime alongside Windows builds for Maya 2024 through 2027. Testing in Maya on macOS is pending.

## [0.8.5] - 2026-11-06

### Fixed
- Prevented duplicate IK/append evaluation of Maya poses before physics, correcting leg collider alignment and skirt penetration.
- Applied the physics world's fixed timestep and maximum substeps to the live native solver, including same-frame setting changes.
- Removed one-substep Bullet readback latency by using the current simulated body pose.
- Corrected compound PMX rigid-body rotations and their bone bindings in both native PMX and Maya descriptor paths; joint rotation conventions remain unchanged.
- Initialized new physics worlds with native MMD gravity while preserving existing scene settings.

### Validation
- Passed the native physics release gate: collision checks and two deterministic Maya 2024 native physics bake runs.
- Verified the real-model skirt fixture on the sampled frames; this is not a guarantee of collision-free clothing for every model or motion.
- Windows binaries target Maya 2024-2027; macOS binaries remain excluded.

## [0.8.4] - 2026-11-04

### Added
- Added model discovery and skeleton inspection through SceneModelService for external plugins.
- Added PMX display-frame filtering and a display-frame view to Animator Toolset.

### Changed
- Simplified selected-model resolution, VMD export actions, and HumanIK bake calls using the playback range by default.
- Added search icons to editors and compacted Animator Toolset controls.
- Distributed Windows binaries for Maya 2024-2027 only; macOS rebuilds remain deferred.

### Fixed
- Restored HumanIK target inputs and Control Rig state when switching or detaching targets.
- Validated unresolved HumanIK writers before preview, ignored disconnected writers, and loaded required plugins before reusing MEL procedures.
- Supported the reviewed arm-IK feedback path in HumanIK.
- Preserved blended material rendering when morph alpha returns to one.
- Validated mixed bone animation routes per channel group during VMD curve fitting.
- Matched Rig knee and toe IK evaluation to Bake by preserving PMX angle-limit axes and the pre-IK effector position.

### Known Limitations
- Control Rig Bake Timeline can still reject motion that exceeds the existing curve-fitting tolerance.
- External-plugin connection and bake API work remains incomplete.
- macOS binaries are excluded from this Windows release.

## [0.8.3] - 2026-10-24

### Added
- Added physics bone controllers to Control Rig Manager for posing and animating secondary bones. Creating these controllers requires an existing Control Rig.
- Preserved physics controller animation routes during VMD import, motion clearing, and VMD export.

### Changed
- Updated the mmd-anim source, Windows runtime, and validation CLI to v0.5.3, including upstream IK and append-rotation fixes. The bundled macOS runtime still requires a rebuild.
- Reset retained IK history for each independent bake sample when native batch evaluation falls back to per-frame evaluation.
- Simplified physics controller actions and added explanatory tooltips.
- Added an Enable Physics checkbox and restored physics baking for the current playback range.

### Fixed
- Prevented copied physics controller metadata from modifying the original model's nodes.
- Excluded physics controller joints from Bone Sync registration as PMX bones.
- Kept physics controllers under the Controls hierarchy with matching namespaces.
- Used the supported Maya scene-read callback for restoring physics controllers.

### Known Limitations
- macOS plugin and runtime rebuilds are temporarily skipped. Bundled macOS binaries remain from earlier versions and are not validated for v0.8.3.

## [0.8.1] - 2026-09-27

### Changed
- Reduced PMX import work when creating vertex morphs, resolving bone paths, hashing textures, and binding material morphs. Added progress updates during morph conversion.
- Reduced VMD import overhead by batching key replacement, tangent authoring, and rotation conversion, and reusing sparse key groups and static bind transforms.
- Exported model VMD motion from the current Maya animation curves with validation and interpolation fitting.
- Required native geometry loading for PMX imports and retired persisted native-import route switches.
- Expanded readable bone and morph name conversion through the 500 most frequent names.

### Fixed
- Restored bone-only PMX import through the native authoring path.
- Kept VMD IK solver inputs on their Animation Layer so layer weight and motion clearing respect ownership.
- Preserved empty indexed vertex morphs in PMX export and bone morph ownership during name translation.
- Preserved source morph identities and unique aliases when native import filters vertex morph targets.
- Corrected model overview counts for intermediate meshes and registry-owned morphs.
- Preserved editable smoothing across welded UV seams and restored transparent material passes after scene reload.
- Corrected left finger control placement and curl axes, and synchronized edits across selected Animator Toolset morph rows.
- Preserved morph import calls across Maya module reloads and warned when MMD rendering falls back to the standard viewport.

## [0.8.0] - 2026-09-17

### Added
- Added panel-local MMD Render for DirectX 11, including PMX material ordering, outlines, material morphs, and self-shadow modes and material flags. Standard VP2 editing panels can remain open alongside the MMD preview.
- Added compact MMD Render settings backed by the scene MMD light, and imported VMD self-shadow mode and distance tracks.

### Changed
- Made native PMX import the default UI route with full editable model authoring, including material-split meshes, rig, morph, and physics setup.
- Used Standard Surface for new model previews while retaining MMD material attributes as the source for editing, saving, and PMX export. Removed obsolete native-import and shader-creation UI switches.
- Reduced redundant geometry uploads, material evaluation, and unrelated morph dirty propagation in the MMD viewport.
- Retired the temporary legacy-preview migration tool. Re-import the source model to use the current display setup; existing scene edits and animation are not transferred automatically.

### Fixed
- Preserved welded UV topology, normals, skin weights, material memos, and model identity in native import, including repeated imports and renamed models.
- Restored textured material previews and base material values after removing the last material morph.
- Recovered MMD rendering after temporary panel fallback and kept curve overlays out of shaded object-set passes.
- Refreshed MMD Render settings when scene lights change and cleared legacy layouts before rebuilding controls.

### Known Limitations
- MMD Render is experimental and requires DirectX 11. Self-shadow distance is stored but does not affect rendering; MMD image parity and a general 16 ms playback target are not established.

## [0.7.2] - 2026-09-03

### Added
- Restored `MMD > Tools > Translate MMD Names` with a modeless CSV preview, a bundled standard-name dictionary, optional Maya node renaming, and a single undoable apply operation. Numbered and named suffixes can inherit dictionary translations, with an exact-match option.
- Added Maya's keyframe hotkey support for the selected Animator Toolset morph, with a clearer selection highlight.

### Changed
- Prefer compatible native C++ DG nodes during startup, retaining the Python fallback when native loading is unavailable.
- Batch UV-seam welding by material while preserving UV, morph, and skinning boundaries.
- Simplified model import settings and removed the separate export scale option; model scale is applied consistently at import and export boundaries.
- Expanded readable bone and morph name conversion and kept original PMX names available in the editor.

### Fixed
- Preserved model scale across fast import, VMD playback, physics authoring, and PMX export.
- Made VMD motion replacement transactional and kept layer-owned morph and quaternion animation curves correctly associated during reimport.
- Preserved full DAG paths and model namespaces when switching models, resolving morph meshes, and renaming colliding imported meshes.
- Stabilized morph list refreshes and assigned unique English display labels in PMX order.
- Refreshed discovered Tools menu entries when the submenu opens and reported discovery errors.

## [0.7.1] - 2026-08-28

### Added
- Added current-character pose export to VPD through the normal Export workflow, with model-scoped MMD identity checks, Shift-JIS validation, parse verification, and atomic publication.
- Added VMD camera and light export for evaluated Maya cameras, including dense Bake Timeline export and Preserve Keys export for MMD CameraRig animation.

### Changed
- Updated the bundled `mmd-anim` runtime to v0.4.3 and limited extreme Bullet effective masses while preserving authored PMX mass values.
- Added a non-blocking import warning for known legacy soft-constraint PMX physics patterns without changing their solver behavior.

### Fixed
- Routed normal VMD morph keys through the selected additive Animation Layer for both blendShape and Morph Controller paths.
- Mirrored MMD joints and Control Rig controls from bind-space skin deltas, including asymmetric and oriented joint hierarchies.
- Welded UV-seam vertices only when their Vertex, UV, and Additional UV morph signatures are equivalent, preserving morph and skinning boundaries.

## [0.7.0] - 2026-08-25

### Added
- Published a validation-gated Export workflow for the supported PMX 2.0 model and VMD character-animation scope.
- Added Create MMD Model with packaged project-authored templates and transactional Material, Bone, and Morph authoring workflows, including shared and custom toon settings.

### Changed
- Made PMD import-only and standardized PMX vertex export on BDEF4. SDEF/QDEF are imported as linear skin weights without retaining their deformation-specific auxiliary data.
- Preserved the supported PMX 2.0 bone/IK metadata, additional UV channels, UV/additional-UV morph metadata, display data, materials, and physics data through export and fresh import. Maya UV-set deformation and complete visual parity remain outside the supported claim.
- Standardized VMD export on a fixed timeline bake with the current scene as the motion authority. Character export remains separate, while explicit camera and light targets export dense evaluated tracks with canonical camera interpolation; self-shadow export remains unsupported. Source-VMD keys, interpolation, and raw payload identity are not export contracts.
### Fixed
- Exported current character motion from both Control Rig and non-Control scene routes, including validated Animation Layer and IK-owned motion.
- Made Reset Pose restore animated rigs without authoring new keys.
- Restored Export result and history routing, owned legacy Material Morph projection, and successful Physics Apply status reporting.
- Kept unsupported PMX 2.1 Flip morphs, Impulse morphs, and soft bodies fail-closed instead of silently dropping them.

## [0.6.2] - 2026-08-01

### Fixed
- Fixed PMX/PMD imports under current and numeric Maya namespaces, including generated namespace regression coverage.
- Fixed split-mesh shape resolution by using the full DAG path when applying mesh attributes.
- Welded UV-seam duplicate geometric vertices through the native C++ mesh path while preserving face-corner UVs, authored normals, and source metadata for skin/morph processing.
- Replaced per-collider physics authoring constraints with offset-parent matrix follow, migrated legacy follow graphs, and pruned solver kinematic inputs that close DG cycles on complex rigs.

## [0.6.1] - 2026-07-30

### Added
- Added an opt-in MMD Control Rig authoring workflow with model-import creation, automatic binding, a manager and picker, IK/FK and twist controls, animation-layer support, reversible bake/restore operations, and direct VMD import to existing controls.
- Added experimental registered sparse VMD import and per-control rotation time curves so editable Control Rig keys can retain MMD Bezier timing and quaternion short-path evaluation.
- Added model-scoped Bone Morph routing for Control Rig motion and export, saved physics bind-basis evaluation, physics enable pre-roll, and tri-state Animator visibility controls.

### Changed
- Updated the bundled `mmd-anim` runtime to 0.3.3 and expanded runtime provenance and compiled-track introspection used by VMD import.
- Made MMD Control Rig and HumanIK ownership explicit so only one authoring route writes the underlying MMD rig at a time.
- Locked Control Rig authoring channels and preserved their authored basis, animation-layer ownership, and sparse key timing across creation, reimport, bake, save, and reopen workflows.
- Made the Physics tab Enable checkbox toggle simulation immediately instead of automatically pre-rolling every frame from the saved start frame.

### Fixed
- Stabilized native and Python CCD IK handling for local axes, bind-space reconstruction, root-space goals, non-finite inputs, near-zero quaternions, and Maya-authored iteration and angle-limit values.
- Made VMD reimport transactional across namespaced models, IK state keys, registered rotation timing, curve connections, metadata, and pre-existing motion, with exact rollback on failure.
- Kept finger controls attached to evaluated wrists, excluded zero-weight skin influences, isolated HumanIK Bone Morph writers, and preserved model-scoped morph weights during export.
- Improved live physics startup and playback with saved bind bases, deterministic pre-roll, unchanged-pose caching, and support for unattached rigid bodies.

### Known Issues
- MMD Control Rig, registered sparse VMD keys, and rotation time curves remain experimental and opt-in. For the broadest compatibility, use the normal high-precision Bake path.
- The external world-space mesh oracle can show a shared residual on SDEF-deformed vertices (observed maximum `0.026398` on the coverage fixture). Because the same residual appears on both legacy and Control Rig routes, it is excluded from bone-route parity and release acceptance.
- HumanIK retargeting remains experimental and may require manual lower-body or locomotion correction on some models.
- User-facing PMX/PMD/VMD export remains unavailable; current writer and round-trip paths are development-only.
- Additional UV, Flip, Impulse, and PMX 2.1 soft-body workflows remain unsupported.

## [0.6.0] - 2026-07-26

### Added
- Added opt-in real-time physics playback backed by `mmd-anim`. The Physics tab can enable per-frame Maya timeline evaluation, with bounded fixed-step catch-up for forward jumps and deterministic reset behavior for backward or oversized jumps.
- Added experimental HumanIK retargeting between imported MMD models: a standalone dockable HumanIK Editor with pair-based Character/Source selection, automatic characterization from the rest pose, a full finger profile, external HIK characters as retarget sources, and baking retargeted motion back to the MMD rig including MMD leg IK. Setup, target preview, Control Rig, Bake, and Restore run as reversible transactions with journaled ownership.
- Published the Animator Toolset as a standalone dockable window on the MMD menu, with SVG-based Body and Finger pickers, a Morph picker and editor, a non-destructive rest pose toggle, and English/Japanese/Chinese localization.
- Restored a dedicated Display Frames tab for editing PMX frame names, special-frame flags, and ordered bone/morph items with validation, undo, and metadata round-trip support; Animator Toolset remains a separate read-only picker surface.
- Added an opt-in `Reduce Bake Keys` option for Bake Motion that thins dense baked keys through the bundled `mmd-anim` pose reducer, with a quality slider that trades key count against replay tolerance.
- Added a model README dialog after menu and drag-and-drop imports, with a display policy setting.
- Allowed the MMD Tools menu to be torn off.

### Changed
- Expanded the reviewed, corpus-driven MMD name vocabulary so more Japanese bone, material, and morph names resolve to readable ASCII-safe Maya names.
- Refused VMD import while a HumanIK TARGET or HumanIK Control Rig owns the MMD rig, instead of writing conflicting keys.
- Updated the bundled `mmd-anim` runtime to 0.3.2 (native ABI 3) for pose reduction and DCC curve output.
- Cached native IK chain configuration to avoid rebuilding it on every evaluation.
- Standardized product icon buttons and hid namespaces in editor model lists.

### Fixed
- Preserved PMX authored vertex normals end to end: normal and fast import no longer average, unlock, or recompute them; only skinClusters whose authored normals actually differ from the geometric normals are kept off the GPU deformer path; and the GLSL shader transforms normals with the inverse transpose matrix.
- Fixed MMD shader appearance on both backends: sphere texture composition order, additive sphere shading, default light color, texture enablement for hardware shaders, hardware material alpha squaring, fallback texture and PMX color composition, texture alpha on fallback materials, and outline scaling on high-DPI viewports.
- Aligned fast import with the normal import path for morph names, model README data, node naming, and material/morph name sanitization.
- Preserved the full PMX morph index range instead of dropping high indices.
- Invalidated all IK outputs when a goal is edited, and kept IK targets and skin deformation aligned when the model root is moved.
- Recursively cleaned up namespaces left behind by failed imports and preflighted morph controller availability so partial failures report instead of leaving broken scene state.
- Reported physics initialization failures once instead of repeatedly, and skipped Black PMX initialization while physics is off.
- Resolved the MMD plug-in path in `userSetup` and surfaced plug-in startup failures instead of failing silently.

### Known Issues
- HumanIK retargeting is experimental and limited to MMD-to-MMD retargeting between imported models. Characterization can leave a residual stance offset on some models, lower-body and locomotion results may need manual correction, and HumanIK-owned scene state must be released through the HumanIK Editor rather than by deleting nodes.
- The MMD-native Control Rig (NURBS curve controllers layered over the imported MMD rig) is Development Mode only and unsupported in this release; its baked output does not yet match the external `mmd-anim` oracle within tolerance.
- `Reduce Bake Keys` is off by default and applies only to Bake Motion; rig-mode imports are unaffected.
- User-facing PMX/PMD/VMD export remains unavailable; current writer and round-trip paths are development-only.
- Additional UV, Flip, Impulse, and PMX 2.1 soft-body workflows remain unsupported.
- Native VMD physics bake and real-time physics playback remain experimental and opt-in. Live physics currently supports Spring 6DOF joints only; backward or oversized time jumps reset the simulation, and physics caching is unsupported.
- Bake mode remains the recommended fidelity path for complex VMD motion; rig mode may differ for jointOrient, IK, append, and local-axis cases.

## [0.5.0] - 2026-07-19

### Added
- Added a PMX Editor-inspired Physics tab for imported rigid bodies and joints, with editable shape, pose, binding, collision, limit, and spring properties; validation and undo; collider display; and validated PMX round-trip for supported fields.

### Changed
- Exposed the Import Physics option in normal mode and enabled PMX/PMD physics import by default; users can still opt out before import.
- Enabled Create MMD Shaders by default for PMX/PMD imports.
- Updated the bundled `mmd-anim` runtime to v0.3.1.
- Added Maya 2027 release plug-in/runtime artifacts and release verification.
- Centralized supported morph weights on model-scoped controller attributes and improved VMD morph binding and key recovery.

### Fixed
- Fixed material morph sliders on the VP2 OpenGL/GLSL path.
- Fixed VMD IK, append-bone, and model-scoped morph handling across import and playback paths.

### Known Issues
- PMX/PMD physics data is imported by default, but native VMD physics bake remains experimental and opt-in; real-time/live physics simulation is unsupported.
- Create, duplicate, and delete object authoring remain unsupported, as do Controller/IK/arbitrary-key pre-physics poses, animated Collider collision, hair/skirt live collision, random scrubbing, and physics caches.

## [0.4.0] - 2026-07-13

### Added
- Enabled complete-or-none PMX material morph routing for DX11 and GLSL, including diffuse alpha, specular, ambient, edge, and all texture factors.
- Added pass/fail GoldenOracle viewport image comparisons with case-specific thresholds and flat-gray regression detection.
- Kept the Physics panel as a Development Mode-only placeholder for a future scene-physics backend.
- Added native `mmd-anim` physics motion bake with a Maya E2E route gate covering physics-driven bone channels and disabled preview feedback.
- Added HumanIK definition and control-rig creation from supported imported MMD skeletons.

### Changed
- Integrated generated-PMX GoldenOracle visual comparisons for Maya 2025 GLSL and Maya 2026 DX11 into the aggregate release gate.
- Expanded the aggregate release gate to run mayapy unit/integration suites on Maya 2024-2027, with fixed Maya 2025 OpenGL/GLSL and Maya 2026 DX11 viewport captures.
- Updated the bundled and release-gate `mmd-anim` integration to v0.2.0.
- Expanded Morph tab routing so vertex, bone, material, and group morphs share editable weights and PMX panel categories.
- Limited custom import scale to Development Mode; normal imports now use scale 1.0.
- Reduced routine importer, runtime, rig, morph, shader, physics, and UI selection log noise.
- Simplified Import/Export settings and kept unfinished user-facing export actions hidden.
- Raised the supported Python floor to 3.10 and aligned Ruff's parser target with Maya 2024+.
- Deferred PMX 2.1 soft-body decoding on the native fast-import path until soft-body data is requested.
- Retired the Maya scene-physics backend; physics animation now uses the native bake workflow.

### Fixed
- Fixed model-root viewport visibility controls: mesh and joint attributes now drive the `Geometry` and `Skeleton` parent groups immediately after import, while the nonfunctional IK/controller controls were removed.
- Fixed out-of-order IK mini-chain slot construction and added a tentacle-chain regression fixture.
- Fixed Morph tab blendShape addressing and routed bone/material morph weights through the correct IK and shader-backend paths.
- Made unavailable bone-morph runtime nodes fail soft and report partial import outcomes instead of aborting the complete import.
- Fixed IK evaluation so ancestor motion can trigger a solve while baked FK poses that already match their goal are not solved twice.
- Fixed morph metadata reads when legacy scenes do not expose an expected morph-index attribute.
- Fixed native FFI byte-buffer cleanup when decoding or conversion raises an exception.
- Made the CI unit gate fail on unexpected import errors instead of silently classifying them as Maya-only skips.

### Known Issues
- Native physics motion bake remains experimental and opt-in; interactive scene physics is unavailable.
- Display frames are preserved for PMX round-trip; releases through 0.5.0 do not include the dedicated editing UI added under Unreleased.
- User-facing PMX/PMD/VMD export remains unavailable; current writer and round-trip paths are development-only.
- Additional UV, Flip, Impulse, and PMX 2.1 soft-body workflows remain unsupported.
- Bake mode remains the recommended fidelity path for complex VMD motion; rig mode may differ for jointOrient, IK, append, and local-axis cases.

## [0.3.1] - 2026-07-03

### Added
- Added regression gates for import scale drift, animLayer graph comparison, import ordering, and camera motion release oracle coverage.
- Added runtime-backed VMD light motion sampling and auto-clear behavior for re-imported camera and light motion.
- Added progress reporting during MMD model imports.

### Changed
- Updated Windows Release C++ plug-ins and native runtime artifacts for Maya 2024, 2025, 2026, and 2027.
- Improved VMD import/export performance, including faster animLayer API keying and split runtime helper modules.
- Cleaned up animation import settings and model combo labeling in the UI.
- Documented the expanded release verification gates.

### Fixed
- Fixed PMX import scale bind drift by applying import scale before mesh, bone, and morph coordinate generation.
- Fixed sparse VMD camera rig evaluation, interpolation, bake transforms, and oracle gating.
- Fixed duplicate no-namespace mesh imports and duplicate skeleton IK ancestor lookup.
- Fixed PMX joint path refresh after reparenting and sanitized rig node names derived from joint paths.
- Fixed light VMD clear import ordering and material morph integration fixture path handling.

### Known Issues
- macOS Toon capture, `glslShader`, and live VP2.0 behavior still require final real-machine confirmation before publishing the tag.
- The opt-in C++ fast-import `mesh_only=False` path still does not create joints/skinCluster in `maya_smoke`; full joint/skinCluster creation is deferred to a future C++ fast path task.
- Bake mode remains the recommended fidelity path for VMD motion because it bakes final poses from the `mmd-anim` runtime.
- Rig mode remains experimental for complex Bake/Rig mesh parity cases involving jointOrient, IK, append, or local-axis behavior.

## [0.3.0] - 2026-06-27

### Added
- Native MMD runtime/import pipeline based on `mmd-anim` v0.1.7, including native PMX parsing, runtime FFI loading, and refreshed C++ plug-ins for Maya 2024-2027.
- Rig mode runtime path with JO-aware space handling, native rig construction, append/IK DG nodes, and focused Bake/Rig parity regression coverage.
- VMD runtime/bake improvements including batched frame evaluation, Bezier tangent application, IK on/off frame handling, morph key batching, and camera/light fixtures.
- Runtime morph infrastructure for vertex, bone, and material morphs, including DG graph builders and oracle-backed regression fixtures.
- Drag-and-drop installer and import workflow, including Maya `modules` installation, generated `.mod` files for bundled Maya versions, and VMD-only drop warnings before a model is loaded.
- MMD Tools UI and drag-and-drop import routing for supported MMD import entry points.
- GoldenOracle/numeric manifests, Nox verification sessions, and tracked TestModel smoke fixtures.

### Changed
- Release ZIP documentation is limited to the public English README and Japanese README; local release/TODO/developer docs are ignored and not packaged.
- Native runtime artifacts now use `mmd_runtime_ffi.dll` on Windows while keeping compatibility with legacy `mmd_anim_ffi` library names where needed.
- C++ fast-import smoke defaults no longer depend on local Lumine/Addiction assets.
- Import UI and README guidance now favor drag-and-drop install/import and normal UI import paths.
- File > Import is deferred from the release surface; users should use the MMD Tools UI or drag-and-drop import.
- Windows Release and macOS universal plug-in artifacts were rebuilt for Maya 2024, 2025, 2026, and 2027.

### Fixed
- Stabilized MMD import entry points and model-root resolution for VMD import.
- Fixed material morph runtime shader attribute detection and model-root filtering.
- Fixed vertex morph Z-flip/template reuse behavior and reduced stale morph node issues.
- Reduced quaternion warning spam and toon texture enum noise.
- Improved PMX import performance through native parsing, flat skin weights, batched joint attributes, morph conversion optimizations, and per-vertex normal handling.

### Removed
- Removed tracked local-only developer documents (`docs-dev/`, `AGENTS.md`) and stale internal README files from the public repository surface.
- Removed local-asset hardcoded defaults from smoke/viewport scripts.
- Removed stale skipped tests and dead legacy manifest IK/grant constraint methods.

### Known Issues
- The opt-in C++ fast-import `mesh_only=False` path still does not create joints/skinCluster in `maya_smoke`; full joint/skinCluster creation is deferred to a future C++ fast path task.
- Bake mode is the recommended fidelity path for VMD motion because it bakes final poses from the `mmd-anim` runtime.
- Rig mode remains experimental for complex Bake/Rig mesh parity cases involving jointOrient, IK, append, or local-axis behavior.

## [0.2.0] - 2026-06-21

### Added
- DX11 MMD toon shader with gamma-correct viewport look (sRGB-linear rendering space + un-tone-mapped view transform applied automatically on import).
- MMD light controller (`mmd_light` null) created on import; drives a single directional light via vectorProduct connection.
- Per-material DX11 transparency modes: opaque, cutout, and blend selectable from Material tab with batch apply.
- PMX double-sided draw flag reflected as `doubleSided` shape attribute with correct backface culling.
- Automatic non-ASCII texture path resolution: textures with multi-byte paths are copied to an ASCII-safe cache and relinked to dx11Shader slots.
- Deterministic texture cache naming: cache filenames derived from `sha256(PMX-relative path)` for idempotent import/resolve.
- Shader outline rendering is now opt-in from the Material tab (off by default due to draw-order constraints).
- Chinese (zh_CN) translation key completion.
- UI architecture: MayaCmdsAdapter, SceneModelService, SettingsService, and Action classes (ImportModelAction, ImportVmdAction, ExportModelAction) extracted for testability.
- Headless unit tests for Bone, Morph, Material, ImportExport, Info, DisplayPane, and Physics presenters.

### Changed
- DX11 shader status downgraded from "Supported" to "Partial" in README to reflect outline fidelity limitations.
- UI presenter messages standardized to English.
- Dead Display Pane tab hidden; offset details marked as not yet supported.
- Release UI and exporter paths hardened with honest "not implemented" guards.

### Fixed
- Degenerate faces (zero-area triangles with duplicate vertex indices) in PMX files now skipped during import, preventing `setFaceVertexNormals` crash.
- Rigid body creation errors no longer cause entire PMX physics import to return None.
- Grant parent self-reference no longer creates a self-constraint loop.
- `reset_to_defaults` now actually resets settings.
- dx11Shader compound attribute set/create uses cmds fallback on live nodes.
- dx11Shader texture slots properly rebound after post-hoc texture resolve.
- Material tab Apply guards dx11-incompatible attribute sets.
- Duplicate Maya script editor logging eliminated.
- VP2-parity MMD shader restored with improved transparency compositing.
- CullFront used for single-sided dx11 materials (CullBack was inverted on real GPU).

### Notes
- This is an early `0.x` release. Production use is not recommended.
- Please report bugs and feedback through [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues).

## [0.1.0] - 2026-05-08

### Added
- PMD/PMX model import.
- VMD animation import for bones, morphs, cameras, and lights.
- Basic MMD Tools UI with Info, Material, Morph, and Bone tabs.
- Japanese/English UI text support.
- Namespace support for loading multiple models:
  - PMX/PMD importer namespace generation
  - Japanese model name conversion for namespace-safe names
  - Sequential namespace management for duplicate model names
  - VMD importer namespace detection
- NamespaceUtils class:
  - Namespace generation and management
  - Context manager support
  - Cleanup support after import errors
- Maya Python API 2.0 based helper paths for performance-sensitive operations.

### Changed
- Import setting `use_namespace` is now wired to importer behavior.
- Bone list display order follows MMD bone indices.
- Custom attribute names were standardized.
- Release docs and README now use simple `0.x` versioning without alpha/beta suffixes.

### Fixed
- Improved unit and integration test stability.
- Fixed multiple UI issues.
- Improved VMD importer support for morph, camera, and light animation.

### Removed
- Removed unused mocks.
- Removed parent-bone and destination selection buttons from the basic info panel.

### Known Issues
- Large models may have performance issues.
- Some PMX files may fail to import.
- Newly imported VMD motions may not play back correctly after import.
- Physics support is incomplete.
- PMD/PMX/VMD export is not implemented.

### Notes
- This is an early `0.x` release. Production use is not recommended.
- Please report bugs and feedback through [GitHub Issues](https://github.com/yohawing/maya_mmd_tools/issues).
