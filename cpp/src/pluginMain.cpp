/**
 * @file pluginMain.cpp
 *
 * maya_mmd_tools C++ プラグインのエントリポイント (スケルトン)。
 *
 * Phase 0 時点では最小限の initialize / uninitialize のみを提供します。
 * 将来的にはここで MMD ランタイム関連のカスタムノード (例: MmdRuntimePoseDriver,
 * MmdAnimDeformer など) を登録します。
 *
 * mmd-anim-ffi との連携もこのレイヤまたは別ブリッジで実装予定。
 *
 * ビルド方法については同ディレクトリの CMakeLists.txt を参照してください。
 */

#include <maya/MFnPlugin.h>
#include <maya/MGlobal.h>
#include <maya/MNodeClass.h>
#include <maya/MStatus.h>

#include <cstdlib>
#include <string>

#include "mmdRuntimeBridge.h"
#include "mmdRuntimeNode.h"
#include "mmdFastLoad.h"
#include "MmdWeldUvSeamVertices.h"
#include "MmdAppendNode.h"
#include "MmdCcdIkNode.h"
#include "MmdPhysicsBoneDriverNode.h"
#include "MmdOrderedRenderOverride.h"
#include "MmdShadowResources.h"
#include "MmdRenderShape.h"
#include "MmdAuthoringCommandSupport.h"
#include "MmdAuthoringMorphBindingQuery.h"
#include "MmdAuthoringMorphWeightCommand.h"
#include "MmdAuthoringMaterialValueCommand.h"
#include "MmdAuthoringMaterialOutlineCommand.h"
#include "MmdVmdBatchSamplerCommand.h"
#include "MmdVmdTimeCurveCommand.h"
#include "MmdAttributeWatchCommand.h"
#include "MmdVmdScalarFit.h"
#include "MmdVmdLocalChannels.h"
#include "MmdVmdRotationCommand.h"

// 将来のノード登録例 (コメントアウト)
// #include "MmdAnimSkinDeformer.h"

// Track whether C++ actually registered mmdAppend / mmdCcdIk (may be
// skipped when the Python plugin already registered them with the same typeId).
static bool sCppRegisteredAppend = false;
static bool sCppRegisteredCcdIk = false;
static bool sCppRegisteredPhysicsBoneDriver = false;
static bool sCppRegisteredMmdRenderShape = false;
static bool sCppRegisteredMmdRenderWitnessCommand = false;
static bool sCppRegisteredMmdRenderQueueReindexCommand = false;
static bool sCppRegisteredMmdOrderedOverride = false;
static bool sCppRegisteredMmdOrderedWitnessCommand = false;
static bool sCppRegisteredMmdAuthoringSetAttrsCommand = false;
static bool sCppRegisteredMmdAuthoringMorphBindingQueryCommand = false;
static bool sCppRegisteredMmdAuthoringMorphWeightCommand = false;
static bool sCppRegisteredMmdAuthoringMaterialValueCommand = false;
static bool sCppRegisteredMmdAuthoringMaterialOutlineCommand = false;
static bool sCppRegisteredMmdVmdBatchSamplerCommand = false;
static bool sCppRegisteredMmdVmdTimeCurveCommand = false;
static bool sCppRegisteredMmdAttributeWatch = false;
static bool sCppRegisteredMmdVmdBakeWarp = false;
static bool sCppRegisteredMmdVmdScalarFit = false;
static bool sCppRegisteredMmdVmdLocalChannels = false;
static bool sCppRegisteredMmdVmdRotationCommand = false;
static MmdOrderedRenderOverride* sMmdOrderedOverride = nullptr;

static bool isNodeTypeRegistered(const MTypeId& expectedId)
{
    MNodeClass cls(expectedId);
    return cls.typeName().length() > 0;
}

MStatus initializePlugin(MObject obj)
{
    MStatus status;
    MFnPlugin plugin(obj, "yohawing", "0.9.4", "Any");
    MmdOrderedRenderOverride::setPluginLoadPath(plugin.loadPath());

    const uint32_t runtimeAbi = mmd::RuntimeBridge::runtimeAbiVersion();
    if (runtimeAbi != MMD_RUNTIME_ABI_VERSION) {
        const std::string message =
            "mmd-anim runtime ABI mismatch: got=" + std::to_string(runtimeAbi) +
            ", expected=" + std::to_string(MMD_RUNTIME_ABI_VERSION);
        if (!mmd::RuntimeBridge::allowRuntimeAbiMismatch()) {
            MGlobal::displayError((message + ". Refusing to initialize maya_mmd_tools_cpp.").c_str());
            return MS::kFailure;
        }
        MGlobal::displayWarning(
            (message + "; continuing because " + mmd::RuntimeBridge::runtimeAbiMismatchEnvName() + " is set.").c_str());
    } else {
        MGlobal::displayInfo(
            ("mmd-anim runtime ABI verified: " + std::to_string(runtimeAbi)).c_str());
    }

    // mmdRuntimeInstance ノード登録 (Phase 2)
    status = plugin.registerNode(
        "mmdRuntimeInstance",
        MmdRuntimeNode::id,
        MmdRuntimeNode::creator,
        MmdRuntimeNode::initialize);
    CHECK_MSTATUS_AND_RETURN_IT(status);

    MGlobal::displayInfo("maya_mmd_tools_cpp plugin loaded (Phase 2 - mmd-anim runtime).");
    MGlobal::displayInfo("mmdRuntimeInstance node registered. Live MMD evaluation is under development.");

    // mmdFastLoad command (Phase 3 - fast PMX mesh loading)
    status = plugin.registerCommand("mmdFastLoad",
                                    MmdFastLoad::creator,
                                    MmdFastLoad::newSyntax);
    CHECK_MSTATUS_AND_RETURN_IT(status);

    // Native topology normalization used by the Python PMX mesh importer.
    status = plugin.registerCommand("mmdWeldUvSeamVertices",
                                    MmdWeldUvSeamVertices::creator,
                                    MmdWeldUvSeamVertices::newSyntax);
    CHECK_MSTATUS_AND_RETURN_IT(status);

    auto cleanupMmdRenderWitness = [&plugin]() {
        MStatus cleanupStatus;
        bool cleanupSucceeded = true;
        if (sCppRegisteredMmdRenderQueueReindexCommand) {
            cleanupStatus = plugin.deregisterCommand("mmdRenderQueueReindex");
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdRenderQueueReindex command.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredMmdRenderQueueReindexCommand = false;
            }
        }
        if (sCppRegisteredMmdRenderWitnessCommand) {
            cleanupStatus = plugin.deregisterCommand("mmdRenderWitness");
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdRenderWitness command.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredMmdRenderWitnessCommand = false;
            }
        }
        if (sCppRegisteredMmdRenderShape) {
            cleanupStatus = plugin.deregisterNode(MmdRenderShape::id);
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdRenderShape node.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredMmdRenderShape = false;
            }
        }
        return cleanupSucceeded;
    };

    // Opt-in VP2 ownership witness.  This is a custom surface shape
    // classification; it never registers against Maya's built-in
    // drawdb/geometry/mesh path used by ordinary MFnMesh imports.
    status = plugin.registerShape(
        "mmdRenderShape",
        MmdRenderShape::id,
        MmdRenderShape::creator,
        MmdRenderShape::initialize);
    CHECK_MSTATUS_AND_RETURN_IT(status);
    sCppRegisteredMmdRenderShape = true;

    status = plugin.registerCommand("mmdRenderWitness",
                                    MmdRenderWitnessCommand::creator,
                                    MmdRenderWitnessCommand::newSyntax);
    if (!status) {
        cleanupMmdRenderWitness();
        return status;
    }
    sCppRegisteredMmdRenderWitnessCommand = true;

    status = plugin.registerCommand("mmdRenderQueueReindex",
                                    MmdRenderQueueReindexCommand::creator,
                                    MmdRenderQueueReindexCommand::newSyntax);
    if (!status) {
        cleanupMmdRenderWitness();
        return status;
    }
    sCppRegisteredMmdRenderQueueReindexCommand = true;

    // mmdAppend 登録 (Python 版と統一した typeName)
    // Python 版が同じ typeId で登録済みの場合はスキップ
    if (isNodeTypeRegistered(MmdAppendNode::id)) {
        MGlobal::displayInfo("mmdAppend already registered by Python plugin; skipping C++ registration.");
        sCppRegisteredAppend = false;
    } else {
        status = plugin.registerNode(
            "mmdAppend",
            MmdAppendNode::id,
            MmdAppendNode::creator,
            MmdAppendNode::initialize);
        if (!status) {
            cleanupMmdRenderWitness();
            return status;
        }
        sCppRegisteredAppend = true;
        MGlobal::displayInfo("mmdAppend node registered.");
    }

    // mmdCcdIk 登録 (Python 版と統一した typeName)
    // Python 版が同じ typeId で登録済みの場合はスキップ
    if (isNodeTypeRegistered(MmdCcdIkNode::id)) {
        MGlobal::displayInfo("mmdCcdIk already registered by Python plugin; skipping C++ registration.");
        sCppRegisteredCcdIk = false;
    } else {
        status = plugin.registerNode(
            "mmdCcdIk",
            MmdCcdIkNode::id,
            MmdCcdIkNode::creator,
            MmdCcdIkNode::initialize);
        if (!status) {
            cleanupMmdRenderWitness();
            return status;
        }
        sCppRegisteredCcdIk = true;
        MGlobal::displayInfo("mmdCcdIk node registered.");
    }

    // mmdPhysicsBoneDriver 登録
    if (isNodeTypeRegistered(MmdPhysicsBoneDriverNode::id)) {
        MGlobal::displayInfo("mmdPhysicsBoneDriver already registered by Python plugin; skipping C++ registration.");
        sCppRegisteredPhysicsBoneDriver = false;
    } else {
        status = plugin.registerNode(
            "mmdPhysicsBoneDriver",
            MmdPhysicsBoneDriverNode::id,
            MmdPhysicsBoneDriverNode::creator,
            MmdPhysicsBoneDriverNode::initialize);
        if (!status) {
            cleanupMmdRenderWitness();
            return status;
        }
        sCppRegisteredPhysicsBoneDriver = true;
        MGlobal::displayInfo("mmdPhysicsBoneDriver node registered (C++).");
    }

    // MMD Render owns all custom drawing. The shape is only a DG cache;
    // standard VP2 draws and selects the editable Maya source mesh.
    MHWRender::MRenderer* renderer = MHWRender::MRenderer::theRenderer(false);
    const bool supportsMmdRender = renderer && renderer->drawAPI() == MHWRender::kDirectX11;
    const char* enableOrderedRender =
        std::getenv("MMD_TOOLS_CPP_ENABLE_ORDERED_RENDER");
    if (enableOrderedRender && std::string(enableOrderedRender) == "0") {
        MGlobal::displayInfo("mmdOrdered override disabled by explicit opt-out.");
    } else if (supportsMmdRender) {
        status = plugin.registerCommand(
            "mmdOrderedRenderWitness",
            MmdOrderedRenderWitnessCommand::creator,
            MmdOrderedRenderWitnessCommand::newSyntax);
        if (!status) {
            MGlobal::displayWarning(
                "mmdOrderedRenderWitness registration failed; capability skipped.");
        } else {
            sCppRegisteredMmdOrderedWitnessCommand = true;
            sMmdOrderedOverride =
                new MmdOrderedRenderOverride();
            status = renderer->registerOverride(sMmdOrderedOverride);
            if (!status) {
                MGlobal::displayWarning(
                    "mmdOrdered override registration failed; capability skipped.");
                delete sMmdOrderedOverride;
                sMmdOrderedOverride = nullptr;
                status = plugin.deregisterCommand("mmdOrderedRenderWitness");
                if (!status) {
                    MGlobal::displayError(
                        "Failed to roll back mmdOrderedRenderWitness command; "
                        "registration remains tracked.");
                    return status;
                }
                sCppRegisteredMmdOrderedWitnessCommand = false;
            } else {
                sCppRegisteredMmdOrderedOverride = true;
                MmdOrderedRenderOverride::markRegistered(true);
            }
        }
    } else {
        MGlobal::displayWarning(
            "MMD Render requires an active DirectX 11 renderer; override skipped.");
    }

    status = plugin.registerCommand("mmdAuthoringSetAttrs",
                                    MmdAuthoringSetAttrsCommand::creator,
                                    MmdAuthoringSetAttrsCommand::newSyntax);
    if (!status) {
        // This is the final registration step.  Roll back every capability
        // installed above so a command-name collision cannot leave a partial
        // plug-in surface in Maya.
        bool cleanupSucceeded = true;
        MStatus cleanupStatus;
        if (sCppRegisteredMmdOrderedOverride && renderer) {
            cleanupStatus = renderer->deregisterOverride(sMmdOrderedOverride);
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdOrdered override; registration remains tracked.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredMmdOrderedOverride = false;
                MmdOrderedRenderOverride::markRegistered(false);
                delete sMmdOrderedOverride;
                sMmdOrderedOverride = nullptr;
            }
        }
        if (sCppRegisteredMmdOrderedWitnessCommand) {
            cleanupStatus = plugin.deregisterCommand("mmdOrderedRenderWitness");
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdOrderedRenderWitness command; registration remains tracked.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredMmdOrderedWitnessCommand = false;
            }
        }
        if (sCppRegisteredPhysicsBoneDriver) {
            cleanupStatus = plugin.deregisterNode(MmdPhysicsBoneDriverNode::id);
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdPhysicsBoneDriver node; registration remains tracked.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredPhysicsBoneDriver = false;
            }
        }
        if (sCppRegisteredCcdIk) {
            cleanupStatus = plugin.deregisterNode(MmdCcdIkNode::id);
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdCcdIk node; registration remains tracked.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredCcdIk = false;
            }
        }
        if (sCppRegisteredAppend) {
            cleanupStatus = plugin.deregisterNode(MmdAppendNode::id);
            if (!cleanupStatus) {
                MGlobal::displayWarning(
                    "Failed to roll back mmdAppend node; registration remains tracked.");
                cleanupSucceeded = false;
            } else {
                sCppRegisteredAppend = false;
            }
        }
        if (!cleanupMmdRenderWitness()) {
            cleanupSucceeded = false;
        }
        cleanupStatus = plugin.deregisterCommand("mmdWeldUvSeamVertices");
        if (!cleanupStatus) {
            MGlobal::displayWarning("Failed to roll back mmdWeldUvSeamVertices command.");
            cleanupSucceeded = false;
        }
        cleanupStatus = plugin.deregisterCommand("mmdFastLoad");
        if (!cleanupStatus) {
            MGlobal::displayWarning("Failed to roll back mmdFastLoad command.");
            cleanupSucceeded = false;
        }
        cleanupStatus = plugin.deregisterNode(MmdRuntimeNode::id);
        if (!cleanupStatus) {
            MGlobal::displayWarning("Failed to roll back mmdRuntimeInstance node.");
            cleanupSucceeded = false;
        }
        if (!cleanupSucceeded) {
            MGlobal::displayError(
                "mmdAuthoringSetAttrs registration failed and rollback was incomplete; "
                "remaining registrations were kept alive and tracked.");
        }
        return status;
    }
    sCppRegisteredMmdAuthoringSetAttrsCommand = true;

    status = plugin.registerCommand("mmdAuthoringQueryMorphBindings",
                                    MmdAuthoringMorphBindingQueryCommand::creator,
                                    MmdAuthoringMorphBindingQueryCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning(
            "mmdAuthoringQueryMorphBindings registration failed; native morph query is unavailable.");
    } else {
        sCppRegisteredMmdAuthoringMorphBindingQueryCommand = true;
    }

    status = plugin.registerCommand("mmdAuthoringSetMorphWeights",
                                    MmdAuthoringSetMorphWeightsCommand::creator,
                                    MmdAuthoringSetMorphWeightsCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning(
            "mmdAuthoringSetMorphWeights registration failed; native morph writes are unavailable.");
    } else {
        sCppRegisteredMmdAuthoringMorphWeightCommand = true;
    }

    status = plugin.registerCommand("mmdAuthoringSetMaterialValues",
                                    MmdAuthoringSetMaterialValuesCommand::creator,
                                    MmdAuthoringSetMaterialValuesCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning(
            "mmdAuthoringSetMaterialValues registration failed; native material value writes are unavailable.");
    } else {
        sCppRegisteredMmdAuthoringMaterialValueCommand = true;
    }

    status = plugin.registerCommand("mmdAuthoringSetMaterialOutline",
                                    MmdAuthoringSetMaterialOutlineCommand::creator,
                                    MmdAuthoringSetMaterialOutlineCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning(
            "mmdAuthoringSetMaterialOutline registration failed; native material outline writes are unavailable.");
    } else {
        sCppRegisteredMmdAuthoringMaterialOutlineCommand = true;
    }

    // Optional native Bake Timeline sampling capability.  The Python semantic
    // sampler remains available when another plugin owns this command name
    // or the native registration is unavailable.
    status = plugin.registerCommand("mmdVmdBatchSample",
                                    MmdVmdBatchSamplerCommand::creator,
                                    MmdVmdBatchSamplerCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning(
            "mmdVmdBatchSample registration failed; native VMD sampling is unavailable.");
    } else {
        sCppRegisteredMmdVmdBatchSamplerCommand = true;
    }

    status = plugin.registerCommand("mmdVmdRotationSamples",
                                    MmdVmdRotationCommand::creator,
                                    MmdVmdRotationCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning("mmdVmdRotationSamples registration failed.");
    } else {
        sCppRegisteredMmdVmdRotationCommand = true;
    }
    status = plugin.registerCommand("mmdVmdTimeCurveKeys",
                                    MmdVmdTimeCurveCommand::creator,
                                    MmdVmdTimeCurveCommand::newSyntax);
    if (!status) {
        MGlobal::displayWarning("mmdVmdTimeCurveKeys registration failed.");
    } else {
        sCppRegisteredMmdVmdTimeCurveCommand = true;
    }
    status = plugin.registerCommand("mmdAttributeWatch", MmdAttributeWatchCommand::creator);
    sCppRegisteredMmdAttributeWatch = status == MS::kSuccess;
    if (!status) MGlobal::displayWarning("mmdAttributeWatch registration failed.");
    status = plugin.registerCommand("mmdVmdBakeWarp", MmdVmdBakeWarp::creator);
    sCppRegisteredMmdVmdBakeWarp = status == MS::kSuccess;
    if (!status) MGlobal::displayWarning("mmdVmdBakeWarp registration failed.");
    status = plugin.registerCommand("mmdVmdScalarFit", MmdVmdScalarFit::creator);
    sCppRegisteredMmdVmdScalarFit = status == MS::kSuccess;
    if (!status) MGlobal::displayWarning("mmdVmdScalarFit registration failed.");
    status = plugin.registerCommand("mmdVmdLocalChannels", MmdVmdLocalChannels::creator);
    sCppRegisteredMmdVmdLocalChannels = status == MS::kSuccess;
    if (!status) MGlobal::displayWarning("mmdVmdLocalChannels registration failed.");
    return MS::kSuccess;
}

MStatus uninitializePlugin(MObject obj)
{
    MStatus status;
    MFnPlugin plugin(obj);

    // Check live proxy state before deregistering any other plugin feature.
    // Maya cannot unload a registered node type while such nodes exist; this
    // restores the ordinary source mesh first and avoids a partial teardown.
    if (sCppRegisteredMmdRenderShape &&
        !MmdRenderShape::prepareForPluginUnload()) {
        MGlobal::displayError(
            "Cannot unload mmd_tools_cpp while mmdRenderShape nodes are live; "
            "their source visibility has been restored.");
        return MS::kFailure;
    }

    // Retire raw ordered body/caster shader caches before checking the shared
    // receiver registry.  The ordered override may own an unregistered native
    // caster resource provider, so this step must cover both owner modes.
    if (sCppRegisteredMmdOrderedOverride && sMmdOrderedOverride &&
        !sMmdOrderedOverride->prepareForPluginUnload()) {
        MGlobal::displayError(
            "Cannot unload mmd_tools_cpp while ordered raw shaders are active; "
            "their resource ownership could not be retired.");
        return MS::kFailure;
    }

    if (sCppRegisteredMmdVmdBatchSamplerCommand) {
        status = plugin.deregisterCommand("mmdVmdBatchSample");
        if (!status) {
            MGlobal::displayWarning("Failed to deregister mmdVmdBatchSample command.");
        }
        sCppRegisteredMmdVmdBatchSamplerCommand = false;
    }
    if (sCppRegisteredMmdVmdRotationCommand) {
        status = plugin.deregisterCommand("mmdVmdRotationSamples");
        if (!status) return status;
        sCppRegisteredMmdVmdRotationCommand = false;
    }
    if (sCppRegisteredMmdVmdLocalChannels) {
        status = plugin.deregisterCommand("mmdVmdLocalChannels");
        if (!status) return status;
        sCppRegisteredMmdVmdLocalChannels = false;
    }
    if (sCppRegisteredMmdVmdScalarFit) {
        status = plugin.deregisterCommand("mmdVmdScalarFit");
        if (!status) return status;
        sCppRegisteredMmdVmdScalarFit = false;
    }
    if (sCppRegisteredMmdVmdBakeWarp) {
        status = plugin.deregisterCommand("mmdVmdBakeWarp");
        if (!status) return status;
        sCppRegisteredMmdVmdBakeWarp = false;
    }
    if (sCppRegisteredMmdAttributeWatch) {
        MmdAttributeWatchCommand::stopAll();
        status = plugin.deregisterCommand("mmdAttributeWatch");
        if (!status) return status;
        sCppRegisteredMmdAttributeWatch = false;
    }
    if (sCppRegisteredMmdVmdTimeCurveCommand) {
        status = plugin.deregisterCommand("mmdVmdTimeCurveKeys");
        if (!status) return status;
        sCppRegisteredMmdVmdTimeCurveCommand = false;
    }

    // Receiver body shaders keep a supported MRenderTargetAssignment to the
    // caster target for their whole lifetime.  Refuse a partial plug-in
    // teardown until every geometry override has released those shaders;
    // deleting the native override first would invalidate a live assignment.
    if (sMmdOrderedOverride &&
        !MmdShadowResources::shutdownReady()) {
        MGlobal::displayError(
            "Cannot unload mmd_tools_cpp while native receiver shaders are active; "
            "close or replace the scene first.");
        return MS::kFailure;
    }

    if (sCppRegisteredMmdAuthoringMaterialOutlineCommand) {
        status = plugin.deregisterCommand("mmdAuthoringSetMaterialOutline");
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredMmdAuthoringMaterialOutlineCommand = false;
    }

    if (sCppRegisteredMmdAuthoringMaterialValueCommand) {
        status = plugin.deregisterCommand("mmdAuthoringSetMaterialValues");
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredMmdAuthoringMaterialValueCommand = false;
    }

    if (sCppRegisteredMmdAuthoringMorphWeightCommand) {
        status = plugin.deregisterCommand("mmdAuthoringSetMorphWeights");
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredMmdAuthoringMorphWeightCommand = false;
    }

    if (sCppRegisteredMmdAuthoringMorphBindingQueryCommand) {
        status = plugin.deregisterCommand("mmdAuthoringQueryMorphBindings");
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredMmdAuthoringMorphBindingQueryCommand = false;
    }

    if (sCppRegisteredMmdAuthoringSetAttrsCommand) {
        status = plugin.deregisterCommand("mmdAuthoringSetAttrs");
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredMmdAuthoringSetAttrsCommand = false;
    }

    if (sCppRegisteredMmdRenderWitnessCommand) {
        status = plugin.deregisterCommand("mmdRenderWitness");
        if (!status) {
            MGlobal::displayWarning(
                "Failed to deregister mmdRenderWitness command.");
        }
        sCppRegisteredMmdRenderWitnessCommand = false;
    }

    if (sCppRegisteredMmdRenderQueueReindexCommand) {
        status = plugin.deregisterCommand("mmdRenderQueueReindex");
        if (!status) {
            MGlobal::displayWarning(
                "Failed to deregister mmdRenderQueueReindex command.");
        }
        sCppRegisteredMmdRenderQueueReindexCommand = false;
    }


    if (sCppRegisteredMmdOrderedWitnessCommand) {
        status = plugin.deregisterCommand("mmdOrderedRenderWitness");
        if (!status) {
            MGlobal::displayError(
                "Failed to deregister mmdOrderedRenderWitness command.");
            return status;
        }
        sCppRegisteredMmdOrderedWitnessCommand = false;
    }

    if (sCppRegisteredMmdOrderedOverride) {
        MHWRender::MRenderer* renderer = MHWRender::MRenderer::theRenderer();
        status = renderer ? renderer->deregisterOverride(sMmdOrderedOverride)
                          : MS::kFailure;
        if (!status) {
            MGlobal::displayError(
                "Failed to deregister mmdOrdered override; plugin remains loaded.");
            return status;
        }
        sCppRegisteredMmdOrderedOverride = false;
        MmdOrderedRenderOverride::markRegistered(false);
        delete sMmdOrderedOverride;
        sMmdOrderedOverride = nullptr;
    }



    if (sCppRegisteredMmdRenderShape) {
        status = plugin.deregisterNode(MmdRenderShape::id);
        if (!status) {
            MGlobal::displayError(
                "Failed to deregister mmdRenderShape node; plugin remains loaded.");
            return status;
        }
        sCppRegisteredMmdRenderShape = false;
    }

    // 登録ノード解除
    status = plugin.deregisterNode(MmdRuntimeNode::id);
    CHECK_MSTATUS_AND_RETURN_IT(status);

    status = plugin.deregisterCommand("mmdFastLoad");
    CHECK_MSTATUS_AND_RETURN_IT(status);

    status = plugin.deregisterCommand("mmdWeldUvSeamVertices");
    CHECK_MSTATUS_AND_RETURN_IT(status);

    // C++ が登録したノードのみ deregister
    if (sCppRegisteredAppend) {
        status = plugin.deregisterNode(MmdAppendNode::id);
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredAppend = false;
    }

    if (sCppRegisteredCcdIk) {
        status = plugin.deregisterNode(MmdCcdIkNode::id);
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredCcdIk = false;
    }

    if (sCppRegisteredPhysicsBoneDriver) {
        status = plugin.deregisterNode(MmdPhysicsBoneDriverNode::id);
        CHECK_MSTATUS_AND_RETURN_IT(status);
        sCppRegisteredPhysicsBoneDriver = false;
    }

    MGlobal::displayInfo("maya_mmd_tools_cpp plugin unloaded.");
    return MS::kSuccess;
}
