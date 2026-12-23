#pragma once

#include "MmdRenderShape.h"
#include <maya/MFnDagNode.h>
#include <maya/MFnSingleIndexedComponent.h>
#include <maya/MHWGeometry.h>
#include <maya/MViewport2Renderer.h>
#include <d3d11.h>
#include <wrl/client.h>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <utility>
#include <vector>

// Borrow Maya buffers only during the data server callback. The ordered and
// shadow passes consume private copies, never a handle from a previous frame.
class MmdVp2Streams {
    using Geometry = MHWRender::MGeometry;
    using Scene = MHWRender::MDataServerOperation::MViewportScene;
    using Buffer = Microsoft::WRL::ComPtr<ID3D11Buffer>;
    using Items = std::vector<MHWRender::MRenderItem*>;
    struct Buffers {
        Buffer positions, normals;
        unsigned count = 0;
    } buffers_;
    MObjectHandle source_, proxy_;
    unsigned long long revision_ = 0;
    std::vector<unsigned> mapping_;

    static bool copy(ID3D11Device* device, ID3D11DeviceContext* context,
                     MHWRender::MVertexBuffer& stream, Buffer& destination)
    {
        auto* buffer = static_cast<ID3D11Buffer*>(stream.resourceHandle());
        if (!buffer) return false;
        D3D11_BUFFER_DESC desc{};
        buffer->GetDesc(&desc);
        const UINT bytes = stream.vertexCount() * 12U;
        if (desc.ByteWidth < bytes) return false;
        if (!destination) {
            D3D11_BUFFER_DESC target{};
            target.ByteWidth = bytes;
            target.BindFlags = D3D11_BIND_VERTEX_BUFFER;
            if (FAILED(device->CreateBuffer(&target, nullptr, destination.GetAddressOf())))
                return false;
        }
        const D3D11_BOX region{0, 0, 0, bytes, 1, 1};
        context->CopySubresourceRegion(destination.Get(), 0, 0, 0, 0, buffer, 0, &region);
        return true;
    }

    static bool addFaces(MHWRender::MRenderItem& item, std::vector<unsigned>& corners)
    {
        MStatus status;
        MFnSingleIndexedComponent component(item.shadingComponent(), &status);
        MIntArray faces;
        if (!status || !component.getElements(faces) || !faces.length()) return false;
        auto* ib = item.geometry()->indexBuffer(0);
        if (!ib || ib->dataType() != Geometry::kUnsignedInt32 ||
            ib->size() != faces.length() * 3ULL) return false;
        auto* indices = static_cast<const unsigned*>(ib->map());
        if (!indices) return false;
        bool valid = true;
        for (unsigned i = 0; i < faces.length(); ++i) {
            const size_t first = size_t(faces[i]) * 3;
            if (first >= corners.size() || corners[first] != UINT_MAX) {
                valid = false;
                break;
            }
            for (unsigned c = 0; c < 3; ++c)
                corners[first + c] = indices[i * 3 + c];
        }
        ib->unmap();
        return valid;
    }

    static bool sameVector(const float* a, const float* b)
    {
        return std::equal(a, a + 3, b, [](float x, float y) {
            return std::abs(x - y) <= 1e-5f;
        });
    }

    static bool matches(const std::vector<unsigned>& mapping, MHWRender::MVertexBuffer& stream,
                        const std::vector<float>& values, const float* fallbackNormals = nullptr)
    {
        if (values.size() != mapping.size() * 3U) return false;
        auto* data = static_cast<const float*>(stream.map());
        if (!data) return false;
        bool valid = true;
        for (size_t i = 0; valid && i < mapping.size(); ++i) {
            if (mapping[i] == UINT_MAX) continue;
            const float* sample = data + mapping[i] * 3U;
            if (fallbackNormals && sample[0] == 0 && sample[1] == 0 && sample[2] == 0)
                sample = fallbackNormals + i * 3U;
            valid = sameVector(values.data() + i * 3U, sample);
        }
        stream.unmap();
        return valid;
    }

    bool collectItems(const Scene& scene, const MDagPath& source, Items& items, bool& rebuild)
    {
        for (size_t i = 0; i < scene.mCount; ++i) {
            auto* item = scene.mItems[i];
            if (!item || !(item->sourceDagPath() == source)) continue;
            // Selection and wire overlays can outlive their geometry after
            // deselection. Only triangle items contribute PMX face corners.
            if (item->primitive() != Geometry::kTriangles) continue;
            reason = "consolidated";
            if (item->isConsolidated()) return false;
            reason = "multi draw";
            if (item->isMultiDraw()) return false;
            reason = "missing geometry";
            if (!item->geometry()) return false;
            reason = "index buffers";
            if (item->geometry()->indexBufferCount() != 1) return false;
            items.push_back(item);
            if (scene.mFlags[i] & (Scene::MVS_new | Scene::MVS_changedTopo |
                                   Scene::MVS_changedEffect)) rebuild = true;
        }
        reason = "no source items";
        return !items.empty();
    }

    bool buildMapping(MmdRenderShape& shape, const Items& items,
                      MHWRender::MVertexBuffer& positions, MHWRender::MVertexBuffer& normals,
                      std::vector<unsigned>& mapping)
    {
        reason = "geometry";
        shape.updateEvaluatedData();
        if (!shape.hasValidGeometry()) return false;
        const unsigned count = positions.vertexCount();
        const auto& g = shape.geometry();
        size_t size = 0;
        for (const auto& group : g.queueGeometry) size += group.indices.size();
        reason = "faces";
        if (!size || size % 3) return false;
        std::vector<unsigned> corners(size, UINT_MAX);
        for (auto* item : items)
            if (!addFaces(*item, corners)) return false;
        for (unsigned index : corners)
            if (index >= count) return false;
        mapping = g.sourceCornerIndices;
        // Untextured VP2 items may omit UVs. Slot zero always carries
        // PMX UVs, so only vertices sharing a slot need identical UVs.
        reason = "shared attributes";
        const auto& authored = shape.staticNormals();
        if (authored.size() != mapping.size() * 3U ||
            g.sourceVertexIndices.size() != mapping.size() ||
            g.uvs.size() != mapping.size() * 2U) return false;
        std::vector<unsigned> owners(count, UINT_MAX);
        for (size_t i = 0; i < mapping.size(); ++i) {
            auto& corner = mapping[i];
            if (corner == UINT_MAX) continue;
            if (corner >= size) return false;
            corner = corners[corner];
            auto& owner = owners[corner];
            if (owner == UINT_MAX) {
                owner = static_cast<unsigned>(i);
                continue;
            }
            // VP2 can merge nearly identical normals across materials.
            // Apply the same tolerance as the evaluated stream check.
            if (g.sourceVertexIndices[owner] != g.sourceVertexIndices[i] ||
                !sameVector(authored.data() + 3ULL * owner, authored.data() + 3U * i) ||
                g.uvs[2U * owner] != g.uvs[2U * i] ||
                g.uvs[2U * owner + 1U] != g.uvs[2U * i + 1U]) return false;
        }
        for (const auto& group : g.queueGeometry)
            for (unsigned index : group.indices) {
                const size_t id = size_t(group.vertexOffset) + index;
                if (id >= mapping.size() || mapping[id] == UINT_MAX) return false;
            }
        reason = "position";
        if (!matches(mapping, positions, g.positions)) return false;
        reason = "normal";
        if (!matches(mapping, normals, g.normals, authored.data())) return false;
        return true;
    }

public:
    static bool enabled()
    {
        const char* value = std::getenv("MMD_TOOLS_VP2_STREAMS");
        return !value || (value[0] == '1' && !value[1]);
    }

    Microsoft::WRL::ComPtr<ID3D11InputLayout> layout;
    ID3D11Buffer* positions() const { return buffers_.positions.Get(); }
    ID3D11Buffer* normals() const { return buffers_.normals.Get(); }
    const char* reason = "inactive";

    bool capture(const Scene& scene, const MDagPath& source, MmdRenderShape& shape,
                 ID3D11Device* device, ID3D11DeviceContext* context, bool& mappingChanged)
    {
        // Any early return forces a fresh validation, even if the draw is skipped.
        const auto revision = std::exchange(revision_, 0);
        mappingChanged = false;
        reason = "input layout";
        if (!layout) return false;
        reason = "instance";
        if (source.isInstanced()) return false;
        reason = "scene flags";
        if (!scene.mFlags) return false;
        bool rebuild = !revision || revision != shape.geometryBufferRevision() ||
                       source_ != MObjectHandle(source.node()) ||
                       proxy_ != MObjectHandle(shape.thisMObject());
        Items items;
        if (!collectItems(scene, source, items, rebuild)) return false;
        reason = "layout";
        auto* geo = items.front()->geometry();
        if (geo->vertexBufferCount() < 2) return false;
        auto* p = geo->vertexBuffer(0);
        auto* n = geo->vertexBuffer(1);
        if (!p || !n || !p->vertexCount() || p->vertexCount() > UINT_MAX / 96U)
            return false;
        const auto valid = [p](MHWRender::MVertexBuffer* v, Geometry::Semantic type, int dim) {
            const auto& d = v->descriptor();
            return v->vertexCount() == p->vertexCount() && d.semantic() == type &&
                   d.dataType() == Geometry::kFloat && d.dimension() == dim &&
                   d.offset() == 0 && d.stride() == dim;
        };
        if (!valid(p, Geometry::kPosition, 3) || !valid(n, Geometry::kNormal, 3)) return false;
        reason = "shared buffers";
        for (size_t j = 1; j < items.size(); ++j) {
            auto* other = items[j]->geometry();
            if (other->vertexBufferCount() < 2) return false;
            for (int i = 0; i < 2; ++i) {
                auto* stream = other->vertexBuffer(i);
                if (!stream || stream->resourceHandle() != geo->vertexBuffer(i)->resourceHandle())
                    return false;
            }
        }
        const bool resized = buffers_.count != p->vertexCount();
        rebuild = rebuild || resized;
        std::vector<unsigned> mapping;
        if (rebuild && !buildMapping(shape, items, *p, *n, mapping)) return false;

        // Shadow projection must track the deformed mesh even on frames
        // where the proxy does not pull CPU positions.
        reason = "bounds";
        MStatus status;
        MFnDagNode mesh(source, &status);
        if (!status) return false;
        const auto bounds = mesh.boundingBox(&status);
        if (!status) return false;
        // Reuse the current allocations unless the vertex count changes.
        // A failed resize must not replace just one of the two buffers.
        Buffers replacement;
        auto& target = resized ? replacement : buffers_;
        reason = "copy";
        if (!copy(device, context, *p, target.positions) ||
            !copy(device, context, *n, target.normals)) return false;

        if (resized) {
            replacement.count = p->vertexCount();
            buffers_ = std::move(replacement);
        }
        if (rebuild) {
            // Camera refreshes can revalidate an unchanged mapping.
            mappingChanged = resized || mapping != mapping_;
            mapping_ = std::move(mapping);
            source_ = MObjectHandle(source.node());
            proxy_ = MObjectHandle(shape.thisMObject());
        }
        revision_ = rebuild ? shape.geometryBufferRevision() : revision;
        shape.setStreamBounds(bounds);
        reason = "";
        return true;
    }

    void invalidate() { revision_ = 0; }

    // collectFrame has already applied each queue's vertexOffset. Only
    // UVs and the fallback normal are read from the static slot.
    template<class Vertex>
    void remap(std::vector<Vertex>& vertices, std::vector<unsigned>& indices) const
    {
        std::vector<Vertex> reordered(buffers_.count);
        for (auto& index : indices) {
            const unsigned slot = mapping_[index];
            reordered[slot] = vertices[index];
            index = slot;
        }
        vertices.swap(reordered);
    }
};
