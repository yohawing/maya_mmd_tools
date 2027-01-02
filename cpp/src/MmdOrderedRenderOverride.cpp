/**
 * @file MmdOrderedRenderOverride.cpp
 * @brief Opt-in MMD ordered draw operation for the DX11 viewport.
 *
 * The operation deliberately owns only Maya object handles and its own GPU
 * resources. The DX11 stream path copies VP2 positions and normals into
 * owned buffers while the data server exposes them for the current draw.
 */

#include "MmdOrderedRenderOverride.h"

#include "MmdNativeMaterial.h"
#include "MmdShadowResources.h"
#include "MmdRenderShape.h"
#include "MmdRenderProfiler.h"

#include <maya/MDagPath.h>
#include <maya/M3dView.h>
#include <maya/MArgDatabase.h>
#include <maya/MDoubleArray.h>
#include <maya/MDrawContext.h>
#include <maya/MFn.h>
#include <maya/MFnDependencyNode.h>
#include <maya/MFnDagNode.h>
#include <maya/MFnSet.h>
#include <maya/MGlobal.h>
#include <maya/MItDag.h>
#include <maya/MMatrix.h>
#include <maya/MObjectHandle.h>
#include <maya/MPlug.h>
#include <maya/MSelectionList.h>
#include <maya/MStateManager.h>
#include <maya/MStatus.h>
#include <maya/MShaderManager.h>
#include <maya/MTextureManager.h>
#include <maya/MStringArray.h>
#include <maya/MViewport2Renderer.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <d3d11.h>
#include <d3dcompiler.h>
#include "MmdVp2Streams.h"
#endif

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <limits>
#include <memory>
#include <sstream>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace {

constexpr const char* kOverrideName = "mmdOrdered";
constexpr const char* kOperationName = "mmdOrderedOperation";
constexpr const char* kOpaqueOperationName = "mmdOrderedOpaqueOperation";
constexpr const char* kOpaqueSceneName = "mmdOrderedOpaqueScene";
constexpr const char* kPreSceneUIName = "mmdOrderedPreSceneUI";
constexpr const char* kNonMmdTransparentSceneName =
    "mmdOrderedNonMmdTransparentScene";
constexpr const char* kPostSceneUIName = "mmdOrderedPostSceneUI";
constexpr unsigned int kOrderedTargetSize = 2048U;
constexpr const char* kMissingRenderDataWarning =
    "MMD Render: This model has no MMD render data; using standard viewport "
    "display. Reimport the PMX in a new scene with DirectX 11 enabled.";

// Every technique the override can ask an .fx file for.
constexpr const char* kTechniques[] = {
    "MMDNativeOpaque", "MMDNativeOpaqueDoubleSided",
    "MMDNativeTranslucent", "MMDNativeTranslucentDoubleSided",
    "MMDNativeOutline", "MMDNativeOutlineDoubleSided",
    "MMDNativeOutlineTranslucent", "MMDNativeOutlineTranslucentDoubleSided",
    "MMDNativeCaster", "MMDNativeCasterCutout"};

MHWRender::MShaderInstance* loadTechnique(
    const MHWRender::MShaderManager& manager, const std::string& path,
    const char* technique, std::string& error)
{
    // A custom .fx file can live anywhere and still include the bundled ones.
    static bool includePathAdded = false;
    if (!includePathAdded) {
        MString directory;
        directory.setUTF8(std::filesystem::u8path(mmd::bundledNativeShaderPath())
                              .parent_path().u8string().c_str());
        includePathAdded = manager.addShaderIncludePath(directory) == MStatus::kSuccess;
    }
    MString effectPath;
    effectPath.setUTF8(path.c_str());
    MHWRender::MShaderCompileMacro macro{
        MString("_MAYA_PLUGIN_HANDLES_ALL_UNIFORMS_"), MString("TRUE")};
    MHWRender::MShaderInstance* shader = manager.getEffectsFileShader(
        effectPath, MString(technique), &macro, 1U);
    if (!shader) {
        error = std::string("could not load technique ") + technique + " from " + path;
        const std::string detail = MHWRender::MShaderManager::getLastError().asUTF8();
        if (!detail.empty()) {
            error += ": " + detail;
        }
    }
    return shader;
}

MmdOrderedRenderOverride* gOrderedOverride = nullptr;
bool gRegistered = false;

std::string jsonEscape(const std::string& value)
{
    std::string result;
    result.reserve(value.size());
    for (const char character : value) {
        if (character == '\\' || character == '"') {
            result.push_back('\\');
        } else if (static_cast<unsigned char>(character) < 0x20) {
            // Shader compiler messages have line breaks.
            result += character == '\n' ? "\\n" : " ";
            continue;
        }
        result.push_back(character);
    }
    return result;
}

bool isOrderedPanelSelected()
{
    MStringArray panels;
    if (!MGlobal::executeCommand(
            MString("getPanel -type \"modelPanel\""), panels, false, false)) {
        return false;
    }

    for (unsigned int index = 0U; index < panels.length(); ++index) {
        MStatus status;
        MString command("modelEditor -q -rendererOverrideName \"");
        command += panels[index];
        command += "\"";
        const MString selected = MGlobal::executeCommandStringResult(
            command, false, false, &status);
        if (status && selected == MString(kOverrideName)) {
            return true;
        }
    }
    return false;
}

bool isMmdShape(const MDagPath& path)
{
    MStatus status;
    MFnDependencyNode dependencyNode(path.node(), &status);
    return status && dependencyNode.typeName() == MString("mmdRenderShape");
}

bool sourceMeshPath(const MDagPath& proxy, MDagPath& source)
{
    MPlug input(proxy.node(), MmdRenderShape::aInputMesh);
    const MPlug upstream = input.source();
    return !upstream.isNull() && upstream.node().hasFn(MFn::kMesh) &&
           MDagPath::getAPathTo(upstream.node(), source);
}

bool isolateContainsPath(const MSelectionList& members, const MDagPath& path)
{
    MDagPath ancestor = path;
    while (ancestor.length() > 0U) {
        MStatus status;
        if (members.hasItem(ancestor, MObject::kNullObj, &status) && status) {
            return true;
        }
        if (!ancestor.pop()) {
            break;
        }
    }
    return false;
}

bool buildPanelShapePaths(const MString& destination,
                          std::vector<MDagPath>& shapePaths,
                          MSelectionList& nonMmdSelection,
                          bool& missingRenderData,
                          std::string& error)
{
    missingRenderData = false;
    std::vector<MObject> renderSources;
    if (destination.length() == 0U) {
        error = "ordered setup has no destination panel";
        return false;
    }

    int isolateState = 0;
    const MString quotedDestination =
        MString("\"") + destination + MString("\"");
    if (!MGlobal::executeCommand(
            MString("isolateSelect -q -state ") + quotedDestination,
            isolateState,
            false,
            false)) {
        error = "isolateSelect -q -state failed";
        return false;
    }

    MSelectionList isolateMembers;
    if (isolateState != 0) {
        MStatus commandStatus;
        const MString setName = MGlobal::executeCommandStringResult(
            MString("isolateSelect -q -viewObjects ") + quotedDestination,
            false,
            false,
            &commandStatus);
        if (!commandStatus) {
            error = "isolateSelect -q -viewObjects failed";
            return false;
        }
        if (setName.length() > 0U) {
            MSelectionList setSelection;
            if (!setSelection.add(setName)) {
                error = "isolateSelect view set could not be resolved";
                return false;
            }
            MObject setObject;
            if (!setSelection.getDependNode(0U, setObject)) {
                error = "isolateSelect view set is not a dependency node";
                return false;
            }
            MFnSet viewSet(setObject, &commandStatus);
            if (!commandStatus || !viewSet.getMembers(isolateMembers, true)) {
                error = "MFnSet::getMembers failed for isolate set";
                return false;
            }
        }
    }

    MStatus iteratorStatus;
    MItDag iterator(MItDag::kDepthFirst, MFn::kShape, &iteratorStatus);
    if (!iteratorStatus) {
        error = "MItDag shape enumeration failed";
        return false;
    }
    for (;;) {
        const bool done = iterator.isDone(&iteratorStatus);
        if (!iteratorStatus) {
            error = "MItDag shape enumeration failed";
            return false;
        }
        if (done) {
            break;
        }
        MDagPath path;
        if (!iterator.getPath(path)) {
            error = "MItDag path lookup failed";
            return false;
        }
        // A hidden proxy is still valid render data. Do not diagnose visibility
        // choices as missing data on its ordinary source mesh.
        const bool mmdShape = isMmdShape(path);
        if (mmdShape) {
            MDagPath source;
            if (sourceMeshPath(path, source)) {
                renderSources.push_back(source.node());
            }
        }
        MStatus visibilityStatus;
        const bool visible = path.isVisible(&visibilityStatus);
        if (!visibilityStatus) {
            error = "MItDag visibility lookup failed";
            return false;
        }
        const bool templated = path.isTemplated(&visibilityStatus);
        if (!visibilityStatus) {
            error = "MItDag visibility lookup failed";
            return false;
        }
        if (visible && !templated) {
            const bool panelIncludesPath = isolateState == 0 ||
                isolateContainsPath(isolateMembers, path);
            if (mmdShape) {
                MDagPath source;
                const bool hasSource = sourceMeshPath(path, source);
                if ((!hasSource || (source.isVisible() && !source.isTemplated())) &&
                    (panelIncludesPath || (hasSource && isolateContainsPath(isolateMembers, source)))) {
                    shapePaths.push_back(path);
                }
            } else if (panelIncludesPath && !nonMmdSelection.add(path, MObject::kNullObj, true)) {
                error = "could not build non-MMD scene selection";
                return false;
            }
        }
        if (!iterator.next()) {
            error = "MItDag shape enumeration failed";
            return false;
        }
    }
    // Remove sources only from this panel's shaded passes. Their native VP2
    // selection/component UI is still drawn by the ordinary UI operations.
    for (const MDagPath& proxy : shapePaths) {
        MDagPath source;
        if (sourceMeshPath(proxy, source)) {
            for (unsigned int index = 0; index < nonMmdSelection.length(); ++index) {
                MDagPath candidate;
                if (nonMmdSelection.getDagPath(index, candidate) && candidate == source) {
                    nonMmdSelection.remove(index);
                    break;
                }
            }
        }
    }
    M3dView view;
    if (M3dView::getM3dViewFromModelPanel(destination, view) &&
        (view.objectDisplay() & M3dView::kDisplayMeshes) != 0U) {
        for (unsigned int index = 0U; index < nonMmdSelection.length(); ++index) {
            MDagPath path;
            if (!nonMmdSelection.getDagPath(index, path) ||
                !path.node().hasFn(MFn::kMesh) ||
                MFnDagNode(path).isIntermediateObject() ||
                std::find(renderSources.begin(), renderSources.end(), path.node()) != renderSources.end()) {
                continue;
            }
            while (path.length() > 0U) {
                if (MFnDependencyNode(path.node()).hasAttribute("mmd_model_name")) {
                    missingRenderData = true;
                    break;
                }
                path.pop();
            }
            if (missingRenderData) break;
        }
    }
    return true;
}

class OrderedSceneRender : public MHWRender::MSceneRender {
public:
    OrderedSceneRender(const MString& name,
                       MHWRender::MSceneRender::MSceneFilterOption filter,
                       unsigned int clearMask,
                       const MSelectionList* selection = nullptr)
        : MSceneRender(name)
        , filter_(filter)
        , hasSelection_(selection != nullptr)
    {
        if (selection) {
            selection_ = *selection;
        }
        clearOperation().setMask(clearMask);
        clearOperation().setClearDepth(1.0F);
    }

    MHWRender::MSceneRender::MSceneFilterOption renderFilterOverride() override
    {
        return filter_;
    }

    const MSelectionList* objectSetOverride() override
    {
        return hasSelection_ ? &selection_ : nullptr;
    }

    MUint64 getObjectTypeExclusions() override
    {
        MUint64 excluded = MSceneRender::getObjectTypeExclusions();
        // An explicit object set can draw curves even in a shaded-only pass.
        // Leave them to the post-scene UI pass to avoid duplicate line/depth writes.
        if ((filter_ & MHWRender::MSceneRender::kRenderShadedItems) != 0) {
            excluded |= MHWRender::MFrameContext::kExcludeNurbsCurves;
        }
        // The grid pass does not need joint draw lists. Keep meshes in
        // VP2 so selection changes do not interrupt the data server.
        // Leave the post-scene selection and component overlays untouched.
        if (filter_ == MHWRender::MSceneRender::kRenderPreSceneUIItems) {
            excluded |= MHWRender::MFrameContext::kExcludeJoints;
        }
        return excluded;
    }

private:
    MHWRender::MSceneRender::MSceneFilterOption filter_;
    MSelectionList selection_;
    bool hasSelection_ = false;
};

}  // namespace

class MmdOrderedRenderOverride::OrderedRenderOperation
    : public MHWRender::MUserRenderOperation {
public:
    using MShaderInstance = MHWRender::MShaderInstance;
    using MTexture = MHWRender::MTexture;
    using MTextureManager = MHWRender::MTextureManager;

    struct ShapeRecord {
        MDagPath path;
        MObjectHandle handle;
    };

    OrderedRenderOperation(const MString& name,
                           MmdOrderedRenderOverride* owner,
                           std::vector<ShapeRecord> records,
                           const std::string& shaderPath)
        : MUserRenderOperation(name)
        , owner_(owner)
        , records_(std::move(records))
        , shaderPath_(shaderPath)
    {
        resetFrame();
    }

    ~OrderedRenderOperation() override { releaseResources(); }

    void setRecords(std::vector<ShapeRecord> records)
    {
        records_ = std::move(records);
        resetFrame();
    }


    bool setShaderPath(const std::string& shaderPath)
    {
        invalidatePreflightCache();
        if (!releaseShaderCache()) {
            return false;
        }
        shaderPath_ = shaderPath;
        return true;
    }

    void resetWitness()
    {
        drawCount_ = 0U;
        casterDrawCount_ = 0U;
        receiverDrawCount_ = 0U;
        casterMaterialIndices_.clear();
        pmxOrder_.clear();
        outlineOrder_.clear();
        lastError_.clear();
        frameResources_ = MmdShadowResources::FrameResources();
        frameResourcesReady_ = false;
        shadowReady_ = false;
        targetWidth_ = 0U;
        targetHeight_ = 0U;
        targetHandleReady_ = false;
    }

    void resetFrame()
    {
        streamsActive_ = false;
        framePrepared_ = false;
        framePreparationFailed_ = false;
        resetWitness();
    }

    MStatus execute(const MHWRender::MDrawContext& drawContext) override
    {
        return executePass(drawContext, false);
    }

    MStatus executePass(const MHWRender::MDrawContext& drawContext,
                        bool opaquePhase)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.Execute");
        MString drawDestination;
        drawContext.renderingDestination(drawDestination);
        destination_ = drawDestination.asChar();
#ifndef _WIN32
        return fail("MMD ordered render requires DirectX 11");
#else
        // Raw DX11 draws bypass VP2 render-item draw modes. Respect this
        // panel's style before drawing any filled body, hull or shadow pass.
        const unsigned int style = drawContext.getDisplayStyle();
        if (!(style & (MHWRender::MFrameContext::kGouraudShaded |
                       MHWRender::MFrameContext::kFlatShaded))) {
            return MStatus::kSuccess;
        }
        if (!prepareFrame(drawContext)) {
            return MStatus::kFailure;
        }

        if (opaquePhase && frameResourcesReady_ &&
            frameResources_.selfShadowMode > 0) {
            if (!renderCasters(drawContext)) {
                return MStatus::kFailure;
            }
        }

        for (const DrawPlan& plan : framePlans_) {
            const bool planOpaque =
                plan.order.pass != mmd::MmdDrawPass::Transparent;
            if (planOpaque != opaquePhase) {
                continue;
            }
            MProfilingScope drawProfile(mmdRenderProfileCategory(), MProfiler::kColorB_L1,
                                        plan.outline ? "MMD.DrawOutline" : "MMD.DrawBody");
            MShaderInstance* shader =
                shaderFor(plan.material, plan.order.pass, plan.outline);
            if (!shader || shader->bind(drawContext) != MStatus::kSuccess) {
                return fail("ordered shader bind failed");
            }
            int selfShadowMode = 0;
            if (!bindMaterial(shader, plan,
                              (style & MHWRender::MFrameContext::kTextured) != 0U) ||
                (!plan.outline && !bindToonSampler(shader)) ||
                !setBodyShadowParameters(shader, plan, selfShadowMode) ||
                !setFrameParameters(shader, drawContext, plan.world) ||
                shader->updateParameters(drawContext) != MStatus::kSuccess ||
                shader->activatePass(drawContext, 0U) != MStatus::kSuccess) {
                shader->unbind(drawContext);
                resetInputAssembler();
                return fail("ordered shader parameter update failed");
            }

            bindVertices();
            context_->IASetIndexBuffer(indexBuffer_, DXGI_FORMAT_R32_UINT, 0U);
            context_->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            context_->DrawIndexed(plan.indexCount,
                                  plan.firstIndex,
                                  0);
            ++drawCount_;
            if (selfShadowMode > 0) {
                ++receiverDrawCount_;
            }
            pmxOrder_.push_back(plan.order);
            outlineOrder_.push_back(plan.outline);
            resetInputAssembler();
            if (shader->unbind(drawContext) != MStatus::kSuccess) {
                return fail("ordered shader unbind failed");
            }
        }
        return MStatus::kSuccess;
#endif
    }

    bool requiresResetDeviceStates() const override { return true; }

#ifdef _WIN32
    class StreamOp final : public MHWRender::MDataServerOperation {
        OrderedRenderOperation& owner_;
    public:
        explicit StreamOp(OrderedRenderOperation& owner)
            : MDataServerOperation("mmdOrderedStreams"), owner_(owner) {}

        MStatus execute(const MHWRender::MDrawContext& ctx, const MViewportScene& scene) override
        {
            owner_.captureStreams(ctx, scene);
            return MS::kSuccess;
        }
    };

    void captureStreams(const MHWRender::MDrawContext& ctx,
                        const MHWRender::MDataServerOperation::MViewportScene& scene)
    {
        streamsActive_ = false;
        streams_.reason = "inactive";
        if (records_.size() != 1 || !ensureResources(ctx)) return;
        const auto& record = records_.front();
        MDagPath source;
        if (!record.handle.isValid() || !record.handle.isAlive() || !record.path.isValid() ||
            !record.path.isVisible() || record.path.isTemplated() ||
            !sourceMeshPath(record.path, source)) return;
        MStatus status;
        auto* shape = MmdRenderShape::fromMObject(record.handle.object(), &status);
        if (!shape || !status) return;
        shape->updateDirtyMaterials();
        bool mappingChanged = false;
        streamsActive_ = streams_.capture(scene, source, *shape, device_, context_, mappingChanged);
        if (mappingChanged) cachedGeometryKey_.clear();
    }
#endif

    std::string diagnosticsJson(bool captureShadowDepth, bool missingRenderData) const
    {
        std::ostringstream result;
        result << "{\"override\":\"" << kOverrideName
               << "\",\"registered\":true,\"state\":\""
               << (lastError_.empty() ? "active" : "error")
               << "\",\"enabled\":true,\"drawCount\":" << drawCount_
               << ",\"panel\":\"" << jsonEscape(destination_) << "\""
               << ",\"shapeCount\":" << records_.size()
               << ",\"missingRenderData\":" << (missingRenderData ? "true" : "false")
               << ",\"reasonCode\":\"" << (missingRenderData ? "missing_render_data" : "") << "\""
               << ",\"casterDrawCount\":" << casterDrawCount_
               << ",\"vp2Streams\":" << (streamsActive_ ? "true" : "false")
               << ",\"vp2StreamFrames\":" << streamFrames_
#ifdef _WIN32
               << ",\"vp2Fallback\":\"" << streams_.reason << "\""
#endif
               << ",\"geometryUploads\":" << geometryUploadCount_
               << ",\"casterMaterialIndices\":[";
        for (std::size_t index = 0U; index < casterMaterialIndices_.size();
             ++index) {
            if (index != 0U) {
                result << ',';
            }
            result << casterMaterialIndices_[index];
        }
        result << "],\"receiverDrawCount\":" << receiverDrawCount_
               << ",\"frameResourcesReady\":"
               << (frameResourcesReady_ ? "true" : "false")
               << ",\"sameFrameShadowReady\":"
               << (shadowReady_ ? "true" : "false")
               << ",\"selfShadowMode\":"
               << frameResources_.selfShadowMode
               << ",\"targetSize\":{\"width\":" << targetWidth_
               << ",\"height\":" << targetHeight_
               << "},\"targetHandleReady\":"
               << (targetHandleReady_ ? "true" : "false")
               << ",\"error\":\"" << jsonEscape(lastError_)
               << "\",\"pmxOrder\":[";
        for (std::size_t index = 0U; index < pmxOrder_.size(); ++index) {
            if (index != 0U) {
                result << ',';
            }
            result << "{\"materialIndex\":"
                   << pmxOrder_[index].materialIndex
                   << ",\"submeshIndex\":"
                   << pmxOrder_[index].submeshIndex
                   << ",\"pass\":\""
                   << mmd::mmdDrawPassName(pmxOrder_[index].pass)
                   << "\",\"outline\":"
                   << (outlineOrder_[index] ? "true" : "false") << "}";
        }
        result << "]";
        if (captureShadowDepth) {
            result << ",\"shadowDepth\":" << shadowDepthJson();
        }
        result << "}";
        return result.str();
    }

    bool prepareForPluginUnload()
    {
#ifdef _WIN32
        return releaseResourcesForUnload();
#else
        return true;
#endif
    }

private:
    // Explicit witness readback only. Normal frame rendering never maps the
    // 2048-square GPU target to the CPU.
    std::string shadowDepthJson() const
    {
        if (!shadowReady_ || !frameResources_.colorTarget) {
            return "{\"available\":false}";
        }
        int rowPitch = 0;
        std::size_t slicePitch = 0U;
        void* raw = frameResources_.colorTarget->rawData(rowPitch, slicePitch);
        const unsigned int size = MmdShadowResources::kTargetSize;
        if (!raw || rowPitch < static_cast<int>(size * sizeof(float)) ||
            slicePitch < static_cast<std::size_t>(rowPitch) * size) {
            if (raw) {
                MHWRender::MRenderTarget::freeRawData(raw);
            }
            return "{\"available\":false}";
        }
        std::size_t written = 0U;
        std::size_t invalid = 0U;
        float minimum = 1.0F;
        float maximum = 0.0F;
        std::uint64_t hash = 1469598103934665603ULL;
        const auto* bytes = static_cast<const unsigned char*>(raw);
        for (unsigned int y = 0U; y < size; ++y) {
            for (unsigned int x = 0U; x < size; ++x) {
                float value;
                const auto* pixel = bytes + static_cast<std::size_t>(y) * rowPitch +
                                    static_cast<std::size_t>(x) * sizeof(float);
                std::memcpy(&value, pixel, sizeof(value));
                for (std::size_t index = 0U; index < sizeof(value); ++index) {
                    hash = (hash ^ pixel[index]) * 1099511628211ULL;
                }
                if (!std::isfinite(value) || value < 0.0F || value > 1.0F) {
                    ++invalid;
                } else if (value < 1.0F) {
                    ++written;
                    minimum = std::min(minimum, value);
                    maximum = std::max(maximum, value);
                }
            }
        }

        MHWRender::MRenderTarget::freeRawData(raw);
        std::ostringstream result;
        result << "{\"available\":true,\"writtenSamples\":" << written
               << ",\"invalidSamples\":" << invalid
               << ",\"minimum\":" << minimum << ",\"maximum\":" << maximum
               << ",\"hash\":\"" << std::hex << hash << "\"}";
        return result.str();
    }

    struct DrawPlan {
        mmd::MmdRenderQueueInput material;
        mmd::MmdRenderQueueEntry order;
        bool outline = false;
        MMatrix world = MMatrix::identity;
        unsigned int firstIndex = 0U;
        unsigned int indexCount = 0U;
    };

    struct GeometryKey {
        MObjectHandle handle;
        std::uint64_t revision;
        std::uint64_t bufferRevision;
        MMatrix world;
        bool visible;
        bool sameBuffers(const GeometryKey& other) const
        {
            return handle == other.handle && bufferRevision == other.bufferRevision &&
                   visible == other.visible;
        }
        bool operator==(const GeometryKey& other) const
        {
            return revision == other.revision && world == other.world &&
                   sameBuffers(other);
        }
    };

#ifdef _WIN32
    static bool samePreflightMaterial(
        const mmd::MmdRenderQueueInput& left,
        const mmd::MmdRenderQueueInput& right)
    {
        return mmd::sameMmdRenderQueueInput(left, right);
    }

    static bool samePreflightPlan(const DrawPlan& left,
                                  const DrawPlan& right)
    {
        return left.order.materialIndex == right.order.materialIndex &&
               left.order.submeshIndex == right.order.submeshIndex &&
               left.order.pass == right.order.pass &&
               left.order.inputIndex == right.order.inputIndex &&
               left.outline == right.outline &&
               samePreflightMaterial(left.material, right.material);
    }

    bool samePreflightPlans(const std::vector<DrawPlan>& cached,
                            const std::vector<DrawPlan>& current,
                            bool castersOnly) const
    {
        auto cachedPlan = cached.begin();
        auto currentPlan = current.begin();
        while (true) {
            if (castersOnly) {
                while (cachedPlan != cached.end() && !isCasterPlan(*cachedPlan)) {
                    ++cachedPlan;
                }
                while (currentPlan != current.end() && !isCasterPlan(*currentPlan)) {
                    ++currentPlan;
                }
            }
            if (cachedPlan == cached.end() || currentPlan == current.end()) {
                return cachedPlan == cached.end() && currentPlan == current.end();
            }
            if (!samePreflightPlan(*cachedPlan, *currentPlan)) {
                return false;
            }
            ++cachedPlan;
            ++currentPlan;
        }
    }

    void invalidatePreflightCache()
    {
        bodyPreflightValid_ = false;
        casterPreflightValid_ = false;
        bodyPreflightPlans_.clear();
        casterPreflightPlans_.clear();
    }

    struct NativeVertex {
        float position[3];
        float texCoord0[2];
        float texCoord1[2];
        float vertexColor0[4];
        float vertexColor1[4];
        float normal[3];
        float tangent[3];
        float binormal[3];
    };

    static_assert(sizeof(NativeVertex) == 96U,
                  "unexpected ordered vertex packing");

    static constexpr D3D11_INPUT_ELEMENT_DESC kInputLayout[8] = {
        {"POSITION", 0U, DXGI_FORMAT_R32G32B32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, position)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"TEXCOORD", 0U, DXGI_FORMAT_R32G32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, texCoord0)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"TEXCOORD", 1U, DXGI_FORMAT_R32G32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, texCoord1)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"COLOR", 0U, DXGI_FORMAT_R32G32B32A32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, vertexColor0)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"COLOR", 1U, DXGI_FORMAT_R32G32B32A32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, vertexColor1)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"NORMAL", 0U, DXGI_FORMAT_R32G32B32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, normal)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"TANGENT", 0U, DXGI_FORMAT_R32G32B32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, tangent)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
        {"BINORMAL", 0U, DXGI_FORMAT_R32G32B32_FLOAT, 0U,
         static_cast<UINT>(offsetof(NativeVertex, binormal)),
         D3D11_INPUT_PER_VERTEX_DATA, 0U},
    };

    struct D3DRelease {
        template <typename T>
        static void release(T*& object)
        {
            if (object) {
                object->Release();
                object = nullptr;
            }
        }
    };

    class RawTargetScope {
    public:
        explicit RawTargetScope(ID3D11DeviceContext* context)
            : context_(context)
        {
            if (!context_) {
                return;
            }
            context_->OMGetRenderTargets(
                D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT,
                renderTargets_, &depthStencilView_);
            viewportCount_ = D3D11_VIEWPORT_AND_SCISSORRECT_OBJECT_COUNT_PER_PIPELINE;
            context_->RSGetViewports(&viewportCount_, viewports_);
            captured_ = true;
        }

        ~RawTargetScope()
        {
            if (!captured_) {
                return;
            }
            context_->OMSetRenderTargets(
                D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT, renderTargets_,
                depthStencilView_);
            context_->RSSetViewports(viewportCount_, viewports_);
            for (ID3D11RenderTargetView*& renderTarget : renderTargets_) {
                D3DRelease::release(renderTarget);
            }
            D3DRelease::release(depthStencilView_);
        }

        bool bind(MHWRender::MRenderTarget* colorTarget,
                  MHWRender::MRenderTarget* depthTarget)
        {
            if (!captured_ || !colorTarget || !depthTarget) {
                return false;
            }
            ID3D11RenderTargetView* colorView =
                static_cast<ID3D11RenderTargetView*>(
                    colorTarget->resourceHandle());
            ID3D11DepthStencilView* depthView =
                static_cast<ID3D11DepthStencilView*>(
                    depthTarget->resourceHandle());
            if (!colorView || !depthView) {
                return false;
            }

            context_->OMSetRenderTargets(1U, &colorView, depthView);
            const D3D11_VIEWPORT viewport = {
                0.0F,
                0.0F,
                static_cast<float>(kOrderedTargetSize),
                static_cast<float>(kOrderedTargetSize),
                0.0F,
                1.0F};
            context_->RSSetViewports(1U, &viewport);
            const float clearColor[4] = {1.0F, 1.0F, 1.0F, 1.0F};
            context_->ClearRenderTargetView(colorView, clearColor);
            context_->ClearDepthStencilView(depthView, D3D11_CLEAR_DEPTH,
                                             1.0F, 0U);
            return true;
        }

        bool captured() const { return captured_; }

    private:
        static constexpr UINT kMaxRenderTargets =
            D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT;
        static constexpr UINT kMaxViewports =
            D3D11_VIEWPORT_AND_SCISSORRECT_OBJECT_COUNT_PER_PIPELINE;

        ID3D11DeviceContext* context_ = nullptr;
        ID3D11RenderTargetView* renderTargets_[kMaxRenderTargets] = {};
        ID3D11DepthStencilView* depthStencilView_ = nullptr;
        D3D11_VIEWPORT viewports_[kMaxViewports] = {};
        UINT viewportCount_ = 0U;
        bool captured_ = false;
    };

    const char* techniqueFor(const mmd::MmdRenderQueueInput& material,
                             mmd::MmdDrawPass pass,
                             bool outline) const
    {
        if (outline) {
            if (pass == mmd::MmdDrawPass::Transparent) {
                return material.doubleSided
                           ? "MMDNativeOutlineTranslucentDoubleSided"
                           : "MMDNativeOutlineTranslucent";
            }
            return material.doubleSided ? "MMDNativeOutlineDoubleSided"
                                        : "MMDNativeOutline";
        }
        if (pass == mmd::MmdDrawPass::Transparent) {
            return material.doubleSided ? "MMDNativeTranslucentDoubleSided"
                                        : "MMDNativeTranslucent";
        }
        return material.doubleSided ? "MMDNativeOpaqueDoubleSided"
                                    : "MMDNativeOpaque";
    }

    static bool casterUsesAlpha(const DrawPlan& plan)
    {
        return plan.order.pass != mmd::MmdDrawPass::Opaque;
    }

    bool isCasterPlan(const DrawPlan& plan) const
    {
        return !plan.outline && plan.material.selfShadowMap;
    }

    MStatus fail(const std::string& message)
    {
        invalidatePreflightCache();
        lastError_ = message;
        if (owner_) {
            owner_->requestFallback(message);
        }
        return MStatus::kFailure;
    }

    bool collectFrame(std::vector<DrawPlan>& plans,
                      std::vector<NativeVertex>& vertices,
                      std::vector<unsigned int>& indices,
                      MSelectionList& visibleSelection,
                      std::size_t vertexCountHint,
                      std::size_t indexCountHint,
                      bool rebuildBuffers)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.CollectFrame");
        // Reserve the current visible streams once, avoiding repeated copies
        // of earlier shapes as the aggregate CPU buffers grow.
        if (rebuildBuffers) {
            vertices.reserve(vertexCountHint);
            indices.reserve(indexCountHint);
        }
        std::size_t packedVertexCount = 0U;
        std::size_t packedIndexCount = 0U;
        for (std::size_t shapeIndex = 0U; shapeIndex < records_.size();
             ++shapeIndex) {
            const ShapeRecord& record = records_[shapeIndex];
            if (!record.handle.isValid() || !record.handle.isAlive() ||
                !record.path.isValid()) {
                fail("ordered shape handle/path is invalid");
                return false;
            }
            MStatus visibilityStatus;
            const bool visible = record.path.isVisible(&visibilityStatus);
            if (!visibilityStatus) {
                fail("ordered shape visibility lookup failed");
                return false;
            }
            if (!visible) {
                continue;
            }
            MStatus templatedStatus;
            const bool templated = record.path.isTemplated(&templatedStatus);
            if (!templatedStatus) {
                fail("ordered shape template lookup failed");
                return false;
            }
            if (templated) {
                continue;
            }
            MStatus status;
            MmdRenderShape* shape =
                MmdRenderShape::fromMObject(record.handle.object(), &status);
            if (!shape || !status || !shape->hasValidGeometry()) {
                fail("ordered shape geometry is unavailable");
                return false;
            }

            if (!visibleSelection.add(record.path)) {
                fail("ordered caster selection could not be built");
                return false;
            }

            const MmdRenderShape::GeometryData& geometry = shape->geometry();
            const std::size_t vertexCount = geometry.positions.size() / 3U;
            if (vertexCount == 0U || geometry.positions.size() % 3U != 0U ||
                geometry.normals.size() < vertexCount * 3U ||
                geometry.uvs.size() < vertexCount * 2U) {
                fail("ordered shape geometry streams are incomplete");
                return false;
            }
            if (geometry.queueGeometry.empty()) {
                continue;
            }
            const unsigned int vertexBase =
                static_cast<unsigned int>(packedVertexCount);
            if (packedVertexCount > std::numeric_limits<unsigned int>::max() -
                                      vertexCount) {
                fail("ordered vertex buffer is too large");
                return false;
            }
            if (rebuildBuffers) {
                MProfilingScope packProfile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                            "MMD.PackVertices");
                for (std::size_t vertex = 0U; vertex < vertexCount; ++vertex) {
                    NativeVertex packet = {};
                    const std::size_t source = vertex * 3U;
                    packet.position[0] = geometry.positions[source];
                    packet.position[1] = geometry.positions[source + 1U];
                    packet.position[2] = geometry.positions[source + 2U];
                    packet.normal[0] = geometry.normals[source];
                    packet.normal[1] = geometry.normals[source + 1U];
                    packet.normal[2] = geometry.normals[source + 2U];
                    // The native shader uses the otherwise unused tangent
                    // slot for the same zero-normal repair as the CPU path.
                    if (streamsActive_)
                        std::copy_n(shape->staticNormals().data() + source, 3, packet.tangent);
                    packet.texCoord0[0] = geometry.uvs[vertex * 2U];
                    packet.texCoord0[1] = geometry.uvs[vertex * 2U + 1U];
                    vertices.push_back(packet);
                }
            }
            packedVertexCount += vertexCount;

            for (const MmdRenderShape::QueueGeometry& queueGeometry :
                 geometry.queueGeometry) {
                if (queueGeometry.indices.empty() ||
                    queueGeometry.indices.size() >
                        std::numeric_limits<UINT>::max()) {
                    fail("ordered queue entry has no valid indices");
                    return false;
                }
                if (packedIndexCount >
                    std::numeric_limits<UINT>::max() -
                        queueGeometry.indices.size()) {
                    fail("ordered index buffer is too large");
                    return false;
                }
                DrawPlan plan;
                plan.material = queueGeometry.material;
                if (plan.material.toonTexturePath.empty()) {
                    plan.material.toonTexturePath =
                        mmd::nativeMaterialSharedToonPath(plan.material.sharedToonIndex);
                }
                plan.order = queueGeometry.entry;
                MStatus matrixStatus;
                plan.world = record.path.inclusiveMatrix(&matrixStatus);
                if (!matrixStatus) {
                    fail("ordered shape world matrix is unavailable");
                    return false;
                }
                plan.firstIndex = static_cast<UINT>(packedIndexCount);
                plan.indexCount = static_cast<UINT>(queueGeometry.indices.size());
                // Unchanged streams retain the indices validated at upload.
                if (rebuildBuffers) {
                    MProfilingScope packProfile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                                "MMD.PackIndices");
                    for (const uint32_t localIndex : queueGeometry.indices) {
                        const std::size_t sourceIndex =
                            static_cast<std::size_t>(queueGeometry.vertexOffset) +
                            static_cast<std::size_t>(localIndex);
                        if (sourceIndex >= vertexCount) {
                            fail("ordered queue index exceeds shape vertices");
                            return false;
                        }
                        indices.push_back(vertexBase +
                                         static_cast<unsigned int>(sourceIndex));
                    }
                }
                packedIndexCount += queueGeometry.indices.size();
                const bool outline = queueGeometry.material.edgeDrawing &&
                                     queueGeometry.material.edgeSize > 0.0F &&
                                     queueGeometry.material.edgeAlpha > 0.0F;
                const bool transparent =
                    queueGeometry.entry.pass == mmd::MmdDrawPass::Transparent;
                if (outline && !transparent) {
                    DrawPlan outlinePlan = plan;
                    outlinePlan.outline = true;
                    plans.push_back(std::move(outlinePlan));
                }
                plans.push_back(std::move(plan));
                if (outline && transparent) {
                    DrawPlan outlinePlan = plans.back();
                    outlinePlan.outline = true;
                    plans.push_back(std::move(outlinePlan));
                }
            }
        }
        return true;
    }

    void updateTargetDiagnostics()
    {
        if (!frameResources_.colorTarget || !frameResources_.depthTarget) {
            return;
        }
        MHWRender::MRenderTargetDescription description;
        frameResources_.colorTarget->targetDescription(description);
        targetWidth_ = description.width();
        targetHeight_ = description.height();
        targetHandleReady_ =
            frameResources_.colorTarget->resourceHandle() != nullptr &&
            frameResources_.depthTarget->resourceHandle() != nullptr;
    }

    bool setCasterParameters(MShaderInstance* shader, const DrawPlan& plan)
    {
        // CasterPS only writes depth. CasterCutoutPS also reads main alpha.
        if (casterUsesAlpha(plan)) {
            const auto& material = plan.material;
            auto* texture = acquireTexture(material.mainTexturePath);
            MHWRender::MTextureAssignment assignment{texture};
            if ((texture && !shader->setParameter("MainTexture", assignment)) ||
                !shader->setParameter("HasMainTexture", texture ? 1 : 0) ||
                !shader->setParameter("MainTextureMultiply", material.mainTextureMultiply.data()) ||
                !shader->setParameter("MainTextureAdd", material.mainTextureAdd.data()) ||
                !shader->setParameter("DiffuseColorA", material.diffuseAlpha) ||
                !shader->setParameter("Opacity", 1.0F)) return false;
        }
        return shader->setParameter("World", plan.world) &&
               shader->setParameter("CasterLightViewProjection",
                                    frameResources_.lightViewProjection) &&
               shader->setParameter("CasterDepthBias",
                                    frameResources_.depthBias);
    }

    bool setBodyShadowParameters(MShaderInstance* shader,
                                 const DrawPlan& plan,
                                 int& selfShadowMode)
    {
        const bool receiverEligible =
            !plan.outline && plan.material.selfShadow && frameResourcesReady_ &&
            shadowReady_ && frameResources_.selfShadowMode > 0 &&
            frameResources_.colorTarget != nullptr;
        selfShadowMode = receiverEligible ? frameResources_.selfShadowMode : 0;

        if (selfShadowMode > 0) {
            MHWRender::MRenderTargetAssignment assignment{
                frameResources_.colorTarget};
            if (shader->setParameter("NativeCasterDepthTexture", assignment) !=
                MStatus::kSuccess) {
                return false;
            }
            MmdShadowResources::registerReceiverShader(shader);
            receiverShaders_.insert(shader);
        }
        if (frameResourcesReady_ &&
            (shader->setParameter("CasterLightViewProjection",
                                  frameResources_.lightViewProjection) !=
                 MStatus::kSuccess ||
             shader->setParameter("CasterDepthBias", frameResources_.depthBias) !=
                 MStatus::kSuccess)) {
            return false;
        }
        return shader->setParameter("NativeSelfShadowMode", selfShadowMode) ==
               MStatus::kSuccess;
    }

    MShaderInstance* casterShaderFor(const DrawPlan& plan)
    {
        const char* technique = casterUsesAlpha(plan) ? "MMDNativeCasterCutout" : "MMDNativeCaster";
        const std::string key = std::string("caster:") + technique;
        return shaderForTechnique(key, technique, false, "caster");
    }

    bool preflightCasters(const std::vector<DrawPlan>& plans,
                          const MHWRender::MDrawContext& drawContext)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.PreflightCasters");
        for (const DrawPlan& plan : plans) {
            if (!isCasterPlan(plan)) {
                continue;
            }
            MShaderInstance* shader = casterShaderFor(plan);
            if (!shader || shader->bind(drawContext) != MStatus::kSuccess) {
                fail("ordered caster preflight shader bind failed");
                return false;
            }
            const bool parametersReady =
                setCasterParameters(shader, plan);
            const bool parametersUpdated =
                parametersReady &&
                shader->updateParameters(drawContext) == MStatus::kSuccess;
            const bool passActivated =
                parametersUpdated &&
                shader->activatePass(drawContext, 0U) == MStatus::kSuccess;
            const MStatus unbindStatus = shader->unbind(drawContext);
            if (!parametersReady || !parametersUpdated || !passActivated ||
                unbindStatus != MStatus::kSuccess) {
                fail("ordered caster preflight failed");
                return false;
            }
        }
        return true;
    }

    bool renderCasters(const MHWRender::MDrawContext& drawContext)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.RenderCasters");
        RawTargetScope targetScope(context_);
        if (!targetScope.captured() ||
            !targetScope.bind(frameResources_.colorTarget,
                              frameResources_.depthTarget)) {
            shadowReady_ = false;
            fail("ordered caster target binding failed");
            return false;
        }
        targetHandleReady_ = true;
        for (const DrawPlan& plan : framePlans_) {
            if (!isCasterPlan(plan)) {
                continue;
            }
            MShaderInstance* shader = casterShaderFor(plan);
            if (!shader || shader->bind(drawContext) != MStatus::kSuccess) {
                shadowReady_ = false;
                fail("ordered caster shader bind failed");
                return false;
            }
            const bool parametersReady =
                setCasterParameters(shader, plan);
            const bool parametersUpdated =
                parametersReady &&
                shader->updateParameters(drawContext) == MStatus::kSuccess;
            const bool passActivated =
                parametersUpdated &&
                shader->activatePass(drawContext, 0U) == MStatus::kSuccess;
            if (!parametersReady || !parametersUpdated || !passActivated) {
                shader->unbind(drawContext);
                resetInputAssembler();
                shadowReady_ = false;
                fail("ordered caster shader parameter update failed");
                return false;
            }

            bindVertices();
            context_->IASetIndexBuffer(indexBuffer_, DXGI_FORMAT_R32_UINT, 0U);
            context_->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            context_->DrawIndexed(plan.indexCount, plan.firstIndex, 0);
            ++casterDrawCount_;
            casterMaterialIndices_.push_back(plan.order.materialIndex);
            resetInputAssembler();
            if (shader->unbind(drawContext) != MStatus::kSuccess) {
                shadowReady_ = false;
                fail("ordered caster shader unbind failed");
                return false;
            }
        }
        shadowReady_ = true;
        return true;
    }

    bool prepareFrame(const MHWRender::MDrawContext& drawContext)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.PrepareFrame");
        if (framePrepared_) {
            return true;
        }
        if (framePreparationFailed_) {
            return false;
        }

        std::vector<DrawPlan> newPlans;
        std::vector<NativeVertex> vertices;
        std::vector<unsigned int> indices;
        MSelectionList visibleSelection;
        if (!ensureResources(drawContext)) {
            framePreparationFailed_ = true;
            return false;
        }
        if (!streamsActive_) streams_.invalidate();
        if (streamsActive_) ++streamFrames_;
        std::vector<GeometryKey> key;
        bool keyValid = true;
        std::size_t vertexCount = 0U;
        std::size_t indexCount = 0U;
        for (const ShapeRecord& record : records_) {
            MStatus status;
            MmdRenderShape* shape = record.handle.isValid() && record.handle.isAlive()
                ? MmdRenderShape::fromMObject(record.handle.object(), &status) : nullptr;
            if (shape && status && !streamsActive_) {
                shape->updateEvaluatedData();
            }
            if (!shape || !status || !shape->hasValidGeometry() || !record.path.isValid()) {
                keyValid = false;
                break;
            }
            const bool visible = record.path.isVisible() && !record.path.isTemplated();
            key.push_back({record.handle, shape->renderDataRevision(), shape->geometryBufferRevision(),
                           record.path.inclusiveMatrix(), visible});
            const auto& geometry = shape->geometry();
            if (visible && !geometry.queueGeometry.empty()) {
                const std::size_t count = geometry.positions.size() / 3U;
                if (count > std::numeric_limits<UINT>::max() / sizeof(NativeVertex) - vertexCount) {
                    framePreparationFailed_ = true;
                    return fail("ordered frame exceeds DX11 buffer size") == MS::kSuccess;
                }
                vertexCount += count;
                for (const auto& entry : geometry.queueGeometry) {
                    if (entry.indices.size() >
                        std::numeric_limits<UINT>::max() / sizeof(unsigned int) - indexCount) {
                        framePreparationFailed_ = true;
                        return fail("ordered frame exceeds DX11 buffer size") == MS::kSuccess;
                    }
                    indexCount += entry.indices.size();
                }
            }
        }
        const bool reuseBuffers = keyValid && streamsActive_ == streamedBuffers_ &&
            vertexBuffer_ && indexBuffer_ &&
            key.size() == cachedGeometryKey_.size() &&
            std::equal(key.begin(), key.end(), cachedGeometryKey_.begin(),
                       [](const GeometryKey& left, const GeometryKey& right) {
                           return left.sameBuffers(right);
                       });
        const bool reusePlans = reuseBuffers && !key.empty() && key == cachedGeometryKey_;
        if (reusePlans) {
            for (std::size_t i = 0; i < key.size(); ++i) {
                if (key[i].visible && !visibleSelection.add(records_[i].path)) {
                    return fail("ordered cached selection could not be built") == MS::kSuccess;
                }
            }
        } else if (!collectFrame(newPlans, vertices, indices, visibleSelection,
                                 vertexCount, indexCount, !reuseBuffers)) {
            framePreparationFailed_ = true;
            return false;
        }
        // Keep the last successfully packed plans in place across frames.
        if (!reusePlans && newPlans.empty()) {
            cachedGeometryKey_.clear();
            framePlans_.clear();
            framePrepared_ = true;
            return true;
        }
        if (!reuseBuffers && streamsActive_) streams_.remap(vertices, indices);
        if (!reuseBuffers && !uploadFrame(vertices, indices)) {
            framePreparationFailed_ = true;
            return false;
        }
        streamedBuffers_ = streamsActive_;
        cachedGeometryKey_ = std::move(key);
        if (!reusePlans) framePlans_ = std::move(newPlans);
        const auto& plans = framePlans_;
        MmdShadowResources* nativeCasterOwner =
            owner_ ? owner_->nativeCasterOwner_.get() : nullptr;
        if (!nativeCasterOwner) {
            fail("ordered native caster resource owner is unavailable");
            framePreparationFailed_ = true;
            return false;
        }
        const MStatus resourceStatus = nativeCasterOwner->prepareFrameResources(
            visibleSelection, frameResources_, true);
        if (resourceStatus != MStatus::kSuccess) {
            fail("ordered native caster frame resource preparation failed");
            framePreparationFailed_ = true;
            return false;
        }
        frameResourcesReady_ = frameResources_.ready;
        updateTargetDiagnostics();
        const bool textured =
            (drawContext.getDisplayStyle() & MHWRender::MFrameContext::kTextured) != 0U;
        const bool bodyPreflightRequired =
            !bodyPreflightValid_ || bodyPreflightTextured_ != textured ||
            !samePreflightPlans(bodyPreflightPlans_, plans, false);
        const bool castersActive =
            frameResourcesReady_ && frameResources_.selfShadowMode > 0;
        const bool casterPreflightRequired =
            castersActive &&
            (!casterPreflightValid_ ||
             casterPreflightShadowMode_ != frameResources_.selfShadowMode ||
             !samePreflightPlans(casterPreflightPlans_, plans, true));
        if ((bodyPreflightRequired && !preflight(plans, drawContext)) ||
            (casterPreflightRequired && !preflightCasters(plans, drawContext))) {
            framePreparationFailed_ = true;
            return false;
        }
        // Publish only after every required preflight succeeds. Dynamic
        // camera, world and light values are still set and checked by the
        // actual draw on every frame; this cache covers stable shader,
        // technique, texture and material structure only.
        if (bodyPreflightRequired) {
            bodyPreflightPlans_ = plans;
            bodyPreflightTextured_ = textured;
            bodyPreflightValid_ = true;
        }
        if (casterPreflightRequired) {
            casterPreflightPlans_ = plans;
            casterPreflightShadowMode_ = frameResources_.selfShadowMode;
            casterPreflightValid_ = true;
        }
        framePrepared_ = true;
        return true;
    }

    bool ensureResources(const MHWRender::MDrawContext&)
    {
        MHWRender::MRenderer* renderer = MHWRender::MRenderer::theRenderer(false);
        if (!renderer || renderer->drawAPI() != MHWRender::kDirectX11) {
            fail("DirectX 11 renderer is unavailable");
            return false;
        }
        ID3D11Device* device =
            static_cast<ID3D11Device*>(renderer->GPUDeviceHandle());
        if (!device) {
            fail("MRenderer::GPUDeviceHandle returned null");
            return false;
        }
        if (device_ != device) {
            if (!releaseResourcesForUnload()) {
                fail("ordered resource retirement failed during device change");
                return false;
            }
            device_ = device;
            device_->GetImmediateContext(&context_);
            if (!context_) {
                fail("ID3D11Device::GetImmediateContext failed");
                return false;
            }
        }
        if (inputLayout_) {
            return true;
        }
        ID3DBlob* vertexShader = nullptr;
        ID3DBlob* errorBlob = nullptr;
        // Custom shaders share the bundled vertex input, so it defines the layout.
        const std::filesystem::path shaderFilePath =
            std::filesystem::u8path(mmd::bundledNativeShaderPath());
        const HRESULT compileStatus = D3DCompileFromFile(
            shaderFilePath.c_str(), nullptr,
            D3D_COMPILE_STANDARD_FILE_INCLUDE, "MainVS", "vs_5_0",
            D3DCOMPILE_ENABLE_STRICTNESS, 0U, &vertexShader, &errorBlob);
        if (FAILED(compileStatus)) {
            D3DRelease::release(errorBlob);
            D3DRelease::release(vertexShader);
            fail("D3DCompileFromFile(MainVS) failed");
            return false;
        }
        const HRESULT layoutStatus = device_->CreateInputLayout(
            kInputLayout, 8U, vertexShader->GetBufferPointer(),
            vertexShader->GetBufferSize(), &inputLayout_);
        if (SUCCEEDED(layoutStatus) && MmdVp2Streams::enabled()) {
            D3D11_INPUT_ELEMENT_DESC elements[8];
            std::copy_n(kInputLayout, 8, elements);
            elements[0].InputSlot = 1;
            elements[5].InputSlot = 2;
            elements[0].AlignedByteOffset = elements[5].AlignedByteOffset = 0;
            device_->CreateInputLayout(elements, 8, vertexShader->GetBufferPointer(),
                                       vertexShader->GetBufferSize(), streams_.layout.GetAddressOf());
        }
        D3DRelease::release(errorBlob);
        D3DRelease::release(vertexShader);
        if (FAILED(layoutStatus)) {
            fail("CreateInputLayout failed");
            return false;
        }
        return true;
    }

    bool ensureDynamicBuffer(ID3D11Buffer*& buffer,
                             UINT byteWidth,
                             UINT bindFlags)
    {
        if (buffer &&
            bufferCapacity_[bindFlags == D3D11_BIND_INDEX_BUFFER] >= byteWidth) {
            return true;
        }
        D3D11_BUFFER_DESC description = {};
        description.Usage = D3D11_USAGE_DYNAMIC;
        description.ByteWidth = byteWidth;
        description.BindFlags = bindFlags;
        description.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        ID3D11Buffer* replacement = nullptr;
        if (FAILED(device_->CreateBuffer(&description, nullptr, &replacement))) {
            fail(bindFlags == D3D11_BIND_INDEX_BUFFER
                     ? "CreateBuffer(index) failed"
                     : "CreateBuffer(vertex) failed");
            return false;
        }
        D3DRelease::release(buffer);
        buffer = replacement;
        bufferCapacity_[bindFlags == D3D11_BIND_INDEX_BUFFER] = byteWidth;
        return true;
    }

    bool uploadBuffer(ID3D11Buffer*& buffer, UINT bindFlags, const void* data, UINT bytes)
    {
        if (!ensureDynamicBuffer(buffer, bytes, bindFlags)) return false;
        D3D11_MAPPED_SUBRESOURCE mapped = {};
        if (FAILED(context_->Map(buffer, 0U, D3D11_MAP_WRITE_DISCARD, 0U, &mapped))) {
            fail(bindFlags == D3D11_BIND_INDEX_BUFFER ? "Map(index) failed" : "Map(vertex) failed");
            return false;
        }
        std::memcpy(mapped.pData, data, bytes);
        context_->Unmap(buffer, 0U);
        return true;
    }

    bool uploadFrame(const std::vector<NativeVertex>& vertices,
                     const std::vector<unsigned int>& indices)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.UploadFrame");
        if (vertices.size() > std::numeric_limits<UINT>::max() / sizeof(NativeVertex) ||
            indices.size() > std::numeric_limits<UINT>::max() / sizeof(unsigned int)) {
            return fail("ordered frame exceeds DX11 buffer size") == MStatus::kSuccess;
        }
        const UINT vertexBytes =
            static_cast<UINT>(vertices.size() * sizeof(NativeVertex));
        const UINT indexBytes =
            static_cast<UINT>(indices.size() * sizeof(unsigned int));
        // Either allocation or WRITE_DISCARD can invalidate the old contents.
        // prepareFrame publishes the new key only after both uploads succeed.
        cachedGeometryKey_.clear();
        if (!uploadBuffer(vertexBuffer_, D3D11_BIND_VERTEX_BUFFER, vertices.data(), vertexBytes) ||
            !uploadBuffer(indexBuffer_, D3D11_BIND_INDEX_BUFFER, indices.data(), indexBytes)) {
            return false;
        }
        ++geometryUploadCount_;
        return true;
    }

    MShaderInstance* shaderForTechnique(const std::string& key,
                                        const char* technique,
                                        bool transparent,
                                        const char* role)
    {
        const auto found = shaders_.find(key);
        if (found != shaders_.end()) {
            return found->second;
        }
        MHWRender::MRenderer* renderer =
            MHWRender::MRenderer::theRenderer(false);
        const MHWRender::MShaderManager* manager =
            renderer ? renderer->getShaderManager() : nullptr;
        if (!manager) {
            fail("MShaderManager is unavailable");
            return nullptr;
        }
        std::string error;
        MShaderInstance* shader =
            loadTechnique(*manager, shaderPath_, technique, error);
        if (!shader) {
            fail(error);
            return nullptr;
        }
        if (shader->setIsTransparent(transparent) != MStatus::kSuccess) {
            manager->releaseShader(shader);
            fail(std::string("setIsTransparent failed for ordered ") + role);
            return nullptr;
        }
        shaders_.emplace(key, shader);
        return shader;
    }

    MShaderInstance* shaderFor(const mmd::MmdRenderQueueInput& material,
                               mmd::MmdDrawPass pass,
                               bool outline)
    {
        const char* technique = techniqueFor(material, pass, outline);
        const std::string key(technique);
        return shaderForTechnique(
            key, technique,
            std::string(technique).find("Translucent") != std::string::npos,
            "material");
    }

    MTexture* acquireTexture(const std::string& path)
    {
        if (path.empty()) {
            return nullptr;
        }
        const auto found = textures_.find(path);
        if (found != textures_.end()) {
            return found->second;
        }
        MHWRender::MRenderer* renderer = MHWRender::MRenderer::theRenderer(false);
        MTextureManager* manager = renderer ? renderer->getTextureManager() : nullptr;
        if (!manager) {
            fail("MTextureManager is unavailable");
            return nullptr;
        }
        MString mayaPath;
        mayaPath.setUTF8(path.c_str());
        MTexture* texture = manager->acquireTexture(mayaPath, 0U, false);
        textures_.emplace(path, texture);
        return texture;
    }

    bool bindMaterial(MShaderInstance* shader,
                      const DrawPlan& plan,
                      bool textured)
    {
        const auto& material = plan.material;
        if (plan.outline) {
            return shader->setParameter("EdgeColorRGB", material.edgeColor.data()) &&
                   shader->setParameter("EdgeColorA", material.edgeAlpha) &&
                   shader->setParameter("EdgeSize", material.edgeSize) &&
                   shader->setParameter("NativeSrgbOutput", 1);
        }
        const auto& toonPath = material.toonTexturePath;
        MTexture* mainTexture = textured ? acquireTexture(material.mainTexturePath) : nullptr;
        MTexture* sphereTexture = textured ? acquireTexture(material.sphereTexturePath) : nullptr;
        MTexture* toonTexture = textured ? acquireTexture(toonPath) : nullptr;
        return mmd::bindNativeMaterialParameters(
            shader, material, mainTexture, sphereTexture, toonTexture,
            textured && !toonPath.empty(), frameResources_.lightDirection,
            frameResources_.lightColor);
    }

    bool bindToonSampler(MShaderInstance* shader)
    {
        // Maya's native effect instance left this sampler wrapped at V=1 even
        // though the FX declaration requests clamp, mixing the white top texel
        // into the authored toon bottom texel. Bind the runtime state directly.
        if (!toonSampler_) {
            MHWRender::MSamplerStateDesc description;
            description.filter = MHWRender::MSamplerState::kMinMagMipLinear;
            description.addressU = MHWRender::MSamplerState::kTexClamp;
            description.addressV = MHWRender::MSamplerState::kTexClamp;
            description.addressW = MHWRender::MSamplerState::kTexClamp;
            toonSampler_ = MHWRender::MStateManager::acquireSamplerState(
                description);
            if (!toonSampler_) {
                fail("failed to acquire ordered ToonSampler state");
                return false;
            }
        }
        if (shader->setParameter("ToonSampler", *toonSampler_) !=
            MStatus::kSuccess) {
            fail("failed to bind ordered ToonSampler state");
            return false;
        }
        return true;
    }

    bool setFrameParameters(MShaderInstance* shader,
                            const MHWRender::MDrawContext& drawContext,
                            const MMatrix& world)
    {
        MStatus status;
        const MMatrix view = drawContext.getMatrix(
            MHWRender::MFrameContext::kViewMtx, &status);
        if (!status) {
            return false;
        }
        const MMatrix viewInverse = drawContext.getMatrix(
            MHWRender::MFrameContext::kViewInverseMtx, &status);
        if (!status) {
            return false;
        }
        const MMatrix projection = drawContext.getMatrix(
            MHWRender::MFrameContext::kProjectionMtx, &status);
        if (!status) {
            return false;
        }
        const MMatrix viewProjection = drawContext.getMatrix(
            MHWRender::MFrameContext::kViewProjMtx, &status);
        if (!status) {
            return false;
        }
        const MDoubleArray viewPosition = drawContext.getTuple(
            MHWRender::MFrameContext::kViewPosition, &status);
        if (!status || viewPosition.length() < 3U) {
            return false;
        }
        int originX = 0;
        int originY = 0;
        int width = 0;
        int height = 0;
        if (drawContext.getViewportDimensions(originX, originY, width, height) !=
            MStatus::kSuccess) {
            return false;
        }
        const float viewPositionValue[3] = {
            static_cast<float>(viewPosition[0]),
            static_cast<float>(viewPosition[1]),
            static_cast<float>(viewPosition[2])};
        const float screenSize[2] = {static_cast<float>(width),
                                     static_cast<float>(height)};
        const MMatrix worldInverse = world.inverse();
        const MMatrix worldInverseTranspose = worldInverse.transpose();
        return shader->setParameter("View", view) &&
               shader->setParameter("ViewInv", viewInverse) &&
               shader->setParameter("Projection", projection) &&
               shader->setParameter("ViewProjection", viewProjection) &&
               shader->setParameter("ViewPosition", viewPositionValue) &&
               shader->setParameter("ScreenSize", screenSize) &&
               shader->setParameter("DevicePixelRatio", 1.0F) &&
               shader->setParameter("World", world) &&
               shader->setParameter("WorldInverse", worldInverse) &&
               shader->setParameter("WorldInverseTranspose",
                                    worldInverseTranspose) &&
               shader->setParameter("WorldViewProjection",
                                    world * viewProjection);
    }

    bool preflight(const std::vector<DrawPlan>& plans,
                   const MHWRender::MDrawContext& drawContext)
    {
        MProfilingScope profile(mmdRenderProfileCategory(), MProfiler::kColorC_L1,
                                "MMD.Preflight");
        for (const DrawPlan& plan : plans) {
            MShaderInstance* shader =
                shaderFor(plan.material, plan.order.pass, plan.outline);
            if (!shader) {
                if (lastError_.empty()) {
                    fail("ordered preflight shader is unavailable");
                }
                return false;
            }
            if (!bindMaterial(shader, plan,
                              (drawContext.getDisplayStyle() &
                               MHWRender::MFrameContext::kTextured) != 0U)) {
                if (lastError_.empty()) {
                    fail("ordered preflight material binding failed");
                }
                return false;
            }
            if (shader->bind(drawContext) != MStatus::kSuccess) {
                fail("ordered preflight shader bind failed");
                return false;
            }
            const bool toonSamplerBound = plan.outline || bindToonSampler(shader);
            const bool bodyModeReset = toonSamplerBound &&
                shader->setParameter("NativeSelfShadowMode", 0) ==
                MStatus::kSuccess;
            const bool frameParametersReady =
                bodyModeReset && setFrameParameters(shader, drawContext,
                                                    plan.world);
            const bool parametersUpdated =
                frameParametersReady &&
                shader->updateParameters(drawContext) == MStatus::kSuccess;
            const bool passActivated =
                parametersUpdated &&
                shader->activatePass(drawContext, 0U) == MStatus::kSuccess;
            const MStatus unbindStatus = shader->unbind(drawContext);
            if (!frameParametersReady) {
                fail("ordered preflight frame parameters failed");
                return false;
            }
            if (!parametersUpdated) {
                fail("ordered preflight shader parameter update failed");
                return false;
            }
            if (!passActivated) {
                fail("ordered preflight shader pass activation failed");
                return false;
            }
            if (unbindStatus != MStatus::kSuccess) {
                fail("ordered preflight shader unbind failed");
                return false;
            }
        }
        return true;
    }

    void bindVertices()
    {
        ID3D11Buffer* buffers[] = {vertexBuffer_, streams_.positions(), streams_.normals()};
        const UINT strides[] = {sizeof(NativeVertex), 12, 12};
        const UINT offsets[3]{};
        context_->IASetInputLayout(streamsActive_ ? streams_.layout.Get() : inputLayout_);
        context_->IASetVertexBuffers(0, streamsActive_ ? 3 : 1, buffers, strides, offsets);
    }

    void resetInputAssembler()
    {
        ID3D11Buffer* empty[3]{};
        const UINT zero[3]{};
        context_->IASetInputLayout(nullptr);
        context_->IASetVertexBuffers(0, streamsActive_ ? 3 : 1, empty, zero, zero);
        context_->IASetIndexBuffer(nullptr, DXGI_FORMAT_R32_UINT, 0U);
    }

    bool releaseShaderCache()
    {
        MHWRender::MRenderer* renderer =
            MHWRender::MRenderer::theRenderer(false);
        const MHWRender::MShaderManager* shaderManager =
            renderer ? renderer->getShaderManager() : nullptr;
        if (!shaderManager &&
            (!shaders_.empty() || !receiverShaders_.empty())) {
            lastError_ = "MShaderManager unavailable while retiring ordered shaders";
            return false;
        }
        if (shaderManager) {
            for (const auto& shader : shaders_) {
                if (!shader.second) {
                    continue;
                }
                const bool receiver =
                    receiverShaders_.count(shader.second) != 0U;
                if (receiver) {
                    MmdShadowResources::beginReceiverShaderRetire(
                        shader.second);
                }
                shaderManager->releaseShader(shader.second);
                if (receiver) {
                    MmdShadowResources::finishReceiverShaderRetire(
                        shader.second);
                }
            }
        }
        receiverShaders_.clear();
        shaders_.clear();
        return true;
    }

    bool releaseResourcesForUnload()
    {
        invalidatePreflightCache();
        cachedGeometryKey_.clear();
        framePlans_.clear();
        streams_ = {};
        streamsActive_ = false;
        if (!releaseShaderCache()) {
            return false;
        }
        MHWRender::MRenderer* renderer =
            MHWRender::MRenderer::theRenderer(false);
        MTextureManager* textureManager =
            renderer ? renderer->getTextureManager() : nullptr;
        if (textureManager) {
            for (const auto& texture : textures_) {
                if (texture.second) {
                    textureManager->releaseTexture(texture.second);
                }
            }
        }
        textures_.clear();
        if (toonSampler_) {
            MHWRender::MStateManager::releaseSamplerState(toonSampler_);
            toonSampler_ = nullptr;
        }
        D3DRelease::release(inputLayout_);
        D3DRelease::release(vertexBuffer_);
        D3DRelease::release(indexBuffer_);
        D3DRelease::release(context_);
        device_ = nullptr;
        bufferCapacity_[0] = 0U;
        bufferCapacity_[1] = 0U;
        return true;
    }

    void releaseResources()
    {
        (void)releaseResourcesForUnload();
    }

    std::unordered_map<std::string, MShaderInstance*> shaders_;
    std::unordered_map<std::string, MTexture*> textures_;
    const MHWRender::MSamplerState* toonSampler_ = nullptr;
    ID3D11Device* device_ = nullptr;
    ID3D11DeviceContext* context_ = nullptr;
    MmdVp2Streams streams_;
    bool streamedBuffers_ = false;
    ID3D11InputLayout* inputLayout_ = nullptr;
    ID3D11Buffer* vertexBuffer_ = nullptr;
    ID3D11Buffer* indexBuffer_ = nullptr;
    UINT bufferCapacity_[2] = {0U, 0U};
#else
    MStatus fail(const std::string& message)
    {
        lastError_ = message;
        if (owner_) {
            owner_->requestFallback(message);
        }
        return MStatus::kFailure;
    }

    void releaseResources() {}
#endif

    MmdOrderedRenderOverride* owner_ = nullptr;
    bool streamsActive_ = false;
    unsigned long long streamFrames_ = 0;
    std::vector<ShapeRecord> records_;
    std::string shaderPath_;
    std::string destination_;
    unsigned int drawCount_ = 0U;
    unsigned int geometryUploadCount_ = 0U;
    std::vector<GeometryKey> cachedGeometryKey_;
    std::vector<DrawPlan> bodyPreflightPlans_;
    std::vector<DrawPlan> casterPreflightPlans_;
    bool bodyPreflightValid_ = false;
    bool casterPreflightValid_ = false;
    bool bodyPreflightTextured_ = false;
    int casterPreflightShadowMode_ = 0;
    unsigned int casterDrawCount_ = 0U;
    unsigned int receiverDrawCount_ = 0U;
    std::string lastError_;
    std::vector<DrawPlan> framePlans_;
    bool framePrepared_ = false;
    bool framePreparationFailed_ = false;
    MmdShadowResources::FrameResources frameResources_;
    bool frameResourcesReady_ = false;
    bool shadowReady_ = false;
    unsigned int targetWidth_ = 0U;
    unsigned int targetHeight_ = 0U;
    bool targetHandleReady_ = false;
    std::unordered_set<MShaderInstance*> receiverShaders_;
    std::vector<std::size_t> casterMaterialIndices_;
    std::vector<mmd::MmdRenderQueueEntry> pmxOrder_;
    std::vector<bool> outlineOrder_;
};

class MmdOrderedRenderOverride::OpaqueRenderOperation
    : public MHWRender::MUserRenderOperation {
public:
    explicit OpaqueRenderOperation(OrderedRenderOperation* owner)
        : MUserRenderOperation(MString(kOpaqueOperationName))
        , owner_(owner)
    {
    }

    MStatus execute(const MHWRender::MDrawContext& drawContext) override
    {
        return owner_ ? owner_->executePass(drawContext, true)
                      : MStatus::kFailure;
    }

    bool requiresResetDeviceStates() const override { return true; }

private:
    OrderedRenderOperation* owner_ = nullptr;
};

MmdOrderedRenderOverride::MmdOrderedRenderOverride()
    : MRenderOverride(overrideName())
    , nativeCasterOwner_(new MmdShadowResources())
{
    gOrderedOverride = this;
}

MmdOrderedRenderOverride::~MmdOrderedRenderOverride()
{
    MHWRender::MRenderOperation* detached = nullptr;
    if (operationsInstalled_) {
        detached = mOperations.take(MString(kOperationName));
    }
    mOperations.clear();
    if (detached) {
        delete detached;
    } else if (!operationsInstalled_) {
        delete operation_;
    }
    operation_ = nullptr;
    nativeCasterOwner_ = nullptr;
    if (gOrderedOverride == this) {
        gOrderedOverride = nullptr;
    }
}

MHWRender::DrawAPI MmdOrderedRenderOverride::supportedDrawAPIs() const
{
    return MHWRender::kDirectX11;
}

MString MmdOrderedRenderOverride::uiName() const
{
    return MString("MMD Render");
}

MStatus MmdOrderedRenderOverride::setup(const MString& destination)
{
    activeDestination_ = destination.asChar();
    FallbackState& fallback = activeFallbackState();
    if (operationsInstalled_ && !fallback.requested) {
        if (operation_) {
            operation_->resetFrame();
        }
        return MRenderOverride::setup(destination);
    }

    if (operationsInstalled_ && fallback.requested) {
        MHWRender::MRenderOperation* detached =
            mOperations.take(MString(kOperationName));
        mOperations.clear();
        if (!detached) {
            operation_ = nullptr;
        }
        operationsInstalled_ = false;
    }

    if (fallback.requested) {
        MHWRender::MRenderer* fallbackRenderer =
            MHWRender::MRenderer::theRenderer(false);
        mOperations.clear();
        if (fallbackRenderer) {
            fallbackRenderer->getStandardViewportOperations(mOperations);
        }
        // Render one complete standard VP2 frame, then allow the raw path to
        // retry. Keep the reason until a later raw setup succeeds so a
        // transient failure remains diagnosable without becoming permanent.
        fallback.frameActive = true;
        return MRenderOverride::setup(destination);
    }

    MHWRender::MRenderer* renderer = MHWRender::MRenderer::theRenderer(false);
    if (!renderer) {
        requestFallback("VP2 renderer is unavailable");
        return MRenderOverride::setup(destination);
    }

    mOperations.clear();
    renderer->getStandardViewportOperations(mOperations);

    PanelNotice& notice = panelNotices_[activeDestination_];
    notice.hasDrawables = false;
    notice.missingRenderData = false;

    M3dView view;
    if (M3dView::getM3dViewFromModelPanel(destination, view) &&
        view.displayStyle() == M3dView::kWireFrame) {
        // Editing wires belong to the source Maya meshes. Keep the complete
        // standard operation list instead of filtering them out of this panel.
        if (operation_) operation_->resetFrame();
        warnOnce("", true);
        return MRenderOverride::setup(destination);
    }

    std::vector<MDagPath> shapePaths;
    MSelectionList nonMmdSelection;
    std::string error;
    if (!buildPanelShapePaths(destination, shapePaths, nonMmdSelection,
                             notice.missingRenderData, error)) {
        requestFallback(error, true);
        return MRenderOverride::setup(destination);
    }
    notice.hasDrawables = !shapePaths.empty();
    warnOnce(notice.missingRenderData ? kMissingRenderDataWarning : "", true);
    if (shapePaths.empty()) {
        if (operation_) {
            operation_->resetFrame();
        }
        return MRenderOverride::setup(destination);
    }

    std::vector<OrderedRenderOperation::ShapeRecord> records;
    records.reserve(shapePaths.size());
    for (const MDagPath& path : shapePaths) {
        records.push_back({path, MObjectHandle(path.node())});
    }
    std::unique_ptr<OrderedRenderOperation> newOperation;
    if (!operation_) {
        newOperation.reset(new OrderedRenderOperation(
            kOperationName,
            this,
            std::move(records),
            mmd::nativeMaterialShaderPath()));
        operation_ = newOperation.get();
    } else {
        operation_->setRecords(std::move(records));
    }
    OrderedRenderOperation* orderedOperation = operation_;
    // The imported light and its control curve need no transparent pass. Keep
    // both UI passes and conservatively retain both scene passes for any
    // other object, including custom draw overrides.
    bool needsTransparent = false;
    for (unsigned i = 0; i < nonMmdSelection.length(); ++i) {
        MDagPath path;
        if (!nonMmdSelection.getDagPath(i, path) ||
            (path.node().apiType() != MFn::kDirectionalLight &&
             path.node().apiType() != MFn::kNurbsCurve)) {
            needsTransparent = true;
            break;
        }
    }
    using Scene = MHWRender::MSceneRender;
    using Clear = MHWRender::MClearOperation;
    // Keep the standard operation as an insertion point until the owned
    // passes are installed. Attach the reusable operation last.
    const auto& standard = MHWRender::MRenderOperation::kStandardSceneName;
    const auto add = [&](std::unique_ptr<MHWRender::MRenderOperation> op) {
        if (!mOperations.insertBefore(standard, op.get())) return false;
        op.release();
        return true;
    };
    // Pre-scene UI can leave depth behind even when the grid is hidden.
    constexpr unsigned depth = Clear::kClearDepth | Clear::kClearStencil;
    if (!add(std::make_unique<OrderedSceneRender>(
            kPreSceneUIName, Scene::kRenderPreSceneUIItems, depth)) ||
        !add(std::make_unique<OrderedSceneRender>(
            kOpaqueSceneName, Scene::kRenderOpaqueShadedItems, depth, &nonMmdSelection)) ||
        !add(std::make_unique<OpaqueRenderOperation>(orderedOperation)) ||
        (needsTransparent && !add(std::make_unique<OrderedSceneRender>(
            kNonMmdTransparentSceneName, Scene::kRenderTransparentShadedItems,
            Clear::kClearNone, &nonMmdSelection))) ||
        !add(std::make_unique<OrderedSceneRender>(
            kPostSceneUIName, Scene::kRenderPostSceneUIItems, Clear::kClearNone)) ||
        !mOperations.remove(standard) ||
        !mOperations.insertBefore(kPostSceneUIName, orderedOperation)) {
        mOperations.clear();
        renderer->getStandardViewportOperations(mOperations);
        requestFallback("could not install ordered scene operations", true);
        if (newOperation) operation_ = nullptr;
        return MRenderOverride::setup(destination);
    }
    if (newOperation) {
        newOperation.release();
    }
#ifdef _WIN32
    if (shapePaths.size() == 1 && MmdVp2Streams::enabled()) {
        auto streams = std::make_unique<OrderedRenderOperation::StreamOp>(*orderedOperation);
        if (mOperations.insertBefore(kOpaqueOperationName, streams.get())) streams.release();
    }
#endif
    operationsInstalled_ = true;
    FallbackState& completed = activeFallbackState();
    if (completed.retryPending) {
        // Keep the retry marker through execute(). A successful cleanup clears
        // it; another failure can still latch this panel to standard VP2.
        completed.rawRetryActive = true;
    } else {
        clearFallback();
    }
    return MRenderOverride::setup(destination);
}

MStatus MmdOrderedRenderOverride::cleanup()
{
    if (operationsInstalled_) {
        MHWRender::MRenderOperation* detached =
            mOperations.take(MString(kOperationName));
        mOperations.clear();
        if (detached != operation_) {
            operation_ = nullptr;
        }
    } else {
        mOperations.clear();
    }
    operationsInstalled_ = false;
    const MStatus status = MRenderOverride::cleanup();
    FallbackState& fallback = activeFallbackState();
    if (fallback.frameActive) {
        fallback.frameActive = false;
        if (!fallback.latched) {
            fallback.requested = false;
            fallback.retryPending = true;
        }
    } else if (fallback.rawRetryActive && !fallback.requested) {
        clearFallback();
    }
    if (fallbackDiagnosticReason().empty()) {
        warnOnce("");
    }
    return status;
}

const MString& MmdOrderedRenderOverride::overrideName()
{
    static const MString name(kOverrideName);
    return name;
}

void MmdOrderedRenderOverride::setPluginLoadPath(const MString& loadPath)
{
    mmd::setNativeMaterialPluginLoadPath(loadPath);
}

void MmdOrderedRenderOverride::markRegistered(bool registered)
{
    gRegistered = registered;
}

std::string MmdOrderedRenderOverride::setShader(const std::string& path)
{
    MHWRender::MRenderer* renderer = MHWRender::MRenderer::theRenderer(false);
    const MHWRender::MShaderManager* manager =
        renderer ? renderer->getShaderManager() : nullptr;
    if (!gOrderedOverride || !manager) {
        return "MMD Render is unavailable";
    }
    const std::string previous = mmd::nativeMaterialShaderPath();
    mmd::setNativeMaterialShaderPath(path);
    const std::string next = mmd::nativeMaterialShaderPath();

    // Forget the compiled file first, so an edited one is read again.
    MString effectPath;
    effectPath.setUTF8(next.c_str());
    MHWRender::MShaderCompileMacro macro{
        MString("_MAYA_PLUGIN_HANDLES_ALL_UNIFORMS_"), MString("TRUE")};
    for (const char* technique : kTechniques) {
        manager->removeEffectFromCache(effectPath, MString(technique), &macro, 1U);
    }
    std::string error;
    for (const char* technique : kTechniques) {
        MHWRender::MShaderInstance* shader =
            loadTechnique(*manager, next, technique, error);
        if (!shader) {
            mmd::setNativeMaterialShaderPath(previous);
            return error;
        }
        manager->releaseShader(shader);
    }
    if (gOrderedOverride->operation_ &&
        !gOrderedOverride->operation_->setShaderPath(next)) {
        return "the shaders in use could not be released";
    }
    gOrderedOverride->fallbackStates_.clear();
    gOrderedOverride->panelNotices_.clear();
    M3dView::scheduleRefreshAllViews();
    return std::string();
}

bool MmdOrderedRenderOverride::prepareForPluginUnload()
{
    if (operation_ && !operation_->prepareForPluginUnload()) {
        return false;
    }
    if (operation_) {
        operation_->resetFrame();
    }
    return true;
}

void MmdOrderedRenderOverride::requestFallback(
    const std::string& reason,
    bool currentFrameUsesStandard)
{
    FallbackState& fallback = activeFallbackState();
    if (fallback.retryPending) {
        // A raw retry failed again. Keep this panel on stable standard VP2
        // instead of alternating failed raw and fallback frames forever.
        fallback.latched = true;
    }
    fallback.requested = true;
    fallback.retryPending = false;
    fallback.rawRetryActive = false;
    fallback.frameActive = currentFrameUsesStandard;
    fallback.reason = reason;
    warnOnce("MMD Render: Could not use MMD rendering; using standard viewport display. "
             "See Script Editor for details. Reason: " + reason);
}

void MmdOrderedRenderOverride::warnOnce(const std::string& message, bool missingData)
{
    PanelNotice& notice = panelNotices_[activeDestination_];
    // Missing data and draw failure can coexist in a mixed-model scene.
    // Keep their suppression independent across the fallback retry.
    bool& shown = missingData ? notice.missingWarningShown : notice.renderWarningShown;
    if (message.empty()) {
        shown = false;
        return;
    }
    if (shown) return;
    shown = true;
    MString warning;
    warning.setUTF8(message.c_str());
    MGlobal::displayWarning(warning);
}

void MmdOrderedRenderOverride::clearFallback()
{
    fallbackStates_.erase(activeDestination_);
}

MmdOrderedRenderOverride::FallbackState&
MmdOrderedRenderOverride::activeFallbackState()
{
    return fallbackStates_[activeDestination_];
}

const MmdOrderedRenderOverride::FallbackState*
MmdOrderedRenderOverride::activeFallbackState() const
{
    const auto found = fallbackStates_.find(activeDestination_);
    return found == fallbackStates_.end() ? nullptr : &found->second;
}

std::string MmdOrderedRenderOverride::fallbackDiagnosticReason() const
{
    const FallbackState* active = activeFallbackState();
    return active ? active->reason : std::string();
}

std::string MmdOrderedRenderOverride::diagnosticsJson(bool captureShadowDepth)
{
    if (!gOrderedOverride) {
        return std::string("{\"override\":\"mmdOrdered\",\"registered\":") +
               (gRegistered ? "true" : "false") +
               ",\"state\":\"unavailable\"}";
    }
    if (!isOrderedPanelSelected()) {
        std::ostringstream result;
        result << "{\"override\":\"mmdOrdered\",\"registered\":"
               << (gRegistered ? "true" : "false")
               << ",\"state\":\"inactive\",\"enabled\":false"
               << ",\"drawCount\":0,\"panel\":\"\",\"shapeCount\":0"
               << ",\"casterDrawCount\":0,\"geometryUploads\":0"
               << ",\"casterMaterialIndices\":[],\"receiverDrawCount\":0"
               << ",\"frameResourcesReady\":false"
               << ",\"sameFrameShadowReady\":false,\"selfShadowMode\":0"
               << ",\"targetSize\":{\"width\":0,\"height\":0}"
               << ",\"targetHandleReady\":false,\"error\":\"\""
               << ",\"pmxOrder\":[]";
        if (captureShadowDepth) {
            result << ",\"shadowDepth\":{\"available\":false}";
        }
        result << "}";
        return result.str();
    }
    const std::string fallbackReason =
        gOrderedOverride->fallbackDiagnosticReason();
    const PanelNotice& notice =
        gOrderedOverride->panelNotices_[gOrderedOverride->activeDestination_];
    if (fallbackReason.empty() && notice.hasDrawables && gOrderedOverride->operation_) {
        return gOrderedOverride->operation_->diagnosticsJson(captureShadowDepth, notice.missingRenderData);
    }
    std::ostringstream result;
    result << "{\"override\":\"mmdOrdered\",\"registered\":"
           << (gRegistered ? "true" : "false")
           << ",\"state\":\"" << (!fallbackReason.empty() || notice.missingRenderData ? "fallback" : "idle")
           << "\",\"drawCount\":0"
           << ",\"casterDrawCount\":0,\"receiverDrawCount\":0"
           << ",\"missingRenderData\":" << (notice.missingRenderData ? "true" : "false")
           << ",\"reasonCode\":\"" << (!fallbackReason.empty() ? "render_failed" :
                                      notice.missingRenderData ? "missing_render_data" : "no_drawables") << "\""
           << ",\"error\":\""
           << jsonEscape(fallbackReason.empty() && notice.missingRenderData ? kMissingRenderDataWarning : fallbackReason)
           << "\",\"pmxOrder\":[]}";
    return result.str();
}

void* MmdOrderedRenderWitnessCommand::creator()
{
    return new MmdOrderedRenderWitnessCommand;
}

MSyntax MmdOrderedRenderWitnessCommand::newSyntax()
{
    MSyntax syntax;
    syntax.addFlag("-sd", "-shadowDepth");
    syntax.addFlag("-sh", "-shader", MSyntax::kString);
    return syntax;
}

MStatus MmdOrderedRenderWitnessCommand::doIt(const MArgList& args)
{
    MStatus status;
    const MSyntax commandSyntax = newSyntax();
    MArgDatabase arguments(commandSyntax, args, &status);
    if (!status) {
        return status;
    }
    if (arguments.isFlagSet("-sh")) {
        // Returns the error text instead of failing, so the caller can show it.
        MString path;
        arguments.getFlagArgument("-sh", 0, path);
        MString error;
        error.setUTF8(MmdOrderedRenderOverride::setShader(path.asUTF8()).c_str());
        setResult(error);
        return MS::kSuccess;
    }
    setResult(MString(MmdOrderedRenderOverride::diagnosticsJson(
        arguments.isFlagSet("-sd")).c_str()));
    return MS::kSuccess;
}

bool MmdOrderedRenderWitnessCommand::isUndoable() const
{
    return false;
}
