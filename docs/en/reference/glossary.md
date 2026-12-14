---
title: Glossary
description: Definitions of the main MMD and Maya terms used in this documentation.
---
This page lists the main MMD and Maya terms used in this documentation.

## File formats [#ファイル形式]

| Term | Meaning |
| --- | --- |
| PMX | The MMD model format. It stores vertices, materials, bones, morphs, display frames, rigid bodies, joints, and more. This tool targets PMX 2.0. |
| PMD | An older MMD model format that predates PMX. This tool supports importing it only. |
| VMD | A motion format that stores keyframes for bones, morphs, cameras, lights, and more. |
| VPD | A format that stores a static bone pose. |

## Model components [#モデルの構成要素]

| Term | Meaning |
| --- | --- |
| Material | Settings that control how a surface looks, such as colors, textures, and drawing flags. In MMD Editor, you edit them on the `材質` tab. |
| Bone | A bone used to move the model. In Maya, bones are created as joints. |
| IK | A system that calculates the rotations of a chain of bones so that the chain reaches a target position. In MMD, it is mainly used for legs. |
| Append (付与) | A system that makes a bone take on a specified proportion of another bone's rotation or translation. |
| Local axis | The reference axes for rotation, defined separately for each bone. |
| Morph | A system for deforming the model, for example for facial expressions. Types include vertex, bone, material, group, and UV morphs. |
| Display frame | A group that MMD uses to sort bones and morphs into categorized lists. |
| Rigid body | A solid shape that physics simulation uses for gravity and collision calculations. |
| Joint (physics) | An element that connects two rigid bodies and constrains them with movement limits and springs. It is different from a Maya joint (bone). |
| SDEF / QDEF | Special vertex deformation methods in PMX. This tool converts them to BDEF4 on import. |
| BDEF4 | A method that deforms each vertex using weights from up to four bones. |
| Semi-standard bones | A widely used set of bones that MMD models add on top of the standard bones. Control rig generation assumes this setup. |

## Maya features [#mayaでの機能]

| Term | Meaning |
| --- | --- |
| MMD Editor | The main window of this tool, opened from `MMD > MMD Editor`. |
| Current model | The model selected at the top of MMD Editor. Edits and motion imports apply to this model. |
| MMD Render | A RenderOverride that draws the viewport with MMD shaders. It works with DirectX 11 only. |
| RenderOverride | A Maya mechanism for replacing the rendering process of Viewport 2.0. |
| Viewport 2.0 | Maya's standard viewport. You can choose DirectX 11 or OpenGL as its rendering engine. |
| Bake | Writing the results of IK, append, or physics out as keyframes on every frame. |
| Controller | A handle placed in the viewport for manipulating a rig, light, or camera. |
| Control rig | A set of controllers generated for animation work (experimental). |
| HumanIK | Maya's character rigging feature. This tool uses it to retarget animation to MMD models (experimental). |
| Bullet | The physics engine used for physics simulation. |
| mmd-anim | An MMD animation evaluation library used for tasks such as baking VMD motions. |
