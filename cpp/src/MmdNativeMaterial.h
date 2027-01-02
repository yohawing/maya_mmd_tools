/**
 * @file MmdNativeMaterial.h
 * @brief Shared native MMD material parameter binding.
 */

#pragma once

#include <maya/MShaderManager.h>
#include <maya/MTextureManager.h>

#include <array>
#include <string>

#include "MmdRenderQueue.h"

namespace mmd {

/** Resolve the product shader path configured by the plug-in. */
void setNativeMaterialPluginLoadPath(const MString& loadPath);
/** Return the .fx file to draw with: the chosen one, MMD_TOOLS_NATIVE_SHADER_PATH, or the bundled one. */
std::string nativeMaterialShaderPath();
/** Choose another .fx file for this session. An empty path clears the choice. */
void setNativeMaterialShaderPath(const std::string& path);
std::string bundledNativeShaderPath();
std::string nativeMaterialSharedToonPath(int sharedToonIndex);

/**
 * Bind an already-resolved native material to one shader instance.
 *
 * Texture acquisition and handle ownership remain with the caller.  This
 * keeps the geometry override's cache and destruction path independent from
 * other native drawing operations.
 */
bool bindNativeMaterialParameters(
    MHWRender::MShaderInstance* shader,
    const MmdRenderQueueInput& material,
    MHWRender::MTexture* mainTexture,
    MHWRender::MTexture* sphereTexture,
    MHWRender::MTexture* toonTexture,
    bool toonTextureRequested,
    const std::array<float, 3>& lightDirection,
    const std::array<float, 3>& lightColor);

}  // namespace mmd
