/**
 * mmdFastLoad.cpp
 *
 * Implementation of the mmdFastLoad command.
 *
 * Reads a PMX file and builds Maya mesh(es) using the mmd-anim-ffi
 * typed-buffer ABI:
 *   - Geometry  : mmd_runtime_parse_pmx_positions/uvs/indices_buffer
 *   - Normals   : mmd_runtime_parse_pmx_normals_buffer (authored, optional)
 *   - Materials : split via mmd_runtime_pmx_material_split_* (one mesh / material)
 *   - Morphs    : mmd_runtime_parse_pmx_non_geometry_json -> morphs[].vertexOffsets
 *
 * Coordinate conversions match the Python importer:
 *   - Position: (x, y, -z) * scale
 *   - UV:       V flipped (1.0 - v)
 *   - Winding:  reversed (PMX CCW -> Maya CW)
 */

#include "mmdFastLoad.h"
#include "MmdAuthoredEdgeSmoothing.h"
#include "MmdRenderQueue.h"
#include "MmdTextureAlphaClassifier.h"
#include "MmdRenderShape.h"
#include "MmdUvSeamWeldPlan.h"

#include <maya/MArgDatabase.h>
#include <maya/MDagModifier.h>
#include <maya/MDagPath.h>
#include <maya/MFloatArray.h>
#include <maya/MFnDependencyNode.h>
#include <maya/MFnDagNode.h>
#include <maya/MFnIntArrayData.h>
#include <maya/MFnMesh.h>
#include <maya/MFnNumericAttribute.h>
#include <maya/MImage.h>
#include <maya/MFnSet.h>
#include <maya/MFnTransform.h>
#include <maya/MFnTypedAttribute.h>
#include <maya/MGlobal.h>
#include <maya/MIntArray.h>
#include <maya/MPointArray.h>
#include <maya/MPlug.h>
#include <maya/MSelectionList.h>
#include <maya/MStringArray.h>

// mmd-anim-ffi C ABI header (path set by CMake)
#include "mmd_runtime.h"

// Header-only JSON parser (vendored). Used to read the non-geometry JSON
// (vertex morphs) and the material-split manifest.
#include "third_party/json.hpp"

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

using nlohmann::json;

namespace {

MString mStringFromUtf8(const std::string& value)
{
    MString result;
    result.setUTF8(value.c_str());
    return result;
}

bool assignInitialShadingGroup(const MObject& meshObject)
{
    MStatus status;
    MFnDagNode meshFn(meshObject, &status);
    if (!status) {
        return false;
    }
    MDagPath meshPath;
    if (!meshFn.getPath(meshPath)) {
        return false;
    }

    MSelectionList selection;
    MObject shadingGroup;
    if (!selection.add("initialShadingGroup") ||
        !selection.getDependNode(0, shadingGroup)) {
        return false;
    }
    MFnSet shadingSet(shadingGroup, &status);
    return status && shadingSet.addMember(meshPath);
}

} // namespace

// -----------------------------------------------------------------------
// Construction / destruction
// -----------------------------------------------------------------------

MmdFastLoad::MmdFastLoad()  = default;
MmdFastLoad::~MmdFastLoad() = default;

// -----------------------------------------------------------------------
// Creator / syntax
// -----------------------------------------------------------------------

void* MmdFastLoad::creator()
{
    return new MmdFastLoad();
}

MSyntax MmdFastLoad::newSyntax()
{
    MSyntax syntax;

    // -file / -f  <path>   (required)
    syntax.addFlag("-f", "-file", MSyntax::kString);

    // -name / -n  <string> (optional)
    syntax.addFlag("-n", "-name", MSyntax::kString);

    // -scale / -s <double> (optional, default 1.0)
    syntax.addFlag("-s", "-scale", MSyntax::kDouble);

    // -morphs / -mo <bool> (optional, default false)
    syntax.addFlag("-mo", "-morphs", MSyntax::kBoolean);

    // -split / -sp <bool> (optional, default false)
    syntax.addFlag("-sp", "-split", MSyntax::kBoolean);

    // -vp2Ownership / -vo <bool> (optional, default false)
    // Explicit opt-in to the custom DAG shape and VP2 geometry override.
    syntax.addFlag("-vo", "-vp2Ownership", MSyntax::kBoolean);

    syntax.addFlag("-crf", "-checkRepeatedFaces", MSyntax::kBoolean);
    syntax.enableEdit(false);

    return syntax;
}

// -----------------------------------------------------------------------
// Argument parsing
// -----------------------------------------------------------------------

bool MmdFastLoad::parseArgs(const MArgList& args)
{
    MArgDatabase argData(newSyntax(), args);

    if (!argData.isFlagSet("-f")) {
        MGlobal::displayError("[mmdFastLoad] Required flag missing: -file/-f <path>");
        return false;
    }

    // Maya's MString stores command arguments as Unicode.  Preserve the
    // UTF-8 byte sequence here so Windows filesystem code can convert it to
    // the native wide path instead of truncating non-ASCII characters through
    // the current code page.
    filePath_ = argData.flagArgumentString("-f", 0).asUTF8();

    if (argData.isFlagSet("-n")) {
        baseName_ = argData.flagArgumentString("-n", 0).asUTF8();
    }

    if (argData.isFlagSet("-s")) {
        scale_ = argData.flagArgumentDouble("-s", 0);
    }

    if (argData.isFlagSet("-mo")) {
        enableMorphs_ = argData.flagArgumentBool("-mo", 0);
    }

    if (argData.isFlagSet("-sp")) {
        enableSplit_ = argData.flagArgumentBool("-sp", 0);
    }

    if (argData.isFlagSet("-crf")) checkRepeatedFaces_ = argData.flagArgumentBool("-crf", 0);
    if (argData.isFlagSet("-vo")) {
        enableVp2Ownership_ = argData.flagArgumentBool("-vo", 0);
    }

    if (scale_ <= 0.0) {
        MGlobal::displayError("[mmdFastLoad] -scale must be > 0.0");
        return false;
    }

    return true;
}

// -----------------------------------------------------------------------
// Helpers
// -----------------------------------------------------------------------

namespace {

/**
 * Sanitize a string for use as a Maya node name:
 * keep alphanumeric + underscore, replace everything else with '_',
 * ensure it does not start with a digit.
 */
std::string sanitizeName(const std::string& raw)
{
    std::string out;
    out.reserve(raw.size());
    for (unsigned char c : raw) {
        if (c < 128 && (std::isalnum(c) || c == '_')) {
            out += static_cast<char>(c);
        } else {
            out += '_';
        }
    }
    if (out.empty()) {
        out = "MMDModel";
    }
    if (std::isdigit(static_cast<unsigned char>(out[0]))) {
        out.insert(0U, "M_");
    }
    return out;
}

std::string uniqueName(const std::string& base, std::set<std::string>& used)
{
    std::string candidate = sanitizeName(base);
    if (candidate.empty()) {
        candidate = "MMDNode";
    }

    std::string unique = candidate;
    unsigned int counter = 1;
    while (used.find(unique) != used.end()) {
        unique = candidate + "_" + std::to_string(counter++);
    }
    used.insert(unique);
    return unique;
}

std::string quoteMelName(const MString& name)
{
    return "\"" + std::string(name.asChar()) + "\"";
}

float materialDiffuseAlpha(const json& material)
{
    if (!material.is_object() || !material.contains("diffuse") ||
        !material["diffuse"].is_array() || material["diffuse"].size() < 4 ||
        !material["diffuse"][3].is_number()) {
        return 1.0f;
    }
    return material["diffuse"][3].get<float>();
}

std::string materialTransparencyMode(const json& material)
{
    for (const char* key : {"transparencyMode", "alphaMode", "transparency"}) {
        if (!material.is_object() || !material.contains(key) ||
            !material[key].is_string()) {
            continue;
        }
        return material[key].get<std::string>();
    }
    return {};
}

std::array<float, 3> materialDiffuseColor(const json& material)
{
    std::array<float, 3> color = {1.0F, 1.0F, 1.0F};
    if (!material.is_object() || !material.contains("diffuse") ||
        !material["diffuse"].is_array() || material["diffuse"].size() < 3U) {
        return color;
    }

    for (std::size_t component = 0; component < color.size(); ++component) {
        const json& value = material["diffuse"][component];
        if (!value.is_number()) {
            return {1.0F, 1.0F, 1.0F};
        }
        const double numericValue = value.get<double>();
        if (!std::isfinite(numericValue)) {
            return {1.0F, 1.0F, 1.0F};
        }
        color[component] = static_cast<float>(numericValue);
    }
    return color;
}

std::array<float, 3> materialColorProperty(
    const json& material,
    const char* key,
    const std::array<float, 3>& fallback)
{
    std::array<float, 3> color = fallback;
    if (!material.is_object() || !material.contains(key) ||
        !material[key].is_array() || material[key].size() < 3U) {
        return color;
    }
    for (std::size_t component = 0; component < color.size(); ++component) {
        const json& value = material[key][component];
        if (!value.is_number()) {
            return fallback;
        }
        const double numericValue = value.get<double>();
        if (!std::isfinite(numericValue)) {
            return fallback;
        }
        color[component] = static_cast<float>(numericValue);
    }
    return color;
}

float materialScalarProperty(const json& material,
                             const char* key,
                             float fallback)
{
    if (!material.is_object() || !material.contains(key) ||
        !material[key].is_number()) {
        return fallback;
    }
    const double numericValue = material[key].get<double>();
    return std::isfinite(numericValue) ? static_cast<float>(numericValue)
                                       : fallback;
}

float materialColorAlphaProperty(const json& material,
                                 const char* key,
                                 float fallback)
{
    if (!material.is_object() || !material.contains(key) ||
        !material[key].is_array() || material[key].size() < 4U ||
        !material[key][3].is_number()) {
        return fallback;
    }
    const double numericValue = material[key][3].get<double>();
    return std::isfinite(numericValue) ? static_cast<float>(numericValue)
                                       : fallback;
}

int materialIntegerProperty(const json& material, const char* key, int fallback)
{
    if (!material.is_object() || !material.contains(key)) {
        return fallback;
    }
    if (material[key].is_number_integer()) {
        return material[key].get<int>();
    }
    if (material[key].is_string()) {
        const std::string mode = material[key].get<std::string>();
        if (mode == "multiply") {
            return 1;
        }
        if (mode == "add") {
            return 2;
        }
        if (mode == "subtexture") {
            return 3;
        }
    }
    return fallback;
}

std::string materialTexturePath(const json& material,
                                const char* key,
                                const std::filesystem::path& modelDirectory)
{
    if (!material.is_object() || !material.contains(key) ||
        !material[key].is_string()) {
        return {};
    }

    const std::string raw = material[key].get<std::string>();
    if (raw.empty()) {
        return {};
    }

    try {
        const std::filesystem::path path = std::filesystem::u8path(raw);
        const std::filesystem::path resolved =
            path.is_absolute() ? path : modelDirectory / path;
        return resolved.lexically_normal().u8string();
    } catch (const std::filesystem::filesystem_error&) {
        return {};
    }
}

int materialSharedToonIndex(const json& material)
{
    if (!material.is_object() || !material.contains("sharedToonIndex") ||
        !material["sharedToonIndex"].is_number_integer()) {
        return -1;
    }
    const int index = material["sharedToonIndex"].get<int>();
    return index >= 0 && index <= 9 ? index : -1;
}

bool materialDoubleSided(const json& material)
{
    if (!material.is_object() || !material.contains("flags") ||
        !material["flags"].is_object()) {
        return false;
    }
    return material["flags"].value("doubleSided", false);
}

bool materialEdgeDrawing(const json& material)
{
    if (!material.is_object() || !material.contains("flags") ||
        !material["flags"].is_object()) {
        return false;
    }
    return material["flags"].value("edge", false);
}

bool materialSelfShadowMap(const json& material)
{
    if (!material.is_object() || !material.contains("flags") ||
        !material["flags"].is_object()) {
        return false;
    }
    // PMX keeps caster and receiver eligibility as separate flags.  The
    // native caster handoff must consume selfShadowMap, never selfShadow.
    return material["flags"].value("selfShadowMap", false);
}

bool materialSelfShadow(const json& material)
{
    if (!material.is_object() || !material.contains("flags") ||
        !material["flags"].is_object()) {
        return false;
    }
    // PMX keeps receiver and caster eligibility as separate flags.  The
    // native receiver handoff must consume selfShadow, never selfShadowMap.
    return material["flags"].value("selfShadow", false);
}

void populateNativeMaterial(const json& material,
                            const std::filesystem::path& modelDirectory,
                            mmd::MmdRenderQueueInput& input)
{
    input.diffuseColor = materialDiffuseColor(material);
    input.diffuseAlpha = materialDiffuseAlpha(material);
    input.specularColor = materialColorProperty(
        material, "specular", {0.0F, 0.0F, 0.0F});
    input.specularPower = materialScalarProperty(material, "specularPower", 0.0F);
    input.ambientColor = materialColorProperty(
        material, "ambient", {0.3F, 0.3F, 0.3F});
    input.edgeColor = materialColorProperty(
        material, "edgeColor", {0.0F, 0.0F, 0.0F});
    input.edgeAlpha = materialColorAlphaProperty(material, "edgeColor", 1.0F);
    input.edgeSize = materialScalarProperty(material, "edgeSize", 0.0F);
    input.edgeDrawing = materialEdgeDrawing(material);
    input.sphereMode = materialIntegerProperty(material, "sphereMode", 0);
    input.mainTexturePath =
        materialTexturePath(material, "texturePath", modelDirectory);
    input.sphereTexturePath =
        materialTexturePath(material, "sphereTexturePath", modelDirectory);
    input.toonTexturePath =
        materialTexturePath(material, "toonTexturePath", modelDirectory);
    input.sharedToonIndex = materialSharedToonIndex(material);
    input.doubleSided = materialDoubleSided(material);
    input.selfShadowMap = materialSelfShadowMap(material);
    input.selfShadow = materialSelfShadow(material);
}

std::filesystem::path nativeModelDirectory(const std::string& modelPath)
{
    try {
        return std::filesystem::u8path(modelPath).parent_path();
    } catch (const std::filesystem::filesystem_error&) {
        return {};
    }
}

struct DecodedTextureAlpha {
    std::size_t width = 0U;
    std::size_t height = 0U;
    std::vector<std::uint8_t> alpha;
};

const DecodedTextureAlpha* loadTextureAlpha(
    const std::string& path,
    std::unordered_map<std::string, DecodedTextureAlpha>& cache)
{
    const auto cached = cache.find(path);
    if (cached != cache.end()) {
        return cached->second.alpha.empty() ? nullptr : &cached->second;
    }

    DecodedTextureAlpha decoded;
    MString mayaPath;
    mayaPath.setUTF8(path.c_str());
    MImage image;
    unsigned int width = 0U;
    unsigned int height = 0U;
    if (image.readFromFile(mayaPath, MImage::kByte) &&
        image.getSize(width, height) && width > 0U && height > 0U) {
        const unsigned char* pixels = image.pixels();
        const std::size_t pixelCount =
            static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
        if (pixels && pixelCount <=
                          std::numeric_limits<std::size_t>::max() / 4U) {
            decoded.width = width;
            decoded.height = height;
            decoded.alpha.resize(pixelCount);
            for (std::size_t index = 0U; index < pixelCount; ++index) {
                decoded.alpha[index] = pixels[index * 4U + 3U];
            }
        }
    }
    const auto inserted = cache.emplace(path, std::move(decoded));
    return inserted.first->second.alpha.empty() ? nullptr
                                                 : &inserted.first->second;
}

void classifyMaterialTextureAlpha(
    mmd::MmdRenderQueueInput& input,
    std::unordered_map<std::string, DecodedTextureAlpha>& cache,
    const std::vector<float>& uvs, const std::vector<uint32_t>& indices)
{
    if (!input.transparencyMode.empty()) return;
    // Match the imported shader's blend mode even when a morph later raises
    // diffuse alpha to one. Its texture may still contain soft transparency.
    if (input.diffuseAlpha < 0.999F) {
        input.transparencyMode = "blend";
        return;
    }
    if (input.mainTexturePath.empty()) return;
    const DecodedTextureAlpha* decoded = loadTextureAlpha(input.mainTexturePath, cache);
    if (decoded) {
        input.transparencyMode = mmd::mmdTextureAlphaModeName(
            mmd::classifyMmdTextureAlpha(decoded->alpha, decoded->width,
                                        decoded->height, uvs, indices));
    }
}

std::string quoteMelName(const std::string& name)
{
    return "\"" + name + "\"";
}

/**
 * Read a binary file into a byte vector.  Returns empty on failure.
 */
std::vector<uint8_t> readBinaryFile(const std::string& path)
{
    std::filesystem::path nativePath;
    try {
        nativePath = std::filesystem::u8path(path);
    } catch (const std::filesystem::filesystem_error&) {
        return {};
    }

    std::ifstream ifs(nativePath, std::ios::binary | std::ios::ate);
    if (!ifs) {
        return {};
    }
    std::streamsize size = ifs.tellg();
    if (size <= 0) {
        return {};
    }
    ifs.seekg(0, std::ios::beg);

    std::vector<uint8_t> buf(static_cast<size_t>(size));
    if (!ifs.read(reinterpret_cast<char*>(buf.data()), size)) {
        return {};
    }
    return buf;
}

// --- Byte-buffer adapters (own the buffer; free before returning) ---------

std::vector<float> bufferToFloatsAndFree(mmd_runtime_ffi_byte_buffer_t buffer)
{
    std::vector<float> out;
    if (buffer.data && buffer.len >= sizeof(float)) {
        const size_t count = buffer.len / sizeof(float);
        out.resize(count);
        std::memcpy(out.data(), buffer.data, count * sizeof(float));
    }
    mmd_runtime_byte_buffer_free(buffer);
    return out;
}

std::vector<uint32_t> bufferToU32AndFree(mmd_runtime_ffi_byte_buffer_t buffer)
{
    std::vector<uint32_t> out;
    if (buffer.data && buffer.len >= sizeof(uint32_t)) {
        const size_t count = buffer.len / sizeof(uint32_t);
        out.resize(count);
        std::memcpy(out.data(), buffer.data, count * sizeof(uint32_t));
    }
    mmd_runtime_byte_buffer_free(buffer);
    return out;
}

bool validateFastLoadGeometry(const std::string& label,
                              const std::vector<float>& positions,
                              const std::vector<float>& normals,
                              const std::vector<float>& uvs,
                              const std::vector<uint32_t>& indices,
                              size_t* vertexCount)
{
    auto reject = [&label](const std::string& reason) {
        MGlobal::displayError(
            MString("[mmdFastLoad] Invalid ") + label.c_str() + ": " +
            reason.c_str());
        return false;
    };
    if (positions.empty() || positions.size() % 3U != 0U ||
        indices.empty() || indices.size() % 3U != 0U) {
        return reject("positions/indices are empty or not complete triangles");
    }
    const size_t count = positions.size() / 3U;
    if ((!normals.empty() && normals.size() != positions.size()) ||
        (!uvs.empty() && uvs.size() != count * 2U)) {
        return reject("normal or UV count does not match positions");
    }
    for (const float value : positions) {
        if (!std::isfinite(value)) {
            return reject("positions contain a non-finite value");
        }
    }
    for (const float value : normals) {
        if (!std::isfinite(value)) {
            return reject("normals contain a non-finite value");
        }
    }
    for (const float value : uvs) {
        if (!std::isfinite(value)) {
            return reject("UVs contain a non-finite value");
        }
    }
    for (const uint32_t index : indices) {
        if (index >= count) {
            return reject("indices reference a vertex outside the position stream");
        }
    }
    if (vertexCount) {
        *vertexCount = count;
    }
    return true;
}

json parseJsonBufferAndFree(mmd_runtime_ffi_byte_buffer_t buffer)
{
    json result;
    if (buffer.data && buffer.len > 0) {
        const char* begin = reinterpret_cast<const char*>(buffer.data);
        result = json::parse(begin, begin + buffer.len, nullptr, /*allow_exceptions=*/false);
    }
    mmd_runtime_byte_buffer_free(buffer);
    return result;
}

// --- Mesh construction ----------------------------------------------------

struct BuiltMesh {
    bool         ok = false;
    MString      transformName;
    MString      meshName;
    MPointArray  points;           // Maya-space base points (for morph targets)
    MIntArray    polygonCounts;
    MIntArray    polygonConnects;
};

/**
 * Build a single Maya mesh from flat PMX geometry buffers.
 *   positions : flat f32, length = vertCount * 3   (PMX space)
 *   uvs       : flat f32, length = vertCount * 2   (may be empty)
 *   indices   : flat u32, triangle list            (PMX CCW winding)
 * The new transform is renamed to desiredTransformName (uniqued by Maya).
 */
BuiltMesh buildMesh(const std::vector<float>&    positions,
                    const std::vector<float>&    normals,
                    const std::vector<float>&    uvs,
                    const std::vector<uint32_t>& indices,
                    double                       scale,
                    const MString&               desiredTransformName,
                    const std::vector<uint32_t>* cornerSourceIndices = nullptr,
                    const std::vector<uint32_t>* activeUvSources = nullptr)
{
    BuiltMesh result;

    const size_t vertCount  = positions.size() / 3;
    const size_t indexCount = indices.size();
    if (vertCount == 0 || indexCount == 0) {
        return result;
    }
    if (cornerSourceIndices && cornerSourceIndices->size() != indexCount) {
        return result;
    }

    // ---- Points: (x, y, -z) * scale ----
    result.points.setLength(static_cast<unsigned int>(vertCount));
    for (size_t i = 0; i < vertCount; ++i) {
        result.points[static_cast<unsigned int>(i)] = MPoint(
            positions[i * 3]     * scale,
            positions[i * 3 + 1] * scale,
           -positions[i * 3 + 2] * scale);
    }

    // ---- Triangles with reversed winding (PMX CCW -> Maya CW) ----
    const unsigned int triCount = static_cast<unsigned int>(indexCount / 3);
    result.polygonCounts = MIntArray(triCount, 3);
    result.polygonConnects.setLength(static_cast<unsigned int>(triCount * 3));
    for (unsigned int t = 0; t < triCount; ++t) {
        const unsigned int base = t * 3;
        result.polygonConnects[base]     = static_cast<int>(indices[base + 2]);
        result.polygonConnects[base + 1] = static_cast<int>(indices[base + 1]);
        result.polygonConnects[base + 2] = static_cast<int>(indices[base]);
    }

    MFnMesh meshFn;
    MStatus status;
    MObject meshObj = meshFn.create(
        static_cast<int>(vertCount),
        static_cast<int>(triCount),
        result.points,
        result.polygonCounts,
        result.polygonConnects,
        MObject::kNullObj,
        &status);
    if (!status) {
        return result;
    }

    // ---- Authored normals: (x, y, z) -> (x, y, -z), no position scale ----
    // Assign every authored normal to its reversed-winding face corner.  A
    // shared geometric vertex may retain distinct authored normals per face.
    // Invalid entries are intentionally omitted so Maya keeps its geometric
    // fallback for those corners without poisoning valid entries.
    MVectorArray authoredNormals;
    MIntArray    authoredFaceIds;
    MIntArray    authoredVertexIds;
    const size_t normalCount = normals.size() / 3U;
    for (unsigned int faceId = 0; faceId < triCount; ++faceId) {
        for (unsigned int corner = 0; corner < 3U; ++corner) {
            const unsigned int connectIndex = faceId * 3U + corner;
            const int vertexId = result.polygonConnects[connectIndex];
            const size_t sourceIndex = cornerSourceIndices
                ? static_cast<size_t>((*cornerSourceIndices)[
                    (connectIndex / 3U) * 3U + 2U - (connectIndex % 3U)])
                : static_cast<size_t>(vertexId);
            if (vertexId < 0 || sourceIndex >= normalCount) {
                continue;
            }
            const size_t normalIndex = sourceIndex;
            const double x = static_cast<double>(normals[normalIndex * 3]);
            const double y = static_cast<double>(normals[normalIndex * 3 + 1]);
            const double z = static_cast<double>(normals[normalIndex * 3 + 2]);
            const double length = std::sqrt(x * x + y * y + z * z);
            if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z) ||
                !std::isfinite(length) || length <= 0.0) {
                continue;
            }
            authoredNormals.append(MVector(x / length, y / length, -z / length));
            authoredFaceIds.append(static_cast<int>(faceId));
            authoredVertexIds.append(vertexId);
        }
    }
    MStatus authoredNormalStatus = MS::kSuccess;
    if (authoredFaceIds.length() > 0) {
        authoredNormalStatus = meshFn.setFaceVertexNormals(
            authoredNormals, authoredFaceIds, authoredVertexIds, MSpace::kObject);
    }

    MDagPath dagPath;
    MStatus dagStatus = MDagPath::getAPathTo(meshObj, dagPath);
    if (!authoredNormalStatus || !dagStatus || (authoredFaceIds.length() > 0 &&
                       !mmdSoftenContinuousAuthoredEdges(meshFn, dagPath))) {
        MStatus parentStatus;
        MObject parent = meshFn.parent(0, &parentStatus);
        if (parentStatus && !parent.isNull()) {
            MDagModifier cleanup;
            cleanup.deleteNode(parent);
            cleanup.doIt();
        }
        return result;
    }
    MFnTransform transformFn(dagPath.transform(), &dagStatus);
    if (!dagStatus) {
        return result;
    }
    transformFn.setName(desiredTransformName);
    // Record the created DAG names before optional UV authoring.  If a later
    // UV operation fails, callers can still remove the partially-built root.
    result.transformName = transformFn.name();
    result.meshName = meshFn.name();

    // ---- UVs (V-flip) ----
    const size_t sourceUvCount = cornerSourceIndices ? uvs.size() / 2U : vertCount;
    if (uvs.size() >= sourceUvCount * 2U && sourceUvCount > 0U) {
        MString uvSetName("map1");
        // MFnMesh::create() already creates an empty map1 on a fresh mesh.
        // Recreating it makes Maya silently allocate map11, leaving the
        // hardware shader sampling the empty current map1 instead.
        MStringArray uvSetNames;
        MStatus uvStatus = meshFn.getUVSetNames(uvSetNames);
        if (!uvStatus) {
            return result;
        }
        bool hasUvSet = false;
        for (unsigned int i = 0; i < uvSetNames.length(); ++i) {
            if (uvSetNames[i] == uvSetName) {
                hasUvSet = true;
                break;
            }
        }
        if (!hasUvSet && !meshFn.createUVSet(uvSetName)) {
            return result;
        }
        meshFn.setCurrentUVSetName(uvSetName);

        // Match the Python mesh converter: UV identities are independent of
        // geometric vertex identities and use exact (u, 1-v) value pairs.
        // Keep the first occurrence so the face-corner IDs are deterministic.
        std::map<std::pair<double, double>, int> uvByValue;
        MFloatArray uArr;
        MFloatArray vArr;
        std::vector<int> sourceUvIds(sourceUvCount, -1);
        const size_t activeUvCount = activeUvSources ? activeUvSources->size() : sourceUvCount;
        for (size_t slot = 0; slot < activeUvCount; ++slot) {
            const size_t i = activeUvSources ? (*activeUvSources)[slot] : slot;
            if (i >= sourceUvCount) return result;
            const double u = static_cast<double>(uvs[i * 2]);
            const double v = 1.0 - static_cast<double>(uvs[i * 2 + 1]);
            const auto key = std::make_pair(u, v);
            auto found = uvByValue.find(key);
            if (found == uvByValue.end()) {
                const int uvId = static_cast<int>(uArr.length());
                uvByValue.emplace(key, uvId);
                uArr.append(static_cast<float>(u));
                vArr.append(static_cast<float>(v));
                sourceUvIds[i] = uvId;
            } else {
                sourceUvIds[i] = found->second;
            }
        }
        meshFn.setUVs(uArr, vArr, &uvSetName);

        MIntArray uvCounts(triCount, 3);
        MIntArray uvConnects;
        uvConnects.setLength(static_cast<unsigned int>(triCount * 3));
        for (unsigned int t = 0; t < triCount; ++t) {
            const unsigned int base = t * 3;
            const uint32_t source0 = cornerSourceIndices ? (*cornerSourceIndices)[base] : indices[base];
            const uint32_t source1 = cornerSourceIndices ? (*cornerSourceIndices)[base + 1U] : indices[base + 1U];
            const uint32_t source2 = cornerSourceIndices ? (*cornerSourceIndices)[base + 2U] : indices[base + 2U];
            if (source0 >= sourceUvCount || source1 >= sourceUvCount || source2 >= sourceUvCount) {
                return result;
            }
            if (sourceUvIds[source0] < 0 || sourceUvIds[source1] < 0 || sourceUvIds[source2] < 0) {
                return result;
            }
            uvConnects[base]     = sourceUvIds[source2];
            uvConnects[base + 1] = sourceUvIds[source1];
            uvConnects[base + 2] = sourceUvIds[source0];
        }
        meshFn.assignUVs(uvCounts, uvConnects, &uvSetName);
    }

    result.ok = true;
    return result;
}

struct WeldedFastLoadGeometry {
    MmdUvSeamWeldPlan plan;
    std::vector<float> positions;
    std::vector<uint32_t> indices;
};

bool buildWeldedFastLoadGeometry(const uint8_t* data, size_t len,
                                 const std::vector<float>& sourcePositions,
                                 const std::vector<uint32_t>& sourceIndices,
                                 WeldedFastLoadGeometry& welded)
{
    if (!data || len == 0U || sourcePositions.size() % 3U != 0U ||
        sourceIndices.empty() || sourceIndices.size() % 3U != 0U) {
        return false;
    }
    const size_t sourceCount = sourcePositions.size() / 3U;
    if (sourceCount > std::numeric_limits<uint32_t>::max()) return false;
    std::vector<uint8_t> bytes(data, data + len);
    MmdUvSeamWeldGeometry geometry;
    if (!loadMmdUvSeamWeldGeometry(bytes, geometry) ||
        geometry.positions.size() != sourcePositions.size() ||
        geometry.positions != sourcePositions) {
        return false;
    }
    std::vector<uint32_t> identitySources(sourceCount);
    std::vector<int> sourceToOldLocal(sourceCount);
    for (size_t i = 0; i < sourceCount; ++i) {
        identitySources[i] = static_cast<uint32_t>(i);
        sourceToOldLocal[i] = static_cast<int>(i);
    }
    std::vector<int> faceCounts(sourceIndices.size() / 3U, 3);
    std::vector<int> reversedConnects(sourceIndices.size());
    for (size_t i = 0; i < sourceIndices.size(); ++i) {
        if (sourceIndices[i] >= sourceCount) return false;
    }
    for (size_t triangle = 0; triangle < faceCounts.size(); ++triangle) {
        const size_t base = triangle * 3U;
        reversedConnects[base] = static_cast<int>(sourceIndices[base + 2U]);
        reversedConnects[base + 1U] = static_cast<int>(sourceIndices[base + 1U]);
        reversedConnects[base + 2U] = static_cast<int>(sourceIndices[base]);
    }
    if (!buildMmdUvSeamWeldPlan(geometry, identitySources, sourceToOldLocal,
                                faceCounts, reversedConnects, welded.plan) ||
        welded.plan.sourceToLocal.size() != sourceCount ||
        welded.plan.localToSource.size() != welded.plan.vertexCount ||
        welded.plan.remappedPolygonConnects.size() != sourceIndices.size()) {
        return false;
    }
    welded.positions.resize(static_cast<size_t>(welded.plan.vertexCount) * 3U);
    for (size_t local = 0; local < welded.plan.localToSource.size(); ++local) {
        const uint32_t source = welded.plan.localToSource[local];
        if (source >= sourceCount || welded.plan.sourceToLocal[source] < 0 ||
            static_cast<uint32_t>(welded.plan.sourceToLocal[source]) != local) {
            return false;
        }
        std::copy_n(sourcePositions.begin() + static_cast<std::ptrdiff_t>(source * 3U),
                    3U, welded.positions.begin() + static_cast<std::ptrdiff_t>(local * 3U));
    }
    welded.indices.resize(sourceIndices.size());
    for (size_t triangle = 0; triangle < faceCounts.size(); ++triangle) {
        const size_t base = triangle * 3U;
        welded.indices[base] = static_cast<uint32_t>(welded.plan.remappedPolygonConnects[base + 2U]);
        welded.indices[base + 1U] = static_cast<uint32_t>(welded.plan.remappedPolygonConnects[base + 1U]);
        welded.indices[base + 2U] = static_cast<uint32_t>(welded.plan.remappedPolygonConnects[base]);
    }
    return true;
}

bool makeSourceToLocalMap(const MmdUvSeamWeldPlan& plan,
                          std::unordered_map<uint32_t, uint32_t>& mapping)
{
    mapping.clear();
    mapping.reserve(plan.sourceToLocal.size());
    for (size_t source = 0; source < plan.sourceToLocal.size(); ++source) {
        const int local = plan.sourceToLocal[source];
        if (local < 0 || static_cast<uint32_t>(local) >= plan.vertexCount) {
            return false;
        }
        mapping.emplace(static_cast<uint32_t>(source), static_cast<uint32_t>(local));
    }
    return mapping.size() == plan.sourceToLocal.size();
}

MObject buildVp2Proxy(
    const MString& shapeName, MObject sourceTransformObject,
    const MObject& sourceMeshObject,
    const std::vector<std::vector<float>>& submeshPositions,
    const std::vector<std::vector<float>>& submeshNormals,
    const std::vector<std::vector<float>>& submeshUvs,
    const std::vector<std::vector<uint32_t>>& submeshIndices,
    const std::vector<mmd::MmdRenderQueueInput>& queueInputs,
    double scale, const std::vector<std::vector<uint32_t>>& submeshSourceIndices)
{
    MStatus status;
    // A non-null parent makes the custom shape a direct child of the source
    // transform instead of creating a second top-level transform.
    MFnDagNode shapeCreator;
    MObject shapeObject = shapeCreator.create(
        MmdRenderShape::id, shapeName, sourceTransformObject, &status);
    if (!status || shapeObject.isNull()) {
        MGlobal::displayError(
            "[mmdFastLoad] Failed to create VP2 render shape.");
        return MObject::kNullObj;
    }

    MmdRenderShape* shape = MmdRenderShape::fromMObject(shapeObject, &status);
    if (!status || !shape ||
        !shape->setMaterialSplitGeometry(
            submeshPositions, submeshNormals, submeshUvs, submeshIndices,
            queueInputs, scale, submeshSourceIndices)) {
        MGlobal::displayError(
            "[mmdFastLoad] VP2 ownership geometry rejected by mmdRenderShape.");
        return MObject::kNullObj;
    }

    MStatus sourceDependencyStatus;
    MFnDependencyNode sourceDependency(sourceMeshObject,
                                       &sourceDependencyStatus);
    MStatus shapeDependencyStatus;
    MFnDependencyNode shapeDependency(shapeObject, &shapeDependencyStatus);
    if (!sourceDependencyStatus || !shapeDependencyStatus) {
        MGlobal::displayError(
            "[mmdFastLoad] Failed to attach VP2 dependency nodes.");
        return MObject::kNullObj;
    }
    MStatus sourcePlugStatus;
    MPlug sourceOutput =
        sourceDependency.findPlug("outMesh", true, &sourcePlugStatus);
    MStatus shapePlugStatus;
    MPlug shapeInput = shapeDependency.findPlug(
        MmdRenderShape::aInputMesh, true, &shapePlugStatus);
    if (!sourcePlugStatus || !shapePlugStatus || sourceOutput.isNull() ||
        shapeInput.isNull()) {
        MGlobal::displayError(
            "[mmdFastLoad] Failed to resolve VP2 mesh connection plugs.");
        return MObject::kNullObj;
    }
    MDGModifier connection;
    if (!connection.connect(sourceOutput, shapeInput) || !connection.doIt()) {
        MGlobal::displayError(
            "[mmdFastLoad] Failed to connect source mesh to VP2 shape.");
        return MObject::kNullObj;
    }

    return shapeObject;
}

bool writeWeldProvenance(const MObject& transformObject,
                         const MmdUvSeamWeldPlan& plan)
{
    MStatus status;
    MFnDependencyNode dependency(transformObject, &status);
    if (!status) return false;
    const auto writeArray = [&dependency](const char* name,
                                          const auto& values) {
        MStatus plugStatus;
        MPlug plug = dependency.findPlug(name, true, &plugStatus);
        if (!plugStatus) {
            MFnTypedAttribute attribute;
            MObject attributeObject = attribute.create(name, name, MFnData::kIntArray,
                                                       MObject::kNullObj, &plugStatus);
            if (!plugStatus || !dependency.addAttribute(attributeObject)) return false;
            plug = dependency.findPlug(name, true, &plugStatus);
            if (!plugStatus) return false;
        }
        MIntArray ints;
        ints.setLength(static_cast<unsigned int>(values.size()));
        for (size_t i = 0; i < values.size(); ++i) {
            const int64_t value = static_cast<int64_t>(values[i]);
            if (value < -1 || value > std::numeric_limits<int>::max()) return false;
            ints[static_cast<unsigned int>(i)] = static_cast<int>(value);
        }
        MFnIntArrayData arrayData;
        MObject dataObject = arrayData.create(ints, &plugStatus);
        return plugStatus && plug.setValue(dataObject);
    };
    return writeArray("mmd_source_vertex_indices", plan.localToSource) &&
           writeArray("mmd_source_to_local_indices", plan.sourceToLocal);
}

/**
 * Create vertex-morph blendShape targets on baseTransformName from the parsed
 * morph list (non-geometry JSON `morphs` array).
 *
 * globalToLocal: when non-null, a morph offset's PMX `vertexIndex` is looked up
 * in this map and remapped to a local mesh vertex (material-split case). Offsets
 * not present in the map are ignored, so each submesh only gets the morphs that
 * actually move its vertices. When null, vertexIndex is used directly.
 */
unsigned int buildVertexMorphBlendShapes(
    const json&                                       morphs,
    const MString&                                    baseTransformName,
    const MPointArray&                                basePoints,
    const MIntArray&                                  polygonCounts,
    const MIntArray&                                  polygonConnects,
    double                                            scale,
    const std::unordered_map<uint32_t, uint32_t>*     globalToLocal)
{
    if (!morphs.is_array() || morphs.empty()) {
        return 0;
    }

    const std::string baseName(baseTransformName.asChar());
    std::set<std::string> usedNames;

    std::string blendShapeNode;   // created lazily on first attached target
    unsigned int created = 0;
    MIntArray sourceMorphIndices;

    for (size_t morphIndex = 0; morphIndex < morphs.size(); ++morphIndex) {
        const json& morph = morphs[morphIndex];
        if (!morph.is_object()) {
            continue;
        }
        if (morph.value("type", std::string()) != "vertex") {
            continue;
        }
        auto offsetsIt = morph.find("vertexOffsets");
        if (offsetsIt == morph.end() || !offsetsIt->is_array() || offsetsIt->empty()) {
            continue;
        }

        // Aggregate repeated source offsets first, then apply each welded
        // local exactly once. Equivalent source vertices have identical
        // morph signatures by weld construction; a different accumulated
        // delta is rejected rather than doubled.
        std::unordered_map<uint32_t, std::array<double, 3>> sourceDeltas;
        bool malformed = false;
        for (const json& off : *offsetsIt) {
            if (!off.is_object()) { malformed = true; break; }
            const uint32_t pmxVertex = off.value("vertexIndex", 0u);
            auto posIt = off.find("position");
            if (posIt == off.end() || !posIt->is_array() || posIt->size() < 3) {
                malformed = true;
                break;
            }
            const double dx = (*posIt)[0].get<double>();
            const double dy = (*posIt)[1].get<double>();
            const double dz = (*posIt)[2].get<double>();
            if (!std::isfinite(dx) || !std::isfinite(dy) || !std::isfinite(dz)) {
                malformed = true;
                break;
            }
            std::array<double, 3>& accumulated = sourceDeltas[pmxVertex];
            accumulated[0] += dx;
            accumulated[1] += dy;
            accumulated[2] += dz;
            if (!std::isfinite(accumulated[0]) || !std::isfinite(accumulated[1]) ||
                !std::isfinite(accumulated[2])) {
                malformed = true;
                break;
            }
        }
        if (malformed) {
            MGlobal::displayWarning("[mmdFastLoad] Skipping malformed vertex morph.");
            continue;
        }

        // Apply offsets onto a copy of the base points.
        MPointArray targetPoints(basePoints);
        bool touched = false;
        std::unordered_map<uint32_t, std::array<double, 3>> localDeltas;
        bool conflictingMapping = false;
        for (const auto& sourceDelta : sourceDeltas) {
            const uint32_t pmxVertex = sourceDelta.first;
            uint32_t localVertex = pmxVertex;
            if (globalToLocal) {
                auto it = globalToLocal->find(pmxVertex);
                if (it == globalToLocal->end()) {
                    continue;
                }
                localVertex = it->second;
            }
            if (localVertex >= targetPoints.length()) {
                conflictingMapping = true;
                break;
            }
            const std::array<double, 3>& delta = sourceDelta.second;
            const auto inserted = localDeltas.emplace(localVertex, delta);
            if (!inserted.second && inserted.first->second != delta) {
                conflictingMapping = true;
                break;
            }
        }
        if (conflictingMapping) {
            MGlobal::displayWarning("[mmdFastLoad] Skipping vertex morph with conflicting weld mapping.");
            continue;
        }
        for (const auto& localDelta : localDeltas) {
            const uint32_t localVertex = localDelta.first;
            const std::array<double, 3>& delta = localDelta.second;
            const double dx = delta[0];
            const double dy = delta[1];
            const double dz = delta[2];
            targetPoints[localVertex].x += dx * scale;
            targetPoints[localVertex].y += dy * scale;
            targetPoints[localVertex].z += -dz * scale;
            touched = true;
        }
        if (!touched) {
            continue;   // morph does not affect this mesh
        }

        // Lazily create the blendShape deformer on the first real target.
        if (blendShapeNode.empty()) {
            const std::string blendShapeName =
                uniqueName(baseName + "_vertexMorphs", usedNames);
            MStringArray cmdResult;
            MStatus status = MGlobal::executeCommand(
                MString(("blendShape -name " + quoteMelName(blendShapeName) + " " +
                         quoteMelName(baseTransformName)).c_str()),
                cmdResult, false, false);
            if (!status || cmdResult.length() == 0) {
                MGlobal::displayWarning(
                    "[mmdFastLoad] Failed to create vertex morph blendShape.");
                return created;
            }
            blendShapeNode = cmdResult[0].asChar();
        }

        std::string rawName = morph.value("name", std::string());
        if (rawName.empty()) {
            rawName = "morph_" + std::to_string(created);
        }
        const std::string morphName = uniqueName(rawName, usedNames);
        const std::string targetTransformName =
            uniqueName(baseName + "_" + morphName + "_target", usedNames);

        MFnMesh  targetMeshFn;
        MStatus  createStatus;
        MObject  targetMeshObj = targetMeshFn.create(
            static_cast<int>(targetPoints.length()),
            static_cast<int>(polygonCounts.length()),
            targetPoints,
            polygonCounts,
            polygonConnects,
            MObject::kNullObj,
            &createStatus);
        if (!createStatus) {
            MGlobal::displayWarning(
                MString("[mmdFastLoad] Failed to create morph target: ") +
                morphName.c_str());
            continue;
        }

        MDagPath targetDag;
        MDagPath::getAPathTo(targetMeshObj, targetDag);
        MFnTransform targetTransformFn(targetDag.transform());
        targetTransformFn.setName(MString(targetTransformName.c_str()));

        const std::string targetName(targetTransformFn.name().asChar());
        MGlobal::executeCommand(
            MString(("setAttr " + quoteMelName(targetName + ".visibility") + " 0").c_str()),
            false, false);
        MGlobal::executeCommand(
            MString(("parent " + quoteMelName(targetName) + " " +
                     quoteMelName(baseTransformName)).c_str()),
            false, false);

        const std::string editCmd =
            "blendShape -edit -target " + quoteMelName(baseTransformName) + " " +
            std::to_string(created) + " " + quoteMelName(targetName) + " 1.0 " +
            quoteMelName(blendShapeNode);
        MStatus status = MGlobal::executeCommand(MString(editCmd.c_str()), false, false);
        if (!status) {
            MGlobal::displayWarning(
                MString("[mmdFastLoad] Failed to attach morph target: ") +
                morphName.c_str());
            continue;
        }

        MGlobal::executeCommand(
            MString(("aliasAttr " + quoteMelName(morphName) + " " +
                     quoteMelName(blendShapeNode + ".w[" + std::to_string(created) + "]"))
                        .c_str()),
            false, false);
        // Maya stores the target delta on the blendShape deformer when the
        // target is attached. Keeping the temporary mesh afterward only
        // pollutes the user-visible DAG and diverges from the Python importer.
        const MStatus deleteStatus = MGlobal::executeCommand(
            MString(("delete " + quoteMelName(targetName)).c_str()),
            false, false);
        if (!deleteStatus) {
            MGlobal::displayError(
                MString("[mmdFastLoad] Failed to remove temporary morph target: ") +
                targetName.c_str());
            return created;
        }
        sourceMorphIndices.append(static_cast<int>(morphIndex));
        ++created;
    }

    if (created > 0) {
        // Preserve the actual target order, including skipped malformed or
        // welded-away morphs, for the Python Unicode alias bridge.
        MSelectionList selection;
        MObject node;
        MStatus status = selection.add(blendShapeNode.c_str());
        if (status) status = selection.getDependNode(0, node);
        MFnDependencyNode dependency(node, &status);
        if (status) {
            MFnIntArrayData data;
            MObject value = data.create(sourceMorphIndices, &status);
            MFnTypedAttribute attribute;
            MObject attr = attribute.create("mmd_source_morph_indices",
                                           "mmd_source_morph_indices",
                                           MFnData::kIntArray, value, &status);
            if (status) status = dependency.addAttribute(attr);
        }
        if (!status) {
            MGlobal::displayWarning("[mmdFastLoad] Failed to persist morph target indices.");
        }
    }

    return created;
}

} // anonymous namespace

// -----------------------------------------------------------------------
// doIt / redoIt / undoIt
// -----------------------------------------------------------------------

MStatus MmdFastLoad::doIt(const MArgList& args)
{
    if (!parseArgs(args)) {
        return MS::kFailure;
    }

    // Default base name from filename (strip extension)
    if (baseName_.empty()) {
        size_t lastSep = filePath_.find_last_of("/\\");
        std::string fname = (lastSep == std::string::npos)
                                ? filePath_
                                : filePath_.substr(lastSep + 1);
        size_t dot = fname.rfind('.');
        baseName_ = (dot == std::string::npos) ? fname : fname.substr(0, dot);
    }

    return redoIt();
}

// A scalar result asks the importer to repair material ranges before retrying.
// No Maya nodes have been created and this probe must not enter the undo queue.
bool MmdFastLoad::needsFaceRepair(const std::vector<uint32_t>& indices)
{
    if (!checkRepeatedFaces_) return false;
    for (size_t i = 0; i + 2 < indices.size(); i += 3) {
        const auto a = indices[i], b = indices[i + 1], c = indices[i + 2];
        if (a == b || b == c || c == a) {
            needsRepair_ = true;
            setResult(MString("repeatedVertexFaces"));
            return true;
        }
    }
    return false;
}

MStatus MmdFastLoad::redoIt()
{
    needsRepair_ = false;
    // Clear any stale undo state
    transformName_.clear();
    meshName_.clear();
    createdRoots_.clear();

    const std::string safeName = sanitizeName(baseName_);

    // ---- Read PMX file ----
    std::vector<uint8_t> pmxBytes = readBinaryFile(filePath_);
    if (pmxBytes.empty()) {
        MGlobal::displayError(
            MString("[mmdFastLoad] Could not read file: ") +
            mStringFromUtf8(filePath_));
        return MS::kFailure;
    }
    const uint8_t* data = pmxBytes.data();
    const size_t   len  = pmxBytes.size();

    if (enableSplit_) return loadSplit(safeName, data, len);
    return enableVp2Ownership_ ? loadVp2Ownership(safeName, data, len)
                               : loadSingle(safeName, data, len);
}

MStatus MmdFastLoad::loadSingle(const std::string& safeName,
                                const uint8_t* data, size_t len)
{
    // ---- Geometry from typed buffers ----
    std::vector<float>    positions = bufferToFloatsAndFree(
        mmd_runtime_parse_pmx_positions_buffer(data, len));
    std::vector<float>    normals = bufferToFloatsAndFree(
        mmd_runtime_parse_pmx_normals_buffer(data, len));
    std::vector<float>    uvs = bufferToFloatsAndFree(
        mmd_runtime_parse_pmx_uvs_buffer(data, len));
    std::vector<uint32_t> indices = bufferToU32AndFree(
        mmd_runtime_parse_pmx_indices_buffer(data, len));

    if (needsFaceRepair(indices)) return MS::kSuccess;
    if (positions.empty() || indices.empty()) {
        MGlobal::displayError(
            "[mmdFastLoad] PMX parse returned no geometry.\n"
            "  Ensure the mmd-anim FFI library is available and the PMX is valid.");
        return MS::kFailure;
    }

    WeldedFastLoadGeometry welded;
    if (!buildWeldedFastLoadGeometry(data, len, positions, indices, welded)) {
        MGlobal::displayError("[mmdFastLoad] Failed to build complete UV-seam weld plan.");
        return MS::kFailure;
    }
    std::unordered_map<uint32_t, uint32_t> sourceToLocal;
    if (enableMorphs_ && !makeSourceToLocalMap(welded.plan, sourceToLocal)) {
        MGlobal::displayError("[mmdFastLoad] Incomplete UV-seam weld morph mapping.");
        return MS::kFailure;
    }

    BuiltMesh mesh = buildMesh(welded.positions, normals, uvs, welded.indices, scale_,
                               MString((safeName + "_fast").c_str()), &indices);
    if (!mesh.ok) {
        MGlobal::displayError("[mmdFastLoad] MFnMesh::create failed.");
        return MS::kFailure;
    }
    MSelectionList provenanceSelection;
    MObject provenanceTransform;
    if (!provenanceSelection.add(mesh.transformName) ||
        !provenanceSelection.getDependNode(0, provenanceTransform) ||
        !writeWeldProvenance(provenanceTransform, welded.plan)) {
        MGlobal::displayError("[mmdFastLoad] Failed to persist UV-seam weld provenance.");
        MDagModifier cleanup;
        cleanup.deleteNode(provenanceTransform);
        cleanup.doIt();
        return MS::kFailure;
    }

    // ---- Vertex morphs (non-geometry JSON) ----
    if (enableMorphs_) {
        json nonGeo = parseJsonBufferAndFree(
            mmd_runtime_parse_pmx_non_geometry_json(data, len));
        if (nonGeo.is_object() && nonGeo.contains("morphs")) {
            const unsigned int created = buildVertexMorphBlendShapes(
                nonGeo["morphs"], mesh.transformName, mesh.points,
                mesh.polygonCounts, mesh.polygonConnects, scale_,
                &sourceToLocal);
            if (created > 0) {
                MGlobal::displayInfo(
                    MString("[mmdFastLoad] Created vertex morph targets: ") +
                    std::to_string(created).c_str());
            }
        }
    }

    transformName_ = mesh.transformName;
    meshName_      = mesh.meshName;
    createdRoots_.append(mesh.transformName);

    MStringArray result;
    result.append(transformName_);
    result.append(meshName_);
    setResult(result);

    MGlobal::displayInfo(
        MString("[mmdFastLoad] Created mesh: ") + transformName_ +
        " (" + meshName_ + ")");
    return MS::kSuccess;
}

MStatus MmdFastLoad::loadSplit(const std::string& safeName,
                              const uint8_t* data, size_t len)
{
    // Share the PMX parse and weld signatures across every material.
    const std::unique_ptr<mmd_runtime_pmx_material_split_t,
                         decltype(&mmd_runtime_pmx_material_split_free)> split(
        mmd_runtime_pmx_material_split_create(data, len, 0u),
        &mmd_runtime_pmx_material_split_free);
    if (!split) return MS::kFailure;
    const size_t meshCount = mmd_runtime_pmx_material_split_mesh_count(split.get());
    const json manifest = parseJsonBufferAndFree(
        mmd_runtime_pmx_material_split_manifest_json(split.get()));
    const json nonGeo = parseJsonBufferAndFree(
        mmd_runtime_parse_pmx_non_geometry_json(data, len));
    if (!meshCount || !manifest.contains("meshes") ||
        !manifest["meshes"].is_array() || manifest["meshes"].size() != meshCount ||
        !nonGeo.contains("materials") || !nonGeo["materials"].is_array()) {
        MGlobal::displayError("[mmdFastLoad] Incomplete material-split metadata.");
        return MS::kFailure;
    }
    std::vector<std::vector<uint32_t>> materialIndices(meshCount);
    for (size_t i = 0; i < meshCount; ++i) {
        materialIndices[i] = bufferToU32AndFree(
            mmd_runtime_pmx_material_split_indices_buffer(split.get(), i));
        if (needsFaceRepair(materialIndices[i])) return MS::kSuccess;
    }
    MmdUvSeamWeldGeometry geometry;
    if (!loadMmdUvSeamWeldGeometry(std::vector<uint8_t>(data, data + len), geometry)) {
        return MS::kFailure;
    }
    const size_t sourceCount = geometry.positions.size() / 3U;
    std::vector<float> sourceNormals(sourceCount * 3U);
    std::vector<float> sourceUvs(sourceCount * 2U);
    const auto modelDirectory = nativeModelDirectory(filePath_);
    std::unordered_map<std::string, DecodedTextureAlpha> alphaCache;

    MStatus status;
    MFnTransform groupFn;
    MObject group = groupFn.create(MObject::kNullObj, &status);
    if (!status) return status;
    groupFn.setName(MString((safeName + "_fast").c_str()));
    auto fail = [&]() {
        MDagModifier cleanup;
        cleanup.deleteNode(group);
        cleanup.doIt();
        MGlobal::displayError("[mmdFastLoad] Material-split construction failed.");
        return MS::kFailure;
    };
    std::set<std::string> usedNames;
    try {
        for (size_t i = 0; i < meshCount; ++i) {
            const json& entry = manifest["meshes"][i];
            if (!entry.contains("originalMaterialIndex") ||
                !entry.contains("originalVertexIndices") ||
                !entry["originalVertexIndices"].is_array()) return fail();
            const size_t materialIndex = entry["originalMaterialIndex"].get<size_t>();
            if (materialIndex >= nonGeo["materials"].size() ||
                materialIndex > static_cast<size_t>(std::numeric_limits<int>::max())) return fail();
            const auto positions = bufferToFloatsAndFree(
                mmd_runtime_pmx_material_split_positions_buffer(split.get(), i));
            const auto normals = bufferToFloatsAndFree(
                mmd_runtime_pmx_material_split_normals_buffer(split.get(), i));
            const auto uvs = bufferToFloatsAndFree(
                mmd_runtime_pmx_material_split_uvs_buffer(split.get(), i));
            const auto indices = std::move(materialIndices[i]);
            if (positions.empty() && indices.empty()) continue;
            size_t vertexCount = 0;
            if (!validateFastLoadGeometry("material-split geometry", positions, normals,
                                          uvs, indices, &vertexCount)) return fail();
            const auto sources = entry["originalVertexIndices"].get<std::vector<uint32_t>>();
            if (sources.size() != vertexCount) return fail();
            std::vector<int> sourceToOldLocal(sourceCount, -1);
            for (size_t v = 0; v < sources.size(); ++v) {
                if (sources[v] >= sourceCount || v > static_cast<size_t>(std::numeric_limits<int>::max())) return fail();
                sourceToOldLocal[sources[v]] = static_cast<int>(v);
                // Reuse the split handle's buffers instead of reparsing the PMX.
                std::copy_n(normals.data() + v * 3U, 3U, sourceNormals.data() + sources[v] * 3U);
                std::copy_n(uvs.data() + v * 2U, 2U, sourceUvs.data() + sources[v] * 2U);
            }
            std::vector<int> counts(indices.size() / 3U, 3);
            std::vector<int> connects(indices.size());
            std::vector<uint32_t> sourceCorners(indices.size());
            for (size_t face = 0; face < counts.size(); ++face) {
                for (size_t corner = 0; corner < 3; ++corner) {
                    const size_t slot = face * 3U + corner;
                    const uint32_t local = indices[slot];
                    if (local >= sources.size()) return fail();
                    sourceCorners[slot] = sources[local];
                    connects[face * 3U + 2U - corner] = static_cast<int>(local);
                }
            }
            MmdUvSeamWeldPlan plan;
            if (!buildMmdUvSeamWeldPlan(geometry, sources, sourceToOldLocal,
                                        counts, connects, plan)) return fail();
            std::vector<float> weldedPositions;
            for (uint32_t source : plan.localToSource) {
                if (source >= sourceCount) return fail();
                const auto begin = geometry.positions.begin() + source * 3U;
                weldedPositions.insert(weldedPositions.end(), begin, begin + 3U);
            }
            std::vector<uint32_t> weldedIndices(indices.size());
            for (size_t face = 0; face < counts.size(); ++face) {
                for (size_t corner = 0; corner < 3; ++corner) {
                    weldedIndices[face * 3U + corner] =
                        static_cast<uint32_t>(plan.remappedPolygonConnects[face * 3U + 2U - corner]);
                }
            }
            const json& material = nonGeo["materials"][materialIndex];
            const std::string name = uniqueName(safeName + "_material_" + std::to_string(materialIndex), usedNames);
            BuiltMesh mesh = buildMesh(weldedPositions, sourceNormals, sourceUvs,
                                       weldedIndices, scale_, MString(name.c_str()), &sourceCorners, &sources);
            MSelectionList selection;
            MObject transform;
            if (!selection.add(mesh.transformName) || !selection.getDependNode(0, transform)) return fail();
            // Parent immediately so every later failure removes this mesh too.
            MDagModifier parent;
            if (!parent.reparentNode(transform, group) || !parent.doIt()) return fail();
            if (!mesh.ok || !writeWeldProvenance(transform, plan)) return fail();
            MFnDagNode transformFn(transform);
            const MObject meshObject = transformFn.child(0);
            MFnNumericAttribute indexAttribute;
            const MObject index = indexAttribute.create("mmd_material_index", "mmd_material_index",
                MFnNumericData::kInt, static_cast<int>(materialIndex), &status);
            if (!status || !transformFn.addAttribute(index)) return fail();
            if (!assignInitialShadingGroup(meshObject)) return fail();
            if (enableMorphs_ && nonGeo.contains("morphs") && nonGeo["morphs"].is_array()) {
                std::unordered_map<uint32_t, uint32_t> mapping;
                for (size_t source = 0; source < plan.sourceToLocal.size(); ++source) {
                    if (plan.sourceToLocal[source] >= 0)
                        mapping.emplace(static_cast<uint32_t>(source), static_cast<uint32_t>(plan.sourceToLocal[source]));
                }
                buildVertexMorphBlendShapes(nonGeo["morphs"], transformFn.fullPathName(),
                    mesh.points, mesh.polygonCounts, mesh.polygonConnects, scale_, &mapping);
            }
            if (enableVp2Ownership_) {
                mmd::MmdRenderQueueInput input;
                input.materialIndex = materialIndex;
                input.submeshIndex = 0;
                populateNativeMaterial(material, modelDirectory, input);
                input.transparencyMode = materialTransparencyMode(material);
                classifyMaterialTextureAlpha(input, alphaCache, uvs, indices);
                std::vector<uint32_t> localSources;
                for (uint32_t source : sources) {
                    const int local = plan.sourceToLocal[source];
                    if (local < 0) return fail();
                    localSources.push_back(static_cast<uint32_t>(local));
                }
                if (buildVp2Proxy(MString((name + "_render").c_str()), transform, meshObject,
                        {positions}, {normals}, {uvs}, {indices}, {input}, scale_, {localSources}).isNull()) return fail();
            }
        }
    } catch (const json::exception& error) {
        MGlobal::displayError(MString("[mmdFastLoad] Invalid split metadata: ") + error.what());
        return fail();
    }
    transformName_ = groupFn.fullPathName();
    meshName_.clear();
    createdRoots_.append(transformName_);
    MStringArray result;
    result.append(transformName_);
    setResult(result);
    return MS::kSuccess;
}

MStatus MmdFastLoad::loadVp2Ownership(const std::string& safeName,
                                      const uint8_t* data,
                                      size_t len)
{
    // This path intentionally keeps one ordinary source mesh as the DG
    // authority while the material-split shape owns only VP2 draw buffers.
    mmd_runtime_pmx_material_split_t* split =
        mmd_runtime_pmx_material_split_create(data, len, /*flags=*/0u);
    if (!split) {
        MGlobal::displayError(
            "[mmdFastLoad] VP2 ownership split creation failed.");
        return MS::kFailure;
    }

    const size_t meshCount = mmd_runtime_pmx_material_split_mesh_count(split);
    if (meshCount == 0U) {
        MGlobal::displayError(
            "[mmdFastLoad] VP2 ownership split produced no meshes.");
        mmd_runtime_pmx_material_split_free(split);
        return MS::kFailure;
    }

    auto releaseSplit = [&split]() {
        if (split) {
            mmd_runtime_pmx_material_split_free(split);
            split = nullptr;
        }
    };
    auto failBeforeMutation = [&releaseSplit](const char* reason) {
        MGlobal::displayError(
            MString("[mmdFastLoad] VP2 ownership validation failed: ") +
            reason);
        releaseSplit();
        return MS::kFailure;
    };

    // Parse and validate every source buffer before creating any Maya node.
    std::vector<float> sourcePositions = bufferToFloatsAndFree(
        mmd_runtime_parse_pmx_positions_buffer(data, len));
    std::vector<float> sourceNormals = bufferToFloatsAndFree(
        mmd_runtime_parse_pmx_normals_buffer(data, len));
    std::vector<float> sourceUvs = bufferToFloatsAndFree(
        mmd_runtime_parse_pmx_uvs_buffer(data, len));
    std::vector<uint32_t> sourceIndices = bufferToU32AndFree(
        mmd_runtime_parse_pmx_indices_buffer(data, len));
    if (needsFaceRepair(sourceIndices)) {
        releaseSplit();
        return MS::kSuccess;
    }
    size_t sourceVertexCount = 0U;
    if (!validateFastLoadGeometry("whole-model geometry", sourcePositions,
                                  sourceNormals, sourceUvs, sourceIndices,
                                  &sourceVertexCount)) {
        releaseSplit();
        return MS::kFailure;
    }
    if (sourceVertexCount >
        static_cast<size_t>(std::numeric_limits<uint32_t>::max())) {
        return failBeforeMutation("whole-model vertex count exceeds mapping range");
    }
    WeldedFastLoadGeometry welded;
    if (!buildWeldedFastLoadGeometry(data, len, sourcePositions, sourceIndices,
                                     welded)) {
        return failBeforeMutation("whole-model UV-seam weld plan is incomplete");
    }
    std::unordered_map<uint32_t, uint32_t> sourceToLocal;
    if (enableMorphs_ && !makeSourceToLocalMap(welded.plan, sourceToLocal)) {
        return failBeforeMutation("whole-model UV-seam weld morph mapping is incomplete");
    }

    json manifest = parseJsonBufferAndFree(
        mmd_runtime_pmx_material_split_manifest_json(split));
    json nonGeo = parseJsonBufferAndFree(
        mmd_runtime_parse_pmx_non_geometry_json(data, len));
    const json* materials = (nonGeo.is_object() && nonGeo.contains("materials") &&
                             nonGeo["materials"].is_array())
                                ? &nonGeo["materials"]
                                : nullptr;
    const json* manifestMeshes =
        (manifest.is_object() && manifest.contains("meshes") &&
         manifest["meshes"].is_array())
                                     ? &manifest["meshes"]
                                     : nullptr;
    if (!manifestMeshes || manifestMeshes->size() != meshCount) {
        return failBeforeMutation("material-split manifest does not cover every submesh");
    }
    const std::filesystem::path modelDirectory = nativeModelDirectory(filePath_);

    std::vector<mmd::MmdRenderQueueInput> queueInputs;
    queueInputs.reserve(meshCount);
    for (size_t i = 0; i < meshCount; ++i) {
        if (!(*manifestMeshes)[i].is_object()) {
            return failBeforeMutation("material-split manifest contains a non-object mesh entry");
        }
        size_t originalMaterialIndex = i;
        const auto materialIndexValue =
            (*manifestMeshes)[i].find("originalMaterialIndex");
        if (materialIndexValue != (*manifestMeshes)[i].end()) {
            if (!materialIndexValue->is_number_unsigned() &&
                !materialIndexValue->is_number_integer()) {
                return failBeforeMutation(
                    "manifest material index is not an integer");
            }
            uint64_t rawMaterialIndex = 0U;
            try {
                if (materialIndexValue->is_number_unsigned()) {
                    rawMaterialIndex = materialIndexValue->get<uint64_t>();
                } else {
                    const int64_t signedIndex =
                        materialIndexValue->get<int64_t>();
                    if (signedIndex < 0) {
                        return failBeforeMutation(
                            "manifest material index is negative");
                    }
                    rawMaterialIndex = static_cast<uint64_t>(signedIndex);
                }
            } catch (const json::exception&) {
                return failBeforeMutation(
                    "manifest material index cannot be read");
            }
            if (rawMaterialIndex >
                static_cast<uint64_t>(std::numeric_limits<size_t>::max())) {
                return failBeforeMutation("manifest material index is too large");
            }
            originalMaterialIndex = static_cast<size_t>(rawMaterialIndex);
        }
        if (materials && originalMaterialIndex >= materials->size()) {
            return failBeforeMutation("manifest material index is out of range");
        }

        mmd::MmdRenderQueueInput input;
        input.materialIndex = originalMaterialIndex;
        input.submeshIndex = i;
        if (materials && originalMaterialIndex < materials->size()) {
            const json& material = (*materials)[originalMaterialIndex];
            populateNativeMaterial(material, modelDirectory, input);
            // Keep the authored PMX mode when present.  An empty mode falls
            // back to diffuse alpha in the queue classifier, so materials
            // with alpha below one enter the native translucent pass.
            input.transparencyMode = materialTransparencyMode(material);
        }
        queueInputs.push_back(std::move(input));
    }
    std::vector<std::vector<float>> submeshPositions(meshCount);
    std::vector<std::vector<float>> submeshNormals(meshCount);
    std::vector<std::vector<float>> submeshUvs(meshCount);
    std::vector<std::vector<uint32_t>> submeshIndices(meshCount);
    std::vector<std::vector<uint32_t>> submeshSourceIndices(meshCount);
    for (size_t i = 0; i < meshCount; ++i) {
        submeshPositions[i] = bufferToFloatsAndFree(
            mmd_runtime_pmx_material_split_positions_buffer(split, i));
        submeshNormals[i] = bufferToFloatsAndFree(
            mmd_runtime_pmx_material_split_normals_buffer(split, i));
        submeshUvs[i] = bufferToFloatsAndFree(
            mmd_runtime_pmx_material_split_uvs_buffer(split, i));
        submeshIndices[i] = bufferToU32AndFree(
            mmd_runtime_pmx_material_split_indices_buffer(split, i));
        size_t submeshVertexCount = 0U;
        if (!validateFastLoadGeometry(
                "material-split submesh " + std::to_string(i),
                submeshPositions[i], submeshNormals[i], submeshUvs[i],
                submeshIndices[i], &submeshVertexCount)) {
            releaseSplit();
            return MS::kFailure;
        }

        const json& manifestMesh = (*manifestMeshes)[i];
        const auto sourceMapping = manifestMesh.find("originalVertexIndices");
        if (sourceMapping == manifestMesh.end() || !sourceMapping->is_array() ||
            sourceMapping->size() != submeshVertexCount) {
            return failBeforeMutation(
                "manifest source mapping does not match submesh vertex count");
        }
        submeshSourceIndices[i].reserve(submeshVertexCount);
        for (const json& value : *sourceMapping) {
            if (!value.is_number_unsigned() && !value.is_number_integer()) {
                return failBeforeMutation("manifest source mapping contains a non-integer");
            }
            uint64_t sourceIndex = 0U;
            try {
                if (value.is_number_unsigned()) {
                    sourceIndex = value.get<uint64_t>();
                } else {
                    const int64_t signedIndex = value.get<int64_t>();
                    if (signedIndex < 0) {
                        return failBeforeMutation("manifest source mapping contains a negative index");
                    }
                    sourceIndex = static_cast<uint64_t>(signedIndex);
                }
            } catch (const json::exception&) {
                return failBeforeMutation("manifest source mapping index cannot be read");
            }
            if (sourceIndex >= sourceVertexCount ||
                sourceIndex > std::numeric_limits<uint32_t>::max()) {
                return failBeforeMutation("manifest source mapping index is outside source vertices");
            }
            const int local = welded.plan.sourceToLocal[static_cast<size_t>(sourceIndex)];
            if (local < 0 || static_cast<uint32_t>(local) >= welded.plan.vertexCount) {
                return failBeforeMutation("manifest source mapping has no welded local vertex");
            }
            submeshSourceIndices[i].push_back(
                static_cast<uint32_t>(local));
        }
    }
    // Classify texture alpha once during import, using only texels covered by
    // each material's UV triangles.  This is intentionally outside the VP2
    // frame/update path: soft-alpha textures (for example hair shadows) must
    // use the translucent technique even when authored diffuse alpha is 1.
    std::unordered_map<std::string, DecodedTextureAlpha> alphaCache;
    for (size_t i = 0; i < meshCount; ++i) {
        classifyMaterialTextureAlpha(queueInputs[i], alphaCache, submeshUvs[i], submeshIndices[i]);
    }
    releaseSplit();

    const std::vector<mmd::MmdRenderQueueEntry> renderQueue =
        mmd::buildMmdRenderQueue(queueInputs);
    if (renderQueue.size() != meshCount) {
        return failBeforeMutation("material queue does not cover every submesh");
    }
    for (const mmd::MmdRenderQueueEntry& entry : renderQueue) {
        if (entry.submeshIndex >= meshCount ||
            !mmd::findMmdRenderQueueInput(queueInputs, entry)) {
            return failBeforeMutation("material queue contains an invalid entry");
        }
    }

    auto deleteRoot = [](const MObject& rootObject) {
        if (rootObject.isNull()) {
            return;
        }
        MDagModifier cleanup;
        if (cleanup.deleteNode(rootObject)) {
            cleanup.doIt();
        }
    };
    auto deleteRootByName = [&deleteRoot](const MString& rootName) {
        if (rootName.length() == 0U) {
            return;
        }
        MSelectionList selection;
        MObject rootObject;
        if (selection.add(rootName) &&
            selection.getDependNode(0, rootObject)) {
            deleteRoot(rootObject);
        }
    };

    // The source mesh is the ordinary Maya DG owner.  Its blendShape targets
    // are therefore created before the proxy connection is made.
    BuiltMesh sourceMesh = buildMesh(
        welded.positions, sourceNormals, sourceUvs, welded.indices, scale_,
        MString((safeName + "_fast").c_str()), &sourceIndices);
    if (!sourceMesh.ok) {
        MGlobal::displayError("[mmdFastLoad] Failed to build VP2 source mesh.");
        deleteRootByName(sourceMesh.transformName);
        return MS::kFailure;
    }

    MStatus status;
    MSelectionList sourceSelection;
    MObject sourceTransformObject = MObject::kNullObj;
    if (!sourceSelection.add(sourceMesh.transformName) ||
        !sourceSelection.getDependNode(0, sourceTransformObject)) {
        MGlobal::displayError(
            "[mmdFastLoad] Failed to resolve VP2 source transform.");
        deleteRootByName(sourceMesh.transformName);
        return MS::kFailure;
    }
    if (!writeWeldProvenance(sourceTransformObject, welded.plan)) {
        MGlobal::displayError("[mmdFastLoad] Failed to persist VP2 UV-seam weld provenance.");
        deleteRoot(sourceTransformObject);
        return MS::kFailure;
    }
    sourceSelection.clear();
    MObject sourceMeshObject = MObject::kNullObj;
    if (!sourceSelection.add(sourceMesh.meshName) ||
        !sourceSelection.getDependNode(0, sourceMeshObject)) {
        MGlobal::displayError("[mmdFastLoad] Failed to resolve VP2 source mesh.");
        deleteRoot(sourceTransformObject);
        return MS::kFailure;
    }
    // The HLSL native override is intentionally DX11-only.  Give the ordinary
    // source mesh Maya's default material so unsupported VP2 APIs display a
    // neutral fallback instead of Maya's bright-green unassigned-material
    // diagnostic.  The Python wrapper may replace this with authored PMX
    // materials after the command returns.
    if (!assignInitialShadingGroup(sourceMeshObject)) {
        MGlobal::displayError(
            "[mmdFastLoad] Failed to assign the VP2 source fallback material.");
        deleteRoot(sourceTransformObject);
        return MS::kFailure;
    }

    if (enableMorphs_) {
        const json* morphs =
            (nonGeo.is_object() && nonGeo.contains("morphs") &&
             nonGeo["morphs"].is_array())
                ? &nonGeo["morphs"]
                : nullptr;
        if (morphs) {
            buildVertexMorphBlendShapes(
                *morphs, sourceMesh.transformName, sourceMesh.points,
                sourceMesh.polygonCounts, sourceMesh.polygonConnects, scale_,
                &sourceToLocal);
        }
    }

    const MObject shapeObject = buildVp2Proxy(
        MString((safeName + "_render").c_str()), sourceTransformObject,
        sourceMeshObject, submeshPositions, submeshNormals, submeshUvs,
        submeshIndices, queueInputs, scale_, submeshSourceIndices);
    if (shapeObject.isNull()) {
        deleteRoot(sourceTransformObject);
        return MS::kFailure;
    }

    MStatus sourceTransformStatus;
    MFnDagNode sourceTransformFn(sourceTransformObject, &sourceTransformStatus);
    MStatus sourceMeshStatus;
    MFnDagNode sourceMeshFn(sourceMeshObject, &sourceMeshStatus);
    MStatus shapeStatus;
    MFnDagNode shapeFn(shapeObject, &shapeStatus);
    if (!sourceTransformStatus || !sourceMeshStatus || !shapeStatus) {
        deleteRoot(sourceTransformObject);
        return MS::kFailure;
    }
    MStatus rootPathStatus;
    const MString rootName = sourceTransformFn.fullPathName(&rootPathStatus);
    MStatus sourceMeshPathStatus;
    const MString sourceMeshPath =
        sourceMeshFn.fullPathName(&sourceMeshPathStatus);
    MStatus shapePathStatus;
    const MString shapePath = shapeFn.fullPathName(&shapePathStatus);
    if (!rootPathStatus || !sourceMeshPathStatus || !shapePathStatus) {
        deleteRoot(sourceTransformObject);
        return MS::kFailure;
    }

    transformName_ = rootName;
    meshName_ = sourceMeshPath;
    createdRoots_.append(rootName);

    MStringArray result;
    result.append(rootName);
    result.append(sourceMeshPath);
    result.append(shapePath);
    setResult(result);

    MGlobal::displayInfo(
        MString("[mmdFastLoad] Created VP2 source/proxy pair: ") +
        sourceMeshPath + " + " + shapePath + " (queue entries=" +
        std::to_string(queueInputs.size()).c_str() + ")");
    return MS::kSuccess;
}

MStatus MmdFastLoad::undoIt()
{
    if (createdRoots_.length() == 0) {
        return MS::kSuccess;  // nothing to undo
    }

    MDagModifier dagMod;
    for (unsigned int i = 0; i < createdRoots_.length(); ++i) {
        MSelectionList sel;
        if (!sel.add(createdRoots_[i]) || sel.length() == 0) {
            continue;
        }
        MObject node;
        MStatus status = sel.getDependNode(0, node);
        if (!status || !node.hasFn(MFn::kDagNode)) {
            continue;
        }
        status = dagMod.deleteNode(node);
        if (!status) {
            return status;
        }
    }
    MStatus status = dagMod.doIt();
    if (!status) {
        return status;
    }

    transformName_.clear();
    meshName_.clear();
    createdRoots_.clear();
    return MS::kSuccess;
}

bool MmdFastLoad::isUndoable() const
{
    return !needsRepair_;
}
